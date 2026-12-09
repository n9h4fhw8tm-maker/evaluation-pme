"""Parcours d'import et de validation via l'API, sur des dépôts synthétiques (données fictives)."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from tests import synthetiques as s
from tests.conftest import bce_valide


def _dossier(client: TestClient, bce: str | None = s.BCE) -> int:
    r = client.post("/api/dossiers", json={"societe": {"denomination": "Fictive SA", "bce": bce}})
    return int(r.json()["id"])


def _importer(client: TestClient, did: int, *fichiers: tuple[str, bytes]) -> dict[str, Any]:
    r = client.post(
        f"/api/dossiers/{did}/imports",
        files=[("fichiers", (nom, contenu)) for nom, contenu in fichiers],
    )
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def _exercices(client: TestClient, did: int) -> dict[str, dict[str, Any]]:
    return {e["date_cloture"]: e for e in client.get(f"/api/dossiers/{did}/exercices").json()}


def _ligne(ex: dict[str, Any], code: str) -> dict[str, Any]:
    return next(lg for lg in ex["lignes"] if lg["code"] == code)


# Données fictives cohérentes : 20/58 = 21/28 + 29/58 ; 10/49 = 10/15 + 17/49 ;
# 9901 = 9900 − 62 ; 9903 = 9901 − 65/66B ; 9904 = 9903 − 67/77
CSV = s.csv_cbso(
    {
        "20/58": "1000.10",
        "21/28": "600",
        "29/58": "400.10",
        "10/49": "1000.10",
        "10/15": "500",
        "17/49": "500.10",
        "9900": "300",
        "62": "200",
        "9901": "100",
        "65/66B": "10",
        "9903": "90",
        "67/77": "10",
        "9904": "80",
    }
)
XBRL = s.xbrl_cbso(
    {
        ("20/58", "N"): "1000.10",
        ("20/58", "N-1"): "900",
        ("10/49", "N"): "1000.10",
        ("70", "N"): "5000",
    }
)
PDF = s.pdf_bnb([("20/58", "1.000", "900"), ("10/49", "1.000", "900")])


def test_import_et_priorite_des_sources(client: TestClient) -> None:
    did = _dossier(client, bce=None)
    r = _importer(client, did, ("depot.csv", CSV))
    assert r["erreurs"] == []
    rap = r["rapports"][0]
    assert rap["format"] == "csv" and rap["exercices"][0]["action"] == "cree"
    dossier = client.get(f"/api/dossiers/{did}").json()
    assert dossier["societe"]["bce"] == s.BCE  # repris du dépôt
    assert dossier["societe"]["forme_juridique"] == "Société anonyme"

    # XBRL du même dépôt : même rang → complète seulement ; son comparatif crée 2024
    r = _importer(client, did, ("depot.xbrl", XBRL))["rapports"][0]
    actions = {e["date_cloture"]: e["action"] for e in r["exercices"]}
    assert actions == {"2025-12-31": "complete", "2024-12-31": "cree"}
    exs = _exercices(client, did)
    assert _ligne(exs["2025-12-31"], "20/58")["valeur"] == "1000.10"
    assert _ligne(exs["2025-12-31"], "20/58")["source"]["type"] == "csv"  # source conservée
    assert _ligne(exs["2025-12-31"], "70")["source"]["type"] == "xbrl"  # complété
    assert exs["2024-12-31"]["comparatif"] is True

    # PDF moins fiable : n'écrase rien
    r = _importer(client, did, ("depot.pdf", PDF))["rapports"][0]
    assert {e["action"] for e in r["exercices"]} <= {"ignore_moins_fiable", "complete"}
    assert _ligne(_exercices(client, did)["2025-12-31"], "20/58")["valeur"] == "1000.10"

    # contrôles et codes manquants fournis à l'écran de validation
    ex = _exercices(client, did)["2025-12-31"]
    assert {c["id"] for c in ex["controles"]} >= {"total_actif", "total_passif"}
    assert all(c["conforme"] for c in ex["controles"])
    assert ex["codes_manquants"] == []


def test_doublon_bce_et_format_inconnu(client: TestClient) -> None:
    did = _dossier(client)
    _importer(client, did, ("a.csv", CSV))
    r = _importer(client, did, ("copie.csv", CSV))
    assert r["rapports"][0]["deja_importe"] is True
    autre = _dossier(client, bce=bce_valide("07654321"))
    r = _importer(client, autre, ("a.csv", CSV), ("notes.txt", b"bonjour"))
    assert r["rapports"] == []
    erreurs = {e["nom"]: e["erreur"] for e in r["erreurs"]}
    assert "concerne l'entreprise" in erreurs["a.csv"]
    assert "non reconnu" in erreurs["notes.txt"]
    assert (
        client.post("/api/dossiers/999/imports", files=[("fichiers", ("a.csv", CSV))]).status_code
        == 404
    )


def test_correction_saisie_et_verrouillage(client: TestClient) -> None:
    did = _dossier(client)
    _importer(client, did, ("a.csv", CSV))
    base = f"/api/dossiers/{did}/exercices/2025-12-31"
    r = client.patch(f"{base}/lignes/20/58", json={"valeur": "1000.20", "commentaire": "PDF"})
    assert r.status_code == 200
    lg = _ligne(r.json()[0], "20/58")
    assert (lg["valeur"], lg["valeur_origine"], lg["statut"]) == ("1000.20", "1000.10", "corrige")
    r = client.patch(f"{base}/lignes/70", json={"valeur": "5000"})
    assert _ligne(r.json()[0], "70")["statut"] == "saisi"
    assert client.patch(f"{base}/lignes/70", json={"valeur": 5000.5}).status_code == 422

    # verrouillage : plus de correction ni d'import sur cet exercice
    assert client.post(f"{base}/verrouiller").json()[0]["verrouille"] is True
    assert client.patch(f"{base}/lignes/70", json={"valeur": "1"}).status_code == 409
    r = _importer(client, did, ("depot.xbrl", XBRL))["rapports"][0]
    assert r["exercices"][0]["action"] == "ignore_verrouille"
    assert client.delete(base).status_code == 409
    client.post(f"{base}/verrouiller", params={"etat": "false"})

    # un import plus fiable ne remplace jamais une correction manuelle
    rectif = s.csv_cbso({"20/58": "2000", "10/49": "2000"})
    _importer(client, did, ("rectificatif.csv", rectif))
    ex = _exercices(client, did)["2025-12-31"]
    assert _ligne(ex, "20/58")["valeur"] == "1000.20"
    assert client.delete(base).status_code == 204
    assert client.delete(base).status_code == 404
    assert client.patch(f"{base}/lignes/70", json={"valeur": "1"}).status_code == 404
    assert client.post(f"{base}/verrouiller").status_code == 404


def test_reclassement_signale(client: TestClient) -> None:
    did = _dossier(client)
    _importer(client, did, ("n.xbrl", XBRL))  # comparatif 2024 : 20/58 = 900
    principal_2024 = (
        s.csv_cbso({"20/58": "950", "10/49": "950"})
        .replace(b"2025-12-31", b"2024-12-31")
        .replace(b"2025-01-01", b"2024-01-01")
    )
    r = _importer(client, did, ("n-1.csv", principal_2024))["rapports"][0]
    assert r["exercices"][0]["action"] == "remplace"
    assert any(a["code"] == "reclassement" for a in r["alertes"])
    ecarts = {e["code"]: e for e in r["ecarts_comparatifs"]["2024-12-31"]}
    assert ecarts["20/58"]["ecart"] == "-50"  # comparatif 900 contre dépôt 950


def test_pages_pdf_et_fichiers(client: TestClient) -> None:
    did = _dossier(client)
    r = _importer(client, did, ("depot.pdf", PDF), ("depot.csv", CSV))
    fichiers = {f["format"]: f for f in client.get(f"/api/dossiers/{did}/imports").json()}
    pdf_id, csv_id = fichiers["pdf"]["id"], fichiers["csv"]["id"]
    assert fichiers["pdf"]["pages"] == 2 and fichiers["pdf"]["rapport"]["format"] == "pdf"
    pages = client.get(f"/api/imports/{pdf_id}/pages").json()
    assert pages[0]["numero"] == 1 and pages[0]["largeur"] == "595.0"
    image = client.get(f"/api/imports/{pdf_id}/pages/2.png")
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    assert client.get(f"/api/imports/{pdf_id}/pages/9.png").status_code == 404
    assert client.get(f"/api/imports/{csv_id}/pages").status_code == 400
    assert client.get(f"/api/imports/{csv_id}/pages/1.png").status_code == 400
    assert client.get(f"/api/imports/{csv_id}/fichier").content == CSV
    assert client.get("/api/imports/999/fichier").status_code == 404
    ex = _exercices(client, did)["2025-12-31"]
    assert ex["fichier_format"] == "csv"  # source la plus fiable retenue
    assert r["erreurs"] == []

    # duplication : la copie garde le lien vers les fichiers ; suppression complète
    copie = client.post(f"/api/dossiers/{did}/dupliquer").json()["id"]
    assert _exercices(client, copie)["2025-12-31"]["fichier_id"] is not None
    assert client.delete(f"/api/dossiers/{did}").status_code == 204
    assert client.get(f"/api/dossiers/{copie}/exercices").status_code == 200
    assert client.get("/api/dossiers/999/exercices").status_code == 404


def test_balance_puis_depot_publie(client: TestClient) -> None:
    """Une balance crée l'exercice ; le dépôt publié du même exercice la remplace (rang)."""
    from tests.unit.test_balance_pcmn import BALANCE_SRL, classeur

    did = _dossier(client, bce=None)
    balance = classeur(BALANCE_SRL, ["Période du 01/01/2025 au 31/12/2025"])
    rap = _importer(client, did, ("balance.xlsx", balance))["rapports"][0]
    assert rap["format"] == "balance" and rap["exercices"][0]["action"] == "cree"
    ex = _exercices(client, did)["2025-12-31"]
    assert _ligne(ex, "9904")["valeur"] == "45500"
    assert _ligne(ex, "9904")["source"]["type"] == "balance"

    rap = _importer(client, did, ("depot.csv", CSV))["rapports"][0]
    assert rap["exercices"][0]["action"] != "ignore_moins_fiable"
    ex = _exercices(client, did)["2025-12-31"]
    assert _ligne(ex, "9904")["valeur"] == "80" and _ligne(ex, "9904")["source"]["type"] == "csv"


def test_pdf_comptable_complete_un_depot(client: TestClient) -> None:
    """Le compte de résultats d'un logiciel comptable complète le dépôt BNB du même exercice
    (rubriques absentes) sans remplacer ses montants ; les écarts sont signalés."""
    from tests.pdf_comptable_fictif import DETAILLE, entete, pdf

    did = _dossier(client)
    _importer(client, did, ("depot.csv", CSV))
    contenu = pdf(DETAILLE, entete(2025, tva="0123.456.749"))
    rap = _importer(client, did, ("cr_2025.pdf", contenu))["rapports"][0]
    assert rap["format"] == "pdf_comptable"
    codes = {a["code"] for a in rap["alertes"]}
    assert "ecart_sources" in codes
    ex = _exercices(client, did)["2025-12-31"]
    assert _ligne(ex, "9901")["valeur"] == "100"  # dépôt BNB conservé
    assert _ligne(ex, "9901")["source"]["type"] == "csv"
    assert _ligne(ex, "630")["valeur"] == "30000.00"  # rubrique absente du dépôt : complétée
    assert _ligne(ex, "630")["source"]["type"] == "document_comptable"


def test_donnees_manquantes_et_questions_client(client: TestClient) -> None:
    """Compte de résultats seul : bilan inconnu (jamais nul), informations manquantes listées,
    ajoutées aux questions au client et au brouillon d'e-mail sur demande."""
    from tests.pdf_comptable_fictif import DETAILLE, pdf

    did = _dossier(client, bce=None)
    _importer(client, did, ("cr_2024.pdf", pdf(DETAILLE)))
    analyse = client.get(f"/api/dossiers/{did}/analyse").json()
    manquants = {d["id"]: d for d in analyse["donnees_manquantes"]}
    assert {
        "comptes_exercices_anterieurs",
        "comptes_bilan_2024-12-31",
        "comptes_effectif",
    } <= set(manquants)
    assert "comptes_chiffre_affaires" not in manquants  # 70 lu dans le document
    assert not any(d["incluse"] for d in manquants.values())
    agregats = analyse["agregats"]["2024-12-31"]
    assert agregats["ebitda"]["valeur"] == "131000.00"
    assert agregats["capitaux_propres"]["valeur"] is None  # bilan non fourni : inconnu

    r = client.put(
        f"/api/dossiers/{did}/questionnaire/demandes-comptables",
        json={"ids": ["comptes_bilan_2024-12-31", "comptes_bilan_2024-12-31", "autre"]},
    )
    assert r.status_code == 200 and r.json()["demandes_comptables"] == ["comptes_bilan_2024-12-31"]
    analyse = client.get(f"/api/dossiers/{did}/analyse").json()
    premiere = analyse["qoe"]["questions"][0]
    assert premiere["piste"] == "comptes_bilan_2024-12-31" and premiere["priorite"] == 1
    assert "bilan détaillé au 31/12/2024" in premiere["question"]
    courriel = client.get(f"/api/dossiers/{did}/questionnaire/courriel").json()
    assert "bilan détaillé au 31/12/2024" in courriel["corps"]

    q = client.get(f"/api/dossiers/{did}/questionnaire").json()
    q["reponses"]["comptes_bilan_2024-12-31"] = {
        "texte": "Envoyé par courrier",
        "document_recu": True,
    }
    client.put(f"/api/dossiers/{did}/questionnaire", json=q)
    analyse = client.get(f"/api/dossiers/{did}/analyse").json()
    bilan = next(d for d in analyse["donnees_manquantes"] if d["id"] == "comptes_bilan_2024-12-31")
    assert bilan["incluse"] and bilan["repondue"]


def test_compte_de_resultats_et_bilan_pdf(client: TestClient) -> None:
    """Compte de résultats et bilan du même exercice : un seul exercice complet, sans
    information manquante sur le bilan."""
    from tests.pdf_comptable_fictif import BILAN, DETAILLE, ENTETE_BILAN, pdf

    did = _dossier(client, bce=None)
    _importer(
        client, did, ("cr_2024.pdf", pdf(DETAILLE)), ("bilan_2024.pdf", pdf(BILAN, ENTETE_BILAN))
    )
    analyse = client.get(f"/api/dossiers/{did}/analyse").json()
    assert [e["date_cloture"] for e in analyse["exercices"]] == ["2024-12-31"]
    agregats = analyse["agregats"]["2024-12-31"]
    assert agregats["capitaux_propres"]["valeur"] == "270000.00"
    assert agregats["ebitda"]["valeur"] == "131000.00"
    ids = {d["id"] for d in analyse["donnees_manquantes"]}
    assert "comptes_bilan_2024-12-31" not in ids and "comptes_exercices_anterieurs" in ids


def test_supprimer_un_fichier_importe(client: TestClient) -> None:
    """Supprimer un fichier retire ses données ; les exercices sont reconstitués à partir des
    fichiers restants ; corrections manuelles conservées ; exercice verrouillé protégé."""
    from tests.pdf_comptable_fictif import DETAILLE, entete, pdf
    from tests.unit.test_balance_pcmn import BALANCE_SRL, classeur

    did = _dossier(client)
    balance = classeur(BALANCE_SRL, ["Période du 01/01/2025 au 31/12/2025"])
    _importer(client, did, ("balance.xlsx", balance))
    _importer(client, did, ("depot.csv", CSV))
    _importer(client, did, ("cr_2025.pdf", pdf(DETAILLE, entete(2025))))
    fichiers = {f["nom"]: f["id"] for f in client.get(f"/api/dossiers/{did}/imports").json()}
    ex = _exercices(client, did)["2025-12-31"]
    assert _ligne(ex, "9904")["valeur"] == "80"  # dépôt BNB retenu
    assert _ligne(ex, "630")["source"]["type"] == "document_comptable"
    base = f"/api/dossiers/{did}/exercices/2025-12-31"
    client.patch(f"{base}/lignes/20/58", json={"valeur": "1000.20", "commentaire": "PDF"})

    # exercice verrouillé contenant des valeurs du fichier : refus
    client.post(f"{base}/verrouiller")
    r = client.delete(f"/api/dossiers/{did}/imports/{fichiers['depot.csv']}")
    assert r.status_code == 409 and "verrouillé" in r.json()["detail"]
    client.post(f"{base}/verrouiller", params={"etat": "false"})

    # suppression du dépôt BNB : la balance reprend la main, le PDF complète toujours
    r = client.delete(f"/api/dossiers/{did}/imports/{fichiers['depot.csv']}")
    assert r.status_code == 200, r.text
    assert r.json()["exercices_recalcules"] == ["2025-12-31"]
    ex = _exercices(client, did)["2025-12-31"]
    assert (
        _ligne(ex, "9904")["valeur"] == "45500"
        and _ligne(ex, "9904")["source"]["type"] == "balance"
    )
    assert _ligne(ex, "20/58")["valeur"] == "1000.20"  # correction manuelle conservée
    noms = [f["nom"] for f in client.get(f"/api/dossiers/{did}/imports").json()]
    assert sorted(noms) == ["balance.xlsx", "cr_2025.pdf"]

    # suppression du PDF puis de la balance : seule la ligne corrigée subsiste
    client.delete(f"/api/dossiers/{did}/imports/{fichiers['cr_2025.pdf']}")
    ex = _exercices(client, did)["2025-12-31"]
    assert not any(lg["code"] == "630" and lg["valeur"] == "30000.00" for lg in ex["lignes"])
    r = client.delete(f"/api/dossiers/{did}/imports/{fichiers['balance.xlsx']}")
    assert r.json()["exercices_recalcules"] == ["2025-12-31"]
    ex = _exercices(client, did)["2025-12-31"]
    assert [lg["code"] for lg in ex["lignes"] if lg["valeur"] is not None] == ["20/58"]
    assert (
        client.delete(f"/api/dossiers/{did}/imports/{fichiers['balance.xlsx']}").status_code == 404
    )


def test_supprimer_le_seul_fichier(client: TestClient) -> None:
    did = _dossier(client)
    _importer(client, did, ("depot.csv", CSV))
    fid = client.get(f"/api/dossiers/{did}/imports").json()[0]["id"]
    r = client.delete(f"/api/dossiers/{did}/imports/{fid}")
    assert r.json()["exercices_supprimes"] == ["2025-12-31"]
    assert _exercices(client, did) == {}
    # le même fichier peut être réimporté
    rap = _importer(client, did, ("depot.csv", CSV))["rapports"][0]
    assert not rap.get("deja_importe") and rap["exercices"][0]["action"] == "cree"

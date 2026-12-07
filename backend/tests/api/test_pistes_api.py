"""Alertes de normalisation par l'API : décision, réouverture, rattachement, sauvegarde."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient

from tests import synthetiques as s
from tests.api.test_analyse_api import COMPTES, _dossier


def _piste(client: TestClient, did: int, detecteur: str) -> dict[str, Any]:
    pistes = client.get(f"/api/dossiers/{did}/analyse").json()["pistes"]
    return next(p for p in pistes if p["detecteur"] == detecteur)


def test_decision_reouverture_et_rattachement(client: TestClient) -> None:
    did = _dossier(client)
    assert _piste(client, did, "frais_prives")["statut"] == "a_traiter"
    vide = client.put(
        f"/api/dossiers/{did}/pistes/frais_prives",
        json={"statut": "ecartee", "justification": "   "},
    )
    assert vide.status_code == 422  # justification obligatoire
    r = client.put(
        f"/api/dossiers/{did}/pistes/frais_prives",
        json={"statut": "verifiee", "justification": "Grand livre 61 revu, aucun frais privé"},
    )
    assert r.status_code == 200 and r.json()["statut"] == "verifiee"
    p = _piste(client, did, "frais_prives")
    assert p["statut"] == "verifiee" and p["decision"]["justification"].startswith("Grand")
    # retraitement rattaché à une alerte, avec origine et pièce justificative
    r = client.post(
        f"/api/dossiers/{did}/retraitements",
        json={
            "exercice": "2025-12-31",
            "categorie": "remuneration_dirigeant",
            "libelle": "Rémunération au niveau de marché",
            "montant": "-20",
            "justification": "marché",
            "piste": "remuneration_dirigeant",
            "origine": "direction",
            "piece_justificative": "Convention de management",
        },
    )
    assert r.status_code == 201
    assert _piste(client, did, "remuneration_dirigeant")["statut"] == "retraitee"
    # la sauvegarde JSON conserve décisions et rattachements
    sauvegarde = client.get(f"/api/dossiers/{did}/export.json").json()
    nouveau = client.post(
        "/api/dossiers/import-json",
        files=[("fichier", ("s.json", json.dumps(sauvegarde).encode()))],
    ).json()["id"]
    assert _piste(client, nouveau, "frais_prives")["statut"] == "verifiee"
    rt = client.get(f"/api/dossiers/{nouveau}/retraitements").json()[0]
    assert (rt["piste"], rt["origine"], rt["piece_justificative"]) == (
        "remuneration_dirigeant", "direction", "Convention de management")  # fmt: skip
    # réouverture
    assert client.delete(f"/api/dossiers/{did}/pistes/frais_prives").status_code == 204
    assert _piste(client, did, "frais_prives")["statut"] == "a_traiter"
    assert (
        client.put(
            "/api/dossiers/9999/pistes/x", json={"statut": "ecartee", "justification": "x"}
        ).status_code
        == 404
    )


# --- Phase 12 : options du moteur de retraitement ---------------------------------------------

#: exercices fictifs : 76A = 20 en 2024 et 2025 (présumé récurrent, P3), 649 = 30 en 2025
_MODIFS = {
    2024: {"76A": "20", "9900": "320", "9901": "120", "9903": "110", "9904": "100"},
    2025: {"76A": "20", "649": "30", "9900": "320", "9901": "150", "9903": "140",
           "9904": "130"},
}  # fmt: skip


def _dossier_qoe(client: TestClient) -> int:
    did = int(client.post("/api/dossiers", json={"societe": {"denomination": "F"}}).json()["id"])
    for annee in (2023, 2024, 2025):
        lignes = COMPTES | _MODIFS.get(annee, {})
        contenu = (
            s.csv_cbso(lignes, modele="m81-f")
            .replace(b"2025-12-31", f"{annee}-12-31".encode())
            .replace(b"2025-01-01", f"{annee}-01-01".encode())
            .replace(b"2026-00000001", f"{annee}".encode())
        )
        r = client.post(
            f"/api/dossiers/{did}/imports", files=[("fichiers", (f"{annee}.csv", contenu))]
        )
        assert r.json()["erreurs"] == []
    return did


def test_accepter_options_et_recommandations(client: TestClient) -> None:
    did = _dossier_qoe(client)
    a = client.get(f"/api/dossiers/{did}/analyse").json()
    assert a["qoe"]["recommandations_en_attente"] == 2
    j = _piste(client, did, "charges_activees_649")
    assert j["statut_suggestion"] == "recommande" and j["code"] == "J-01"
    # acceptation d'une option : un retraitement par exercice, rattaché à l'option
    r = client.post(
        f"/api/dossiers/{did}/pistes/{j['id']}/accepter", json={"option": j["option_recommandee"]}
    )
    assert r.status_code == 200, r.text
    assert len(r.json()["retraitements"]) == 1
    rt = client.get(f"/api/dossiers/{did}/retraitements").json()
    assert [(x["exercice"], x["montant"], x["option"]) for x in rt] == [
        ("2025-12-31", "-30", j["option_recommandee"])]  # fmt: skip
    assert rt[0]["justification"].startswith("J-01 — option acceptée")
    assert _piste(client, did, "charges_activees_649")["statut"] == "retraitee"
    pont = client.get(f"/api/dossiers/{did}/analyse").json()["qoe"]["pont"][-1]
    assert [(lg["famille"], lg["montant"]) for lg in pont["lignes"] if not lg["automatique"]] == [
        ("J", "-30")]  # fmt: skip
    # toutes les recommandations restantes d'un coup : réintégration des 76A récurrents
    r = client.post(f"/api/dossiers/{did}/pistes/accepter-recommandations")
    assert r.json() == {"acceptees": ["B-01"], "retraitements": 2, "ignorees": []}
    b = _piste(client, did, "non_recurrents_76A")
    assert b["statut"] == "retraitee" and len(b["retraitements"]) == 2
    # « ne pas retraiter » accepté : décision écartée, justifiée automatiquement
    f = _piste(client, did, "frais_prives")
    ne_pas = next(o for o in f["options"] if o["ne_pas_retraiter"])
    r = client.post(
        f"/api/dossiers/{did}/pistes/frais_prives/accepter",
        json={"option": ne_pas["id"], "justification": "Grand livre revu"},
    )
    assert r.json()["decision"]["statut"] == "ecartee"
    assert _piste(client, did, "frais_prives")["decision"]["option"] == ne_pas["id"]
    # option non chiffrée : refus explicite
    r = client.post(
        f"/api/dossiers/{did}/pistes/frais_prives/accepter", json={"option": "frais_prives#1"}
    )
    assert r.status_code == 422 and "Modifier" in r.json()["detail"]
    # rouvrir : les retraitements créés par l'acceptation disparaissent, pas les autres
    client.post(
        f"/api/dossiers/{did}/retraitements",
        json={"exercice": "2025-12-31", "categorie": "autre", "libelle": "Saisi", "montant": "5",
              "justification": "x", "piste": j["id"]},
    )  # fmt: skip
    assert client.delete(f"/api/dossiers/{did}/pistes/{j['id']}").status_code == 204
    restants = client.get(f"/api/dossiers/{did}/retraitements").json()
    assert [x["libelle"] for x in restants if x["piste"] == j["id"]] == ["Saisi"]


def test_reglages_du_contexte(client: TestClient) -> None:
    did = _dossier_qoe(client)
    assert _piste_ou_rien(client, did, "convention_ifrs16") is None
    r = client.patch(
        f"/api/dossiers/{did}",
        json={"contexte": {"convention_multiples": "post_ifrs16",
                           "traitement_immobilier": "hors_exploitation",
                           "base_valeur": "acquereur_determine"}},
    )  # fmt: skip
    assert r.status_code == 200
    contexte = client.get(f"/api/dossiers/{did}").json()["contexte"]
    assert (contexte["convention_multiples"], contexte["traitement_immobilier"]) == (
        "post_ifrs16", "hors_exploitation")  # fmt: skip
    p = _piste_ou_rien(client, did, "convention_ifrs16")
    assert p is not None and p["type"] == "anomalie"
    qoe = client.get(f"/api/dossiers/{did}/analyse").json()["qoe"]
    assert qoe["convention"] == "post_ifrs16" and qoe["base_valeur"] == "acquereur_determine"


def _piste_ou_rien(client: TestClient, did: int, detecteur: str) -> dict[str, Any] | None:
    pistes = client.get(f"/api/dossiers/{did}/analyse").json()["pistes"]
    return next((p for p in pistes if p["detecteur"] == detecteur), None)

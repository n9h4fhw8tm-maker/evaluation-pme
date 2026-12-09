"""Sélection des méthodes et évaluation via l'API (données fictives)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient

from tests.api.test_analyse_api import _dossier


def _evaluation(client: TestClient, did: int) -> dict[str, Any]:
    r = client.get(f"/api/dossiers/{did}/evaluation")
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def test_parcours_selection(client: TestClient) -> None:
    did = _dossier(client)
    r = client.patch(
        f"/api/dossiers/{did}",
        json={"contexte": {"profil": "pme_operationnelle", "secteur_reference": "Machinery"}},
    )
    assert r.status_code == 200, r.text

    ev = _evaluation(client, did)
    assert ev["configs_enregistrees"] is False and ev["prereglage"] == "pme_operationnelle"
    m4 = next(r for r in ev["resultats"] if r["instance"] == "M4")
    assert m4["alertes"][0]["code"] == "prerequis_manquants"  # OLO 10 ans non saisie
    assert "OLO 10 ans" in m4["alertes"][0]["message"]

    r = client.put(
        f"/api/dossiers/{did}/hypotheses/rf_olo_10_ans",
        json={"valeur": "0.031", "source": "OLO 10 ans du 28/11/2026"},
    )
    assert r.status_code == 200, r.text
    ev = _evaluation(client, did)
    m4 = next(r for r in ev["resultats"] if r["instance"] == "M4")
    assert isinstance(m4["centrale"], str) and m4["poids_normalise"] is not None

    # Préréglage enregistré puis sélection modifiée : M1 activé, M4 désactivé
    ev = client.post(
        f"/api/dossiers/{did}/methodes/prereglage", json={"prereglage": "holding_immobiliere"}
    ).json()
    assert ev["configs_enregistrees"] is True and ev["prereglage"] == "holding_immobiliere"
    configs = ev["configs"]
    for c in configs:
        if c["instance"] == "M4":
            c["active"] = False
            c["justification_exclusion"] = "Holding sans exploitation propre"
        if c["instance"] == "M1":
            c["poids"] = "0.1"
    r = client.put(
        f"/api/dossiers/{did}/methodes", json={"configs": configs, "prereglage": "personnalise"}
    )
    assert r.status_code == 200, r.text
    ev = _evaluation(client, did)
    assert ev["prereglage"] == "personnalise"
    actives = {r["instance"]: r["poids_normalise"] for r in ev["resultats"] if r["active"]}
    assert set(actives) == {"M1", "M2-continuite", "M3"}
    assert abs(Decimal(actives["M1"]) - Decimal("0.1") / Decimal("1.1")) < Decimal("1e-20")
    m4 = next(c for c in ev["configs"] if c["instance"] == "M4")
    assert m4["justification_exclusion"] == "Holding sans exploitation propre"


def test_selection_refusee(client: TestClient) -> None:
    did = _dossier(client)
    mauvais = [
        {"instance": "M99", "methode_id": "M99", "active": True},
        {"instance": "M1", "methode_id": "M1"},
    ]
    r = client.put(f"/api/dossiers/{did}/methodes", json={"configs": mauvais})
    assert r.status_code == 422 and "M99" in r.json()["detail"]
    double = [{"instance": "M1", "methode_id": "M1"}] * 2
    r = client.put(f"/api/dossiers/{did}/methodes", json={"configs": double})
    assert r.status_code == 422 and "double" in r.json()["detail"]
    params = [
        {
            "instance": "M2-continuite",
            "methode_id": "M2",
            "parametres": {"postes": [{"code": "22", "libelle": "x", "latence": "nulle"}]},
        }
    ]
    r = client.put(f"/api/dossiers/{did}/methodes", json={"configs": params})
    assert r.status_code == 422 and "justification obligatoire" in r.json()["detail"]
    r = client.patch(f"/api/dossiers/{did}", json={"contexte": {"secteur_reference": "Inconnu"}})
    assert r.status_code == 422


def test_referentiels(client: TestClient) -> None:
    secteurs = client.get("/api/referentiel/secteurs").json()
    assert secteurs["date_mise_a_jour"] == "2026-01-05" and len(secteurs["secteurs"]) == 96
    machinery = next(s for s in secteurs["secteurs"] if s["secteur"] == "Machinery")
    assert isinstance(machinery["beta_desendette"], str)
    prereglages = client.get("/api/referentiel/prereglages").json()
    assert [p["id"] for p in prereglages][:2] == ["patrimonial", "holding_immobiliere"]


def test_import_csv_comparables(client: TestClient) -> None:
    csv = "Société;EV;EBITDA;Source\nAlpha;1.000.000;100.000;Bloomberg\n".encode()
    r = client.post("/api/methodes/M5/import-csv", files=[("fichier", ("pairs.csv", csv))])
    assert r.status_code == 200, r.text
    assert r.json()["lignes"][0]["valeur_entreprise"] == "1000000"
    r = client.post("/api/methodes/M3/import-csv", files=[("fichier", ("x.csv", csv))])
    assert r.status_code == 404


def test_synthese_api(client: TestClient) -> None:
    did = _dossier(client)
    client.patch(f"/api/dossiers/{did}", json={"contexte": {"profil": "holding"}})
    client.put(
        f"/api/dossiers/{did}/hypotheses/rf_olo_10_ans", json={"valeur": "0.03", "source": "test"}
    )
    r = client.get(f"/api/dossiers/{did}/synthese")
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["synthese"]["contexte"] == "controle" and corps["llm_disponible"] is False
    assert isinstance(corps["synthese"]["valeur_100"]["centrale"], str)
    r = client.put(
        f"/api/dossiers/{did}/synthese",
        json={"justification_ponderation": " Holding patrimoniale ", "commentaire": "Texte"},
    )
    assert r.json()["justification_ponderation"] == "Holding patrimoniale"
    proposition = client.post(f"/api/dossiers/{did}/synthese/commentaire").json()
    assert proposition["origine"] == "trame"
    assert proposition["texte"].startswith("Facteurs de valeur")

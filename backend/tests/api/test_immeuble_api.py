"""Immeuble du dirigeant par l'API : enregistrement, synthèse, sauvegarde JSON."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from tests.api.test_analyse_api import _dossier


def test_immeuble_du_dirigeant(client: TestClient) -> None:
    did = _dossier(client)
    vide = client.get(f"/api/dossiers/{did}/immeuble-dirigeant").json()
    assert vide["present"] is False
    assert client.get(f"/api/dossiers/{did}/synthese").json()["immeuble"] is None

    corps = {
        "present": True,
        "description": "Atelier et bureaux",
        "loyer_marche_annuel": "30000",
        "source_loyer": "estimation d'un agent immobilier",
        "taux_rendement": "0.05",
        "valeur_expertise": "550000",
        "source_expertise": "rapport d'expertise",
    }
    r = client.put(f"/api/dossiers/{did}/immeuble-dirigeant", json=corps)
    assert r.status_code == 200 and r.json()["valeur_expertise"] == "550000"
    assert (
        client.put(
            f"/api/dossiers/{did}/immeuble-dirigeant", json={**corps, "taux_rendement": 0.05}
        ).status_code
        == 422
    )  # taux en chaîne uniquement

    s = client.get(f"/api/dossiers/{did}/synthese").json()
    im = s["immeuble"]
    assert im["methode"] == "expertise_et_capitalisation"
    assert (im["valeur"]["basse"], im["valeur"]["centrale"], im["valeur"]["haute"]) == (
        "550000",
        "550000",
        "600000",
    )
    # questionnaire sans loyer payé au dirigeant : alerte de cohérence (P6)
    assert "immeuble_loyer_absent" in {a["code"] for a in im["alertes"]}

    assert client.get(f"/api/dossiers/{did}/export.pdf").status_code == 200
    # sauvegarde JSON : l'immeuble suit le dossier
    sauvegarde = client.get(f"/api/dossiers/{did}/export.json").json()
    nouveau = client.post(
        "/api/dossiers/import-json",
        files=[("fichier", ("s.json", json.dumps(sauvegarde).encode()))],
    ).json()["id"]
    assert client.get(f"/api/dossiers/{nouveau}/immeuble-dirigeant").json() == r.json()

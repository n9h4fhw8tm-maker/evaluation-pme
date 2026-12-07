"""Questionnaire client par l'API : enregistrement, effet sur l'analyse, e-mail, sauvegarde."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from tests.api.test_analyse_api import _dossier


def test_questionnaire_analyse_courriel_et_sauvegarde(client: TestClient) -> None:
    did = _dossier(client)
    assert client.get(f"/api/dossiers/{did}/questionnaire").json()["dirigeants"] == []
    courriel = client.get(f"/api/dossiers/{did}/questionnaire/courriel").json()
    assert courriel["questions"] > 0 and courriel["destinataire"] is None
    total = courriel["questions"]
    # non contraignant : un questionnaire vide est accepté
    assert client.put(f"/api/dossiers/{did}/questionnaire", json={}).status_code == 200
    corps = {
        "dirigeants": [
            {"fonction": "Gérant", "statut": "mandataire",
             "cout_total": {"2024-12-31": "90000", "2025-12-31": "95000"}},
        ],
        "locaux": "location_tiers",
        "reponses": {"ajustements_audit": {"texte": "Aucun", "document_recu": False}},
        "contact_email": "contact@exemple.be",
    }  # fmt: skip
    r = client.put(f"/api/dossiers/{did}/questionnaire", json=corps)
    assert r.status_code == 200 and r.json()["mis_a_jour_le"] is not None
    # montant décimal envoyé en nombre JSON : refusé (jamais de float)
    refus = dict(corps, depenses_privees={"2025-12-31": 5.5})
    assert client.put(f"/api/dossiers/{did}/questionnaire", json=refus).status_code == 422
    pistes = client.get(f"/api/dossiers/{did}/analyse").json()["pistes"]
    a = next(p for p in pistes if p["detecteur"] == "remuneration_dirigeant")
    assert a["questions"][0]["repondue"] and "Questionnaire : 1 dirigeant" in a["constat"]
    c = next(p for p in pistes if p["detecteur"] == "loyers_parties_liees")
    assert "loués à un tiers" in c["constat"]
    courriel = client.get(f"/api/dossiers/{did}/questionnaire/courriel").json()
    assert courriel["destinataire"] == "contact@exemple.be"
    assert courriel["questions"] == total - 3 and courriel["documents"] == 3
    assert "Pour chaque dirigeant" not in courriel["corps"]
    # la sauvegarde JSON conserve le questionnaire
    sauvegarde = client.get(f"/api/dossiers/{did}/export.json").json()
    nouveau = client.post(
        "/api/dossiers/import-json",
        files=[("fichier", ("s.json", json.dumps(sauvegarde).encode()))],
    ).json()["id"]
    q = client.get(f"/api/dossiers/{nouveau}/questionnaire").json()
    assert q["dirigeants"][0]["cout_total"] == {"2024-12-31": "90000", "2025-12-31": "95000"}
    assert client.get("/api/dossiers/999/questionnaire").status_code == 404

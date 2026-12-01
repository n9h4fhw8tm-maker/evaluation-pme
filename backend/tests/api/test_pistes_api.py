"""Alertes de normalisation par l'API : décision, réouverture, rattachement, sauvegarde."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient

from tests.api.test_analyse_api import _dossier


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

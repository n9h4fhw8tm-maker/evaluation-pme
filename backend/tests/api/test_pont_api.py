"""Passage valeur d'entreprise → titres et sensibilité par l'API (phase 15)."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

from tests.api.test_exports import _preparer


def test_pont_titres_et_sensibilite(client: TestClient) -> None:
    did = _preparer(client)  # préréglage holding, OLO saisie : une valeur centrale existe
    n = client.get(f"/api/dossiers/{did}/analyse").json()["normatif"]
    assert n["tresorerie_minimale"]["entrees"]["jours"] == "18"  # paramètre par défaut
    base = Decimal(n["dette_nette_ajustee"]["valeur"])

    r = client.put(
        f"/api/dossiers/{did}/pont-titres",
        json={"jours_tresorerie_minimale": "0", "justification_tresorerie": "trésorerie libre"},
    )
    assert r.status_code == 200 and r.json()["jours_tresorerie_minimale"] == "0"
    n = client.get(f"/api/dossiers/{did}/analyse").json()["normatif"]
    assert n["tresorerie_minimale"] is None
    assert Decimal(n["dette_nette_ajustee"]["valeur"]) <= base
    refus = client.put(
        f"/api/dossiers/{did}/pont-titres",
        json={"decisions": {"x": {"statut": "inclus", "justification": ""}}},
    )
    assert refus.status_code == 422  # justification obligatoire
    assert (
        client.get(f"/api/dossiers/{did}").json()["pont_titres"]["jours_tresorerie_minimale"] == "0"
    )

    s = client.get(f"/api/dossiers/{did}/sensibilite").json()
    assert {lg["id"] for lg in s["lignes"]} >= {
        "ebitda",
        "prime_taille",
        "jours_tresorerie_minimale",
    }
    assert client.get(f"/api/dossiers/{did}/export.pdf").status_code == 200

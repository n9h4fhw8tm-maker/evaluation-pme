"""Normalisation pluriannuelle par l'API : poids, valeur fixée, base, écart, sauvegarde."""

from __future__ import annotations

import json
import re
from decimal import Decimal

from fastapi.testclient import TestClient

from tests.api.test_analyse_api import _dossier


def _retenu(client: TestClient, did: int, cle: str) -> Decimal:
    a = client.get(f"/api/dossiers/{did}/analyse").json()
    return Decimal(
        next(lg["retenue"]["valeur"] for lg in a["normalisation"]["lignes"] if lg["cle"] == cle)
    )


def test_parametres_de_normalisation_et_sauvegarde(client: TestClient) -> None:
    did = _dossier(client)  # 2023, 2024, 2025 : EBITDA normatif 100 chaque année
    a = client.get(f"/api/dossiers/{did}/analyse").json()
    # défaut 1 / 2 / 3 (décision du 09/12/2026)
    assert {d: Decimal(p) for d, p in a["normalisation"]["poids"].items()} == {
        "2023-12-31": Decimal(1) / 6,
        "2024-12-31": Decimal(2) / 6,
        "2025-12-31": Decimal(3) / 6,
    }
    assert a["normalisation"]["base_multiples"] == "dernier_exercice"
    # EBITDA normatif identique chaque année : moyenne simple recommandée
    assert a["normalisation"]["recommandation"]["methode"] == "moyenne_simple"
    # rémunération : 30 comptabilisés en 2025, marché 50 → effet −20 (calculé par le serveur)
    r = client.post(
        f"/api/dossiers/{did}/retraitements",
        json={
            "exercice": "2025-12-31",
            "categorie": "remuneration_dirigeant",
            "libelle": "Rémunération au niveau de marché",
            "montant": "0",
            "justification": "marché",
            "nature": "charge",
            "valeur_comptable": "30",
            "valeur_normative": "50",
        },
    )
    assert r.status_code == 201 and r.json()[0]["montant"] == "-20"
    # (1 × 100 + 2 × 100 + 3 × 80) ÷ 6 = 540 ÷ 6 = 90
    assert _retenu(client, did, "ebitda") == Decimal(90)
    parametres = {
        "poids": {"2024-12-31": "1", "2025-12-31": "1"},
        "base_evaluation": "dernier_exercice",
        "valeurs_retenues": {"amortissements": {"valeur": "10", "justification": "statu quo"}},
    }
    r = client.put(f"/api/dossiers/{did}/normalisation", json=parametres)
    assert r.status_code == 200 and r.json()["base_evaluation"] == "dernier_exercice"
    assert _retenu(client, did, "ebitda") == Decimal(90)  # (100 + 80) ÷ 2
    assert _retenu(client, did, "amortissements") == Decimal(10)
    refus = client.put(
        f"/api/dossiers/{did}/normalisation",
        json={**parametres, "valeurs_retenues": {"ebit": {"valeur": "1", "justification": "x"}}},
    )
    assert refus.status_code == 422  # agrégat dérivé : non saisissable
    # la sauvegarde JSON conserve les paramètres et l'écart au marché
    sauvegarde = client.get(f"/api/dossiers/{did}/export.json").json()
    nouveau = client.post(
        "/api/dossiers/import-json",
        files=[("fichier", ("s.json", json.dumps(sauvegarde).encode()))],
    ).json()["id"]
    assert client.get(f"/api/dossiers/{nouveau}").json()["normalisation"] == r.json()
    rt = client.get(f"/api/dossiers/{nouveau}/retraitements").json()[0]
    assert (rt["nature"], rt["valeur_comptable"], rt["montant"]) == ("charge", "30", "-20")


def test_poids_nul_serialise_sans_notation_scientifique(client: TestClient) -> None:
    did = _dossier(client)
    client.put(
        f"/api/dossiers/{did}/normalisation",
        json={"poids": {"2023-12-31": "0", "2024-12-31": "0.4", "2025-12-31": "0.6"}},
    )
    texte = client.get(f"/api/dossiers/{did}/analyse").text
    # « 0E+1 » cassait l'interface (les codes d'anomalie « E-01 » ne sont pas des nombres)
    assert re.search(r"\d[eE][+-]\d", texte) is None

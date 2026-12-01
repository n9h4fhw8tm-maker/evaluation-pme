"""Analyse, retraitements et hypothèses via l'API (données fictives)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests import synthetiques as s

COMPTES = {
    "20/58": "1000",
    "21/28": "600",
    "29/58": "400",
    "10/49": "1000",
    "10/15": "500",
    "10/11": "500",
    "110": "500",
    "17/49": "500",
    "17": "300",
    "170/4": "300",
    "42/48": "200",
    "44": "200",
    "9900": "300",
    "62": "200",
    "9901": "100",
    "65/66B": "10",
    "65": "10",
    "9903": "90",
    "67/77": "10",
    "9904": "80",
}


def _depot(annee: int) -> bytes:
    contenu = s.csv_cbso(COMPTES, modele="m81-f")
    return (
        contenu.replace(b"2025-12-31", f"{annee}-12-31".encode())
        .replace(b"2025-01-01", f"{annee}-01-01".encode())
        .replace(b"2026-00000001", f"{annee}".encode())
    )


def _dossier(client: TestClient) -> int:
    did = int(
        client.post("/api/dossiers", json={"societe": {"denomination": "Fictive"}}).json()["id"]
    )
    for annee in (2023, 2024, 2025):
        r = client.post(
            f"/api/dossiers/{did}/imports", files=[("fichiers", (f"{annee}.csv", _depot(annee)))]
        )
        assert r.json()["erreurs"] == []
    return did


def test_analyse_complete(client: TestClient) -> None:
    did = _dossier(client)
    a = client.get(f"/api/dossiers/{did}/analyse").json()
    assert [e["date_cloture"] for e in a["exercices"]] == ["2023-12-31", "2024-12-31", "2025-12-31"]
    ratios = {r["id"]: r for r in a["ratios"]}
    assert len(ratios) == len(client.get("/api/referentiel/ratios").json())
    assert ratios["solvabilite"]["valeurs"][-1]["calcul"]["valeur"] == "0.5"
    assert ratios["solvabilite"]["valeurs"][-1]["couleur"] == "vert"
    assert ratios["solvabilite"]["tendance"] == "stable"
    controles = a["controles"][-1]
    assert controles["actif_net"]["valeur"] == "500"
    assert all(i["conforme"] for i in controles["identites"])
    pont = a["normatif"]["ponts"][-1]
    assert pont["ebitda_normatif"]["valeur"] == "100"  # 9901 (rien d'autre publié)
    assert pont["impot_normatif"]["valeur"] == "22.50"  # 25 % × (100 − 10)
    assert {x["code"] for x in a["alertes"]} == {"exercices_non_valides", "pistes_normalisation"}
    assert client.get("/api/dossiers/999/analyse").status_code == 404


def test_retraitements_et_hypotheses(client: TestClient) -> None:
    did = _dossier(client)
    base = f"/api/dossiers/{did}/retraitements"
    corps = {
        "exercice": "2025-12-31",
        "categorie": "remuneration_dirigeant",
        "libelle": "Gérant au marché",
        "montant": "40",
        "justification": "Benchmark",
    }
    liste = client.post(base, json=corps).json()
    assert len(liste) == 1 and liste[0]["niveau"] is None
    rid = liste[0]["id"]
    pont = client.get(f"/api/dossiers/{did}/analyse").json()["normatif"]["ponts"][-1]
    assert pont["ebitda_normatif"]["valeur"] == "140"
    modifie = client.put(f"{base}/{rid}", json={**corps, "montant": "-20"}).json()
    assert modifie[0]["montant"] == "-20"
    assert client.post(base, json={**corps, "montant": 40.5}).status_code == 422
    assert client.put(f"{base}/999", json=corps).status_code == 404
    assert client.delete(f"{base}/{rid}").status_code == 204
    assert client.delete(f"{base}/{rid}").status_code == 404
    assert client.get(base).json() == []

    hyp = f"/api/dossiers/{did}/hypotheses"
    assert client.get(hyp).json()["isoc_regime_pme"]["valeur"] == "0"
    r = client.put(f"{hyp}/isoc_regime_pme", json={"valeur": "1", "source": "Conditions vérifiées"})
    assert r.json()["isoc_regime_pme"]["surchargee"] is True
    pont = client.get(f"/api/dossiers/{did}/analyse").json()["normatif"]["ponts"][-1]
    assert pont["impot_normatif"]["valeur"] == "18.00"  # 20 % × 90
    assert (
        client.put(f"{hyp}/isoc_regime_pme", json={"valeur": "2", "source": "x"}).status_code == 422
    )
    assert client.put(f"{hyp}/inconnue", json={"valeur": "1", "source": "x"}).status_code == 404
    retabli = client.delete(f"{hyp}/isoc_regime_pme").json()
    assert retabli["isoc_regime_pme"]["surchargee"] is False
    assert client.get("/api/dossiers/999/hypotheses").status_code == 404
    assert client.get("/api/dossiers/999/retraitements").status_code == 404
    assert client.post("/api/dossiers/999/retraitements", json=corps).status_code == 404

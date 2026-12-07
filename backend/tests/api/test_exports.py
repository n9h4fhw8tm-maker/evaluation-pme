"""Exports PDF, Excel, JSON et aller-retour JSON complet (données fictives)."""

from __future__ import annotations

import io
import json
from typing import Any

import openpyxl
from fastapi.testclient import TestClient

from tests.api.test_analyse_api import _dossier


def _preparer(client: TestClient) -> int:
    did = _dossier(client)
    client.patch(
        f"/api/dossiers/{did}",
        json={
            "contexte": {
                "profil": "holding",
                "nombre_actions": 100,
                "date_evaluation": "2026-06-30",
            }
        },
    )
    client.put(
        f"/api/dossiers/{did}/hypotheses/rf_olo_10_ans", json={"valeur": "0.03", "source": "test"}
    )
    client.post(
        f"/api/dossiers/{did}/retraitements",
        json={
            "exercice": "2025-12-31",
            "categorie": "remuneration_dirigeant",
            "libelle": "Rémunération normalisée",
            "montant": "5",
            "justification": "marché",
        },
    )
    client.post(
        f"/api/dossiers/{did}/methodes/prereglage", json={"prereglage": "holding_immobiliere"}
    )
    client.put(
        f"/api/dossiers/{did}/synthese",
        json={
            "justification_ponderation": "Holding patrimoniale",
            "commentaire": "Commentaire test",
        },
    )
    # choix manuels enregistrés à part : la justification et le commentaire sont conservés
    r = client.put(
        f"/api/dossiers/{did}/synthese",
        json={"contexte_retenu": "minoritaire", "facteurs_appliques": {"M2-continuite": False}},
    )
    assert r.json()["commentaire"] == "Commentaire test"
    assert r.json()["contexte_retenu"] == "minoritaire"
    return did


def _resume(client: TestClient, did: int) -> dict[str, Any]:
    s = client.get(f"/api/dossiers/{did}/synthese").json()
    ev = client.get(f"/api/dossiers/{did}/evaluation").json()
    return {
        "synthese": s["synthese"]["valeur_100"],
        "commentaire": s["commentaire"],
        "justification": s["justification_ponderation"],
        "methodes": [(r["instance"], r["centrale"]) for r in ev["resultats"]],
        "prereglage": ev["prereglage"],
        "contexte": (s["contexte_retenu"], s["facteurs_appliques"], s["synthese"]["contexte"]),
    }


def test_export_pdf_et_excel(client: TestClient) -> None:
    did = _preparer(client)
    r = client.get(f"/api/dossiers/{did}/export.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert "attachment" in r.headers["content-disposition"]
    r = client.get(f"/api/dossiers/{did}/export.xlsx")
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames[:2] == ["Dossier", "Synthèse"]
    assert client.get("/api/dossiers/9999/export.pdf").status_code == 404


def test_aller_retour_json(client: TestClient) -> None:
    did = _preparer(client)
    r = client.get(f"/api/dossiers/{did}/export.json")
    assert r.status_code == 200
    sauvegarde = r.json()
    assert sauvegarde["format"] == "evaluation-pme/dossier" and len(sauvegarde["fichiers"]) == 3
    assert all(f["contenu_base64"] for f in sauvegarde["fichiers"])
    r = client.post(
        "/api/dossiers/import-json",
        files=[("fichier", ("sauvegarde.json", json.dumps(sauvegarde).encode()))],
    )
    assert r.status_code == 201, r.text
    nouveau = r.json()["id"]
    assert nouveau != did
    assert _resume(client, nouveau) == _resume(client, did)
    # lignes tracées et fichiers sources conservés (visionneuse, audit)
    exs = client.get(f"/api/dossiers/{nouveau}/exercices").json()
    assert all(e["fichier_id"] is not None for e in exs if not e["comparatif"])
    imports = client.get(f"/api/dossiers/{nouveau}/imports").json()
    assert len(imports) == 3


def test_import_json_refuse(client: TestClient) -> None:
    def envoyer(contenu: bytes) -> Any:  # noqa: ANN401
        return client.post("/api/dossiers/import-json", files=[("fichier", ("x.json", contenu))])

    assert envoyer(b"pas du json").status_code == 422
    assert "non reconnu" in envoyer(b'{"format": "autre"}').json()["detail"]
    did = _preparer(client)
    sauvegarde = client.get(f"/api/dossiers/{did}/export.json").json()
    sauvegarde["fichiers"][0]["sha256"] = "0" * 64
    assert "altéré" in envoyer(json.dumps(sauvegarde).encode()).json()["detail"]


def test_exports_avec_valeur_fiscale_art102(client: TestClient) -> None:
    """M11 active (avec une valeur de transaction 2025) : écran, PDF, Excel et présentation."""
    did = _preparer(client)
    configs = client.get(f"/api/dossiers/{did}/evaluation").json()["configs"]
    for c in configs:
        if c["instance"] == "M11":
            c["active"] = True
            c["poids"] = "0.1"
            c["parametres"] = {"valeur_transaction_2025": "1"}
    r = client.put(
        f"/api/dossiers/{did}/methodes", json={"configs": configs, "prereglage": "personnalise"}
    )
    assert r.status_code == 200, r.text
    ev = client.get(f"/api/dossiers/{did}/evaluation").json()
    m11 = next(x for x in ev["resultats"] if x["instance"] == "M11")
    assert m11["famille"] == "fiscale" and m11["centrale"] is not None
    assert "valeur_fiscale_ponderee" in {a["code"] for a in ev["alertes"]}
    for chemin in ("export.pdf", "export.xlsx", "presentation.pptx", "presentation.pdf"):
        r = client.get(f"/api/dossiers/{did}/{chemin}")
        assert r.status_code == 200, (chemin, r.text[:300])
    wb = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/dossiers/{did}/export.xlsx").content))
    assert any("M11" in nom for nom in wb.sheetnames)

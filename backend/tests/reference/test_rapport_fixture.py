"""Critère de fin de phase 6 : rapport complet généré sur une fixture réelle (BRAUNS).

Dépôts publics CBSO de BRAUNS (BCE 0442663260) : XBRL des exercices et CSV du dépôt rectificatif
2024. Ignoré si les fixtures (hors Git) sont absentes. Le taux OLO est une valeur de test.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from tests.conftest import DOSSIER_FIXTURES

BRAUNS = DOSSIER_FIXTURES.parent / "cbso" / "0442663260"
SECTIONS = (
    "1. Identification de la société",
    "2. Date, contexte et objet de l'évaluation",
    "3. Analyse historique et ratios",
    "4. Retraitements",
    "5. Méthodes retenues",
    "6. Méthodes écartées",
    "7. Synthèse",
    "8. Hypothèses et sources",
    "9. Limites",
)


@pytest.mark.skipif(not BRAUNS.exists(), reason="fixtures absentes")
def test_rapport_complet_sur_brauns(client: TestClient, tmp_path: Path) -> None:
    did = client.post(
        "/api/dossiers",
        json={
            "societe": {"denomination": "BRAUNS", "bce": "0442663260"},
            "contexte": {"profil": "immobiliere", "date_evaluation": "2026-06-30"},
        },
    ).json()["id"]
    fichiers = [*sorted(BRAUNS.glob("*.xbrl")), BRAUNS / "2025-00531635.csv"]
    r = client.post(
        f"/api/dossiers/{did}/imports",
        files=[("fichiers", (f.name, f.read_bytes())) for f in fichiers],
    )
    assert r.json()["erreurs"] == []
    client.put(
        f"/api/dossiers/{did}/hypotheses/rf_olo_10_ans",
        json={"valeur": "0.03", "source": "valeur de test"},
    )
    client.post(
        f"/api/dossiers/{did}/methodes/prereglage", json={"prereglage": "holding_immobiliere"}
    )

    synthese = client.get(f"/api/dossiers/{did}/synthese").json()["synthese"]
    assert synthese["valeur_100"]["centrale"] is not None
    # base normative 20/30/50 (décision du 01/12/2026) : 2025 pèse 50 % et son résultat net
    # normatif est très négatif (plus-value non récurrente de 5,5 M€ exclue) → le bénéfice
    # moyen pondéré de M3 est négatif : M3 n'est pas chiffrée et sort de la pondération
    assert [lg["instance"] for lg in synthese["lignes"]] == ["M2-continuite"]
    ev = client.get(f"/api/dossiers/{did}/evaluation").json()
    m3 = next(r for r in ev["resultats"] if r["instance"] == "M3")
    assert m3["centrale"] is None and m3["alertes"]

    r = client.get(f"/api/dossiers/{did}/export.pdf")
    assert r.status_code == 200
    (tmp_path / "brauns.pdf").write_bytes(r.content)
    document = pymupdf.open(stream=r.content, filetype="pdf")
    pages = [document[i].get_text() for i in range(document.page_count)]
    texte = "\n".join(pages)
    assert document.page_count >= 10
    for section in SECTIONS:
        assert section in texte, section
    assert "BRAUNS" in texte and "0442.663.260" in texte
    assert "Ooghe-Verbaere" in texte  # ratios de défaillance repris

    r = client.get(f"/api/dossiers/{did}/export.xlsx")
    assert r.status_code == 200 and r.content.startswith(b"PK")

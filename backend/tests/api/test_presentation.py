"""Présentation client : PowerPoint (graphiques natifs) et PDF, réglages de l'émetteur."""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from pptx import Presentation as LecteurPptx
from pptx.shapes.autoshape import Shape
from pptx.slide import Slide
from sqlalchemy import create_engine, inspect, text

from app.models.db import ajouter_colonnes_manquantes
from app.rapport.format import montant
from tests.api.test_exports import _preparer


def _textes(diapo: Slide) -> str:
    return " ".join(s.text_frame.text for s in diapo.shapes if isinstance(s, Shape))


def test_reglages_emetteur(client: TestClient) -> None:
    assert client.get("/api/reglages/emetteur").json()["societe"] == "Optivy"
    r = client.put(
        "/api/reglages/emetteur",
        json={
            "societe": "",
            "nom": " Jean Exemple ",
            "fonction": "Associé",
            "email": "",
            "telephone": None,
        },
    )
    assert r.json() == {
        "societe": "Optivy",
        "nom": "Jean Exemple",
        "fonction": "Associé",
        "email": None,
        "telephone": None,
    }
    assert client.get("/api/reglages/emetteur").json()["nom"] == "Jean Exemple"


def test_presentation_pptx_et_pdf(client: TestClient) -> None:
    did = _preparer(client)
    contexte = client.get(f"/api/dossiers/{did}").json()["contexte"]
    client.patch(
        f"/api/dossiers/{did}", json={"contexte": {**contexte, "nom_code": "Projet Atlas"}}
    )
    client.put("/api/reglages/emetteur", json={"nom": "Jean Exemple", "email": "jean@example.com"})

    r = client.get(f"/api/dossiers/{did}/presentation.pptx")
    assert r.status_code == 200, r.text
    assert 'filename="presentation_Projet_Atlas.pptx"' in r.headers["content-disposition"]
    pptx = LecteurPptx(io.BytesIO(r.content))
    diapos = list(pptx.slides)
    assert len(diapos) >= 18  # noqa: PLR2004
    couverture = _textes(diapos[0])
    assert "Projet Atlas" in couverture and "Fictive" not in couverture  # nom de code
    assert "Jean Exemple" in _textes(diapos[-1]) and "jean@example.com" in _textes(diapos[-1])
    graphiques = [s for d in diapos for s in d.shapes if s.has_chart]
    assert len(graphiques) >= 3  # noqa: PLR2004 — performance, structure, football field (natifs)
    assert all("Projet Atlas  |  Strictement confidentiel" in _textes(d) for d in diapos[1:])

    r = client.get(f"/api/dossiers/{did}/presentation.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    pdf = pymupdf.open(stream=r.content, filetype="pdf")
    assert pdf.page_count == len(diapos)  # mêmes pages que le PowerPoint
    texte = "".join(pdf[i].get_text() for i in range(pdf.page_count))
    synthese = client.get(f"/api/dossiers/{did}/synthese").json()["synthese"]
    assert montant(Decimal(synthese["valeur_100"]["centrale"])) in texte  # même valeur qu'à l'écran
    libelles = [v["libelle"] for v in client.get(f"/api/dossiers/{did}/versions").json()]
    assert libelles == ["Présentation client émise"]
    assert client.get("/api/dossiers/999/presentation.pptx").status_code == 404


def test_colonnes_ajoutees_a_une_base_existante(tmp_path: Path) -> None:
    moteur = create_engine(f"sqlite:///{tmp_path / 'ancienne.db'}")
    with moteur.begin() as c:
        c.execute(
            text("CREATE TABLE dossier (id INTEGER PRIMARY KEY, denomination VARCHAR NOT NULL)")
        )
        c.execute(text("INSERT INTO dossier (id, denomination) VALUES (1, 'Ancien')"))
    ajoutees = ajouter_colonnes_manquantes(moteur)
    assert "dossier.nom_code" in ajoutees and "dossier.facteurs_contexte" in ajoutees
    colonnes = {c["name"] for c in inspect(moteur).get_columns("dossier")}
    assert {"nom_code", "facteurs_contexte", "contexte_synthese"} <= colonnes
    with moteur.begin() as c:
        assert c.execute(text("SELECT facteurs_contexte FROM dossier")).scalar() == "{}"
    assert ajouter_colonnes_manquantes(moteur) == []  # idempotent


def test_reperes_marche_wallon_et_bibliotheque(client: TestClient) -> None:
    r = client.get("/api/referentiel/marche-wallon").json()
    assert r["multiple_moyen"] == "5.7" and len(r["par_secteur"]) == 20
    secteurs = {s["secteur"]: s["multiple"] for s in r["par_secteur"]}
    assert secteurs["Production chimie, plastique"] == "9.8"
    assert secteurs["Production bois"] == "4"
    modeles = client.get("/api/referentiel/normalisations").json()
    ids = {m["id"] for m in modeles}
    assert {"remuneration_dirigeant", "honoraires_non_recurrents", "amortissement_goodwill"} <= ids
    assert all(m["justification"] and m["aide"] for m in modeles)

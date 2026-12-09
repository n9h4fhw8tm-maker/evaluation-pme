"""Cahiers de mission d'expertise (phase 17) : contenu prérempli et rendu Word (fictif)."""

from __future__ import annotations

from datetime import date
from io import BytesIO

from docx import Document

from app.models.dossier import Contexte, Dossier, ObjetEvaluation, Societe
from app.models.immeuble import ImmeubleDirigeant
from app.models.questionnaire import Questionnaire
from app.rapport.mission_expertise import construire_mission, generer_docx
from tests.unit.test_analyse import exercice


def _dossier() -> Dossier:
    return Dossier(
        societe=Societe(denomination="Société Fictive SRL", bce="0123456749", siege="Namur"),
        contexte=Contexte(date_evaluation=date(2025, 12, 31), objet=ObjetEvaluation.CESSION_100),
        exercices=[
            exercice(
                {"20/58": 1000, "22": 120, "23": 30, "24": 10, "8199": 900, "8329": 760},
                date(2024, 12, 31),
            ),
            exercice(
                {"20/58": 1100, "22": 100, "23": 20, "24": 5, "8199": 1000, "8329": 900},
                date(2025, 12, 31),
            ),
        ],
        questionnaire=Questionnaire(locaux="proprietaire", surface_m2=2500),
        immeuble_dirigeant=ImmeubleDirigeant(present=True, description="dépôt annexe"),
    )


def test_mission_immobiliere_preremplie() -> None:
    m = construire_mission(_dossier(), "immobilier")
    donnees = {d.libelle: d for d in m.donnees}
    # date de valeur = date d'évaluation (et non la date de visite de l'expert)
    assert donnees["Date de valeur demandée"].valeur == "31/12/2025"
    assert donnees["Objet de l'évaluation des titres"].valeur == "cession de 100 % des titres"
    assert donnees["Surface exploitée déclarée"].valeur == "2.500 m²"
    assert "dépôt annexe" in donnees["Immeuble hors société"].valeur
    assert m.exercices == ["31/12/2024", "31/12/2025"]
    lignes = {lg.code: lg.valeurs for lg in m.comptes}
    assert lignes["22"] == ["120 €", "100 €"]
    # schéma abrégé : total des immobilisations corporelles (8199 / 8329), amorties à 90 %
    assert lignes["8199"] == ["900 €", "1.000 €"] and lignes["8329"] == ["760 €", "900 €"]
    assert "amorties à 90" in m.note_comptes
    titres = [s.titre for s in m.sections]
    assert "Environnement et risques" in titres and "Méthodes d'évaluation" in titres
    exigences = " ".join(e.detail for s in m.sections for e in s.exigences)
    for attendu in ("BDES", "bodemattest", "amiante", "trois transactions", "valeur locative"):
        assert attendu.lower() in exigences.lower()
    assert any("trois transactions" in c for c in m.controle)


def test_mission_mobilier_et_rendu_word() -> None:
    d = _dossier()
    d.contexte.date_evaluation = None
    m = construire_mission(d, "mobilier")
    dv = next(x for x in m.donnees if x.libelle == "Date de valeur demandée")
    assert dv.valeur == "31/12/2025" and "clôture" in (dv.source or "")
    assert [lg.code for lg in m.comptes][:5] == ["23", "24", "25", "26", "27"]
    assert any("registre des immobilisations" in c for c in m.controle)
    contenu = generer_docx(m, emetteur="Analyste, Cabinet", aujourd_hui=date(2026, 1, 15))
    doc = Document(BytesIO(contenu))
    texte = "\n".join(p.text for p in doc.paragraphs)
    assert "Mission d'expertise du matériel" in texte
    assert "15/01/2026 par Analyste, Cabinet" in texte
    assert "Valeur de réalisation" in texte
    cellules = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    assert "Société Fictive SRL" in cellules and "☐ / ☐" in cellules

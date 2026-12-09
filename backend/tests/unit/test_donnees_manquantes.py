"""Informations comptables manquantes (phase 14) et règle « état non fourni = inconnu »."""

from __future__ import annotations

from datetime import date

from app.core.comptes import ComptesExercice
from app.models.questionnaire import Questionnaire, ReponseQuestion
from app.retraitements.donnees_manquantes import donnees_manquantes, en_question
from tests.unit.test_analyse import COMPTES_2024, exercice


def _ce(cloture: date, comptes: dict[str, int] | None = None) -> ComptesExercice:
    return ComptesExercice(exercice(comptes if comptes is not None else COMPTES_2024, cloture))


def _ids(comptes: list[ComptesExercice], **kw: object) -> set[str]:
    return {d.id for d in donnees_manquantes(comptes, **kw)}  # type: ignore[arg-type]


def test_etat_non_fourni_inconnu_jamais_nul() -> None:
    resultats = {"9901": 100, "630": 20, "62": 50}
    ce = _ce(date(2024, 12, 31), resultats)
    assert not ce.a_bilan and ce.a_resultats
    assert ce.valeur("10/15") is None  # bilan non fourni : inconnu
    assert ce.valeur("9087") is None  # annexe non fournie : inconnue
    assert ce.valeur("640/8") == 0  # compte de résultats fourni : rubrique absente = 0
    bilan = _ce(date(2024, 12, 31), {"10/15": 500, "20/58": 900})
    assert bilan.valeur("9901") is None and bilan.valeur("10/15") == 500


def test_exercices_insuffisants_et_trou() -> None:
    comptes = [_ce(date(2021, 12, 31)), _ce(date(2023, 12, 31)), _ce(date(2024, 12, 31))]
    elements = {d.id: d for d in donnees_manquantes(comptes)}
    assert "comptes_exercice_manquant_2021-12-31" in elements
    # 3 exercices : minimum atteint, 5 recommandés (priorité « utile »)
    assert elements["comptes_exercices_anterieurs"].priorite == "moyen"
    assert "5 sont recommandés (il en manque 2)" in elements["comptes_exercices_anterieurs"].libelle
    deux = {d.id: d for d in donnees_manquantes(comptes[1:])}
    assert deux["comptes_exercices_anterieurs"].priorite == "eleve"
    cinq = [_ce(date(a, 12, 31)) for a in range(2020, 2025)]
    assert "comptes_exercices_anterieurs" not in _ids(cinq)
    assert _ids([]) == {"comptes_aucun_exercice"}


def test_chiffre_affaires_effectif_et_actualite() -> None:
    sans_ca = {k: v for k, v in COMPTES_2024.items() if k not in ("70", "9087")}
    comptes = [_ce(date(a, 12, 31), sans_ca) for a in (2022, 2023, 2024)]
    elements = {d.id: d for d in donnees_manquantes(comptes, date_evaluation=date(2026, 6, 30))}
    ca = elements["comptes_chiffre_affaires"]
    assert ca.exercices == ["2022-12-31", "2023-12-31", "2024-12-31"]
    assert [lo.code for lo in ca.localisations] == ["9900"] * 3  # marge brute publiée
    assert "comptes_situation_intermediaire" in elements
    assert elements["comptes_situation_intermediaire"].priorite == "eleve"
    assert "comptes_situation_intermediaire" not in _ids(comptes, date_evaluation=date(2025, 6, 30))


def test_inclusion_et_reponse() -> None:
    comptes = [_ce(date(2024, 12, 31), {"9901": 100, "62": 50})]
    q = Questionnaire(
        demandes_comptables=["comptes_bilan_2024-12-31"],
        reponses={
            "comptes_bilan_2024-12-31": ReponseQuestion(texte="Transmis", document_recu=True)
        },
    )
    elements = {d.id: d for d in donnees_manquantes(comptes, questionnaire=q)}
    bilan = elements["comptes_bilan_2024-12-31"]
    assert bilan.incluse and bilan.repondue
    assert not elements["comptes_exercices_anterieurs"].incluse
    question = en_question(bilan)
    assert question.piste == bilan.id and question.impact == "eleve"
    assert question.constat == bilan.libelle


def test_affectation_seule_ne_vaut_pas_bilan() -> None:
    ce = _ce(date(2024, 12, 31), {"9901": 100, "14P": 300, "694": 50})
    assert not ce.a_bilan and ce.valeur("10/15") is None

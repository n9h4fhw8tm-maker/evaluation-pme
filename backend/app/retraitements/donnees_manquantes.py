"""Informations comptables manquantes après l'import (phase 14), fonction pure.

Après le premier import, l'outil liste ce qui manque pour mener l'analyse comme un évaluateur :
- exercices : moins de trois exercices (moyenne pondérée, test de récurrence P3 du processus
  OPTIVY, tendances) ou exercice manquant entre deux clôtures ;
- états : exercice sans bilan (par exemple reconstitué depuis un compte de résultats de logiciel
  comptable) ou sans compte de résultats ;
- rubriques : chiffre d'affaires (70) non publié en schéma abrégé ou micro (seule la marge brute
  9900 l'est), effectif moyen (9087) absent alors que des frais de personnel (62) sont publiés,
  investissements de l'exercice (annexe) inconnus ;
- actualité : derniers comptes clôturés plus de 12 mois avant la date d'évaluation (situation
  intermédiaire à demander).

Chaque élément porte un identifiant stable, son impact sur les calculs, le document à demander
et le texte de la question. L'analyste choisit, depuis l'écran Import, ceux qui rejoignent les
questions au client (questionnaire et brouillon d'e-mail) : `Questionnaire.demandes_comptables`.
Rien n'est inventé : une donnée manquante reste inconnue tant qu'elle n'est pas fournie.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Literal

from pydantic import Field

from app.core.comptes import ComptesExercice
from app.core.decimal_utils import ZERO
from app.core.types import Modele
from app.extraction.mapping_codes import referentiel
from app.models.questionnaire import Questionnaire
from app.retraitements.qoe_modele import Localisation, QuestionClient

MINIMUM_EXERCICES = 3
#: exercices recommandés (tendance, cycle, test de récurrence ; décision du 09/12/2026)
EXERCICES_RECOMMANDES = 5
#: écart toléré (jours) entre la clôture précédente et le début supposé de l'exercice suivant
TOLERANCE_JOURS = 5
ANCIENNETE_MAX_JOURS = 365
PREFIXE = "comptes_"

Categorie = Literal["exercices", "etats", "rubriques", "actualite", "documents"]
Impact = Literal["eleve", "moyen", "faible"]

EMPLACEMENTS = {"3.1": "Bilan — actif", "3.2": "Bilan — passif", "4": "Compte de résultats"}


class DonneeManquante(Modele):
    """Information comptable absente des documents importés."""

    id: str  # identifiant stable, préfixé « comptes_ »
    categorie: Categorie
    exercices: list[str] = Field(default_factory=list)  # dates de clôture ISO concernées
    libelle: str
    impact: str  # calculs affectés
    document: str  # document à demander au client
    question: str
    priorite: Impact = "moyen"
    #: chiffres publiés qui motivent la demande (rubrique, libellé officiel, montant)
    localisations: list[Localisation] = Field(default_factory=list)
    #: ajoutée par l'analyste aux questions au client
    incluse: bool = False
    repondue: bool = False


def _jj(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _liste(dates: Sequence[date]) -> str:
    return ", ".join(_jj(d) for d in dates)


def _localiser(ce: ComptesExercice, code: str) -> list[Localisation]:
    info = referentiel().get(code)
    if info is None or not ce.publie(code):
        return []
    return [
        Localisation(
            exercice=ce.date.isoformat(),
            code=code,
            libelle=info.libelle,
            emplacement=EMPLACEMENTS.get(info.section, f"Annexe {info.section}"),
            montant=ce.valeur(code),
        )
    ]


def _exercices(comptes: Sequence[ComptesExercice]) -> list[DonneeManquante]:
    resultat: list[DonneeManquante] = []
    if not comptes:
        return [
            DonneeManquante(
                id=f"{PREFIXE}aucun_exercice",
                categorie="exercices",
                libelle="Aucun exercice importé.",
                impact="Aucune analyse ni évaluation possible.",
                document="Comptes annuels des trois derniers exercices (dépôt BNB, ou bilan et "
                "compte de résultats détaillés du logiciel comptable).",
                question="Pouvez-vous nous transmettre les comptes annuels (bilan et compte de "
                "résultats) des trois derniers exercices clôturés ?",
                priorite="eleve",
            )
        ]
    if len(comptes) < EXERCICES_RECOMMANDES:
        premier = comptes[0].date
        manque = EXERCICES_RECOMMANDES - len(comptes)
        insuffisant = len(comptes) < MINIMUM_EXERCICES
        resultat.append(
            DonneeManquante(
                id=f"{PREFIXE}exercices_anterieurs",
                categorie="exercices",
                exercices=[ce.date.isoformat() for ce in comptes],
                libelle=f"{len(comptes)} exercice(s) disponible(s) : "
                + (
                    f"moins que le minimum de {MINIMUM_EXERCICES}, "
                    if insuffisant
                    else f"le minimum de {MINIMUM_EXERCICES} est atteint, "
                )
                + f"{EXERCICES_RECOMMANDES} sont recommandés (il en manque {manque}).",
                impact=(
                    "Moyenne pondérée des années de référence, test de récurrence des "
                    "éléments non récurrents (P3) et tendances peu fiables."
                    if insuffisant
                    else "Tendance, cycle d'activité et test de récurrence des éléments non "
                    "récurrents mieux étayés sur cinq exercices (activité cyclique ou "
                    "irrégulière en particulier)."
                ),
                document=f"Comptes annuels des {manque} exercice(s) clôturé(s) avant le "
                f"{_jj(premier)} (bilan et compte de résultats).",
                question=f"Pouvez-vous nous transmettre les comptes annuels (bilan et compte de "
                f"résultats) des {manque} exercice(s) précédant celui clôturé le {_jj(premier)} ?",
                priorite="eleve" if insuffisant else "moyen",
            )
        )
    for prec, suiv in zip(comptes, comptes[1:], strict=False):
        debut = suiv.exercice.date_debut
        attendu = prec.date + timedelta(days=1)
        if debut is not None:
            trou = (debut - attendu).days > TOLERANCE_JOURS
        else:
            trou = (suiv.date - prec.date).days > suiv.exercice.duree_mois * 31 + TOLERANCE_JOURS
        if trou:
            resultat.append(
                DonneeManquante(
                    id=f"{PREFIXE}exercice_manquant_{prec.date.isoformat()}",
                    categorie="exercices",
                    exercices=[prec.date.isoformat(), suiv.date.isoformat()],
                    libelle=f"Exercice manquant entre les clôtures du {_jj(prec.date)} et du "
                    f"{_jj(suiv.date)}.",
                    impact="Série discontinue : variations, BFR et moyenne pondérée faussés.",
                    document="Comptes annuels de l'exercice ou des exercices intermédiaires.",
                    question=f"Pouvez-vous nous transmettre les comptes annuels de l'exercice "
                    f"(ou des exercices) clôturé(s) entre le {_jj(prec.date)} et le "
                    f"{_jj(suiv.date)} ?",
                    priorite="eleve",
                )
            )
    return resultat


def _etats(comptes: Sequence[ComptesExercice]) -> list[DonneeManquante]:
    resultat: list[DonneeManquante] = []
    for ce in comptes:
        iso, jj = ce.date.isoformat(), _jj(ce.date)
        if not ce.a_bilan:
            resultat.append(
                DonneeManquante(
                    id=f"{PREFIXE}bilan_{iso}",
                    categorie="etats",
                    exercices=[iso],
                    libelle=f"Bilan absent pour l'exercice clôturé le {jj} (seul le compte de "
                    "résultats a été importé).",
                    impact="Fonds propres, dette nette, BFR, actif net (M1, M2), valeur fiscale "
                    "forfaitaire (M11) et ratios de structure inconnus pour cet exercice.",
                    document="Bilan détaillé au "
                    f"{jj} (PDF du logiciel comptable ou balance des comptes), ou dépôt BNB.",
                    question=f"Pouvez-vous nous transmettre le bilan détaillé au {jj} (actif et "
                    "passif), ou la balance des comptes à cette date ?",
                    priorite="eleve",
                    localisations=_localiser(ce, "9904"),
                )
            )
        if not ce.a_resultats:
            resultat.append(
                DonneeManquante(
                    id=f"{PREFIXE}resultats_{iso}",
                    categorie="etats",
                    exercices=[iso],
                    libelle=f"Compte de résultats absent pour l'exercice clôturé le {jj}.",
                    impact="EBITDA, retraitements, méthodes de rendement et de multiples "
                    "inutilisables pour cet exercice.",
                    document=f"Compte de résultats détaillé de l'exercice clôturé le {jj}.",
                    question="Pouvez-vous nous transmettre le compte de résultats détaillé de "
                    f"l'exercice clôturé le {jj} ?",
                    priorite="eleve",
                )
            )
    return resultat


def _rubriques(comptes: Sequence[ComptesExercice]) -> list[DonneeManquante]:
    resultat: list[DonneeManquante] = []
    sans_ca = [ce for ce in comptes if ce.a_resultats and ce.valeur("70") is None]
    if sans_ca:
        dates = [ce.date for ce in sans_ca]
        resultat.append(
            DonneeManquante(
                id=f"{PREFIXE}chiffre_affaires",
                categorie="rubriques",
                exercices=[d.isoformat() for d in dates],
                libelle="Chiffre d'affaires (70) non publié (schéma abrégé ou micro : seule la "
                f"marge brute 9900 l'est) — exercice(s) clôturé(s) le {_liste(dates)}.",
                impact="Seuil de matérialité en % du chiffre d'affaires, marges sur ventes, "
                "repères sectoriels et multiples de chiffre d'affaires indisponibles.",
                document="Compte de résultats détaillé ou balance (comptes 70 et 60/61).",
                question="Pouvez-vous nous communiquer le chiffre d'affaires et les achats "
                f"(approvisionnements et marchandises) des exercices clôturés le {_liste(dates)} ?",
                localisations=[lo for ce in sans_ca for lo in _localiser(ce, "9900")],
            )
        )
    sans_etp = [
        ce
        for ce in comptes
        if ce.a_resultats and not ce.publie("9087") and (ce.valeur("62") or ZERO) > 0
    ]
    if sans_etp:
        dates = [ce.date for ce in sans_etp]
        resultat.append(
            DonneeManquante(
                id=f"{PREFIXE}effectif",
                categorie="rubriques",
                exercices=[d.isoformat() for d in dates],
                libelle="Effectif moyen en équivalents temps plein (9087) absent alors que des "
                f"frais de personnel (62) sont publiés — exercice(s) clôturé(s) le "
                f"{_liste(dates)}.",
                impact="Coût moyen par ETP et contrôle de la rémunération des dirigeants "
                "(famille A) non vérifiables.",
                document="Bilan social ou relevé du secrétariat social (ETP moyens par exercice).",
                question="Quel était l'effectif moyen en équivalents temps plein des exercices "
                f"clôturés le {_liste(dates)} ?",
                priorite="faible",
                localisations=[lo for ce in sans_etp for lo in _localiser(ce, "62")],
            )
        )
    sans_invest = [ce for ce in comptes if ce.a_bilan and ce.valeur("8169") is None]
    if sans_invest:
        dates = [ce.date for ce in sans_invest]
        resultat.append(
            DonneeManquante(
                id=f"{PREFIXE}investissements",
                categorie="rubriques",
                exercices=[d.isoformat() for d in dates],
                libelle="Investissements de l'exercice (acquisitions d'immobilisations, annexe) "
                f"inconnus — exercice(s) clôturé(s) le {_liste(dates)}.",
                impact="Investissements normatifs (DCF, capacité de reprise) estimés sur moins "
                "d'exercices.",
                document="Tableau des immobilisations (acquisitions et cessions par exercice).",
                question="Pouvez-vous nous transmettre le tableau des immobilisations "
                f"(acquisitions et cessions) des exercices clôturés le {_liste(dates)} ?",
                priorite="faible",
            )
        )
    return resultat


def _actualite(
    comptes: Sequence[ComptesExercice], date_evaluation: date | None
) -> list[DonneeManquante]:
    if not comptes or date_evaluation is None:
        return []
    dernier = comptes[-1].date
    if (date_evaluation - dernier).days <= ANCIENNETE_MAX_JOURS:
        return []
    return [
        DonneeManquante(
            id=f"{PREFIXE}situation_intermediaire",
            categorie="actualite",
            exercices=[dernier.isoformat()],
            libelle=f"Derniers comptes clôturés le {_jj(dernier)}, plus de 12 mois avant la date "
            f"d'évaluation ({_jj(date_evaluation)}).",
            impact="Rentabilité et endettement récents inconnus : la valeur repose sur des "
            "comptes anciens.",
            document="Situation intermédiaire récente (bilan et compte de résultats) ou comptes "
            "de l'exercice suivant.",
            question="Pouvez-vous nous transmettre une situation intermédiaire récente (bilan et "
            "compte de résultats) ou les comptes de l'exercice suivant ?",
            priorite="eleve",
        )
    ]


def _expertise(comptes: Sequence[ComptesExercice]) -> list[DonneeManquante]:
    """Patrimoine important détecté (immeuble détenu) : expertise immobilière à obtenir."""
    dernier = comptes[-1]
    return [
        DonneeManquante(
            id=f"{PREFIXE}expertise_immobiliere",
            categorie="documents",
            exercices=[dernier.date.isoformat()],
            libelle="Expertise du bien immobilier : la société détient des terrains et "
            "constructions dont la valeur comptable sous-estime probablement la valeur de marché.",
            impact="Actif net corrigé (valeur de l'immeuble et fiscalité latente sur la "
            "plus-value) : méthode de référence d'une société à patrimoine important.",
            document="Rapport d'expertise immobilière récent (valeur vénale), établi par un "
            "expert indépendant.",
            question="Disposez-vous d'un rapport d'expertise récent des terrains et constructions "
            "de la société (valeur vénale) ? Si oui, pouvez-vous nous le transmettre ?",
            priorite="eleve",
            localisations=_localiser(dernier, "22"),
        )
    ]


def _expertise_mobilier(comptes: Sequence[ComptesExercice]) -> list[DonneeManquante]:
    """Actif net corrigé retenu : valeur de marché du matériel et du mobilier à obtenir."""
    dernier = comptes[-1]
    codes = [c for c in ("23", "24", "25", "26", "27") if dernier.publie(c)] or ["22/27"]
    return [
        DonneeManquante(
            id=f"{PREFIXE}expertise_mobilier",
            categorie="documents",
            exercices=[dernier.date.isoformat()],
            libelle="Valeur de marché du matériel et du mobilier : installations, machines, "
            "matériel roulant et mobilier sont repris à leur valeur comptable, souvent très "
            "éloignée de leur valeur de revente (biens amortis encore utilisés).",
            impact="Actif net corrigé (méthode patrimoniale) : valeur du matériel et fiscalité "
            "latente sur la plus-value.",
            document="Expertise du matériel ou, à défaut, inventaire valorisé (désignation, "
            "marque, année, état, kilométrage, valeur de revente estimée et sa source).",
            question="Disposez-vous d'une expertise ou d'un inventaire valorisé du matériel, des "
            "véhicules et du mobilier de la société (valeur de revente) ? Si oui, pouvez-vous "
            "nous le transmettre ?",
            priorite="eleve",
            localisations=[loc for c in codes for loc in _localiser(dernier, c)],
        )
    ]


def donnees_manquantes(
    comptes: Sequence[ComptesExercice],
    *,
    date_evaluation: date | None = None,
    questionnaire: Questionnaire | None = None,
    expertise_immobiliere: bool = False,
    expertise_mobilier: bool = False,
) -> list[DonneeManquante]:
    """Informations comptables manquantes, de la plus à la moins importante."""
    q = questionnaire or Questionnaire()
    elements = (
        _exercices(comptes)
        + _etats(comptes)
        + _actualite(comptes, date_evaluation)
        + _rubriques(comptes)
        + (_expertise(comptes) if expertise_immobiliere else [])
        + (_expertise_mobilier(comptes) if expertise_mobilier else [])
    )
    rang = {"eleve": 0, "moyen": 1, "faible": 2}
    elements.sort(key=lambda e: rang[e.priorite])
    return [
        e.model_copy(
            update={
                "incluse": e.id in q.demandes_comptables,
                "repondue": bool((r := q.reponses.get(e.id)) and r.texte.strip()),
            }
        )
        for e in elements
    ]


def en_question(d: DonneeManquante) -> QuestionClient:
    """Question au client pour une information comptable manquante (incluse par l'analyste)."""
    return QuestionClient(
        piste=d.id,
        code="Comptes",
        question=d.question,
        document=d.document,
        impact=d.priorite,
        constat=d.libelle,
        localisations=d.localisations,
    )

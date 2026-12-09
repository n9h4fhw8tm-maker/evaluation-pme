"""Analyse complète d'un dossier (fonction pure) : contrôles, pont normatif, ratios.

Fenêtre : les cinq exercices les plus récents (N à N-4, SPEC §2.5), du plus ancien au plus
récent ; alerte si moins de trois exercices.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import Field

from app.controles.legaux import ControlesExercice, controler_exercice
from app.core.comptes import Calcul, ComptesExercice
from app.core.parametres import JeuParametres
from app.core.types import Alerte, Modele, NiveauAlerte
from app.models.dossier import Dossier, Schema
from app.ratios.agregats import calculer_agregats
from app.ratios.calcul import SerieRatio, calculer_ratios
from app.retraitements.detection import PisteNormalisation, alerte_synthese, detecter
from app.retraitements.donnees_manquantes import DonneeManquante, donnees_manquantes, en_question
from app.retraitements.hypotheses import HypotheseEffective, hypotheses_effectives, valeur
from app.retraitements.moyenne import (
    SEUIL_STABILITE_DEFAUT,
    NormalisationRetenue,
    normalisation_retenue,
)
from app.retraitements.normalisation import SyntheseNormative, TauxImpot, synthese_normative
from app.retraitements.patrimoine import (
    ProfilPatrimonial,
    methode_patrimoniale_retenue,
    profil_patrimonial,
)
from app.retraitements.qoe_modele import AnalyseQoE, Seuils
from app.retraitements.qoe_synthese import analyser_qoe

FENETRE = 5
MINIMUM = 3


class ExerciceResume(Modele):
    date_cloture: str
    duree_mois: int
    schema_comptes: Schema | None
    comparatif: bool
    verrouille: bool


class Analyse(Modele):
    exercices: list[ExerciceResume] = Field(default_factory=list)
    agregats: dict[str, dict[str, Calcul]] = Field(default_factory=dict)
    controles: list[ControlesExercice] = Field(default_factory=list)
    normatif: SyntheseNormative | None = None
    #: agrégats normatifs retenus (moyenne pondérée des années de référence ou valeurs saisies)
    normalisation: NormalisationRetenue | None = None
    #: alertes de normalisation (retraitements à envisager) et décisions de l'analyste
    pistes: list[PisteNormalisation] = Field(default_factory=list)
    #: moteur de retraitement de l'EBITDA (phase 12) : revue des familles, pont par famille,
    #: contrôles de cohérence, alertes globales, questions au client
    qoe: AnalyseQoE | None = None
    #: informations comptables manquantes (phase 14), affichées à l'écran Import
    donnees_manquantes: list[DonneeManquante] = Field(default_factory=list)
    #: société à patrimoine important (phase 16) : signaux, préréglage et expertise proposés
    patrimoine: ProfilPatrimonial = Field(default_factory=ProfilPatrimonial)
    ratios: list[SerieRatio] = Field(default_factory=list)
    hypotheses: dict[str, HypotheseEffective] = Field(default_factory=dict)
    alertes: list[Alerte] = Field(default_factory=list)


def fenetre(dossier: Dossier) -> list[ComptesExercice]:
    """Comptes des exercices de la fenêtre d'analyse, du plus ancien au plus récent."""
    tous = sorted(dossier.exercices, key=lambda e: e.date_cloture)
    return [ComptesExercice(e) for e in tous[-FENETRE:]]


def _expertises(
    d: ComptesExercice | None, m2_retenue: bool, seuil_amortissement: Decimal
) -> tuple[bool, bool]:
    """Méthode patrimoniale retenue : valeurs de marché à obtenir pour l'immobilier (22) et pour
    le matériel et le mobilier (23 à 27, ou biens largement amortis encore à l'actif)."""
    if d is None or not m2_retenue or not d.a_bilan:
        return False, False
    zero = Decimal(0)
    immeuble = d.valeur("22") or zero
    corporel = d.valeur("22/27") or zero
    acquisition, amorti = d.valeur("8199") or zero, d.valeur("8329") or zero
    materiel = (
        corporel > immeuble
        or any(d.valeur(c) for c in ("23", "24", "25", "26", "27"))
        or (acquisition > 0 and amorti / acquisition >= seuil_amortissement)
    )
    return immeuble > 0, materiel


def analyser(dossier: Dossier, parametres: JeuParametres) -> Analyse:
    hyp = hypotheses_effectives(parametres, dossier)
    tous = sorted(dossier.exercices, key=lambda e: e.date_cloture)
    retenus = tous[-FENETRE:]
    resultat = Analyse(hypotheses=hyp)
    if len(tous) > FENETRE:
        resultat.alertes.append(
            Alerte(
                code="fenetre",
                niveau=NiveauAlerte.INFO,
                message=f"{len(tous) - FENETRE} exercice(s) plus ancien(s) non retenu(s) dans "
                f"l'analyse (fenêtre de {FENETRE} exercices).",
            )
        )
    if len(retenus) < MINIMUM:
        resultat.alertes.append(
            Alerte(
                code="exercices_insuffisants",
                niveau=NiveauAlerte.ATTENTION,
                message=f"{len(retenus)} exercice(s) disponible(s) : au moins {MINIMUM} sont "
                "recommandés (importez les dépôts antérieurs).",
            )
        )
    comptes = [ComptesExercice(e) for e in retenus]
    resultat.patrimoine = profil_patrimonial(
        comptes[-1] if comptes else None,
        seuil_part=valeur(hyp, "seuil_art102_patrimonial", Decimal("0.5")) or Decimal("0.5"),
        seuil_immeuble=valeur(hyp, "seuil_piste_immeuble", Decimal("0.3")) or Decimal("0.3"),
        seuil_amortissement=valeur(hyp, "seuil_patrimoine_amortissement", Decimal("0.7"))
        or Decimal("0.7"),
    )
    seuil_amort = valeur(hyp, "seuil_patrimoine_amortissement", Decimal("0.7")) or Decimal("0.7")
    m2 = methode_patrimoniale_retenue(dossier, resultat.patrimoine.detecte)
    resultat.patrimoine.methode_patrimoniale_retenue = m2
    immo, mobilier = _expertises(comptes[-1] if comptes else None, m2, seuil_amort)
    resultat.donnees_manquantes = donnees_manquantes(
        comptes,
        date_evaluation=dossier.contexte.date_evaluation,
        questionnaire=dossier.questionnaire,
        expertise_immobiliere=resultat.patrimoine.expertise_recommandee or immo,
        expertise_mobilier=mobilier,
    )
    if not retenus:
        return resultat
    resultat.exercices = [
        ExerciceResume(
            date_cloture=e.date_cloture.isoformat(),
            duree_mois=e.duree_mois,
            schema_comptes=e.schema_comptes,
            comparatif=e.comparatif,
            verrouille=e.verrouille,
        )
        for e in retenus
    ]
    resultat.agregats = {ce.date.isoformat(): calculer_agregats(ce) for ce in comptes}
    resultat.controles = [
        controler_exercice(ce, comptes[i - 1] if i else None) for i, ce in enumerate(comptes)
    ]
    taux = TauxImpot(
        normal=valeur(hyp, "isoc_taux_normal", Decimal("0.25")) or Decimal("0.25"),
        reduit=valeur(hyp, "isoc_taux_reduit_pme", Decimal("0.20")) or Decimal("0.20"),
        tranche=valeur(hyp, "isoc_tranche_taux_reduit", Decimal(100000)) or Decimal(100000),
        regime_pme=valeur(hyp, "isoc_regime_pme", Decimal(0)) == Decimal(1),
    )
    seuil_bfr = valeur(hyp, "seuil_anomalie_bfr", Decimal("0.25")) or Decimal("0.25")
    resultat.normatif = synthese_normative(
        comptes,
        dossier.retraitements,
        taux,
        seuil_bfr=seuil_bfr,
        pont=dossier.pont_titres,
        jours_tresorerie=valeur(hyp, "jours_tresorerie_minimale"),
    )
    resultat.alertes.extend(resultat.normatif.alertes)
    resultat.normalisation = normalisation_retenue(
        comptes,
        resultat.normatif.ponts,
        dossier.normalisation,
        taux,
        valeur(hyp, "seuil_stabilite_ebitda", SEUIL_STABILITE_DEFAUT) or SEUIL_STABILITE_DEFAUT,
    )
    resultat.alertes.extend(resultat.normalisation.alertes)
    seuils = Seuils.depuis(hyp)
    resultat.pistes, mineurs = detecter(
        comptes,
        resultat.normalisation.poids,
        seuils,
        normatif=resultat.normatif,
        contexte=dossier.contexte,
        hypotheses=hyp,
        retraitements=dossier.retraitements,
        decisions=dossier.decisions_pistes,
        questionnaire=dossier.questionnaire,
        immeuble=dossier.immeuble_dirigeant,
    )
    resultat.qoe = analyser_qoe(
        comptes,
        resultat.pistes,
        mineurs,
        resultat.normatif,
        dossier.retraitements,
        dossier.contexte,
        seuils,
        [date.fromisoformat(d) for d, p in resultat.normalisation.poids.items() if p > 0],
        dossier.questionnaire,
        [en_question(d) for d in resultat.donnees_manquantes if d.incluse],
    )
    synthese_pistes = alerte_synthese(resultat.pistes)
    if synthese_pistes is not None:
        resultat.alertes.append(synthese_pistes)
    tva = valeur(hyp, "tva_taux_normal", Decimal("0.21")) or Decimal("0.21")
    resultat.ratios = calculer_ratios(comptes, tva, taux.normal)
    non_verrouilles = [e.date_cloture for e in retenus if not e.verrouille]
    if non_verrouilles:
        resultat.alertes.append(
            Alerte(
                code="exercices_non_valides",
                niveau=NiveauAlerte.INFO,
                message=f"{len(non_verrouilles)} exercice(s) non encore validé(s) et verrouillé(s) "
                "à l'étape Validation.",
            )
        )
    return resultat

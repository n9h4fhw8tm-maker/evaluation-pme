"""Évaluation complète d'un dossier (analyse → méthodes → synthèse), fonction pure.

Point d'entrée commun de l'écran Synthèse, du rapport PDF et de l'export Excel : même calcul,
mêmes chiffres partout (D6 : recalcul complet à chaque appel).
"""

from __future__ import annotations

from decimal import Decimal

from app.core.parametres import JeuParametres
from app.core.types import Modele
from app.methodes.moteur import Evaluation, evaluation_dossier
from app.models.dossier import Dossier
from app.ratios.analyse import Analyse, analyser
from app.retraitements.hypotheses import valeur
from app.synthese.calcul import ResultatSynthese, synthetiser
from app.synthese.commentaire import trame
from app.synthese.immeuble import EnsembleCede, ValeurImmeuble, ensemble_cede, valoriser_immeuble


class EvaluationComplete(Modele):
    analyse: Analyse
    evaluation: Evaluation
    synthese: ResultatSynthese
    trame_commentaire: str
    #: immeuble du dirigeant valorisé à part et valeur de l'ensemble cédé (titres + immeuble)
    immeuble: ValeurImmeuble | None = None
    ensemble: EnsembleCede | None = None


def evaluer_dossier(dossier: Dossier, parametres: JeuParametres) -> EvaluationComplete:
    analyse = analyser(dossier, parametres)
    evaluation = evaluation_dossier(dossier, analyse)
    hyp = analyse.hypotheses
    synthese = synthetiser(
        evaluation.resultats,
        dossier.contexte,
        decote_minoritaire=valeur(hyp, "decote_minoritaire", Decimal("0.20")) or Decimal(0),
        prime_controle=valeur(hyp, "prime_controle", Decimal(0)) or Decimal(0),
        seuil_ecart=valeur(hyp, "seuil_ecart_methodes", Decimal("0.30")) or Decimal("0.30"),
        contexte_retenu=dossier.synthese.contexte_retenu,
        facteurs_appliques=dossier.synthese.facteurs_appliques,
    )
    immeuble = valoriser_immeuble(
        dossier.immeuble_dirigeant, dossier.questionnaire, hyp, analyse.pistes
    )
    return EvaluationComplete(
        analyse=analyse,
        evaluation=evaluation,
        synthese=synthese,
        trame_commentaire=trame(analyse, evaluation.resultats, synthese, hyp),
        immeuble=immeuble,
        ensemble=ensemble_cede(synthese.valeur_quote_part, immeuble),
    )

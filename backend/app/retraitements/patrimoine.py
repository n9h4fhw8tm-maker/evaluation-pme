"""Détection d'une société à patrimoine important (phase 16), fonction pure.

Une société dont la valeur repose surtout sur son patrimoine (immeubles, participations,
placements) s'évalue d'abord par l'actif net corrigé ; les méthodes de rendement et de
multiples y sont moins pertinentes (pratique des réviseurs d'entreprises ; doctrine : cibler les
méthodes adaptées plutôt que moyenner toutes les méthodes).

Signaux (dernier exercice ; seuils paramétrés, à valider) :
1. part patrimoniale comptable : (22 + 28 + 50/53) ÷ 20/58 ≥ `seuil_art102_patrimonial` ;
2. immeuble détenu significatif : 22 ÷ 20/58 ≥ `seuil_piste_immeuble` ;
3. immeuble détenu et immobilisations corporelles largement amorties : 22 > 0 et
   8329 ÷ 8199 ≥ `seuil_patrimoine_amortissement` — la valeur comptable sous-estime alors
   probablement la valeur de marché (plus-value latente) : une expertise est recommandée.
Détection = au moins un signal. Conséquence : préréglage « Évaluation patrimoniale » proposé
(actif net corrigé ; forfait fiscal art. 102 en comparaison) et expertise demandée.
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import Field

from app.core.comptes import ComptesExercice
from app.core.decimal_utils import ZERO, texte_entier, texte_pourcentage
from app.core.types import Modele
from app.methodes.presets import PREREGLAGES, prereglage_propose
from app.models.dossier import Dossier


class SignalPatrimoine(Modele):
    code: str
    constat: str


class ProfilPatrimonial(Modele):
    detecte: bool = False
    #: actif net corrigé (M2) retenu avec un poids : sélection enregistrée, ou préréglage proposé
    methode_patrimoniale_retenue: bool = False
    signaux: list[SignalPatrimoine] = Field(default_factory=list)
    expertise_recommandee: bool = False
    recommandation: str | None = None


def profil_patrimonial(
    ce: ComptesExercice | None,
    *,
    seuil_part: Decimal,
    seuil_immeuble: Decimal,
    seuil_amortissement: Decimal,
) -> ProfilPatrimonial:
    p = ProfilPatrimonial()
    if ce is None or not ce.a_bilan:
        return p
    total = ce.valeur("20/58")
    immeuble = ce.valeur("22") or ZERO
    if total is None or total <= 0:
        return p
    an = f"{ce.date:%Y}"
    patrimoine = sum((ce.valeur(c) or ZERO for c in ("22", "28", "50/53")), ZERO)
    if patrimoine / total >= seuil_part:
        p.signaux.append(
            SignalPatrimoine(
                code="part_patrimoniale",
                constat=f"Actifs patrimoniaux {an} (terrains et constructions 22, "
                "immobilisations financières 28, placements 50/53) : "
                f"{texte_entier(patrimoine)} €, soit "
                f"{texte_pourcentage(patrimoine / total)} du total du bilan (seuil "
                f"{texte_pourcentage(seuil_part)}).",
            )
        )
    if immeuble > 0 and immeuble / total >= seuil_immeuble:
        p.signaux.append(
            SignalPatrimoine(
                code="immeuble_significatif",
                constat=f"Terrains et constructions {an} (22) : {texte_entier(immeuble)} €, soit "
                f"{texte_pourcentage(immeuble / total)} du total du bilan (seuil "
                f"{texte_pourcentage(seuil_immeuble)}).",
            )
        )
    brut, amorti = ce.valeur("8199"), ce.valeur("8329")
    if immeuble > 0 and brut and brut > 0 and amorti is not None:
        taux = amorti / brut
        if taux >= seuil_amortissement:
            p.signaux.append(
                SignalPatrimoine(
                    code="immeuble_amorti",
                    constat=f"Immobilisations corporelles {an} amorties à "
                    f"{texte_pourcentage(taux)} (valeur d'acquisition 8199 : "
                    f"{texte_entier(brut)} €, amortissements 8329 : "
                    f"{texte_entier(amorti)} €) alors que la société détient des terrains et "
                    f"constructions (22 : {texte_entier(immeuble)} €) : la valeur comptable "
                    "sous-estime probablement leur valeur de marché (plus-value latente).",
                )
            )
    p.detecte = bool(p.signaux)
    p.expertise_recommandee = immeuble > 0 and p.detecte
    if p.detecte:
        p.recommandation = (
            "Société à patrimoine important : l'actif net corrigé (immobilisations réévaluées, "
            "fiscalité latente déduite) est la méthode de référence ; préréglage « Évaluation "
            "patrimoniale » proposé (forfait fiscal art. 102 en comparaison)."
            + (
                " Une expertise du bien immobilier est recommandée."
                if p.expertise_recommandee
                else ""
            )
        )
    return p


def methode_patrimoniale_retenue(dossier: Dossier, patrimonial: bool) -> bool:
    """L'actif net corrigé (M2) entre dans la valeur : poids > 0 dans la sélection enregistrée
    ou, à défaut de sélection, dans le préréglage proposé."""
    if dossier.methodes:
        return any(c.methode_id == "M2" and c.active and c.poids > 0 for c in dossier.methodes)
    ctx = dossier.contexte
    propose = prereglage_propose(ctx.profil, ctx.objet, patrimonial)
    return any(mid == "M2" and poids > 0 for mid, poids in PREREGLAGES[propose].values())

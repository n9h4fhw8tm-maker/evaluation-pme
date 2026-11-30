"""M10 — Actualisation des dividendes (DDM, modèle de Gordon), SPEC §9.3 M10, facultative.

Formule :
    D₀ = dividende du dernier exercice (694, rémunération de l'apport), ou moyenne des
         exercices de la fenêtre (poids égaux)
    D₁ = D₀ × (1 + g) [× (1 − précompte mobilier) si l'option « net » est cochée]
    V  = D₁ ÷ (k − g), k = taux de capitalisation de M3 (OLO + primes) par défaut, g = croissance
         terminale du dossier par défaut ; fourchette : g ∓ écart (0,5 point)
    Par défaut, dividende net de précompte mobilier (taux général, paramètre
    `precompte_mobilier_dividendes`), signalé par un astérisque dans la synthèse et les rapports.
Codes BNB : 694 (rémunération de l'apport), 9904 (résultat de l'exercice).
Interprétation : valeur pour un actionnaire minoritaire qui ne perçoit que les dividendes.
Seuils : k > g obligatoire ; aucun dividende distribué → méthode inapplicable.
Source : SPEC §9.3 M10 ; M. Gordon, modèle d'actualisation des dividendes à croissance constante ;
précompte mobilier : CIR 92 art. 269.
"""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict

from app.core.decimal_utils import texte_pourcentage
from app.core.types import NiveauAlerte, Taux
from app.methodes.base import (
    ContexteMethode,
    Famille,
    MethodResult,
    NiveauPertinence,
    Pertinence,
    PrerequisResult,
    UniteRatio,
    parametres_types,
)
from app.methodes.communs import LIEN_MARCHE, UN, ZERO, moyenne_ponderee, ratio_cle
from app.methodes.cout_capital import taux_capitalisation
from app.methodes.registry import register
from app.models.dossier import ObjetEvaluation


class ParametresM10(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_dividende: Literal["dernier", "moyenne"] = "dernier"
    croissance: Taux | None = None  # g ; None : croissance terminale du dossier
    taux: Taux | None = None  # k ; None : taux de capitalisation de M3
    net_de_precompte: bool = True  # décision utilisateur (phase 6) : net, signalé par « * »
    ecart_fourchette_g: Taux = Decimal("0.005")


def _dividendes(ctx: ContexteMethode) -> list[tuple[str, Decimal | None]]:
    return [(ce.date.isoformat(), ctx.agregat("dividendes", i)) for i, ce in enumerate(ctx.comptes)]


@register
class ActualisationDividendes:
    id: ClassVar[str] = "M10"
    nom: ClassVar[str] = "Actualisation des dividendes (DDM)"
    famille: ClassVar[Famille] = "rendement"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = "Valeur des dividendes futurs (Gordon), pour les minoritaires."
    Parametres: ClassVar[type[BaseModel]] = ParametresM10

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        manquants = []
        if not any(v for _, v in _dividendes(ctx)):
            manquants.append("dividendes distribués (694) sur la période analysée")
        if ctx.hypothese("rf_olo_10_ans") is None:
            manquants.append("taux sans risque (OLO 10 ans) à la date d'évaluation")
        return PrerequisResult(
            disponible=not manquants,
            donnees_manquantes=manquants,
            lien_champ=LIEN_MARCHE if manquants else None,
        )

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        if not any(v for _, v in _dividendes(ctx)):
            return Pertinence(
                niveau=NiveauPertinence.DECONSEILLEE,
                raison="Aucun dividende distribué : la méthode ne s'applique pas.",
            )
        if ctx.dossier.contexte.objet is ObjetEvaluation.MINORITAIRE:
            return Pertinence(
                niveau=NiveauPertinence.RECOMMANDEE,
                raison="Participation minoritaire : l'actionnaire ne perçoit que les dividendes.",
            )
        return Pertinence(
            niveau=NiveauPertinence.POSSIBLE,
            raison="Pertinente surtout pour une participation minoritaire.",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM10()

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM10)
        serie = _dividendes(ctx)
        d0 = (
            moyenne_ponderee((v, UN) for _, v in serie)
            if prm.base_dividende == "moyenne"
            else serie[-1][1]
        )
        resultat.etape(
            "d0",
            "Dividende de référence D₀",
            d0,
            "moyenne des dividendes (694)"
            if prm.base_dividende == "moyenne"
            else "694 du dernier exercice",
            codes=dict(serie),
        )
        g = prm.croissance if prm.croissance is not None else ctx.hypothese("croissance_terminale")
        k_calc = taux_capitalisation(ctx, deduire_croissance=False)
        k = prm.taux if prm.taux is not None else k_calc.valeur
        resultat.etape(
            "g",
            "Croissance du dividende g",
            g,
            "saisie" if prm.croissance is not None else "croissance terminale du dossier",
            unite=UniteRatio.POURCENTAGE,
        )
        resultat.etape(
            "k",
            "Taux de rendement exigé k",
            k,
            "saisi" if prm.taux is not None else k_calc.formule,
            unite=UniteRatio.POURCENTAGE,
            codes=k_calc.entrees if prm.taux is None else None,
        )
        if d0 is None or g is None or k is None:
            resultat.alerter(
                "donnees_m10", NiveauAlerte.CRITIQUE, "Dividende, g ou k indisponible."
            )
            return
        if d0 <= 0:
            resultat.alerter(
                "dividende_nul",
                NiveauAlerte.CRITIQUE,
                "Dividende de référence nul : valeur non significative.",
            )
            return
        pm = ctx.hypothese("precompte_mobilier_dividendes") or ZERO
        net = (UN - pm) if prm.net_de_precompte else UN

        def valeur(croissance: Decimal) -> Decimal | None:
            return d0 * (UN + croissance) * net / (k - croissance) if k > croissance else None

        if k <= g:
            resultat.alerter(
                "k_inferieur_g",
                NiveauAlerte.CRITIQUE,
                f"k ({k:.2%}) ≤ g ({g:.2%}) : modèle de Gordon inapplicable.",
            )
            return
        resultat.centrale = resultat.etape(
            "valeur",
            "Valeur des dividendes actualisés",
            valeur(g),
            "D₀ × (1 + g)" + (" × (1 − précompte)" if prm.net_de_precompte else "") + " ÷ (k − g)",
            None,
            D0=d0,
            g=g,
            k=k,
            precompte=pm if prm.net_de_precompte else None,
        )
        if prm.net_de_precompte:
            resultat.renvoi = f"Dividendes nets de précompte mobilier ({texte_pourcentage(pm)})."
        resultat.basse = valeur(g - prm.ecart_fourchette_g)
        resultat.haute = valeur(g + prm.ecart_fourchette_g)
        connus = [(d, v) for d, v in serie if v]
        croissance_hist = None
        if len(connus) >= 2 and connus[0][1] and connus[-1][1]:
            annees = Decimal(len(serie) - 1 - [d for d, _ in serie].index(connus[0][0]))
            if annees > 0 and connus[0][1] > 0 and connus[-1][1] > 0:
                croissance_hist = (connus[-1][1] / connus[0][1]) ** (UN / annees) - UN
        resultat.ratios_cles += [
            ratio_cle(
                "taux_distribution",
                "Taux de distribution (694 ÷ résultat de l'exercice)",
                serie[-1][1],
                ctx.agregat("resultat_net"),
                UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "rendement",
                "Rendement du dividende (D₀ ÷ valeur)",
                d0,
                resultat.centrale,
                UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "croissance_dividende",
                "Croissance annuelle moyenne historique du dividende",
                croissance_hist,
                UN,
                UniteRatio.POURCENTAGE,
                f"À comparer à g = {g:.2%}.",
            ),
        ]

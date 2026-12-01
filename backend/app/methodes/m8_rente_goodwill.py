"""M8 — Rente de goodwill (superprofits, méthode « UEC »), SPEC §9.3 M8.

Formule :
    B  = bénéfice net normatif moyen (pont de la phase 3, poids égaux)
    SP = B − r × ANCC  (superprofit annuel ; r = rémunération normale des actifs)
    GW = SP × (1 − (1 + k)^−n) ÷ k  (rente actualisée sur n années, 5 par défaut)
    V  = ANCC + GW
Défauts : r = OLO 10 ans (placement sans risque), k = taux de capitalisation de M3 (OLO + prime
de risque du marché + prime de taille + prime spécifique) ; modifiables.
Fourchette : ANCC basse / haute de M2 et k ± écart (1 point).
Dépendance : M2 (ANCC). Codes BNB : ceux de M2 et du pont normatif.
Interprétation : SP > 0 → goodwill (rentabilité de l'ANCC > r) ; SP < 0 → badwill.
Source : SPEC §9.3 M8 ; méthode des superprofits / rente de goodwill abrégée (praticiens).
"""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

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
from app.methodes.communs import (
    UN,
    ZERO,
    agregat_normatif,
    combiner,
    dependance,
    ratio_cle,
    resultats_normatifs,
)
from app.methodes.cout_capital import taux_capitalisation
from app.methodes.registry import obtenir, register


class ParametresM8(BaseModel):
    model_config = ConfigDict(extra="forbid")

    duree_annees: int = Field(default=5, ge=1, le=30)
    taux_remuneration: Taux | None = None  # r ; None : OLO 10 ans du dossier
    taux_actualisation: Taux | None = None  # k ; None : taux de capitalisation de M3
    ecart_fourchette_k: Taux = Decimal("0.01")


def annuite(k: Decimal, n: int) -> Decimal:
    """Facteur d'actualisation d'une rente de n années au taux k : (1 − (1 + k)^−n) ÷ k."""
    return (UN - (UN + k) ** -n) / k if k != 0 else Decimal(n)


@register
class RenteGoodwill:
    id: ClassVar[str] = "M8"
    nom: ClassVar[str] = "Rente de goodwill"
    famille: ClassVar[Famille] = "mixte"
    dependances: ClassVar[tuple[str, ...]] = ("M2",)
    description: ClassVar[str] = "ANCC + valeur actualisée des superprofits sur n années."
    Parametres: ClassVar[type[BaseModel]] = ParametresM8

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        return combiner(obtenir("M2")().prerequis(ctx), obtenir("M3")().prerequis(ctx))

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        return Pertinence(
            niveau=NiveauPertinence.POSSIBLE,
            raison="Société dont le patrimoine est significatif et la rentabilité durable ; "
            "ne pas pondérer en même temps M2 (double pondération).",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM8()

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM8)
        m2 = dependance(dependances, "M2", resultat)
        if m2 is None or m2.centrale is None:
            return
        serie = resultats_normatifs(ctx)
        retenu, base = agregat_normatif(ctx, "resultat_net")
        b = resultat.etape(
            "benefice_normatif",
            "Bénéfice net normatif retenu",
            retenu,
            f"résultat net normatif retenu ({base})",
            codes=dict(serie),
        )
        rf = ctx.hypothese("rf_olo_10_ans")
        r = prm.taux_remuneration if prm.taux_remuneration is not None else rf
        k_calc = taux_capitalisation(ctx, deduire_croissance=False)
        k = prm.taux_actualisation if prm.taux_actualisation is not None else k_calc.valeur
        resultat.etape(
            "taux_r",
            "Rémunération normale des actifs r",
            r,
            "saisie" if prm.taux_remuneration is not None else "OLO 10 ans",
            unite=UniteRatio.POURCENTAGE,
        )
        resultat.etape(
            "taux_k",
            "Taux d'actualisation des superprofits k",
            k,
            "saisi" if prm.taux_actualisation is not None else k_calc.formule,
            unite=UniteRatio.POURCENTAGE,
            codes=k_calc.entrees if prm.taux_actualisation is None else None,
        )
        if b is None or r is None or k is None or k <= 0:
            resultat.alerter(
                "taux_m8", NiveauAlerte.CRITIQUE, "Bénéfice, r ou k indisponible (ou k ≤ 0)."
            )
            return
        ancc = m2.centrale
        sp = resultat.etape(
            "superprofit",
            "Superprofit annuel",
            b - r * ancc,
            "B − r × ANCC",
            [f"ANCC : instance {m2.instance}"],
            B=b,
            r=r,
            ANCC=ancc,
        )
        superprofit = sp if sp is not None else ZERO
        gw = resultat.etape(
            "goodwill",
            f"Rente de goodwill actualisée ({prm.duree_annees} ans)",
            superprofit * annuite(k, prm.duree_annees),
            "SP × (1 − (1 + k)^−n) ÷ k",
            None,
            SP=sp,
            k=k,
            n=Decimal(prm.duree_annees),
        )
        goodwill = gw if gw is not None else ZERO
        resultat.centrale = resultat.etape(
            "valeur",
            "Valeur (ANCC + goodwill)",
            ancc + goodwill,
            "ANCC + GW",
            None,
            ANCC=ancc,
            GW=gw,
        )
        e = prm.ecart_fourchette_k

        def valeur(base: Decimal | None, taux: Decimal) -> Decimal | None:
            if base is None or taux <= 0:
                return None
            return base + (b - r * base) * annuite(taux, prm.duree_annees)

        resultat.basse = valeur(m2.basse, k + e)
        resultat.haute = valeur(m2.haute, k - e)
        if superprofit < 0:
            resultat.alerter(
                "badwill",
                NiveauAlerte.ATTENTION,
                "Superprofit négatif : la rentabilité de l'ANCC est inférieure à r (badwill).",
            )
        resultat.ratios_cles += [
            ratio_cle("superprofit", "Superprofit annuel", sp, UN, UniteRatio.EUROS),
            ratio_cle(
                "rentabilite_ancc",
                "Rentabilité de l'ANCC (B ÷ ANCC)",
                b,
                ancc if ancc > 0 else None,
                UniteRatio.POURCENTAGE,
                f"À comparer à r = {r:.2%}.",
            ),
            ratio_cle(
                "part_goodwill",
                "Goodwill ÷ valeur",
                gw,
                resultat.centrale or None,
                UniteRatio.POURCENTAGE,
            ),
        ]

"""M9 — Capacité de reprise (vision acheteur, LBO), SPEC §9.3 M9.

Formule :
    CF         = flux de trésorerie disponible normatif (pont de la phase 3 : EBITDA normatif
                 − ISOC sur l'EBIT normatif − investissements − ΔBFR), moyenne des exercices
                 (poids égaux) ou dernier exercice
    annuité    = CF ÷ DSCR minimum (1,25× par défaut)
    dette max  = annuité × (1 − (1 + i)^−n) ÷ i  (i : taux du crédit, n : durée, 7 ans par défaut)
    dette d'acquisition = dette max − dette nette ajustée (refinancée à la reprise)
    prix des titres = dette d'acquisition + apport du repreneur
                      (apport en montant, ou en part du prix : prix = dette ÷ (1 − part))
Fourchette : taux du crédit ± 1 point (basse : taux + 1 point).
Codes BNB : via le pont normatif (9901, 630, 631/4, 635/8, investissements 8029/8169…, BFR) et
la dette nette ajustée (170/4, 42, 43, 50/53, 54/58, dettes assimilées).
Interprétation : prix maximal finançable par un repreneur sans mettre en péril le service de la
dette ; plafond de négociation, pas une valeur intrinsèque.
Seuils : DSCR ≥ 1,25× (pratique bancaire) ; dette ÷ EBITDA à l'entrée à comparer aux usages
bancaires (souvent 3 à 4×).
Source : SPEC §9.3 M9 et §13 (DSCR minimum, durée du crédit).
"""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import Montant, NiveauAlerte, Taux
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
    LIEN_RETRAITEMENTS,
    UN,
    ZERO,
    agregat_normatif,
    ratio_cle,
)
from app.methodes.m8_rente_goodwill import annuite
from app.methodes.registry import register
from app.models.dossier import ObjetEvaluation


class ParametresM9(BaseModel):
    model_config = ConfigDict(extra="forbid")

    taux_credit: Taux | None = None  # à saisir (conditions de marché de la reprise)
    duree_annees: int | None = Field(default=None, ge=1, le=30)  # None : paramètre du dossier
    dscr_minimum: Decimal | None = Field(default=None, gt=0)  # None : paramètre du dossier
    part_apport: Taux | None = Field(default=None, ge=0, lt=1)
    apport_montant: Montant | None = None
    base_flux: Literal["moyenne", "dernier"] = "moyenne"
    ecart_fourchette_taux: Taux = Decimal("0.01")


def _flux(ctx: ContexteMethode) -> list[tuple[str, Decimal | None]]:
    n = ctx.analyse.normatif
    if n is None:
        return []
    return [(p.date_cloture.isoformat(), p.fcf_normatif.valeur) for p in n.ponts]


@register
class CapaciteReprise:
    id: ClassVar[str] = "M9"
    nom: ClassVar[str] = "Capacité de reprise (LBO)"
    famille: ClassVar[Famille] = "acheteur"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = (
        "Prix finançable par la dette d'acquisition (DSCR minimum) et l'apport du repreneur."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM9

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        n = ctx.analyse.normatif
        if (
            not any(v is not None for _, v in _flux(ctx))
            or n is None
            or n.dette_nette_ajustee is None
        ):
            return PrerequisResult(
                disponible=False,
                donnees_manquantes=["flux de trésorerie normatif et dette nette ajustée"],
                lien_champ=LIEN_RETRAITEMENTS,
            )
        return PrerequisResult(disponible=True)

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        objet = ctx.dossier.contexte.objet
        flux = [v for _, v in _flux(ctx) if v is not None]
        if flux and sum(flux, ZERO) <= 0:
            return Pertinence(
                niveau=NiveauPertinence.DECONSEILLEE,
                raison="Flux de trésorerie normatifs nuls ou négatifs : aucune dette finançable.",
            )
        if objet is ObjetEvaluation.CESSION_100:
            return Pertinence(
                niveau=NiveauPertinence.RECOMMANDEE,
                raison="Cession à 100 % : le prix finançable par un repreneur borne la "
                "négociation.",
            )
        if objet is ObjetEvaluation.MINORITAIRE:
            return Pertinence(
                niveau=NiveauPertinence.DECONSEILLEE,
                raison="Participation minoritaire : pas de reprise du contrôle à financer.",
            )
        return Pertinence(
            niveau=NiveauPertinence.POSSIBLE,
            raison="Vision acheteur : plafond de prix finançable.",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM9()

    def calculer(  # noqa: PLR0914 — calcul séquentiel commenté étape par étape
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM9)
        flux = _flux(ctx)
        retenu, base = agregat_normatif(ctx, "fcf", multiples=True)
        cf = retenu if prm.base_flux == "moyenne" else flux[-1][1]
        resultat.etape(
            "flux",
            "Flux de trésorerie disponible normatif",
            cf,
            f"FCF normatif retenu ({base})"
            if prm.base_flux == "moyenne"
            else "FCF normatif du dernier exercice",
            codes=dict(flux),
        )
        duree = prm.duree_annees or int(ctx.hypothese("duree_credit_acquisition") or 7)
        dscr = prm.dscr_minimum or ctx.hypothese("dscr_minimum") or Decimal("1.25")
        n = ctx.analyse.normatif
        dna = n.dette_nette_ajustee.valeur if n and n.dette_nette_ajustee else None
        # taux saisi, sinon coût du crédit aux entreprises belges (BCE, paramètre du dossier)
        taux_credit = prm.taux_credit
        if taux_credit is None and (defaut := ctx.hypothese("taux_credit_entreprises")):
            taux_credit = defaut
            resultat.etape(
                "taux_credit",
                "Taux du crédit d'acquisition",
                defaut,
                "coût du crédit aux entreprises (paramètre taux_credit_entreprises, BCE)",
                unite=UniteRatio.POURCENTAGE,
            )
        manquants = [
            libelle
            for libelle, v in (
                ("taux du crédit d'acquisition", taux_credit),
                (
                    "apport du repreneur (montant ou part du prix)",
                    prm.part_apport if prm.apport_montant is None else prm.apport_montant,
                ),
                ("flux de trésorerie normatif", cf),
                ("dette nette ajustée", dna),
            )
            if v is None
        ]
        if manquants:
            resultat.alerter(
                "parametres_m9", NiveauAlerte.CRITIQUE, "À saisir : " + ", ".join(manquants) + "."
            )
            return
        flux_v, dna_v, taux = cf or ZERO, dna or ZERO, taux_credit or ZERO
        if flux_v <= 0:
            resultat.alerter(
                "flux_negatif",
                NiveauAlerte.CRITIQUE,
                "Flux disponible nul ou négatif : aucune dette finançable.",
            )
            return
        service = resultat.etape(
            "annuite",
            "Annuité maximale (service de la dette)",
            flux_v / dscr,
            "CF ÷ DSCR minimum",
            None,
            CF=cf,
            DSCR=dscr,
        )

        def prix(i: Decimal) -> tuple[Decimal, Decimal, Decimal]:
            dette_max = (service or ZERO) * annuite(i, duree)
            dette_acq = dette_max - dna_v
            if prm.apport_montant is not None:
                return dette_max, dette_acq, dette_acq + prm.apport_montant
            return dette_max, dette_acq, dette_acq / (UN - (prm.part_apport or ZERO))

        dette_max, dette_acq, p = prix(taux)
        resultat.etape(
            "dette_max",
            "Dette totale finançable",
            dette_max,
            "annuité × (1 − (1 + i)^−n) ÷ i",
            None,
            annuite=service,
            i=taux,
            n=Decimal(duree),
        )
        resultat.etape(
            "dette_acquisition",
            "Dette d'acquisition des titres",
            dette_acq,
            "dette totale − dette nette ajustée",
            [
                "dette nette ajustée refinancée à la reprise ; une trésorerie nette (dette "
                "négative) reprise avec les titres augmente la dette d'acquisition finançable"
            ],
            dette_nette_ajustee=dna,
        )
        resultat.centrale = resultat.etape(
            "prix",
            "Prix des titres finançable",
            p,
            "dette d'acquisition + apport"
            if prm.apport_montant is not None
            else "dette d'acquisition ÷ (1 − part d'apport)",
            None,
            apport=prm.apport_montant,
            part_apport=prm.part_apport,
        )
        resultat.basse = prix(taux + prm.ecart_fourchette_taux)[2]
        haut = taux - prm.ecart_fourchette_taux
        resultat.haute = prix(haut)[2] if haut > 0 else None
        if dette_acq <= 0:
            resultat.alerter(
                "dette_acquisition_negative",
                NiveauAlerte.ATTENTION,
                "La dette existante absorbe la capacité d'endettement : le prix repose sur "
                "l'apport.",
            )
        ebitda, _ = agregat_normatif(ctx, "ebitda", multiples=True)
        resultat.ratios_cles += [
            ratio_cle(
                "dscr",
                "DSCR retenu",
                dscr,
                UN,
                UniteRatio.MULTIPLE,
                "Flux disponible ÷ service de la dette.",
            ),
            ratio_cle(
                "dette_ebitda",
                "Dette totale ÷ EBITDA normatif (à l'entrée)",
                dette_max,
                ebitda if ebitda and ebitda > 0 else None,
                UniteRatio.MULTIPLE,
                "Usage bancaire courant : 3 à 4× l'EBITDA.",
            ),
            ratio_cle(
                "remontee_dividendes",
                "Capacité annuelle de remontée de dividendes (CF − annuité)",
                flux_v - (service or ZERO),
                UN,
                UniteRatio.EUROS,
            ),
            ratio_cle(
                "levier",
                "Part de la dette d'acquisition dans le prix",
                dette_acq,
                p or None,
                UniteRatio.POURCENTAGE,
            ),
        ]

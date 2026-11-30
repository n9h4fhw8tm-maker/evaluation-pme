"""M1 — Actif net comptable (ANC).

Formule : ANC = capitaux propres (10/15) − frais d'établissement (20), au dernier bilan.
Codes BNB : 10/15, 20 ; ratios clés : 10/49, 16, 17, 21/28.
Interprétation : valeur comptable des fonds propres, sans réévaluation ; référence de départ et
plancher indicatif, rarement retenue seule (SPEC §9.3 M1).
Seuil : ANC négatif → alerte (fonds propres comptables négatifs).
Source : SPEC §9.3 M1 ; frais d'établissement traités comme non-valeur (pratique d'évaluation).
"""

from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from app.core.types import NiveauAlerte
from app.methodes.base import (
    ContexteMethode,
    Famille,
    MethodResult,
    NiveauPertinence,
    Pertinence,
    PrerequisResult,
    UniteRatio,
)
from app.methodes.communs import comptes_requis, ratio_cle
from app.methodes.registry import register


class ParametresM1(BaseModel):
    """M1 n'a pas de paramètre."""

    model_config = ConfigDict(extra="forbid")


@register
class ActifNetComptable:
    id: ClassVar[str] = "M1"
    nom: ClassVar[str] = "Actif net comptable (ANC)"
    famille: ClassVar[Famille] = "patrimoniale"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = (
        "Capitaux propres comptables moins les frais d'établissement. Référence de départ et "
        "plancher indicatif."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM1

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        return comptes_requis(ctx, ["10/15"])

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        return Pertinence(
            niveau=NiveauPertinence.POSSIBLE,
            raison="Référence de départ et plancher indicatif, rarement retenue seule.",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM1()

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        d = ctx.dernier_requis()
        notes: list[str] = []
        cp = d.valeur("10/15", notes)
        fe = d.valeur("20", notes)
        anc = None if cp is None or fe is None else cp - fe
        resultat.etape(
            "anc",
            f"Actif net comptable au {d.date:%d/%m/%Y}",
            anc,
            "10/15 − 20",
            notes,
            codes={"10/15": cp, "20": fe},
        )
        resultat.basse = resultat.centrale = resultat.haute = anc
        if anc is not None and anc < 0:
            resultat.alerter(
                "anc_negatif",
                NiveauAlerte.CRITIQUE,
                "Actif net comptable négatif : fonds propres comptables absorbés par les pertes.",
            )
        capitaux_permanents = None
        if cp is not None:
            p16, p17 = d.valeur("16"), d.valeur("17")
            if p16 is not None and p17 is not None:
                capitaux_permanents = cp + p16 + p17
        resultat.ratios_cles += [
            ratio_cle(
                "solvabilite",
                "Solvabilité (10/15 ÷ 10/49)",
                cp,
                d.valeur("10/49"),
                UniteRatio.POURCENTAGE,
                "Part du bilan financée par les fonds propres.",
            ),
            ratio_cle(
                "couverture_immobilisations",
                "Couverture des immobilisations ((10/15 + 16 + 17) ÷ 21/28)",
                capitaux_permanents,
                d.valeur("21/28"),
                UniteRatio.MULTIPLE,
                "≥ 1 : les actifs immobilisés sont financés par des capitaux permanents.",
            ),
        ]

"""M7 — Méthode des praticiens (SPEC §9.3 M7).

Formule : V = w × ANCC + (1 − w) × valeur de rendement, w = 50 % par défaut (modifiable) ;
fourchette : mêmes poids appliqués aux bornes basses et hautes de M2 et M3.
Dépendances : M2 (ANCC, instance de continuité de préférence) et M3 (valeur de rendement),
calculées en arrière-plan si elles ne sont pas actives (« calcul intermédiaire »).
Codes BNB : ceux de M2 (bilan 20/58 à 17/49) et de M3 (pont normatif).
Interprétation : compromis entre valeur patrimoniale et valeur de rendement ; l'écart VR ÷ ANCC
mesure le goodwill (> 1) ou le badwill (< 1) implicite.
Seuil : M7 et M2 / M3 tous pondérés → double pondération signalée par le moteur.
Source : SPEC §9.3 M7 ; méthode « des praticiens » (moyenne de la valeur substantielle et de la
valeur de rendement).
"""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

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
from app.methodes.communs import UN, combiner, dependance, ratio_cle
from app.methodes.registry import obtenir, register


class ParametresM7(BaseModel):
    model_config = ConfigDict(extra="forbid")

    poids_ancc: Decimal = Field(default=Decimal("0.5"), ge=0, le=1)


@register
class MethodePraticiens:
    id: ClassVar[str] = "M7"
    nom: ClassVar[str] = "Méthode des praticiens"
    famille: ClassVar[Famille] = "mixte"
    dependances: ClassVar[tuple[str, ...]] = ("M2", "M3")
    description: ClassVar[str] = (
        "Moyenne pondérée de l'ANCC (M2) et de la valeur de rendement (M3)."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM7

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        return combiner(obtenir("M2")().prerequis(ctx), obtenir("M3")().prerequis(ctx))

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        return Pertinence(
            niveau=NiveauPertinence.POSSIBLE,
            raison="Compromis usuel entre patrimoine et rendement ; ne pas pondérer en même "
            "temps M2 et M3 (double pondération).",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM7()

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM7)
        m2 = dependance(dependances, "M2", resultat)
        m3 = dependance(dependances, "M3", resultat)
        if m2 is None or m3 is None:
            return
        w = prm.poids_ancc

        def combiner_bornes(a: Decimal | None, b: Decimal | None) -> Decimal | None:
            return None if a is None or b is None else w * a + (UN - w) * b

        resultat.centrale = resultat.etape(
            "valeur",
            "Valeur des praticiens",
            combiner_bornes(m2.centrale, m3.centrale),
            "w × ANCC + (1 − w) × valeur de rendement",
            [f"ANCC : instance {m2.instance}"],
            w=w,
            ANCC=m2.centrale,
            valeur_rendement=m3.centrale,
        )
        resultat.basse = combiner_bornes(m2.basse, m3.basse)
        resultat.haute = combiner_bornes(m2.haute, m3.haute)
        resultat.ratios_cles.append(
            ratio_cle(
                "vr_ancc",
                "Valeur de rendement ÷ ANCC",
                m3.centrale,
                m2.centrale if m2.centrale and m2.centrale > 0 else None,
                UniteRatio.MULTIPLE,
                "> 1 : goodwill implicite ; < 1 : badwill (rendement inférieur au patrimoine).",
            )
        )

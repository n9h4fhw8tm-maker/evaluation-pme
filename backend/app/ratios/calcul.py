"""Calcul de tous les ratios enregistrés pour chaque exercice d'un dossier (fonction pure)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.comptes import Calcul, ComptesExercice
from app.core.types import Modele
from app.ratios import defaillance, definitions  # noqa: F401 — enregistrement des ratios
from app.ratios.agregats import calculer_agregats
from app.ratios.base import ContexteRatio, MetaRatio, couleur, ratios

SEUIL_STABLE = Decimal("0.02")  # variation relative sous laquelle la tendance est « stable »


class ValeurRatio(Modele):
    date_cloture: date
    calcul: Calcul
    couleur: Literal["vert", "orange", "rouge"] | None = None


class SerieRatio(Modele):
    id: str
    libelle: str
    famille: str
    formule: str
    codes: list[str]
    interpretation: str
    seuil: str | None
    source: str
    unite: str
    sens: str | None
    valeurs: list[ValeurRatio] = Field(default_factory=list)
    tendance: Literal["hausse", "baisse", "stable"] | None = None


def _tendance(valeurs: list[ValeurRatio]) -> Literal["hausse", "baisse", "stable"] | None:
    connues = [v.calcul.valeur for v in valeurs if v.calcul.valeur is not None]
    if len(connues) < 2:
        return None
    avant, apres = connues[-2], connues[-1]
    reference = abs(avant) if avant != 0 else Decimal(1)
    variation = (apres - avant) / reference
    if abs(variation) < SEUIL_STABLE:
        return "stable"
    return "hausse" if apres > avant else "baisse"


def _serie(meta: MetaRatio) -> SerieRatio:
    return SerieRatio(
        id=meta.id,
        libelle=meta.libelle,
        famille=meta.famille.value,
        formule=meta.formule,
        codes=list(meta.codes),
        interpretation=meta.interpretation,
        seuil=meta.seuil,
        source=meta.source,
        unite=meta.unite,
        sens=meta.sens,
    )


def calculer_ratios(
    exercices: Sequence[ComptesExercice], tva: Decimal, isoc: Decimal
) -> list[SerieRatio]:
    """`exercices` triés du plus ancien au plus récent."""
    agregats = [calculer_agregats(ce) for ce in exercices]
    series = []
    for meta in ratios().values():
        serie = _serie(meta)
        for i, ce in enumerate(exercices):
            ctx = ContexteRatio(
                serie=exercices[: i + 1], agregats=agregats[: i + 1], tva=tva, isoc=isoc
            )
            calc = meta.fonction(ctx)
            serie.valeurs.append(
                ValeurRatio(date_cloture=ce.date, calcul=calc, couleur=couleur(meta, calc.valeur))
            )
        serie.tendance = _tendance(serie.valeurs)
        series.append(serie)
    return series

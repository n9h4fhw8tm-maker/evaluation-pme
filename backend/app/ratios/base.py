"""Socle des ratios (SPEC §8) : chaque ratio est une fonction décorée par `@ratio`.

Les métadonnées (formule en codes BNB, interprétation, seuils, source) alimentent les infobulles
du frontend et l'annexe du rapport. Chaque fonction reçoit un `ContexteRatio` (comptes et
agrégats de l'exercice et de ceux qui le précèdent) et renvoie un `Calcul` tracé.

Seuils : `bon` et `alerte` définissent un code couleur (vert / orange / rouge) selon `sens`
(« haut » : plus c'est élevé, mieux c'est). Ce sont des repères usuels d'analyse financière, à
adapter au secteur (la comparaison sectorielle NACE viendra des données importées).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from app.core.comptes import Calcul, ComptesExercice


class FamilleRatio(StrEnum):
    RENTABILITE = "rentabilite"
    CROISSANCE = "croissance"
    LIQUIDITE = "liquidite"
    ACTIVITE = "activite"
    SOLVABILITE = "solvabilite"
    INVESTISSEMENT = "investissement"
    DEFAILLANCE = "defaillance"


Unite = Literal["pourcentage", "multiple", "jours", "euros", "annees", "score", "euros_etp"]


@dataclass(frozen=True, slots=True)
class ContexteRatio:
    """Données d'un exercice et des exercices antérieurs (du plus ancien au plus récent)."""

    serie: Sequence[ComptesExercice]
    agregats: Sequence[dict[str, Calcul]]
    tva: Decimal
    isoc: Decimal
    hypotheses: dict[str, Decimal] = field(default_factory=dict)

    @property
    def ce(self) -> ComptesExercice:
        return self.serie[-1]

    @property
    def a(self) -> dict[str, Calcul]:
        return self.agregats[-1]

    @property
    def a_prec(self) -> dict[str, Calcul] | None:
        return self.agregats[-2] if len(self.agregats) > 1 else None


FonctionRatio = Callable[[ContexteRatio], Calcul]


@dataclass(frozen=True, slots=True)
class MetaRatio:
    id: str
    libelle: str
    famille: FamilleRatio
    formule: str  # en codes BNB, ex. "29/58 ÷ 42/48"
    codes: tuple[str, ...]
    interpretation: str
    seuil: str | None
    source: str
    unite: Unite
    sens: Literal["haut", "bas"] | None
    bon: Decimal | None
    alerte: Decimal | None
    fonction: FonctionRatio


_RATIOS: dict[str, MetaRatio] = {}


def ratio(
    *,
    id: str,  # noqa: A002 — nom de champ métier
    libelle: str,
    famille: FamilleRatio,
    formule: str,
    codes: tuple[str, ...],
    interpretation: str,
    source: str,
    unite: Unite = "pourcentage",
    seuil: str | None = None,
    sens: Literal["haut", "bas"] | None = None,
    bon: str | None = None,
    alerte: str | None = None,
) -> Callable[[FonctionRatio], FonctionRatio]:
    """Enregistre une fonction de ratio avec ses métadonnées."""

    def decorateur(fonction: FonctionRatio) -> FonctionRatio:
        if id in _RATIOS:
            raise ValueError(f"Ratio en double : {id}")
        if not (fonction.__doc__ or "").strip():
            raise ValueError(f"Le ratio {id} doit avoir une docstring (formule, codes, source).")
        _RATIOS[id] = MetaRatio(
            id,
            libelle,
            famille,
            formule,
            codes,
            interpretation,
            seuil,
            source,
            unite,
            sens,
            Decimal(bon) if bon is not None else None,
            Decimal(alerte) if alerte is not None else None,
            fonction,
        )
        return fonction

    return decorateur


def ratios() -> dict[str, MetaRatio]:
    return dict(_RATIOS)


def couleur(meta: MetaRatio, valeur: Decimal | None) -> Literal["vert", "orange", "rouge"] | None:
    """Code couleur selon les seuils du ratio ; None si pas de seuil ou valeur inconnue."""
    if valeur is None or meta.sens is None or meta.bon is None or meta.alerte is None:
        return None
    if meta.sens == "haut":
        return "vert" if valeur >= meta.bon else "rouge" if valeur < meta.alerte else "orange"
    return "vert" if valeur <= meta.bon else "rouge" if valeur > meta.alerte else "orange"

"""Socle des ratios (SPEC §8) : chaque ratio est une fonction décorée par `@ratio`.

Les métadonnées (formule en codes BNB, interprétation, seuils, source) alimentent directement les
infobulles du frontend et l'annexe du rapport. Les fonctions de ratio sont ajoutées en phase 3.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.models.dossier import Dossier


class FamilleRatio(StrEnum):
    RENTABILITE = "rentabilite"
    CROISSANCE = "croissance"
    LIQUIDITE = "liquidite"
    ACTIVITE = "activite"
    SOLVABILITE = "solvabilite"
    INVESTISSEMENT = "investissement"
    DEFAILLANCE = "defaillance"


FonctionRatio = Callable[[Dossier, date], Decimal | None]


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
    seuil: str | None = None,
) -> Callable[[FonctionRatio], FonctionRatio]:
    """Enregistre une fonction de ratio avec ses métadonnées."""

    def decorateur(fonction: FonctionRatio) -> FonctionRatio:
        if id in _RATIOS:
            raise ValueError(f"Ratio en double : {id}")
        if not (fonction.__doc__ or "").strip():
            raise ValueError(f"Le ratio {id} doit avoir une docstring (formule, codes, source).")
        _RATIOS[id] = MetaRatio(
            id, libelle, famille, formule, codes, interpretation, seuil, source, fonction
        )
        return fonction

    return decorateur


def ratios() -> dict[str, MetaRatio]:
    return dict(_RATIOS)

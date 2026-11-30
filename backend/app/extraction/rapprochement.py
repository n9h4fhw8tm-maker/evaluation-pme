"""Rapprochement des comparatifs : colonne « exercice précédent » du dépôt N contre le dépôt N-1.

Un écart révèle un retraitement, un reclassement ou une rectification (constatés sur les
fixtures : 640/8 repris de 347,50 à 347 ; apport passé de 10/100 à 111 lors de la conversion
SPRL → SRL ; dépôt rectificatif BRAUNS 2024).
"""

from __future__ import annotations

from decimal import Decimal

from app.core.types import Modele, MontantOpt
from app.extraction.mapping_codes import referentiel
from app.extraction.resultat import ExerciceExtrait

TOLERANCE = Decimal("0.01")
#: Seuls les états principaux sont repris en comparatif l'année suivante ; les annexes
#: (8xxx, 9xxx) et le bilan social n'y figurent pas : leur absence n'est pas un écart.
SECTIONS_COMPARABLES = {"3.1", "3.2", "4", "5"}


def _comparable(code: str) -> bool:
    info = referentiel().get(code)
    return info is not None and info.section in SECTIONS_COMPARABLES and not code.endswith("P")


class EcartComparatif(Modele):
    code: str
    valeur_depot_precedent: MontantOpt
    valeur_comparatif: MontantOpt
    ecart: MontantOpt
    arrondi: bool  # écart explicable par l'arrondi à l'euro d'un des deux supports


def rapprocher(comparatif: ExerciceExtrait, precedent: ExerciceExtrait) -> list[EcartComparatif]:
    ecarts = []
    for code in sorted(c for c in set(comparatif.lignes) | set(precedent.lignes) if _comparable(c)):
        a = precedent.lignes.get(code)
        b = comparatif.lignes.get(code)
        va = a.valeur if a else None
        vb = b.valeur if b else None
        if (va or Decimal(0)) == (vb or Decimal(0)):
            continue
        precision = max((ligne.source.precision or TOLERANCE) for ligne in (a, b) if ligne)
        diff = (vb or Decimal(0)) - (va or Decimal(0))
        if abs(diff) <= TOLERANCE:
            continue
        ecarts.append(
            EcartComparatif(
                code=code,
                valeur_depot_precedent=va,
                valeur_comparatif=vb,
                ecart=diff,
                arrondi=abs(diff) <= precision,
            )
        )
    return ecarts

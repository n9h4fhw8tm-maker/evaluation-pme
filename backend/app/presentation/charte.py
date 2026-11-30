"""Charte graphique de la présentation (Optivy) et géométrie commune aux deux rendus.

Couleurs : primaire #14526C (texte, totaux), marque #3EB8EB (décor, hausses), palette catégorielle
validée de l'outil (#3EB8EB, #F47230, #7B5CD6 ; cf. graphique d'évolution) dans un ordre fixe.
Tout le calcul de géométrie reste en `Decimal` ; seul le rendu PowerPoint convertit, au dernier
moment, les valeurs des graphiques en nombres pour l'API de python-pptx.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from app.presentation.modele import EtapeCascade

PRIMAIRE = "14526C"
MARQUE = "3EB8EB"
TEXTE = "16232C"
ATTENUE = "566673"
BORDURE = "D8E2E8"
FOND = "F5F9FB"
PRIMAIRE_CLAIR = "E3F5FC"
BLANC = "FFFFFF"
HAUSSE = "3EB8EB"
BAISSE = "F47230"
#: palette catégorielle validée (daltonisme : ΔE ≥ 24 entre voisines), ordre fixe, jamais recyclée ;
#: contraste < 3:1 pour le cyan et l'orange : valeurs toujours affichées sur les barres
PALETTE = ["3EB8EB", "F47230", "7B5CD6"]


def couleur_serie(i: int, nombre: int) -> str:
    """Une série seule prend le primaire ; plusieurs séries : palette catégorielle."""
    return PRIMAIRE if nombre == 1 else PALETTE[min(i, len(PALETTE) - 1)]


#: surlignage des tableaux de sensibilité (0 = aucun … 3 = cas de base)
INTENSITES = [BLANC, "EEF8FD", "CDEEFA", "9ED9F2"]

UN_MILLION = Decimal(1_000_000)
MILLE = Decimal(1_000)


def echelle(valeurs: Sequence[Decimal | None]) -> tuple[Decimal, str]:
    """Diviseur et unité d'affichage d'un graphique en euros (M€ ou k€)."""
    connues = [abs(v) for v in valeurs if v is not None]
    maximum = max(connues, default=Decimal(0))
    if maximum >= UN_MILLION:
        return UN_MILLION, "M€"
    if maximum >= MILLE:
        return MILLE, "k€"
    return Decimal(1), "€"


class Segment:
    """Barre flottante [bas, haut] décomposée pour un histogramme empilé (positifs au-dessus de
    zéro, négatifs en dessous) : base invisible + partie visible, de chaque côté de zéro."""

    __slots__ = ("base_negative", "base_positive", "visible_negative", "visible_positive")

    def __init__(self, bas: Decimal, haut: Decimal) -> None:
        bas, haut = min(bas, haut), max(bas, haut)
        zero = Decimal(0)
        self.base_positive = bas if bas > 0 else zero
        self.base_negative = haut if haut < 0 else zero
        self.visible_positive = haut - self.base_positive if haut > 0 else zero
        self.visible_negative = bas - self.base_negative if bas < 0 else zero


def segments_cascade(etapes: list[EtapeCascade]) -> list[tuple[EtapeCascade, Decimal, Decimal]]:
    """(étape, bas, haut) de chaque barre d'un pont : totaux depuis zéro, ajustements flottants."""
    resultat = []
    cumul = Decimal(0)
    for e in etapes:
        if e.total:
            cumul = e.montant
            resultat.append((e, min(Decimal(0), e.montant), max(Decimal(0), e.montant)))
        else:
            debut, cumul = cumul, cumul + e.montant
            resultat.append((e, min(debut, cumul), max(debut, cumul)))
    return resultat

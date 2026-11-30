"""Mise en forme belge pour le rapport (arrondi réservé à l'affichage, jamais aux calculs)."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

VIDE = "—"


def _groupes(entier: str) -> str:
    morceaux: list[str] = []
    while len(entier) > 3:
        morceaux.insert(0, entier[-3:])
        entier = entier[:-3]
    morceaux.insert(0, entier)
    return ".".join(morceaux)


def nombre(v: Decimal | int | None, decimales: int = 2) -> str:
    """1234567.891 → « 1.234.567,89 » (séparateur de milliers « . », décimales « , »)."""
    if v is None:
        return VIDE
    d = Decimal(v).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    signe = "-" if d < 0 else ""
    texte = f"{abs(d):f}"
    entier, _, dec = texte.partition(".")
    return f"{signe}{_groupes(entier)}" + (f",{dec}" if decimales else "")


def montant(v: Decimal | int | None, decimales: int = 0) -> str:
    return VIDE if v is None else f"{nombre(v, decimales)} €"


def taux(v: Decimal | None, decimales: int = 1) -> str:
    return VIDE if v is None else f"{nombre(v * 100, decimales)} %"


def date_be(v: date | str | None) -> str:
    if v is None or v == "":
        return VIDE
    d = date.fromisoformat(v) if isinstance(v, str) else v
    return d.strftime("%d/%m/%Y")


def selon_unite(v: Decimal | None, unite: str) -> str:
    """Valeur d'un ratio ou d'une étape selon son unité déclarée."""
    if unite == "pourcentage":
        return taux(v)
    if unite == "multiple":
        return VIDE if v is None else f"{nombre(v, 2)}×"
    if unite == "jours":
        return VIDE if v is None else f"{nombre(v, 0)} j"
    if unite == "annees":
        return VIDE if v is None else f"{nombre(v, 1)} ans"
    if unite == "score":
        return nombre(v, 3)
    return montant(v)

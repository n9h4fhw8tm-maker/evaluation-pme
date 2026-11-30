"""Lecture des montants au format belge, sans jamais passer par float."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

_BELGE = re.compile(
    r"^(?P<signe>[-−(])?\s*(?P<entier>\d{1,3}(?:\.\d{3})+|\d+)(?:,(?P<dec>\d+))?\)?$"
)
_DATE_BELGE = re.compile(r"^(\d{2})[-/.](\d{2})[-/.](\d{4})$")


def lire_montant_belge(texte: str) -> Decimal | None:
    """« 1.234.567,89 » → Decimal("1234567.89") ; « -944 » ou « (944) » → -944.

    Renvoie `None` si le texte n'est pas un montant (le cas est alors traité par l'appelant).
    """
    t = texte.strip().replace(" ", "").replace(" ", "")
    m = _BELGE.match(t)
    if not m:
        return None
    if t.startswith("(") != t.endswith(")"):
        return None
    chiffres = m["entier"].replace(".", "") + ("." + m["dec"] if m["dec"] else "")
    try:
        valeur = Decimal(chiffres)
    except InvalidOperation:  # pragma: no cover — exclu par l'expression régulière
        return None
    return -valeur if m["signe"] else valeur


def lire_montant_point(texte: str) -> Decimal | None:
    """Montant au format machine (« 1234567.89 », « -944 ») utilisé par le CSV et le XBRL."""
    try:
        valeur = Decimal(texte.strip())
    except InvalidOperation:
        return None
    return valeur if valeur.is_finite() else None


def lire_date(texte: str | None) -> date | None:
    """« 2025-12-31 », « 31-12-2025 » ou « 31/12/2025 ». La date 1970-01-01 (valeur par défaut de
    certains exports, constatée sur les fixtures) est traitée comme inconnue."""
    if not texte:
        return None
    t = texte.strip()[:10]
    m = _DATE_BELGE.match(t)
    try:
        d = date(int(m[3]), int(m[2]), int(m[1])) if m else date.fromisoformat(t)
    except ValueError:
        return None
    return None if d == date(1970, 1, 1) else d

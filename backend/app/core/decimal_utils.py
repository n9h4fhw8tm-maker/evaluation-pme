"""Outils `Decimal` : construction sûre, division protégée, moyenne pondérée, arrondi d'affichage.

Règle du projet : aucun `float` dans les calculs. Toute valeur numérique entre dans le système par
`to_decimal`, qui refuse explicitement les `float` (leur représentation binaire est inexacte).
L'arrondi n'intervient qu'à l'affichage et à l'export (`arrondir_affichage`).
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation, localcontext

# Précision de travail : 34 chiffres significatifs (decimal128), largement suffisante pour des
# montants en euros jusqu'au milliard avec des taux à 10 décimales.
PRECISION = 34
CONTEXTE = Context(prec=PRECISION, rounding=ROUND_HALF_UP)

ZERO = Decimal(0)
UN = Decimal(1)
CENT = Decimal(100)


class FloatInterditError(TypeError):
    """Levée quand un `float` est fourni là où un montant ou un taux est attendu."""


def to_decimal(valeur: object) -> Decimal:
    """Convertit `valeur` en `Decimal` sans perte.

    Accepte : `Decimal`, `int` (hors `bool`), `str` (point décimal, ex. "1234.56").
    Refuse : `float`, `bool`, `None` et tout autre type.
    """
    if isinstance(valeur, bool):
        raise TypeError("Un booléen n'est pas un montant.")
    if isinstance(valeur, float):
        raise FloatInterditError(
            f'float interdit ({valeur!r}) : transmettre le montant en chaîne, ex. "1234.56".'
        )
    if isinstance(valeur, Decimal):
        return valeur
    if isinstance(valeur, int):
        return Decimal(valeur)
    if isinstance(valeur, str):
        texte = valeur.strip()
        try:
            resultat = Decimal(texte)
        except InvalidOperation as exc:
            raise ValueError(f"Montant illisible : {valeur!r}") from exc
        if not resultat.is_finite():
            raise ValueError(f"Montant non fini : {valeur!r}")
        return resultat
    raise TypeError(f"Type non accepté pour un montant : {type(valeur).__name__}")


def diviser(numerateur: Decimal | None, denominateur: Decimal | None) -> Decimal | None:
    """Division protégée : renvoie `None` si une donnée manque ou si le dénominateur est nul.

    Un ratio non calculable n'est jamais remplacé par 0 (principe « zéro donnée inventée »).
    """
    if numerateur is None or denominateur is None or denominateur == ZERO:
        return None
    with localcontext(CONTEXTE):
        return numerateur / denominateur


def moyenne_ponderee(valeurs: Iterable[Decimal | None], poids: Iterable[Decimal]) -> Decimal | None:
    """Moyenne pondérée des valeurs disponibles, poids renormalisés sur celles-ci.

    Les valeurs `None` sont ignorées avec leur poids. Renvoie `None` si aucune valeur n'est
    disponible ou si la somme des poids restants est nulle.
    """
    paires = [(v, p) for v, p in zip(valeurs, poids, strict=True) if v is not None]
    with localcontext(CONTEXTE):
        total_poids = sum((p for _, p in paires), ZERO)
        if not paires or total_poids == ZERO:
            return None
        return sum((v * p for v, p in paires), ZERO) / total_poids


def mediane(valeurs: Iterable[Decimal | None]) -> Decimal | None:
    """Médiane des valeurs disponibles (`None` ignorés) ; `None` si aucune valeur."""
    tri = sorted(v for v in valeurs if v is not None)
    if not tri:
        return None
    milieu = len(tri) // 2
    if len(tri) % 2:
        return tri[milieu]
    with localcontext(CONTEXTE):
        return (tri[milieu - 1] + tri[milieu]) / 2


def arrondir_affichage(valeur: Decimal, decimales: int = 2) -> Decimal:
    """Arrondi commercial (demi supérieur) **réservé à l'affichage et à l'export**."""
    return valeur.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)


def texte_entier(valeur: Decimal) -> str:
    """Affichage dans un message : entier arrondi, séparateur de milliers belge (« 1.379 »)."""
    return f"{arrondir_affichage(valeur, 0):,.0f}".replace(",", ".")


def texte_pourcentage(valeur: Decimal) -> str:
    """Affichage dans un message : taux en pourcentage entier, espace insécable (« 93 % »)."""
    return f"{arrondir_affichage(valeur * 100, 0):.0f}\u00a0%"

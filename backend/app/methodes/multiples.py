"""Outils communs aux méthodes de multiples (M5, M6) : quartiles, indicateurs de la cible.

Quartiles : interpolation linéaire inclusive (équivalent d'Excel QUARTILE.INC), en Decimal.
Indicateurs de la cible (dernier exercice, pont normatif de la phase 3) :
    EV/CA     → chiffre d'affaires (70 ; non applicable si le CA n'est pas publié)
    EV/EBITDA → EBITDA normatif ; EV/EBIT → EBIT normatif ; P/E → résultat net normatif
Passage aux fonds propres (multiples de valeur d'entreprise) :
    fonds propres = multiple × indicateur − dette nette ajustée + actifs hors exploitation
                    + écart de BFR normatif (même pont que le DCF).
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from enum import StrEnum

from app.core.types import Modele
from app.methodes.base import ContexteMethode
from app.methodes.communs import agregat_normatif

ZERO = Decimal(0)
QUART = Decimal("0.25")


class TypeMultiple(StrEnum):
    EV_CA = "ev_ca"
    EV_EBITDA = "ev_ebitda"
    EV_EBIT = "ev_ebit"
    PE = "pe"


LIBELLES = {
    TypeMultiple.EV_CA: "EV / CA",
    TypeMultiple.EV_EBITDA: "EV / EBITDA",
    TypeMultiple.EV_EBIT: "EV / EBIT",
    TypeMultiple.PE: "P / E",
}
INDICATEURS = {
    TypeMultiple.EV_CA: "chiffre d'affaires (70)",
    TypeMultiple.EV_EBITDA: "EBITDA normatif",
    TypeMultiple.EV_EBIT: "EBIT normatif",
    TypeMultiple.PE: "résultat net normatif",
}
DEFAUT_RETENUS = [TypeMultiple.EV_EBITDA, TypeMultiple.EV_EBIT, TypeMultiple.PE]


def quantile(valeurs: Sequence[Decimal], q: Decimal) -> Decimal | None:
    """Quantile inclusif à interpolation linéaire (QUARTILE.INC) ; None si aucune valeur."""
    tri = sorted(valeurs)
    if not tri:
        return None
    position = q * (len(tri) - 1)
    bas = int(position)
    fraction = position - bas
    if bas + 1 >= len(tri):
        return tri[bas]
    return tri[bas] + (tri[bas + 1] - tri[bas]) * fraction


class Statistiques(Modele):
    nombre: int
    q1: Decimal | None
    mediane: Decimal | None
    q3: Decimal | None


def statistiques(valeurs: Sequence[Decimal]) -> Statistiques:
    return Statistiques(
        nombre=len(valeurs),
        q1=quantile(valeurs, QUART),
        mediane=quantile(valeurs, Decimal("0.5")),
        q3=quantile(valeurs, 3 * QUART),
    )


class Cible(Modele):
    """Indicateurs de la cible et pont valeur d'entreprise → fonds propres."""

    indicateurs: dict[TypeMultiple, Decimal | None]
    pont_fonds_propres: Decimal | None
    dette_nette_ajustee: Decimal | None
    marge_ebitda: Decimal | None
    croissance: Decimal | None
    levier: Decimal | None  # dette financière nette ÷ EBITDA normatif
    base: str = "dernier exercice"  # base normative des indicateurs


def cible(ctx: ContexteMethode) -> Cible:
    """Indicateurs normatifs de la cible selon la base d'évaluation du dossier (moyenne pondérée
    des années de référence par défaut, ou dernier exercice)."""
    n = ctx.analyse.normatif
    ca, base = agregat_normatif(ctx, "chiffre_affaires", multiples=True)
    ebitda, _ = agregat_normatif(ctx, "ebitda", multiples=True)
    ebit, _ = agregat_normatif(ctx, "ebit", multiples=True)
    rn, _ = agregat_normatif(ctx, "resultat_net", multiples=True)
    dna = n.dette_nette_ajustee.valeur if n and n.dette_nette_ajustee else None
    pont = None
    if dna is not None and n is not None:
        hors = n.total_hors_exploitation.valeur if n.total_hors_exploitation else ZERO
        ecart = n.ecart_bfr.valeur if n.ecart_bfr and n.ecart_bfr.valeur is not None else ZERO
        pont = -dna + (hors or ZERO) + ecart
    tcam = next((s for s in ctx.analyse.ratios if s.id == "tcam_activite"), None)
    dfn = n.dette_financiere_nette.valeur if n and n.dette_financiere_nette else None
    return Cible(
        indicateurs={
            TypeMultiple.EV_CA: ca,
            TypeMultiple.EV_EBITDA: ebitda,
            TypeMultiple.EV_EBIT: ebit,
            TypeMultiple.PE: rn,
        },
        pont_fonds_propres=pont,
        dette_nette_ajustee=dna,
        marge_ebitda=ebitda / ca if ebitda is not None and ca else None,
        croissance=tcam.valeurs[-1].calcul.valeur if tcam and tcam.valeurs else None,
        levier=dfn / ebitda if dfn is not None and ebitda and ebitda > 0 else None,
        base=base,
    )


def fonds_propres(
    type_: TypeMultiple, multiple: Decimal | None, c: Cible
) -> tuple[Decimal | None, str | None]:
    """Valeur des fonds propres pour un multiple ; motif si non applicable."""
    indicateur = c.indicateurs[type_]
    if multiple is None:
        return None, "aucun multiple"
    if indicateur is None:
        return None, f"{INDICATEURS[type_]} indisponible"
    if indicateur <= 0:
        return None, f"{INDICATEURS[type_]} négatif ou nul"
    if type_ is TypeMultiple.PE:
        return multiple * indicateur, None
    if c.pont_fonds_propres is None:
        return None, "dette nette ajustée indisponible"
    return multiple * indicateur + c.pont_fonds_propres, None

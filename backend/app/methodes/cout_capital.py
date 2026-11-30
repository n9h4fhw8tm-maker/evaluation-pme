"""Coût du capital (SPEC §9.3 M3 et M4), calculs purs et tracés.

- Taux de capitalisation M3 : k = OLO 10 ans + prime de risque du marché + prime de taille
  + prime spécifique (− g en option). Pas de bêta : formule de la SPEC (praticiens belges).
- Coût des fonds propres M4 : Ke = OLO 10 ans + βL × ERP + prime de taille + prime spécifique,
  βL = βU × (1 + (1 − t) × D/E) (Hamada), βU et D/E cible = secteur Damodaran Europe.
- WACC = Ke × E/V + Kd × (1 − t) × D/V, avec D/V = (D/E) / (1 + D/E).
"""

from __future__ import annotations

from decimal import Decimal

from app.core.comptes import Calcul
from app.methodes.base import ContexteMethode
from app.methodes.secteurs import Secteur

UN = Decimal(1)


def _somme(termes: dict[str, Decimal | None]) -> Decimal | None:
    if any(v is None for v in termes.values()):
        return None
    return sum((v for v in termes.values() if v is not None), Decimal(0))


def taux_capitalisation(ctx: ContexteMethode, *, deduire_croissance: bool) -> Calcul:
    """k de la valeur de rendement (M3)."""
    termes = {
        "rf_olo_10_ans": ctx.hypothese("rf_olo_10_ans"),
        "prime_risque_marche": ctx.hypothese("prime_risque_marche"),
        "prime_taille": ctx.hypothese("prime_taille"),
        "prime_specifique": ctx.hypothese("prime_specifique"),
    }
    k = _somme(termes)
    formule = "OLO 10 ans + prime de risque du marché + prime de taille + prime spécifique"
    if deduire_croissance:
        g = ctx.hypothese("croissance_terminale")
        termes["croissance_terminale"] = g
        k = None if k is None or g is None else k - g
        formule += " − g"
    notes = [] if termes["rf_olo_10_ans"] is not None else ["OLO 10 ans à saisir"]
    return Calcul(valeur=k, formule=formule, entrees=termes, notes=notes)


def beta_reendette(s: Secteur, impot: Decimal) -> Calcul:
    bu = s.beta_desendette_hors_tresorerie or s.beta_desendette
    de = s.dette_sur_fonds_propres
    valeur = None if bu is None or de is None else bu * (UN + (UN - impot) * de)
    return Calcul(
        valeur=valeur,
        formule="βU × (1 + (1 − t) × D/E)  (Hamada, structure cible sectorielle)",
        entrees={"beta_desendette": bu, "t": impot, "D/E": de},
        notes=[f"secteur Damodaran Europe : {s.secteur}"],
    )


def cout_fonds_propres(ctx: ContexteMethode, beta_l: Decimal | None) -> Calcul:
    termes = {
        "rf_olo_10_ans": ctx.hypothese("rf_olo_10_ans"),
        "beta_reendette": beta_l,
        "prime_risque_marche": ctx.hypothese("prime_risque_marche"),
        "prime_taille": ctx.hypothese("prime_taille"),
        "prime_specifique": ctx.hypothese("prime_specifique"),
    }
    v = None
    if all(x is not None for x in termes.values()):
        rf, b, erp, pt, ps = (x for x in termes.values() if x is not None)
        v = rf + b * erp + pt + ps
    return Calcul(
        valeur=v,
        formule="OLO 10 ans + βL × ERP + prime de taille + prime spécifique",
        entrees=termes,
    )


def wacc(ke: Decimal | None, kd: Decimal | None, impot: Decimal, de: Decimal | None) -> Calcul:
    v = None
    if ke is not None and kd is not None and de is not None:
        poids_dette = de / (UN + de)
        v = ke * (UN - poids_dette) + kd * (UN - impot) * poids_dette
    return Calcul(
        valeur=v,
        formule="Ke × E/V + Kd × (1 − t) × D/V ; D/V = (D/E) / (1 + D/E)",
        entrees={"Ke": ke, "Kd": kd, "t": impot, "D/E": de},
    )

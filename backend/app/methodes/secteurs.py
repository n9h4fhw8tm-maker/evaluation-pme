"""Référentiel sectoriel Damodaran (Europe) : bêtas, structure financière, multiples.

Fichier versionné `data/secteurs_europe.csv`, généré par `tools/generer_secteurs.py` depuis les
fichiers publics de Damodaran (NYU Stern) ; date de mise à jour dans l'en-tête du fichier.
Valeurs non numériques (« NA ») → `None`.
"""

from __future__ import annotations

import csv
import re
from decimal import Decimal, InvalidOperation
from functools import cache
from importlib import resources

from app.core.types import Modele, MontantOpt


class Secteur(Modele):
    secteur: str
    nombre_societes: int | None = None
    beta: MontantOpt = None
    dette_sur_fonds_propres: MontantOpt = None
    taux_impot_effectif: MontantOpt = None
    beta_desendette: MontantOpt = None
    beta_desendette_hors_tresorerie: MontantOpt = None
    ev_ebitda: MontantOpt = None
    ev_ebit: MontantOpt = None


class Referentiel(Modele):
    source: str
    date_mise_a_jour: str | None
    secteurs: list[Secteur]


def _decimal(texte: str) -> Decimal | None:
    try:
        v = Decimal(texte)
    except InvalidOperation:
        return None
    return v if v.is_finite() else None


@cache
def referentiel_secteurs() -> Referentiel:
    fichier = resources.files("app.methodes").joinpath("data/secteurs_europe.csv")
    with fichier.open(encoding="utf-8") as f:
        lignes = f.read().splitlines()
    entete = [x.removeprefix("# ") for x in lignes if x.startswith("#")]
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", entete[0]) if entete else []
    secteurs = []
    for r in csv.DictReader(x for x in lignes if not x.startswith("#")):
        nombre = _decimal(r["nombre_societes"])
        secteurs.append(
            Secteur(
                secteur=r["secteur"],
                nombre_societes=int(nombre) if nombre is not None else None,
                **{k: _decimal(v) for k, v in r.items() if k not in {"secteur", "nombre_societes"}},
            )
        )
    return Referentiel(
        source=" ".join(entete), date_mise_a_jour=dates[0] if dates else None, secteurs=secteurs
    )


def secteur(nom: str | None) -> Secteur | None:
    if not nom:
        return None
    return next((s for s in referentiel_secteurs().secteurs if s.secteur == nom), None)

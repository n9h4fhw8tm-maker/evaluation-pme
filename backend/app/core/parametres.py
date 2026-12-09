"""Chargement et validation de config/parametres_belgique.yaml.

Chaque paramètre porte une valeur (Decimal ou None = à saisir), une source, une date et le drapeau
`a_verifier`. Les valeurs doivent être écrites en chaîne dans le YAML : un nombre YAML serait lu
en float et est refusé.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import Field, model_validator

from app.core.types import Modele, MontantOpt


class Unite(StrEnum):
    TAUX = "taux"
    EUR = "eur"
    MULTIPLE = "multiple"
    ANNEES = "annees"
    INDICATEUR = "indicateur"  # 0 = non, 1 = oui
    M2 = "m2"  # surface en mètres carrés
    JOURS = "jours"


class ParametreDefaut(Modele):
    cle: str
    valeur: MontantOpt
    unite: Unite
    source: str = Field(min_length=1)
    date: date | None
    a_verifier: bool
    description: str = Field(min_length=1)
    plage_min: MontantOpt = None
    plage_max: MontantOpt = None

    @model_validator(mode="after")
    def _coherence(self) -> ParametreDefaut:
        if self.valeur is not None and self.date is None:
            raise ValueError(f"{self.cle} : une valeur par défaut doit être datée.")
        if self.plage_min is not None and self.plage_max is not None:
            if self.plage_min > self.plage_max:
                raise ValueError(f"{self.cle} : plage_min > plage_max.")
            if self.valeur is not None and not self.plage_min <= self.valeur <= self.plage_max:
                raise ValueError(f"{self.cle} : valeur hors de la plage indicative.")
        if self.unite is Unite.TAUX and self.valeur is not None and self.valeur > Decimal(1):
            raise ValueError(f"{self.cle} : un taux s'exprime en fraction (0.25 = 25 %).")
        if self.unite is Unite.INDICATEUR and self.valeur not in (None, Decimal(0), Decimal(1)):
            raise ValueError(f"{self.cle} : un indicateur vaut 0 ou 1.")
        return self


class JeuParametres(Modele):
    version: str
    parametres: dict[str, ParametreDefaut]

    def valeur(self, cle: str) -> Decimal | None:
        return self.parametres[cle].valeur


def charger_parametres(chemin: Path) -> JeuParametres:
    brut = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    if not isinstance(brut, dict) or "parametres" not in brut:
        raise ValueError(f"Fichier de paramètres invalide : {chemin}")
    params = {
        cle: ParametreDefaut.model_validate({"cle": cle, **contenu})
        for cle, contenu in brut["parametres"].items()
    }
    return JeuParametres(version=str(brut["version"]), parametres=params)

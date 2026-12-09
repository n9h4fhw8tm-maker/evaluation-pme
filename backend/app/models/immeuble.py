"""Immeuble utilisé par la société mais appartenant au dirigeant (demande du 09/12/2026).

L'immeuble ne fait pas partie de la société : il n'entre ni dans son actif ni dans la valeur de
ses titres. Traitement retenu (décision de l'utilisateur, option « valoriser à part ») :
- la valeur des titres est calculée sur un EBITDA qui supporte un **loyer de marché** (famille C
  du moteur de retraitement : loyer payé au dirigeant aligné sur le marché, ou loyer déduit s'il
  est mis à disposition gratuitement) ;
- l'immeuble est **valorisé à part** : valeur d'expertise saisie et/ou capitalisation du loyer
  de marché (loyer annuel ÷ taux de rendement locatif) ;
- s'il est cédé avec la société, la synthèse affiche la **valeur de l'ensemble cédé** = valeur
  des titres évalués + valeur de l'immeuble, sans mélanger les deux.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from app.core.types import Modele, MontantOpt, TauxOpt


class ImmeubleDirigeant(Modele):
    #: un immeuble utilisé par la société appartient au dirigeant
    present: bool = False
    proprietaire: Literal["dirigeant", "societe_liee"] = "dirigeant"
    description: str | None = Field(default=None, max_length=300)
    #: cédé avec les titres (sinon : seulement le loyer de marché dans l'EBITDA)
    cede_avec_la_societe: bool = True
    #: surface exploitée par la société (sinon : questionnaire client, puis paramètre)
    surface_m2: MontantOpt = Field(default=None, ge=0)
    #: loyer annuel de marché de l'immeuble (sinon : loyer de marché par m² × surface)
    loyer_marche_annuel: MontantOpt = Field(default=None, ge=0)
    source_loyer: str | None = Field(default=None, max_length=300)
    #: valeur vénale d'expertise (hors frais d'acquisition)
    valeur_expertise: MontantOpt = Field(default=None, ge=0)
    source_expertise: str | None = Field(default=None, max_length=300)
    date_expertise: date | None = None
    #: taux de rendement locatif brut de marché (loyer annuel ÷ valeur)
    taux_rendement: TauxOpt = Field(default=None, gt=0, le=1)
    source_taux: str | None = Field(default=None, max_length=300)

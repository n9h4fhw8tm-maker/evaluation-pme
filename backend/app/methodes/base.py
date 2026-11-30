"""Contrat des méthodes d'évaluation (SPEC §9.1).

Chaque méthode est un module de `app/methodes/` qui déclare une classe décorée par `@register`.
Le registre (registry.py) la découvre automatiquement : ajouter une méthode ne demande aucune
modification ailleurs.
"""

from __future__ import annotations

from enum import StrEnum
from typing import ClassVar, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.core.types import Alerte, Etape, Modele, MontantOpt, Taux
from app.models.dossier import Dossier

Famille = Literal["patrimoniale", "rendement", "flux", "marche", "mixte", "acheteur"]


class NiveauPertinence(StrEnum):
    RECOMMANDEE = "recommandee"
    POSSIBLE = "possible"
    DECONSEILLEE = "deconseillee"


class PrerequisResult(Modele):
    disponible: bool
    donnees_manquantes: list[str] = Field(default_factory=list)
    lien_champ: str | None = None  # route frontend vers le champ à compléter


class Pertinence(Modele):
    niveau: NiveauPertinence
    raison: str


class RatioCle(Modele):
    id: str
    libelle: str
    valeur: MontantOpt
    interpretation: str | None = None


class MethodResult(Modele):
    instance: str
    basse: MontantOpt = None
    centrale: MontantOpt = None
    haute: MontantOpt = None
    etapes: list[Etape] = Field(default_factory=list)
    ratios_cles: list[RatioCle] = Field(default_factory=list)
    alertes: list[Alerte] = Field(default_factory=list)
    intermediaire: bool = False  # calculée comme dépendance, exclue de la synthèse
    poids: Taux | None = None


@runtime_checkable
class ValuationMethod(Protocol):
    id: ClassVar[str]
    nom: ClassVar[str]
    famille: ClassVar[Famille]
    dependances: ClassVar[tuple[str, ...]]
    description: ClassVar[str]

    def prerequis(self, dossier: Dossier) -> PrerequisResult: ...

    def pertinence(self, dossier: Dossier) -> Pertinence: ...

    def parametres_defaut(self, dossier: Dossier) -> BaseModel: ...

    def calculer(
        self,
        dossier: Dossier,
        params: BaseModel,
        dependances: dict[str, MethodResult],
    ) -> MethodResult: ...

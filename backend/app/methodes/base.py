"""Contrat des méthodes d'évaluation (SPEC §9.1).

Chaque méthode est un module de `app/methodes/` qui déclare une classe décorée par `@register`.
Le registre (registry.py) la découvre automatiquement : ajouter une méthode ne demande aucune
modification ailleurs.

Une méthode reçoit un `ContexteMethode` (dossier, analyse de la phase 3, hypothèses effectives,
comptes de la fenêtre) et ses paramètres (modèle Pydantic propre, `Parametres`). Elle est pure :
mêmes entrées → même résultat, sans accès à la base ni à l'API.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.core.comptes import Calcul, ComptesExercice
from app.core.types import Alerte, Modele, MontantOpt, NiveauAlerte, Taux
from app.models.dossier import Dossier
from app.ratios.analyse import Analyse
from app.retraitements.hypotheses import HypotheseEffective

Famille = Literal["patrimoniale", "rendement", "flux", "marche", "mixte", "acheteur", "fiscale"]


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


class UniteRatio(StrEnum):
    EUROS = "euros"
    POURCENTAGE = "pourcentage"
    MULTIPLE = "multiple"
    JOURS = "jours"
    ANNEES = "annees"


class RatioCle(Modele):
    id: str
    libelle: str
    valeur: MontantOpt
    unite: UniteRatio = UniteRatio.MULTIPLE
    interpretation: str | None = None


class EtapeMethode(Calcul):
    """Étape de calcul tracée d'une méthode (formule, entrées, notes) affichée et exportée."""

    id: str
    libelle: str
    unite: UniteRatio = UniteRatio.EUROS


class LigneTableau(Modele):
    libelle: str
    valeurs: list[MontantOpt]
    detail: str | None = None  # source, justification
    total: bool = False


class Tableau(Modele):
    """Tableau de restitution générique (pont ANC → ANCC, plan DCF, sensibilités…)."""

    id: str
    titre: str
    colonnes: list[str]
    lignes: list[LigneTableau]
    unite: UniteRatio = UniteRatio.EUROS
    unites: list[UniteRatio] | None = None  # unité par colonne, si elles diffèrent
    note: str | None = None


class MethodResult(Modele):
    instance: str
    methode_id: str
    nom: str
    famille: Famille
    basse: MontantOpt = None
    centrale: MontantOpt = None
    haute: MontantOpt = None
    etapes: list[EtapeMethode] = Field(default_factory=list)
    tableaux: list[Tableau] = Field(default_factory=list)
    ratios_cles: list[RatioCle] = Field(default_factory=list)
    alertes: list[Alerte] = Field(default_factory=list)
    intermediaire: bool = False  # calculée comme dépendance, exclue de la synthèse
    active: bool = False
    poids: Taux | None = None  # poids saisi
    poids_normalise: Taux | None = None  # renormalisé sur les méthodes actives retenues
    renvoi: str | None = None  # note de bas de page (nom suivi d'un astérisque dans les sorties)

    def alerter(self, code: str, niveau: NiveauAlerte, message: str) -> None:
        self.alertes.append(Alerte(code=code, niveau=niveau, message=message))

    def etape(
        self,
        id_: str,
        libelle: str,
        valeur: Decimal | None,
        formule: str,
        notes: list[str] | None = None,
        *,
        unite: UniteRatio = UniteRatio.EUROS,
        codes: dict[str, Decimal | None] | None = None,
        **entrees: Decimal | None,
    ) -> Decimal | None:
        """Ajoute une étape tracée et renvoie sa valeur (pour chaîner les calculs).

        `codes` : entrées dont le nom n'est pas un identifiant Python (codes BNB, dates)."""
        self.etapes.append(
            EtapeMethode(
                id=id_,
                libelle=libelle,
                valeur=valeur,
                formule=formule,
                entrees={**(codes or {}), **entrees},
                notes=notes or [],
                unite=unite,
            )
        )
        return valeur


@dataclass(frozen=True)
class ContexteMethode:
    """Entrées communes à toutes les méthodes (calculées une fois par évaluation)."""

    dossier: Dossier
    analyse: Analyse
    comptes: tuple[ComptesExercice, ...]  # fenêtre d'analyse, du plus ancien au plus récent

    @property
    def hypotheses(self) -> dict[str, HypotheseEffective]:
        return self.analyse.hypotheses

    def hypothese(self, cle: str) -> Decimal | None:
        h = self.hypotheses.get(cle)
        return h.valeur if h is not None else None

    @property
    def dernier(self) -> ComptesExercice | None:
        return self.comptes[-1] if self.comptes else None

    def dernier_requis(self) -> ComptesExercice:
        """Dernier exercice ; à n'appeler qu'après `prerequis()` (sinon erreur explicite)."""
        if not self.comptes:
            raise ValueError("Aucun exercice : prérequis non vérifiés avant le calcul.")
        return self.comptes[-1]

    def agregat(self, cle: str, rang: int = -1) -> Decimal | None:
        """Agrégat de la phase 3 (ex. « resultat_net ») d'un exercice de la fenêtre."""
        if not self.comptes:
            return None
        date = self.comptes[rang].date.isoformat()
        calc = self.analyse.agregats.get(date, {}).get(cle)
        return calc.valeur if calc is not None else None


def parametres_types[T: BaseModel](params: BaseModel, type_: type[T]) -> T:
    """Paramètres validés par le moteur, typés pour la méthode."""
    if not isinstance(params, type_):
        raise TypeError(f"Paramètres attendus : {type_.__name__}, reçus : {type(params).__name__}")
    return params


@runtime_checkable
class ValuationMethod(Protocol):
    id: ClassVar[str]
    nom: ClassVar[str]
    famille: ClassVar[Famille]
    dependances: ClassVar[tuple[str, ...]]
    description: ClassVar[str]
    Parametres: ClassVar[type[BaseModel]]

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult: ...

    def pertinence(self, ctx: ContexteMethode) -> Pertinence: ...

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel: ...

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        """Remplit `resultat` (fourchette, étapes, tableaux, ratios clés, alertes)."""
        ...

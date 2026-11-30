"""Modèle d'une présentation client, indépendant du format de sortie (PowerPoint ou PDF).

Le contenu est construit une seule fois (`presentation.contenu`) à partir de l'évaluation complète :
les deux rendus affichent donc exactement les mêmes chiffres que l'écran, le rapport et l'Excel.
Les montants des graphiques restent en `Decimal` ; les textes sont déjà mis en forme (format belge).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.types import Modele


class Emetteur(Modele):
    """Conseiller qui émet la présentation (réglage global de l'outil)."""

    societe: str = "Optivy"
    nom: str | None = None
    fonction: str | None = None
    email: str | None = None
    telephone: str | None = None


class Kpi(Modele):
    libelle: str
    valeur: str
    detail: str | None = None
    accent: bool = False


class Serie(Modele):
    nom: str
    valeurs: list[Decimal | None]


class GraphiqueBarres(Modele):
    """Histogramme groupé (une couleur par série, ordre fixe de la palette)."""

    type: Literal["barres"] = "barres"
    titre: str
    categories: list[str]
    series: list[Serie]
    unite: Literal["euros", "pourcentage"] = "euros"


class EtapeCascade(Modele):
    libelle: str
    montant: Decimal
    total: bool = False  # barre pleine depuis zéro (départ, arrivée)


class GraphiqueCascade(Modele):
    """Pont (waterfall) : total de départ, ajustements, total d'arrivée."""

    type: Literal["cascade"] = "cascade"
    titre: str
    etapes: list[EtapeCascade]


class BarreFourchette(Modele):
    libelle: str
    basse: Decimal
    centrale: Decimal
    haute: Decimal
    detail: str | None = None  # poids, astérisque…
    finale: bool = False


class GraphiqueFourchettes(Modele):
    """Football field : une barre basse – haute par méthode, puis la fourchette retenue."""

    type: Literal["fourchettes"] = "fourchettes"
    titre: str
    barres: list[BarreFourchette]


Graphique = GraphiqueBarres | GraphiqueCascade | GraphiqueFourchettes


class TableauDiapo(Modele):
    titre: str | None = None
    colonnes: list[str]
    lignes: list[list[str]]
    totaux: list[int] = Field(default_factory=list)  # indices des lignes de total
    entete: bool = True  # False : pas de ligne d'en-tête (tableau clé / valeur)
    largeur_premiere: Decimal | None = None  # part de la largeur pour la 1re colonne
    #: intensité de surlignage par cellule (0 = aucun … 3 = fort), pour les sensibilités
    intensites: list[list[int]] | None = None
    note: str | None = None


class BlocKpis(Modele):
    type: Literal["kpis"] = "kpis"
    kpis: list[Kpi]


class BlocPuces(Modele):
    type: Literal["puces"] = "puces"
    titre: str | None = None
    puces: list[str]


class BlocTableau(Modele):
    type: Literal["tableau"] = "tableau"
    tableau: TableauDiapo


class BlocGraphique(Modele):
    type: Literal["graphique"] = "graphique"
    graphique: Graphique


Bloc = BlocKpis | BlocPuces | BlocTableau | BlocGraphique


class Diapositive(Modele):
    """Une page. `titre` = rubrique ; `message` = phrase-message en tête (style banque d'affaires).

    Disposition : `gauche` et `droite` (deux colonnes, largeurs `proportion` / reste) ou seulement
    `gauche` (pleine largeur).
    """

    genre: Literal["couverture", "avertissement", "sommaire", "intercalaire", "contenu", "contact"]
    titre: str
    message: str | None = None
    section: str | None = None
    gauche: list[Bloc] = Field(default_factory=list)
    droite: list[Bloc] = Field(default_factory=list)
    proportion: Decimal = Decimal("0.5")
    source: str | None = None
    numero_section: int | None = None


class Presentation(Modele):
    projet: str  # nom de code ou dénomination
    societe: str
    sous_titre: str
    date: str
    emetteur: Emetteur
    diapositives: list[Diapositive]

"""Types de base partagés : montants, taux, sources, valeurs tracées, étapes de calcul, alertes.

- `Montant` / `Taux` : `Decimal` validés sans passer par `float`, sérialisés en chaîne en JSON.
- `ValeurTracee` : une donnée comptable avec sa source (principe de traçabilité).
- `Etape` : une étape de calcul (formule lisible + entrées référencées + résultat), réutilisée par
  l'écran, le rapport PDF et l'export Excel.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer

from app.core.decimal_utils import to_decimal


def _valider_decimal(valeur: object) -> Decimal:
    try:
        return to_decimal(valeur)
    except TypeError as exc:  # Pydantic ne convertit en erreur de validation que les ValueError
        raise ValueError(str(exc)) from exc


def _valider_decimal_optionnel(valeur: object) -> Decimal | None:
    return None if valeur is None else _valider_decimal(valeur)


_SERIALISEUR = PlainSerializer(lambda v: format(v, "f"), return_type=str, when_used="json")
_SERIALISEUR_OPT = PlainSerializer(
    lambda v: None if v is None else format(v, "f"), return_type=str | None, when_used="json"
)

#: Montant en euros. Entrée : chaîne, entier ou Decimal (jamais float). Sortie JSON : chaîne.
Montant = Annotated[Decimal, BeforeValidator(_valider_decimal), _SERIALISEUR]
#: Montant facultatif : `None` = donnée introuvable (signalée, jamais remplacée par 0).
MontantOpt = Annotated[
    Decimal | None, BeforeValidator(_valider_decimal_optionnel), _SERIALISEUR_OPT
]
#: Taux exprimé en fraction (0.25 = 25 %).
Taux = Montant
TauxOpt = MontantOpt


class Modele(BaseModel):
    """Base des modèles du domaine : champs inconnus refusés, affectation validée."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class TypeSource(StrEnum):
    XBRL = "xbrl"
    CSV = "csv"
    EXCEL = "excel"  # export Excel multi-exercices
    PDF = "pdf"
    OCR = "ocr"
    LLM = "llm"
    BALANCE = "balance"
    DOCUMENT_COMPTABLE = "document_comptable"  # PDF d'un logiciel comptable
    SAISIE = "saisie"
    HYPOTHESE = "hypothese"
    CALCUL = "calcul"


class StatutLigne(StrEnum):
    EXTRAIT = "extrait"
    CORRIGE = "corrige"
    SAISI = "saisi"


class Source(Modele):
    """Origine d'une valeur : fichier, page, zone, code BNB, exercice."""

    type: TypeSource
    fichier: str | None = None
    page: int | None = Field(default=None, ge=1)
    bbox: tuple[Montant, Montant, Montant, Montant] | None = None
    code_bnb: str | None = None
    exercice: date | None = None
    texte_brut: str | None = None  # chaîne lue avant conversion, pour l'audit
    precision: MontantOpt = None  # pas d'arrondi du support (ex. 1 = montants publiés à l'euro)
    detail: str | None = (
        None  # précision libre (version de taxonomie, colonne, référence de dépôt…)
    )


class ValeurTracee(Modele):
    """Donnée comptable tracée. `valeur=None` signifie « introuvable » et doit être signalée."""

    valeur: MontantOpt
    source: Source
    confiance: Taux = Decimal(1)
    statut: StatutLigne = StatutLigne.EXTRAIT
    valeur_origine: MontantOpt = None  # conservée lors d'une correction manuelle
    commentaire: str | None = None


class TypeRef(StrEnum):
    CODE_BNB = "code_bnb"
    HYPOTHESE = "hypothese"
    ETAPE = "etape"
    SAISIE = "saisie"


class Ref(Modele):
    """Référence vers une entrée de calcul (code BNB d'un exercice, hypothèse ou autre étape)."""

    type: TypeRef
    cle: str
    exercice: date | None = None


class Etape(Modele):
    """Étape de calcul traçable."""

    id: str
    libelle: str
    formule: str
    entrees: dict[str, Ref] = Field(default_factory=dict)
    resultat: MontantOpt = None


class NiveauAlerte(StrEnum):
    INFO = "info"
    ATTENTION = "attention"
    CRITIQUE = "critique"


class Alerte(Modele):
    code: str
    niveau: NiveauAlerte
    message: str
    references: list[Ref] = Field(default_factory=list)

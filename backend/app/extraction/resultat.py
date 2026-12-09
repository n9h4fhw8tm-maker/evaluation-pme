"""Résultat commun à tous les extracteurs (CSV CBSO, XBRL, export Excel, PDF, OCR, LLM)."""

from __future__ import annotations

from datetime import date, timedelta
from enum import StrEnum

from pydantic import Field

from app.core.types import Alerte, Modele, NiveauAlerte, ValeurTracee
from app.models.dossier import Langue, Schema


class FormatDepot(StrEnum):
    XBRL = "xbrl"
    CSV_CBSO = "csv"
    EXCEL_MULTI = "excel"
    PDF = "pdf"
    BALANCE = "balance"
    PDF_COMPTABLE = "pdf_comptable"  # rapport d'un logiciel comptable (compte de résultats, bilan)
    INCONNU = "inconnu"


class MetadonneesDepot(Modele):
    """Identification du dépôt et de la société, telle que lue dans le fichier."""

    reference: str | None = None
    bce: str | None = None
    denomination: str | None = None
    forme_juridique: str | None = None
    adresse: str | None = None
    code_modele: str | None = None
    schema_comptes: Schema | None = None
    avec_capital: bool | None = None
    langue: Langue | None = None
    devise: str | None = None
    date_assemblee: date | None = None
    type_depot: str | None = None
    rectificatif: bool | None = None
    version_taxonomie: str | None = None


class ExerciceExtrait(Modele):
    """Un exercice lu dans un fichier. `comparatif=True` : colonne « exercice précédent »."""

    date_debut: date | None = None
    date_cloture: date
    duree_mois: int | None = None
    comparatif: bool = False
    ancien_schema: bool = False
    #: dates déduites de la seule année (document comptable) : rattaché à l'import à l'exercice
    #: du dossier clôturé la même année
    cloture_supposee: bool = False
    lignes: dict[str, ValeurTracee] = Field(default_factory=dict)


class ResultatExtraction(Modele):
    format: FormatDepot
    fichier: str
    sha256: str
    metadonnees: MetadonneesDepot = Field(default_factory=MetadonneesDepot)
    exercices: list[ExerciceExtrait] = Field(default_factory=list)
    alertes: list[Alerte] = Field(default_factory=list)
    codes_inconnus: list[str] = Field(default_factory=list)

    def alerter(self, code: str, niveau: NiveauAlerte, message: str) -> None:
        self.alertes.append(Alerte(code=code, niveau=niveau, message=message))

    def exercice_principal(self) -> ExerciceExtrait | None:
        principaux = [e for e in self.exercices if not e.comparatif]
        return max(principaux, key=lambda e: e.date_cloture) if principaux else None


class ExtractionError(ValueError):
    """Fichier illisible ou format non pris en charge."""


def duree_en_mois(debut: date | None, fin: date) -> int | None:
    """Durée d'un exercice en mois entiers (01/01 → 31/12 = 12). `None` si début inconnu."""
    if debut is None:
        return None
    lendemain = fin + timedelta(days=1)  # 01/01 → 31/12 : lendemain 01/01 de l'année suivante
    return (lendemain.year - debut.year) * 12 + (lendemain.month - debut.month)

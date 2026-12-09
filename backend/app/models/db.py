"""Tables SQLite (SQLModel). Les montants sont stockés en TEXT exact, jamais en REAL.

Correspondance avec le modèle métier (models/dossier.py) assurée par services/depot_dossiers.py.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Column, String, UniqueConstraint, inspect, text
from sqlalchemy.engine import Dialect, Engine
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, Session, SQLModel, create_engine

from app.core.decimal_utils import to_decimal


class DecimalTexte(TypeDecorator[Decimal]):
    """Stocke un `Decimal` sous forme de texte (représentation exacte) et le relit en `Decimal`."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> str | None:
        return None if value is None else format(to_decimal(value), "f")

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        return None if value is None else to_decimal(str(value))


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _col_decimal(nullable: bool = True) -> Any:
    return Field(default=None, sa_column=Column(DecimalTexte(), nullable=nullable))


class DossierDB(SQLModel, table=True):
    __tablename__ = "dossier"

    id: int | None = Field(default=None, primary_key=True)
    denomination: str = Field(index=True)
    bce: str | None = Field(default=None, index=True)
    forme_juridique: str | None = None
    nace_bel: str | None = None
    siege: str | None = None
    region: str | None = None
    date_evaluation: date | None = None
    objet: str | None = None
    profil: str | None = None
    quote_part_evaluee: Decimal | None = _col_decimal()
    nombre_actions: int | None = None
    prereglage: str | None = None
    secteur_reference: str | None = None
    nom_code: str | None = None
    base_valeur: str | None = None
    convention_multiples: str | None = None
    traitement_immobilier: str | None = None
    #: paramètres de normalisation pluriannuelle (poids, base, valeurs retenues), JSON validé
    normalisation: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    #: décisions sur les alertes de normalisation (piste → statut, justification), JSON validé
    decisions_pistes: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    #: questionnaire client (phase 13), JSON validé par Pydantic
    questionnaire: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    #: passage valeur d'entreprise → titres (phase 15), JSON validé par Pydantic
    pont_titres: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    #: immeuble du dirigeant valorisé à part, JSON validé par Pydantic
    immeuble_dirigeant: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    commentaire_synthese: str | None = None
    justification_ponderation: str | None = None
    contexte_synthese: str | None = None  # « controle » | « minoritaire » | None (proposé)
    facteurs_contexte: dict[str, bool] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    cree_le: datetime = Field(default_factory=_maintenant)
    modifie_le: datetime = Field(default_factory=_maintenant)
    #: archivé : masqué de l'écran d'accueil, consultable dans les archives
    archive_le: datetime | None = None


class FichierImportDB(SQLModel, table=True):
    __tablename__ = "fichier_import"

    id: int | None = Field(default=None, primary_key=True)
    dossier_id: int = Field(foreign_key="dossier.id", index=True)
    nom: str
    sha256: str
    format: str  # xbrl | csv | excel | pdf | balance
    chemin: str
    schema_detecte: str | None = None
    langue: str | None = None
    taille: int = 0
    importe_le: datetime = Field(default_factory=_maintenant)
    rapport: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))


class ExerciceDB(SQLModel, table=True):
    __tablename__ = "exercice"
    __table_args__ = (UniqueConstraint("dossier_id", "date_cloture"),)

    id: int | None = Field(default=None, primary_key=True)
    dossier_id: int = Field(foreign_key="dossier.id", index=True)
    date_debut: date | None = None
    date_cloture: date
    duree_mois: int
    schema_comptes: str | None = None
    code_modele: str | None = None
    langue: str | None = None
    verrouille: bool = False
    fichier_id: int | None = Field(default=None, foreign_key="fichier_import.id")
    rang_source: int = 0  # fiabilité de la source principale (voir services/import_depots.py)
    reference_depot: str | None = None
    comparatif: bool = False  # exercice alimenté par la colonne « exercice précédent »


class LigneBnbDB(SQLModel, table=True):
    __tablename__ = "ligne_bnb"
    __table_args__ = (UniqueConstraint("exercice_id", "code"),)

    id: int | None = Field(default=None, primary_key=True)
    exercice_id: int = Field(foreign_key="exercice.id", index=True)
    code: str
    valeur: Decimal | None = _col_decimal()
    source: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    confiance: Decimal | None = _col_decimal()
    statut: str = "extrait"
    valeur_origine: Decimal | None = _col_decimal()
    commentaire: str | None = None


class RetraitementDB(SQLModel, table=True):
    __tablename__ = "retraitement"

    id: int | None = Field(default=None, primary_key=True)
    dossier_id: int = Field(foreign_key="dossier.id", index=True)
    exercice: date
    categorie: str
    niveau: str | None = None
    libelle: str
    code_bnb: str | None = None
    montant: Decimal | None = _col_decimal(nullable=False)
    impact_fiscal: bool = True
    justification: str
    nature: str | None = None  # « charge » | « produit » (écart à une valeur de marché)
    valeur_comptable: Decimal | None = _col_decimal()
    valeur_normative: Decimal | None = _col_decimal()
    modele: str | None = None
    piste: str | None = None  # alerte de normalisation à l'origine du retraitement
    origine: str | None = None  # « direction » | « analyste »
    piece_justificative: str | None = None
    option: str | None = None  # option du moteur de retraitement acceptée (phase 12)


class HypotheseDB(SQLModel, table=True):
    """Surcharge, pour un dossier, d'un paramètre de config/parametres_belgique.yaml."""

    __tablename__ = "hypothese"
    __table_args__ = (UniqueConstraint("dossier_id", "cle"),)

    id: int | None = Field(default=None, primary_key=True)
    dossier_id: int = Field(foreign_key="dossier.id", index=True)
    cle: str
    valeur: Decimal | None = _col_decimal()
    source: str
    date_source: date | None = None
    modifie_le: datetime = Field(default_factory=_maintenant)


class MethodeConfigDB(SQLModel, table=True):
    __tablename__ = "methode_config"
    __table_args__ = (UniqueConstraint("dossier_id", "instance"),)

    id: int | None = Field(default=None, primary_key=True)
    dossier_id: int = Field(foreign_key="dossier.id", index=True)
    instance: str
    methode_id: str
    active: bool = False
    poids: Decimal | None = _col_decimal()
    parametres: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    justification_exclusion: str | None = None


class VersionDB(SQLModel, table=True):
    __tablename__ = "version"

    id: int | None = Field(default=None, primary_key=True)
    dossier_id: int = Field(foreign_key="dossier.id", index=True)
    horodatage: datetime = Field(default_factory=_maintenant)
    libelle: str
    instantane: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))


class ReglageDB(SQLModel, table=True):
    """Réglage global de l'outil (ex. émetteur de la présentation client), valeur JSON."""

    __tablename__ = "reglage"

    cle: str = Field(primary_key=True)
    valeur: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))


def creer_moteur(url: str) -> Engine:
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


def initialiser_base(moteur: Engine) -> None:
    """Crée les tables manquantes et ajoute les colonnes apparues depuis la création de la base.

    Mise à jour légère (sans Alembic) : une base existante garde ses dossiers quand une version de
    l'outil ajoute un champ. Seuls des ajouts de colonnes sont gérés (jamais de suppression).
    """
    SQLModel.metadata.create_all(moteur)
    ajouter_colonnes_manquantes(moteur)


def _defaut_sql(colonne: Column[Any]) -> str:
    if colonne.nullable:
        return ""
    if isinstance(colonne.type, JSON):
        return " DEFAULT '{}'"
    python = getattr(colonne.type, "python_type", str)
    return " DEFAULT 0" if python in (int, bool) else " DEFAULT ''"


def ajouter_colonnes_manquantes(moteur: Engine) -> list[str]:
    """Ajoute (ALTER TABLE … ADD COLUMN) les colonnes du modèle absentes de la base."""
    ajoutees: list[str] = []
    inspecteur = inspect(moteur)
    with moteur.begin() as connexion:
        for table in SQLModel.metadata.sorted_tables:
            if not inspecteur.has_table(table.name):
                continue
            existantes = {c["name"] for c in inspecteur.get_columns(table.name)}
            for colonne in table.columns:
                if colonne.name in existantes:
                    continue
                type_sql = colonne.type.compile(dialect=moteur.dialect)
                connexion.execute(
                    text(
                        f'ALTER TABLE "{table.name}" ADD COLUMN "{colonne.name}" {type_sql}'
                        + _defaut_sql(colonne)
                    )
                )
                ajoutees.append(f"{table.name}.{colonne.name}")
    return ajoutees


def sessions(moteur: Engine) -> Iterator[Session]:
    with Session(moteur) as session:
        yield session

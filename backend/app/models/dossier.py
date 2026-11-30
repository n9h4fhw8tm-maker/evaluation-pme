"""Modèle de données du dossier d'évaluation (SPEC §4), indépendant de la base de données.

Ces objets Pydantic sont l'entrée du cœur de calcul. La persistance (models/db.py) les reconstruit
à partir des tables SQLite.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import Field, field_validator, model_validator

from app.core.types import Modele, Montant, MontantOpt, Taux, ValeurTracee


class ObjetEvaluation(StrEnum):
    CESSION_100 = "cession_100"
    MINORITAIRE = "minoritaire"
    SUCCESSION_DONATION = "succession_donation"
    APPORT = "apport"
    LITIGE = "litige"
    LEVEE_DE_FONDS = "levee_de_fonds"
    RESTRUCTURATION = "restructuration"


class ProfilSociete(StrEnum):
    HOLDING = "holding"
    IMMOBILIERE = "immobiliere"
    PME_OPERATIONNELLE = "pme_operationnelle"
    CROISSANCE = "croissance"
    DIFFICULTE = "difficulte"


class Region(StrEnum):
    BRUXELLES = "bruxelles"
    WALLONIE = "wallonie"
    FLANDRE = "flandre"


class Schema(StrEnum):
    """Schéma des comptes annuels (modèles BNB 2020+)."""

    COMPLET = "complet"
    ABREGE = "abrege"
    MICRO = "micro"


class Langue(StrEnum):
    FR = "fr"
    NL = "nl"
    DE = "de"
    EN = "en"


class Societe(Modele):
    bce: str | None = Field(default=None, description="Numéro d'entreprise, 10 chiffres")
    denomination: str = Field(min_length=1)
    forme_juridique: str | None = None
    nace_bel: str | None = None
    siege: str | None = None
    region: Region | None = None

    @field_validator("bce")
    @classmethod
    def _normaliser_bce(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        chiffres = "".join(c for c in v if c.isdigit())
        if len(chiffres) == 9:  # anciens numéros à 9 chiffres : préfixe 0
            chiffres = "0" + chiffres
        if len(chiffres) != 10:
            raise ValueError("Le numéro BCE doit compter 10 chiffres.")
        # Contrôle modulo 97 du numéro d'entreprise belge
        if 97 - int(chiffres[:8]) % 97 != int(chiffres[8:]):
            raise ValueError("Numéro BCE invalide (clé de contrôle modulo 97).")
        return chiffres


class Contexte(Modele):
    date_evaluation: date | None = None
    objet: ObjetEvaluation | None = None
    profil: ProfilSociete | None = None
    quote_part_evaluee: Taux = Decimal(1)
    nombre_actions: int | None = Field(default=None, ge=1)

    @field_validator("quote_part_evaluee")
    @classmethod
    def _quote_part(cls, v: Decimal) -> Decimal:
        if not Decimal(0) < v <= Decimal(1):
            raise ValueError("La quote-part évaluée doit être comprise entre 0 (exclu) et 1.")
        return v


class Exercice(Modele):
    date_debut: date | None = None
    date_cloture: date
    duree_mois: int = Field(ge=1, le=24)
    schema_comptes: Schema | None = None
    code_modele: str | None = None  # ex. "m87-f"
    langue: Langue | None = None
    verrouille: bool = False
    lignes: dict[str, ValeurTracee] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _dates(self) -> Exercice:
        if self.date_debut is not None and self.date_debut >= self.date_cloture:
            raise ValueError("La date de début doit précéder la date de clôture.")
        return self

    @property
    def annualise(self) -> bool:
        """Vrai si l'exercice ne dure pas 12 mois (annualisation requise et signalée)."""
        return self.duree_mois != 12


class CategorieRetraitement(StrEnum):
    REMUNERATION_DIRIGEANT = "remuneration_dirigeant"
    AVANTAGES_NATURE = "avantages_nature"
    LOYERS_PARTIES_LIEES = "loyers_parties_liees"
    NON_RECURRENT = "non_recurrent"
    HORS_EXPLOITATION = "hors_exploitation"
    BFR_NORMATIF = "bfr_normatif"
    DETTE_ASSIMILEE = "dette_assimilee"
    IMPOT_NORMATIF = "impot_normatif"
    AUTRE = "autre"


class Retraitement(Modele):
    id: str | None = None
    exercice: date
    categorie: CategorieRetraitement
    libelle: str = Field(min_length=1)
    code_bnb: str | None = None
    montant: Montant
    impact_fiscal: bool = True
    justification: str = Field(min_length=1)


class Hypothese(Modele):
    """Valeur d'un paramètre pour le dossier (défaut YAML ou surcharge), avec sa source."""

    cle: str
    valeur: MontantOpt
    source: str
    date_source: date | None = None
    surchargee: bool = False


class MethodeConfig(Modele):
    instance: str  # identifiant d'instance, ex. "M2-continuite" (une méthode peut exister 2 fois)
    methode_id: str  # identifiant du plugin, ex. "M2"
    active: bool = False
    poids: Taux = Decimal(0)
    parametres: dict[str, object] = Field(default_factory=dict)
    justification_exclusion: str | None = None


class Fourchette(Modele):
    basse: MontantOpt = None
    centrale: MontantOpt = None
    haute: MontantOpt = None


class Synthese(Modele):
    fourchette: Fourchette = Field(default_factory=Fourchette)
    commentaire: str | None = None


class Dossier(Modele):
    id: int | None = None
    societe: Societe
    contexte: Contexte = Field(default_factory=Contexte)
    exercices: list[Exercice] = Field(default_factory=list)
    retraitements: list[Retraitement] = Field(default_factory=list)
    hypotheses: dict[str, Hypothese] = Field(default_factory=dict)
    methodes: list[MethodeConfig] = Field(default_factory=list)
    synthese: Synthese = Field(default_factory=Synthese)
    cree_le: datetime | None = None
    modifie_le: datetime | None = None

    def exercice(self, date_cloture: date) -> Exercice | None:
        return next((e for e in self.exercices if e.date_cloture == date_cloture), None)

    def valeur(self, code: str, date_cloture: date) -> MontantOpt:
        """Valeur d'un code BNB pour un exercice ; `None` si absent (jamais 0 par défaut)."""
        ex = self.exercice(date_cloture)
        if ex is None or code not in ex.lignes:
            return None
        return ex.lignes[code].valeur

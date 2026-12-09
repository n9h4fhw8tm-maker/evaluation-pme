"""Modèle de données du dossier d'évaluation (SPEC §4), indépendant de la base de données.

Ces objets Pydantic sont l'entrée du cœur de calcul. La persistance (models/db.py) les reconstruit
à partir des tables SQLite.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.core.decimal_utils import to_decimal
from app.core.types import Modele, Montant, MontantOpt, Taux, ValeurTracee
from app.models.immeuble import ImmeubleDirigeant
from app.models.questionnaire import Questionnaire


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
    secteur_reference: str | None = None  # secteur Damodaran Europe (bêta, D/E cible, multiples)
    prereglage: str | None = None  # préréglage de méthodes retenu (SPEC §9.2)
    #: nom de code du projet (confidentialité) : remplace la dénomination dans la présentation
    nom_code: str | None = Field(default=None, max_length=60)
    #: retraitements de l'EBITDA (phase 12) : base de valeur (marché = acquéreur financier, hors
    #: synergies), convention des multiples de référence (IFRS 16) et traitement de l'immobilier
    base_valeur: Literal["marche", "acquereur_determine"] = "marche"
    convention_multiples: Literal["pre_ifrs16", "post_ifrs16"] = "pre_ifrs16"
    traitement_immobilier: Literal["exploitation", "hors_exploitation"] = "exploitation"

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
    comparatif: bool = False  # reconstitué depuis la colonne « exercice précédent » (sans annexe)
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


class NiveauRetraitement(StrEnum):
    """Où l'ajustement s'applique dans le pont comptable → normatif."""

    EXPLOITATION = "exploitation"  # EBITDA, EBIT et résultat net
    AMORTISSEMENTS = "amortissements"  # EBIT et résultat net (pas l'EBITDA)
    FINANCIER = "financier"  # résultat net seulement
    BILAN = "bilan"  # dette nette ajustée, actifs hors exploitation, BFR normatif


NIVEAU_PAR_DEFAUT: dict[CategorieRetraitement, NiveauRetraitement] = {
    CategorieRetraitement.REMUNERATION_DIRIGEANT: NiveauRetraitement.EXPLOITATION,
    CategorieRetraitement.AVANTAGES_NATURE: NiveauRetraitement.EXPLOITATION,
    CategorieRetraitement.LOYERS_PARTIES_LIEES: NiveauRetraitement.EXPLOITATION,
    CategorieRetraitement.NON_RECURRENT: NiveauRetraitement.EXPLOITATION,
    CategorieRetraitement.HORS_EXPLOITATION: NiveauRetraitement.BILAN,
    CategorieRetraitement.BFR_NORMATIF: NiveauRetraitement.BILAN,
    CategorieRetraitement.DETTE_ASSIMILEE: NiveauRetraitement.BILAN,
    CategorieRetraitement.IMPOT_NORMATIF: NiveauRetraitement.FINANCIER,
    CategorieRetraitement.AUTRE: NiveauRetraitement.EXPLOITATION,
}


class Retraitement(Modele):
    """Ajustement justifié.

    Convention de signe : pour les niveaux de résultat, `montant` est l'effet sur le résultat
    normatif (positif = hausse ; ex. rémunération du dirigeant payée 150.000, marché 90.000 →
    +60.000). Pour le niveau « bilan », `montant` est la valeur de l'élément (dette assimilée,
    actif hors exploitation, BFR normatif retenu), toujours positive.

    Écart à une valeur de marché (ex. rémunération du dirigeant établie au niveau de marché) :
    si `nature`, `valeur_comptable` et `valeur_normative` sont
    renseignés, le montant est calculé et tracé :
        charge  → montant = valeur comptable − valeur normative
        produit → montant = valeur normative − valeur comptable
    """

    id: str | None = None
    exercice: date
    categorie: CategorieRetraitement
    niveau: NiveauRetraitement | None = None  # None → niveau par défaut de la catégorie
    libelle: str = Field(min_length=1)
    code_bnb: str | None = None
    montant: Montant
    impact_fiscal: bool = True
    justification: str = Field(min_length=1)
    nature: Literal["charge", "produit"] | None = None
    valeur_comptable: MontantOpt = None
    valeur_normative: MontantOpt = None
    modele: str | None = None  # identifiant du modèle de la bibliothèque de normalisations
    #: alerte de normalisation à l'origine du retraitement (identifiant de la piste détectée)
    piste: str | None = None
    #: origine de l'ajustement (analyse « quality of earnings ») : proposé par la direction
    #: (à vérifier sur pièces) ou ajouté par l'analyste au terme de ses diligences
    origine: Literal["direction", "analyste"] | None = None
    piece_justificative: str | None = Field(default=None, max_length=500)
    #: option du moteur de retraitement acceptée (phase 12) : retraitement créé par
    #: l'acceptation, supprimé si l'alerte est rouverte
    option: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _montant_par_ecart(cls, donnees: object) -> object:
        if not isinstance(donnees, dict):
            return donnees
        nature = donnees.get("nature")
        comptable, normative = donnees.get("valeur_comptable"), donnees.get("valeur_normative")
        if nature in ("charge", "produit") and comptable is not None and normative is not None:
            c, n = to_decimal(comptable), to_decimal(normative)
            donnees = {**donnees, "montant": c - n if nature == "charge" else n - c}
        return donnees

    @property
    def niveau_effectif(self) -> NiveauRetraitement:
        return self.niveau or NIVEAU_PAR_DEFAUT[self.categorie]


#: poids par défaut des années de référence (du plus ancien au plus récent), pratique courante
#: poids 1 / 2 / 3 des trois derniers exercices (≈ 16,7 / 33,3 / 50 %), pondération la plus
#: citée pour la méthode de rendement (décision utilisateur du 09/12/2026, remplace 20/30/50)
POIDS_REFERENCE_DEFAUT = (Decimal(1), Decimal(2), Decimal(3))
#: agrégats normatifs dont la valeur retenue peut être saisie (les autres en découlent)
AGREGATS_SAISISSABLES = (
    "chiffre_affaires",
    "activite",
    "ebitda",
    "amortissements",
    "resultat_financier",
    "capex",
    "variation_bfr",
)


class ValeurRetenue(Modele):
    """Valeur normative fixée par l'analyste (colonne « manuel » des tableaux de normalisation)."""

    valeur: Montant
    justification: str = Field(min_length=1)


class ParametresNormalisation(Modele):
    """Années de référence et base de l'évaluation (décision utilisateur du 01/12/2026).

    `poids` : date de clôture → poids (fraction). Vide → poids par défaut 1 / 2 / 3 sur les
    trois derniers exercices (renormalisés s'il y en a moins). Un exercice absent d'un
    dictionnaire non vide pèse 0.
    `base_evaluation` : méthodes de rendement (rendement, praticiens, rente de goodwill, DCF) :
    moyenne pondérée retenue (défaut) ou le seul dernier exercice.
    `base_multiples` : méthodes de multiples (comparables, transactions, capacité de reprise) :
    EBITDA normalisé du dernier exercice (défaut, pratique des transactions : le multiple
    s'applique à l'EBITDA récent) ou moyenne pondérée (décision utilisateur du 09/12/2026).
    """

    poids: dict[date, Taux] = Field(default_factory=dict)
    base_evaluation: Literal["moyenne_ponderee", "dernier_exercice"] = "moyenne_ponderee"
    base_multiples: Literal["moyenne_ponderee", "dernier_exercice"] = "dernier_exercice"
    valeurs_retenues: dict[str, ValeurRetenue] = Field(default_factory=dict)

    @field_validator("valeurs_retenues")
    @classmethod
    def _cles(cls, v: dict[str, ValeurRetenue]) -> dict[str, ValeurRetenue]:
        inconnues = set(v) - set(AGREGATS_SAISISSABLES)
        if inconnues:
            raise ValueError(f"Agrégat non saisissable : {', '.join(sorted(inconnues))}.")
        return v

    @field_validator("poids")
    @classmethod
    def _poids(cls, v: dict[date, Decimal]) -> dict[date, Decimal]:
        if any(p < 0 for p in v.values()):
            raise ValueError("Un poids ne peut pas être négatif.")
        return v


class DecisionPont(Modele):
    """Décision de l'analyste sur une dette assimilée proposée (phase 15).

    `inclus` : l'élément entre dans la dette nette ajustée (montant retenu = `montant` saisi,
    sinon montant proposé) ; `ecarte` : il n'y entre pas. Justification obligatoire (SPEC §2).
    """

    statut: Literal["inclus", "ecarte"]
    montant: MontantOpt = None
    justification: str = Field(min_length=1, max_length=2000)


class ParametresPont(Modele):
    """Passage de la valeur d'entreprise à la valeur des titres (phase 15).

    `jours_tresorerie_minimale` : jours de charges d'exploitation décaissées laissés dans la
    société (trésorerie d'exploitation, non distribuable) ; None → paramètre du dossier
    (`jours_tresorerie_minimale`), 0 → aucune trésorerie minimale.
    """

    jours_tresorerie_minimale: MontantOpt = Field(default=None, ge=0, le=365)
    justification_tresorerie: str | None = Field(default=None, max_length=2000)
    decisions: dict[str, DecisionPont] = Field(default_factory=dict)


class DecisionPiste(Modele):
    """Décision de l'analyste sur une alerte de normalisation sans retraitement.

    `ecartee`  : l'élément signalé est jugé normal ou récurrent (pas de normalisation) ;
    `verifiee` : le point de contrôle a été examiné, aucun ajustement n'est nécessaire.
    La justification est obligatoire (traçabilité, SPEC §2).
    """

    statut: Literal["ecartee", "verifiee"]
    justification: str = Field(min_length=1, max_length=2000)
    le: datetime | None = None
    #: option « ne pas retraiter » acceptée (phase 12), ou None (rejet de la recommandation)
    option: str | None = None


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
    justification_ponderation: str | None = None
    #: contexte choisi par l'analyste ; None : proposition de l'outil, à confirmer
    contexte_retenu: Literal["controle", "minoritaire"] | None = None
    #: par instance de méthode : appliquer (True) ou non la prime / décote de contexte ;
    #: instance absente : proposition de l'outil, à confirmer
    facteurs_appliques: dict[str, bool] = Field(default_factory=dict)


class Dossier(Modele):
    id: int | None = None
    societe: Societe
    contexte: Contexte = Field(default_factory=Contexte)
    exercices: list[Exercice] = Field(default_factory=list)
    retraitements: list[Retraitement] = Field(default_factory=list)
    hypotheses: dict[str, Hypothese] = Field(default_factory=dict)
    methodes: list[MethodeConfig] = Field(default_factory=list)
    synthese: Synthese = Field(default_factory=Synthese)
    normalisation: ParametresNormalisation = Field(default_factory=ParametresNormalisation)
    #: décisions sur les alertes de normalisation (identifiant de piste → décision)
    decisions_pistes: dict[str, DecisionPiste] = Field(default_factory=dict)
    #: questionnaire client (phase 13, non contraignant)
    questionnaire: Questionnaire = Field(default_factory=Questionnaire)
    #: immeuble utilisé par la société, propriété du dirigeant (valorisé à part)
    immeuble_dirigeant: ImmeubleDirigeant = Field(default_factory=ImmeubleDirigeant)
    #: passage de la valeur d'entreprise à la valeur des titres (phase 15)
    pont_titres: ParametresPont = Field(default_factory=ParametresPont)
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

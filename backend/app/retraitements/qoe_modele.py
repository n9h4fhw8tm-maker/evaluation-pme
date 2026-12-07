"""Modèle du moteur de retraitement de l'EBITDA (phase 12, processus « Quality of Earnings »).

Référence : processus de retraitement de l'EBITDA OPTIVY v1.0 (décembre 2026), appliqué
entièrement par des règles codées (décision utilisateur du 07/12/2026 : aucune IA).

- Une anomalie (`PisteNormalisation`) appartient à une famille A à N et propose au moins deux
  options, dont « ne pas retraiter ». Chaque option porte un montant par exercice (effet sur
  l'EBITDA, signé), un niveau de défendabilité A à D (P8), ses avantages, ses risques, sa
  contrepartie dans le passage à la valeur des fonds propres (rappel, P6) et ses sources.
- L'outil recommande une option et lui attribue un statut ; l'analyste accepte (une à une ou
  toutes les recommandations d'un coup), modifie ou rejette. Rien n'entre dans l'EBITDA utilisé
  par les méthodes sans son accord, sauf l'exclusion automatique des 76A / 66A (phase 3).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.types import Modele, Montant, MontantOpt, NiveauAlerte
from app.models.dossier import DecisionPiste, NiveauRetraitement
from app.retraitements.hypotheses import HypotheseEffective, valeur

Famille = Literal["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N"]
Defendabilite = Literal["A", "B", "C", "D"]
#: statut proposé par l'outil (processus §6.7) ; « automatique » : déjà appliqué par le pont
#: normatif (exclusion des 76A / 66A), aucune décision requise
StatutSuggestion = Literal[
    "recommande", "a_valider", "information_requise", "deconseille", "automatique"
]
#: décision de l'analyste : « retraitee » (option acceptée ou retraitement saisi),
#: « ecartee » (non retraitée, justifiée), « verifiee » (point de contrôle sans ajustement),
#: « automatique » (rien à décider)
StatutPiste = Literal["a_traiter", "retraitee", "ecartee", "verifiee", "automatique"]
Sens = Literal["hausse_ebitda", "baisse_ebitda", "neutre"]
Nature = Literal["charge", "produit"]
Preuve = Literal[
    "comptes_publies", "annexe", "balance", "contrat", "declaration_dirigeant", "hypothese"
]

LIBELLES_FAMILLES: dict[str, str] = {
    "A": "Rémunération des dirigeants et de la famille",
    "B": "Éléments non récurrents",
    "C": "Immobilier et loyers",
    "D": "Location-financement et convention IFRS 16",
    "E": "Parties liées et intragroupe",
    "F": "Charges personnelles ou non opérationnelles",
    "G": "Personnel et run-rate",
    "H": "Subsides et aides publiques",
    "I": "Provisions et réductions de valeur",
    "J": "Stocks, production immobilisée et activation de charges",
    "K": "Cut-off, erreurs et méthodes comptables",
    "L": "Périmètre : activités arrêtées, nouvelles ou cédées",
    "M": "Autres produits d'exploitation (74)",
    "N": "Contrôles de cohérence des données",
}
RANG_DEFENDABILITE = {"A": 0, "B": 1, "C": 2, "D": 3}

SRC_PROCESSUS = "Processus de retraitement de l'EBITDA OPTIVY v1.0 (décembre 2026)"
SRC_CNC_NON_RECURRENT = "Avis CNC 2016/24 (produits et charges non récurrents)"
SRC_CNC_DIRIGEANTS = "Avis CNC 2016/15 (rémunération des administrateurs et gérants)"
SRC_ISOC = "Art. 215, al. 3, 4° CIR 92 (taux réduit ISOC, rémunération minimale du dirigeant)"


class Seuils(Modele):
    """Seuils du moteur (YAML `seuil_qoe_*`, `qoe_annees_recurrence`, `seuil_piste_*`)."""

    variation: Decimal = Decimal("0.3")
    materialite_ebitda: Decimal = Decimal("0.03")
    materialite_ca: Decimal = Decimal("0.005")
    materialite_absolue: Decimal = Decimal(5000)
    annees_recurrence: int = 3
    alerte_ajustements: Decimal = Decimal("0.25")
    production_immobilisee: Decimal = Decimal("0.05")
    personnel: Decimal = Decimal("0.1")
    immeuble: Decimal = Decimal("0.3")

    @classmethod
    def depuis(cls, hyp: dict[str, HypotheseEffective]) -> Seuils:
        d = cls()

        def v(cle: str, defaut: Decimal) -> Decimal:
            return valeur(hyp, cle, defaut) or defaut

        return cls(
            variation=v("seuil_qoe_variation", d.variation),
            materialite_ebitda=v("seuil_qoe_materialite_ebitda", d.materialite_ebitda),
            materialite_ca=v("seuil_qoe_materialite_ca", d.materialite_ca),
            materialite_absolue=v("seuil_qoe_materialite_absolue", d.materialite_absolue),
            annees_recurrence=int(v("qoe_annees_recurrence", Decimal(d.annees_recurrence))),
            alerte_ajustements=v("seuil_qoe_alerte_ajustements", d.alerte_ajustements),
            production_immobilisee=v("seuil_qoe_production_immobilisee", d.production_immobilisee),
            personnel=v("seuil_piste_personnel", d.personnel),
            immeuble=v("seuil_piste_immeuble", d.immeuble),
        )


class PropositionExercice(Modele):
    """Montants proposés pour un exercice (préremplissage de l'éditeur, à ajuster)."""

    valeur_comptable: MontantOpt = None
    valeur_normative: MontantOpt = None
    effet: MontantOpt = None  # charge : comptable − normatif ; produit : normatif − comptable


class SeriePubliee(Modele):
    """Montants de la rubrique concernée pour chaque exercice (report dans l'éditeur).

    `source` : « comptes » (rubrique des comptes déposés) ou « questionnaire » (montant non
    publié, déclaré par le client).
    """

    code: str | None = None
    libelle: str
    emplacement: str
    source: Literal["comptes", "questionnaire"] = "comptes"
    valeurs: dict[str, MontantOpt] = Field(default_factory=dict)


class Localisation(Modele):
    """Où trouver le chiffre dans les comptes déposés (rubrique, libellé officiel, section)."""

    exercice: str  # date de clôture ISO
    code: str
    libelle: str
    emplacement: str  # « Compte de résultats », « Annexe 6.12 — Résultats non récurrents »…
    montant: MontantOpt = None


class OptionRetraitement(Modele):
    id: str  # « <piste>#<n> »
    libelle: str
    methode_calcul: str
    #: effet sur l'EBITDA (ou sur le niveau indiqué) par exercice, signé ; None = à chiffrer
    montants: dict[str, MontantOpt] = Field(default_factory=dict)
    proposition: dict[str, PropositionExercice] = Field(default_factory=dict)
    nature: Nature | None = None
    sens: Sens = "neutre"
    defendabilite: Defendabilite
    avantages: str
    risques: str
    contrepartie: str | None = None  # rappel : passage à la valeur des fonds propres (P6)
    hypotheses: list[str] = Field(default_factory=list)  # paramètres, repères et sources
    modele: str | None = None  # modèle de la bibliothèque (catégorie, niveau du pont)
    niveau: NiveauRetraitement = NiveauRetraitement.EXPLOITATION
    pro_forma: bool = False
    ne_pas_retraiter: bool = False

    @property
    def chiffree(self) -> bool:
        return bool(self.montants) and all(v is not None for v in self.montants.values())


class RechercheSuggeree(Modele):
    """Information à chercher en ligne par l'utilisateur, seulement si elle manque."""

    objet: str
    sites: list[str]
    consigne: str


class QuestionClient(Modele):
    priorite: int = 0
    piste: str
    code: str = ""  # code d'affichage de l'anomalie (« A-01 »)
    question: str
    document: str
    impact: Literal["eleve", "moyen", "faible"] = "moyen"
    recherche: RechercheSuggeree | None = None
    #: questionnaire client (phase 13)
    cle: str = ""  # identifiant de base (réponses libres du questionnaire)
    #: ce que montrent les comptes (chiffres et rubriques d'origine) pour cette question
    constat: str | None = None
    localisations: list[Localisation] = Field(default_factory=list)
    repondue: bool = False
    reponse: str | None = None
    document_recu: bool = False


class PisteNormalisation(Modele):
    """Anomalie ou point de contrôle détecté, avec ses options de retraitement."""

    id: str
    detecteur: str
    type: Literal["anomalie", "controle"]
    famille: Famille | None = None  # None : hors EBITDA (pont de valeur, résultat financier)
    code: str = ""  # « A-01 », attribué dans l'ordre des familles
    niveau: NiveauAlerte
    titre: str
    constat: str  # déclencheur : règle ou constat, avec rubriques et montants
    a_verifier: str  # diligences et questions à poser
    codes_bnb: list[str] = Field(default_factory=list)
    exercices: list[str] = Field(default_factory=list)  # dates ISO concernées
    observations: dict[str, MontantOpt] = Field(default_factory=dict)  # date ISO → rubrique
    reference: MontantOpt = None  # médiane servant de référence (anomalies)
    nature: Nature | None = None
    proposition: dict[str, PropositionExercice] = Field(default_factory=dict)
    localisations: list[Localisation] = Field(default_factory=list)
    serie_publiee: SeriePubliee | None = None
    #: pourquoi le retraitement est suggéré et sur quel fondement (normalisation de l'EBITDA)
    pourquoi: str = ""
    fondements: list[str] = Field(default_factory=list)
    preuves: list[Preuve] = Field(default_factory=list)
    recurrence: str | None = None  # résultat du test P3
    options: list[OptionRetraitement] = Field(default_factory=list)
    option_recommandee: str | None = None
    justification_recommandation: str | None = None
    statut_suggestion: StatutSuggestion = "a_valider"
    materialite: MontantOpt = None  # impact maximal ÷ EBITDA publié de l'exercice
    questions: list[QuestionClient] = Field(default_factory=list)
    modele: str | None = None  # modèle de la bibliothèque proposé (option recommandée)
    modeles_alternatifs: list[str] = Field(default_factory=list)
    lien: Literal["bfr", "poids"] | None = None  # section de la page à consulter
    source: str
    statut: StatutPiste = "a_traiter"
    decision: DecisionPiste | None = None
    retraitements: list[str] = Field(default_factory=list)  # identifiants rattachés

    def option(self, option_id: str | None) -> OptionRetraitement | None:
        return next((o for o in self.options if o.id == option_id), None)


class PointMineur(Modele):
    """Écart sous le seuil de matérialité (P5) : signalé, sans retraitement proposé."""

    piste: str
    famille: Famille | None
    description: str
    montant: MontantOpt
    exercice: str


class RevueFamille(Modele):
    famille: Famille
    libelle: str
    resultat: Literal["anomalie_detectee", "aucune_anomalie", "non_verifiable"]
    commentaire: str


class ControleDonnees(Modele):
    exercice: str
    controle: str
    statut: Literal["ok", "ecart", "non_verifiable"]
    detail: str


class LigneFamille(Modele):
    famille: str  # A à N, ou « saisi » (retraitement sans famille)
    libelle: str
    montant: Montant
    automatique: bool = False


class PontFamillesExercice(Modele):
    """EBITDA publié → retraitements acceptés par famille → EBITDA normalisé (un exercice)."""

    exercice: str
    ebitda_publie: MontantOpt
    lignes: list[LigneFamille] = Field(default_factory=list)
    ebitda_normalise: MontantOpt
    a_valider: list[LigneFamille] = Field(default_factory=list)
    ebitda_avec_a_valider: MontantOpt = None
    pro_forma: list[LigneFamille] = Field(default_factory=list)
    ebitda_avec_pro_forma: MontantOpt = None


class AlerteQoE(Modele):
    type: Literal[
        "ajustements_excessifs", "ebitda_negatif_devenu_positif", "donnees_incompletes",
        "incoherence",
    ]  # fmt: skip
    niveau: NiveauAlerte
    message: str


class AnalyseQoE(Modele):
    """Résultat complet du moteur (GET /dossiers/{id}/analyse → qoe)."""

    niveau_confiance: Literal["eleve", "moyen", "faible"]
    raison_confiance: str
    convention: Literal["pre_ifrs16", "post_ifrs16"]
    base_valeur: str
    controles: list[ControleDonnees] = Field(default_factory=list)
    revue: list[RevueFamille] = Field(default_factory=list)
    points_mineurs: list[PointMineur] = Field(default_factory=list)
    pont: list[PontFamillesExercice] = Field(default_factory=list)
    alertes: list[AlerteQoE] = Field(default_factory=list)
    questions: list[QuestionClient] = Field(default_factory=list)
    recommandations_en_attente: int = 0  # options recommandées chiffrées, non encore décidées

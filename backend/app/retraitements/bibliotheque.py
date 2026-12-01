"""Bibliothèque des normalisations usuelles (page Retraitements).

Source : pratique courante des rapports d'évaluation de PME (normalisation du compte de résultats
ligne à ligne, sur plusieurs années de référence). Chaque modèle préremplit la catégorie, le
niveau dans le pont normatif, le mode de saisie et une justification type, à adapter au dossier.

Modes de saisie :
    ecart       : par exercice, montant comptabilisé et montant normatif (de marché) → l'effet
                  est calculé (charge : comptable − normatif ; produit : normatif − comptable) ;
    neutraliser : par exercice, montant comptabilisé à éliminer (montant normatif = 0) ;
    bilan       : valeur de l'élément au dernier exercice (dette assimilée, actif hors
                  exploitation).
"""

from __future__ import annotations

from typing import Literal

from app.core.types import Modele
from app.models.dossier import CategorieRetraitement, NiveauRetraitement

Mode = Literal["ecart", "neutraliser", "bilan"]


class ModeleNormalisation(Modele):
    id: str
    groupe: str
    libelle: str
    categorie: CategorieRetraitement
    niveau: NiveauRetraitement
    mode: Mode
    nature: Literal["charge", "produit"] | None = None
    impact_fiscal: bool = True
    aide: str
    justification: str
    exemple: str | None = None  # illustration générique


C = CategorieRetraitement
N = NiveauRetraitement

BIBLIOTHEQUE: list[ModeleNormalisation] = [
    # --- Rémunérations et personnel -------------------------------------------------------------
    ModeleNormalisation(
        id="remuneration_dirigeant",
        groupe="Rémunérations et personnel",
        libelle="Rémunération du dirigeant au niveau de marché",
        categorie=C.REMUNERATION_DIRIGEANT,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Remplace la rémunération comptabilisée (salaire, société de management, avantages) "
        "par le coût complet d'un dirigeant de remplacement au prix du marché.",
        justification="Rémunération du management établie à un niveau de marché.",
        exemple="Rémunération du dirigeant portée au coût d'un directeur salarié de marché.",
    ),
    ModeleNormalisation(
        id="frais_personnel",
        groupe="Rémunérations et personnel",
        libelle="Frais de personnel au niveau courant",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Aligne les frais de personnel des années de référence sur l'effectif et les salaires "
        "actuels (embauches ou départs en cours d'année, effectif sous-dimensionné).",
        justification="Frais de personnel établis au niveau de l'effectif actuel.",
        exemple="Frais de personnel établis sur la base du niveau du dernier exercice.",
    ),
    ModeleNormalisation(
        id="aidants_familiaux",
        groupe="Rémunérations et personnel",
        libelle="Collaborateurs familiaux non ou sous-rémunérés",
        categorie=C.REMUNERATION_DIRIGEANT,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Ajoute le coût de marché du travail fourni sans rémunération normale (conjoint, "
        "enfants) qu'un repreneur devrait payer.",
        justification="Coût de marché du travail familial non rémunéré.",
    ),
    ModeleNormalisation(
        id="avantages_nature",
        groupe="Rémunérations et personnel",
        libelle="Avantages de toute nature et frais privés",
        categorie=C.AVANTAGES_NATURE,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="charge",
        aide="Élimine les dépenses privées supportées par la société (véhicules, frais "
        "personnels) qui ne seraient pas supportées après la cession.",
        justification="Frais privés supportés par la société, sans lien avec l'exploitation.",
    ),
    # --- Charges et produits non récurrents ------------------------------------------------------
    ModeleNormalisation(
        id="honoraires_non_recurrents",
        groupe="Charges et produits non récurrents",
        libelle="Honoraires non récurrents (cession, litige, conseil ponctuel)",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="charge",
        aide="Neutralise les honoraires ponctuels : préparation de la cession, litige, mission "
        "de conseil exceptionnelle.",
        justification="Honoraires non récurrents liés à une opération ponctuelle.",
        exemple="Honoraires d'un intermédiaire liés au processus de cession.",
    ),
    ModeleNormalisation(
        id="litiges_sinistres",
        groupe="Charges et produits non récurrents",
        libelle="Litiges, sinistres, restructuration",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="charge",
        aide="Neutralise les charges exceptionnelles non comptabilisées en charges non "
        "récurrentes (66A) : indemnités de litige, sinistre, coûts de réorganisation.",
        justification="Charge exceptionnelle sans caractère récurrent.",
    ),
    ModeleNormalisation(
        id="indemnites_assurance",
        groupe="Charges et produits non récurrents",
        libelle="Indemnités d'assurance",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="produit",
        aide="Neutralise les indemnités perçues à la suite d'un sinistre.",
        justification="Indemnités d'assurance non récurrentes.",
        exemple="Indemnité perçue à la suite d'un sinistre.",
    ),
    ModeleNormalisation(
        id="plus_values_cession",
        groupe="Charges et produits non récurrents",
        libelle="Plus-values sur cession d'immobilisés",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="produit",
        aide="Neutralise les plus-values de cession comptabilisées en autres produits "
        "d'exploitation. Celles publiées en produits non récurrents (76A) sont déjà exclues "
        "automatiquement.",
        justification="Plus-value de cession d'actif, non récurrente.",
        exemple="Plus-value réalisée sur la vente d'un véhicule ou d'un équipement.",
    ),
    ModeleNormalisation(
        id="subsides_ponctuels",
        groupe="Charges et produits non récurrents",
        libelle="Subsides d'exploitation ponctuels",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="produit",
        aide="Neutralise les aides publiques ponctuelles (primes de crise, aides à "
        "l'investissement reconnues en résultat) qui ne se reproduiront pas.",
        justification="Subside d'exploitation sans caractère récurrent.",
        exemple="Prime de crise ou aide ponctuelle comptabilisée en produit d'exploitation.",
    ),
    # --- Parties liées --------------------------------------------------------------------------
    ModeleNormalisation(
        id="loyer_partie_liee",
        groupe="Parties liées",
        libelle="Loyer versé à une partie liée au prix de marché",
        categorie=C.LOYERS_PARTIES_LIEES,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Ramène au prix du marché le loyer payé au dirigeant ou à une société liée "
        "(immeuble d'exploitation détenu à titre privé).",
        justification="Loyer d'une partie liée ramené au prix du marché.",
    ),
    ModeleNormalisation(
        id="mise_a_disposition",
        groupe="Parties liées",
        libelle="Bien mis à disposition gratuitement (loyer de marché)",
        categorie=C.LOYERS_PARTIES_LIEES,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Ajoute le loyer de marché d'un bien utilisé sans contrepartie (montant comptabilisé "
        "nul) et que le repreneur devra louer.",
        justification="Loyer de marché d'un bien mis à disposition sans contrepartie.",
    ),
    ModeleNormalisation(
        id="frais_intragroupe",
        groupe="Parties liées",
        libelle="Frais de gestion intragroupe au prix de marché",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Aligne les management fees facturés par une société liée sur le coût réel des "
        "services rendus.",
        justification="Frais de gestion intragroupe ramenés au prix de marché.",
    ),
    # --- Amortissements et investissements --------------------------------------------------------
    ModeleNormalisation(
        id="amortissements_normatifs",
        groupe="Amortissements et investissements",
        libelle="Amortissements normatifs (investissement annuel moyen)",
        categorie=C.AUTRE,
        niveau=N.AMORTISSEMENTS,
        mode="ecart",
        nature="charge",
        aide="Aligne les amortissements sur l'investissement annuel moyen de maintien. Autre "
        "possibilité : fixer directement les amortissements retenus dans le tableau de "
        "normalisation.",
        justification="Amortissements établis au niveau de l'investissement annuel moyen.",
        exemple="Amortissements alignés sur l'investissement annuel moyen des dernières années.",
    ),
    ModeleNormalisation(
        id="amortissement_goodwill",
        groupe="Amortissements et investissements",
        libelle="Amortissement du fonds de commerce ou du goodwill",
        categorie=C.NON_RECURRENT,
        niveau=N.AMORTISSEMENTS,
        mode="neutraliser",
        nature="charge",
        aide="Neutralise l'amortissement d'un fonds de commerce acquis : charge comptable sans "
        "décaissement ni caractère récurrent.",
        justification="Amortissement du fonds de commerce neutralisé (caractère non récurrent).",
        exemple="Amortissement annuel d'un fonds de commerce acquis.",
    ),
    # --- Résultat financier ----------------------------------------------------------------------
    ModeleNormalisation(
        id="produits_financiers",
        groupe="Résultat financier",
        libelle="Produits financiers non récurrents",
        categorie=C.NON_RECURRENT,
        niveau=N.FINANCIER,
        mode="neutraliser",
        nature="produit",
        aide="Neutralise les produits financiers ponctuels (placements de trésorerie excédentaire "
        "valorisée par ailleurs, plus-values sur titres).",
        justification="Produits financiers sans caractère récurrent.",
        exemple="Produit d'un placement ponctuel de trésorerie.",
    ),
    ModeleNormalisation(
        id="interets_normatifs",
        groupe="Résultat financier",
        libelle="Charges d'intérêts au niveau normatif",
        categorie=C.AUTRE,
        niveau=N.FINANCIER,
        mode="ecart",
        nature="charge",
        aide="Aligne les charges d'intérêts sur l'endettement actuel.",
        justification="Intérêts établis sur la base de l'endettement actuel.",
        exemple="Intérêts établis sur la base de l'endettement du dernier exercice.",
    ),
    # --- Bilan (dernier exercice) ----------------------------------------------------------------
    ModeleNormalisation(
        id="dettes_fiscales_precomptes",
        groupe="Bilan : dette nette ajustée",
        libelle="Impôts et précomptes à payer",
        categorie=C.DETTE_ASSIMILEE,
        niveau=N.BILAN,
        mode="bilan",
        aide="Impôt des sociétés, précompte mobilier (dividende décrété) et précompte "
        "professionnel à payer : décaissements à venir assimilés à de la dette.",
        justification="Dette fiscale à décaisser, assimilée à de l'endettement.",
        exemple="Impôt des sociétés et précompte mobilier à payer à la clôture.",
    ),
    ModeleNormalisation(
        id="autres_dettes",
        groupe="Bilan : dette nette ajustée",
        libelle="Autres dettes non opérationnelles",
        categorie=C.DETTE_ASSIMILEE,
        niveau=N.BILAN,
        mode="bilan",
        aide="Comptes courants d'associés créditeurs, dividendes à payer, dettes envers des "
        "parties liées hors exploitation.",
        justification="Dette non opérationnelle assimilée à de l'endettement.",
        exemple="Compte courant créditeur du dirigeant.",
    ),
    ModeleNormalisation(
        id="creances_hors_exploitation",
        groupe="Bilan : actifs hors exploitation",
        libelle="Créances non opérationnelles",
        categorie=C.HORS_EXPLOITATION,
        niveau=N.BILAN,
        mode="bilan",
        aide="Prêts et créances à long terme, comptes courants débiteurs, autres créances sans "
        "lien avec l'exploitation : ajoutés à la valeur des fonds propres.",
        justification="Créance hors exploitation, ajoutée à la valeur des fonds propres.",
        exemple="Prêt à long terme accordé à une société liée.",
    ),
]


def bibliotheque() -> list[ModeleNormalisation]:
    return list(BIBLIOTHEQUE)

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
        id="remuneration_variable_exceptionnelle",
        groupe="Rémunérations et personnel",
        libelle="Rémunérations variables non récurrentes",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Ramène au niveau habituel les primes ou bonus exceptionnels (prime de cession, "
        "bonus ponctuel) ; à l'inverse, ajoute une rémunération variable normale qui n'aurait "
        "pas été versée.",
        justification="Rémunération variable établie à son niveau récurrent.",
    ),
    ModeleNormalisation(
        id="indemnites_licenciement",
        groupe="Rémunérations et personnel",
        libelle="Indemnités de licenciement, restructuration",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="charge",
        aide="Neutralise les indemnités de rupture et coûts de réorganisation ponctuels. "
        "Pièces : registre du personnel, conventions. Si le poste supprimé a été remplacé, "
        "seule la part non récurrente est neutralisée.",
        justification="Indemnité de rupture ponctuelle, poste non remplacé.",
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
    ModeleNormalisation(
        id="reintegration_non_recurrent",
        groupe="Charges et produits non récurrents",
        libelle="Réintégration d'éléments « non récurrents » qui se répètent",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="produit",
        aide="Les produits et charges non récurrents publiés (76A, 66A) sont exclus "
        "automatiquement. S'ils se répètent chaque année, réintégrer leur part récurrente : "
        "montant comptable = 0 (déjà exclu), montant normatif = part récurrente. Nature "
        "« charge » pour des charges 66A récurrentes.",
        justification="Élément publié en non récurrent mais de nature récurrente.",
    ),
    ModeleNormalisation(
        id="autres_produits_inhabituels",
        groupe="Charges et produits non récurrents",
        libelle="Autres produits d'exploitation inhabituels",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="produit",
        aide="Ramène les autres produits d'exploitation (74) à leur niveau habituel : gain de "
        "litige, refacturation ou produit ponctuel.",
        justification="Autres produits d'exploitation ramenés à leur niveau récurrent.",
    ),
    ModeleNormalisation(
        id="autres_charges_inhabituelles",
        groupe="Charges et produits non récurrents",
        libelle="Autres charges d'exploitation inhabituelles",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Ramène les autres charges d'exploitation (640/8) à leur niveau habituel : "
        "amende, taxe ou charge ponctuelle.",
        justification="Autres charges d'exploitation ramenées à leur niveau récurrent.",
    ),
    ModeleNormalisation(
        id="chiffre_affaires_exceptionnel",
        groupe="Charges et produits non récurrents",
        libelle="Activité exceptionnelle (commande ou événement unique)",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="produit",
        aide="Neutralise la marge réalisée sur un surcroît d'activité qui ne se reproduira pas "
        "(commande unique, événement exceptionnel). Saisir la marge, pas le chiffre "
        "d'affaires. Une année anormalement basse se corrige avec le mode écart.",
        justification="Marge sur une activité exceptionnelle, non reproductible.",
    ),
    ModeleNormalisation(
        id="variation_perimetre",
        groupe="Charges et produits non récurrents",
        libelle="Acquisition ou cession d'activité (pro forma)",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="produit",
        aide="Rend les années de référence comparables : montant comptable = EBITDA de "
        "l'activité inclus dans les comptes, montant normatif = EBITDA pro forma (12 mois "
        "pour une acquisition, 0 pour une activité cédée).",
        justification="EBITDA établi à périmètre constant (pro forma).",
    ),
    ModeleNormalisation(
        id="ajustements_non_comptabilises",
        groupe="Charges et produits non récurrents",
        libelle="Ajustements d'audit non comptabilisés, écritures de clôture",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Ajustements proposés par le réviseur mais non comptabilisés (sous le seuil de "
        "matérialité), régularisations de fin d'exercice, écarts aux règles d'évaluation. "
        "Montant comptable = charge comptabilisée, montant normatif = charge corrigée.",
        justification="Charge corrigée des ajustements non comptabilisés.",
    ),
    ModeleNormalisation(
        id="reclassement_exploitation",
        groupe="Charges et produits non récurrents",
        libelle="Reclassement d'un élément financier en exploitation",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="charge",
        aide="Élément d'exploitation comptabilisé en charges financières (escomptes, "
        "différences de change commerciales) : le porter en exploitation. Ajouter la "
        "contrepartie de signe opposé au niveau « financier » pour ne pas modifier le "
        "résultat net.",
        justification="Élément d'exploitation classé en résultat financier.",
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
    ModeleNormalisation(
        id="reductions_valeur_exceptionnelles",
        groupe="Amortissements et investissements",
        libelle="Réductions de valeur exceptionnelles (stocks, créances)",
        categorie=C.NON_RECURRENT,
        niveau=N.AMORTISSEMENTS,
        mode="ecart",
        nature="charge",
        aide="Ramène les réductions de valeur sur stocks et créances (631/4) à leur niveau "
        "habituel : faillite d'un client important, stock obsolète ponctuel, ou reprise "
        "(montant négatif) qui gonfle le résultat. Sans effet sur l'EBITDA, qui les exclut.",
        justification="Réductions de valeur ramenées à leur niveau récurrent.",
    ),
    ModeleNormalisation(
        id="provisions_inhabituelles",
        groupe="Amortissements et investissements",
        libelle="Provisions et reprises de provisions inhabituelles",
        categorie=C.NON_RECURRENT,
        niveau=N.AMORTISSEMENTS,
        mode="ecart",
        nature="charge",
        aide="Ramène les dotations et reprises de provisions (635/8) à leur niveau habituel : "
        "provision ponctuelle pour litige, reprise d'une provision constituée lors "
        "d'exercices antérieurs. Sans effet sur l'EBITDA, qui les exclut.",
        justification="Provisions ramenées à leur niveau récurrent.",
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
        id="engagement_hors_bilan",
        groupe="Bilan : dette nette ajustée",
        libelle="Engagement hors bilan susceptible d'être appelé",
        categorie=C.DETTE_ASSIMILEE,
        niveau=N.BILAN,
        mode="bilan",
        aide="Garantie donnée pour des tiers ou en faveur des dirigeants, litige probable, "
        "engagement d'achat : montant probable à décaisser, assimilé à de la dette.",
        justification="Engagement hors bilan probable, assimilé à de l'endettement.",
    ),
    # --- Phase 12 : modèles des options du moteur de retraitement --------------------------------
    ModeleNormalisation(
        id="tantiemes_remuneration",
        groupe="Rémunérations et personnel",
        libelle="Rémunération versée en affectation du résultat (695, 696)",
        categorie=C.REMUNERATION_DIRIGEANT,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Tantièmes (695) ou rémunérations aux travailleurs (696) qui remplacent une "
        "rémunération : ils ne passent pas par le compte de résultats et surévaluent "
        "l'EBITDA. Montant comptabilisé = 0, montant normatif = coût à porter en charge.",
        justification="Rémunération versée en affectation du résultat, portée en charge.",
    ),
    ModeleNormalisation(
        id="cout_normatif_reductions_valeur",
        groupe="Charges et produits non récurrents",
        libelle="Coût normatif des pertes sur créances et dépréciations de stocks",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Les réductions de valeur (631/4) sont exclues de l'EBITDA ; si elles sont "
        "structurelles (créances irrécouvrables chaque année), réintégrer un coût normatif "
        "moyen. Montant comptabilisé = 0, montant normatif = coût moyen.",
        justification="Pertes sur créances structurelles réintégrées à leur niveau moyen.",
    ),
    ModeleNormalisation(
        id="production_immobilisee",
        groupe="Charges et produits non récurrents",
        libelle="Production immobilisée non soutenue (72)",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="produit",
        aide="Production immobilisée qui ne correspond pas à des projets identifiables et "
        "rentables : elle gonfle le résultat d'exploitation.",
        justification="Production immobilisée sans projet identifiable, déduite de l'EBITDA.",
    ),
    ModeleNormalisation(
        id="charges_restructuration_activees",
        groupe="Charges et produits non récurrents",
        libelle="Charges de restructuration portées à l'actif (649)",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="produit",
        aide="Le montant négatif de 649 réduit les charges d'exploitation : il est non "
        "récurrent par nature et se neutralise (baisse de l'EBITDA).",
        justification="Charges de restructuration activées (649), non récurrentes.",
    ),
    ModeleNormalisation(
        id="locations_post_ifrs16",
        groupe="Amortissements et investissements",
        libelle="Loyers de location simple et de renting (convention post-IFRS 16)",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="charge",
        aide="Uniquement si les multiples de référence sont post-IFRS 16 : les loyers sont "
        "rajoutés à l'EBITDA et les engagements de location entrent dans la dette nette.",
        justification="Loyers rajoutés pour la cohérence avec des multiples post-IFRS 16.",
    ),
    ModeleNormalisation(
        id="cut_off",
        groupe="Charges et produits non récurrents",
        libelle="Reclassement dans l'exercice économique (cut-off)",
        categorie=C.AUTRE,
        niveau=N.EXPLOITATION,
        mode="ecart",
        nature="charge",
        aide="Produit ou charge comptabilisé dans le mauvais exercice (factures à établir ou à "
        "recevoir, comptes de régularisation) : reclassé dans l'exercice concerné.",
        justification="Élément reclassé dans son exercice économique.",
    ),
    ModeleNormalisation(
        id="activite_arretee",
        groupe="Charges et produits non récurrents",
        libelle="Contribution d'une activité arrêtée ou cédée",
        categorie=C.NON_RECURRENT,
        niveau=N.EXPLOITATION,
        mode="neutraliser",
        nature="produit",
        aide="Retire la contribution à l'EBITDA d'une activité arrêtée ou cédée (positive ou "
        "négative), pour que les exercices soient comparables au périmètre actuel.",
        justification="Contribution d'une activité qui ne fait plus partie du périmètre.",
    ),
    ModeleNormalisation(
        id="immeuble_hors_exploitation",
        groupe="Bilan : actifs hors exploitation",
        libelle="Immeuble hors exploitation (valeur de marché)",
        categorie=C.HORS_EXPLOITATION,
        niveau=N.BILAN,
        mode="bilan",
        aide="Immeuble non utilisé pour l'exploitation : valeur de marché nette de la "
        "fiscalité latente, ajoutée à la valeur des fonds propres. Un immeuble utilisé ne "
        "peut être traité ainsi que si un loyer de marché est porté en charge dans l'EBITDA "
        "normatif (modèle « bien mis à disposition »).",
        justification="Immeuble hors exploitation valorisé séparément.",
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

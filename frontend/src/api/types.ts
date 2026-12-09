/** Types des réponses de l'API. Les montants et taux sont des CHAÎNES décimales. */

export type MontantStr = string;

export type Objet =
  | "cession_100"
  | "minoritaire"
  | "succession_donation"
  | "apport"
  | "litige"
  | "levee_de_fonds"
  | "restructuration";
export type Profil =
  | "holding"
  | "immobiliere"
  | "pme_operationnelle"
  | "croissance"
  | "difficulte";
export type Region = "bruxelles" | "wallonie" | "flandre";

export interface Societe {
  denomination: string;
  bce: string | null;
  forme_juridique: string | null;
  nace_bel: string | null;
  siege: string | null;
  region: Region | null;
}

export interface Contexte {
  date_evaluation: string | null;
  objet: Objet | null;
  profil: Profil | null;
  quote_part_evaluee: MontantStr;
  nombre_actions: number | null;
  secteur_reference?: string | null;
  prereglage?: Prereglage | null;
  nom_code?: string | null;
  /** base de valeur : marché (acquéreur financier, hors synergies) ou acquéreur déterminé */
  base_valeur?: "marche" | "acquereur_determine";
  /** convention des multiples de référence (IFRS 16) */
  convention_multiples?: "pre_ifrs16" | "post_ifrs16";
  /** traitement de l'immobilier dans l'évaluation */
  traitement_immobilier?: "exploitation" | "hors_exploitation";
}

export interface Dossier {
  id: number;
  societe: Societe;
  contexte: Contexte;
  exercices: unknown[];
  normalisation?: ParametresNormalisation;
  pont_titres?: ParametresPont;
  cree_le: string | null;
  modifie_le: string | null;
}

export interface DossierResume {
  id: number;
  denomination: string;
  bce: string | null;
  forme_juridique: string | null;
  date_evaluation: string | null;
  objet: Objet | null;
  profil: Profil | null;
  nombre_exercices: number;
  modifie_le: string;
  archive_le?: string | null;
}

export interface DossierCreation {
  societe: Partial<Societe> & { denomination: string };
  contexte?: Partial<Contexte>;
}

export interface Sante {
  statut: string;
  version_parametres: string;
  llm_disponible: boolean;
  nombre_codes_bnb: number;
  nombre_methodes: number;
}

// --- Import et validation ---------------------------------------------------------------------
export type NiveauAlerte = "info" | "attention" | "critique";

export interface Alerte {
  code: string;
  niveau: NiveauAlerte;
  message: string;
}

export type TypeSource =
  | "xbrl"
  | "csv"
  | "excel"
  | "pdf"
  | "ocr"
  | "llm"
  | "balance"
  | "document_comptable"
  | "saisie"
  | "hypothese"
  | "calcul";

export interface Source {
  type: TypeSource;
  fichier: string | null;
  page: number | null;
  bbox: [MontantStr, MontantStr, MontantStr, MontantStr] | null;
  code_bnb: string | null;
  exercice: string | null;
  texte_brut: string | null;
  precision: MontantStr | null;
  detail: string | null;
}

export interface MetadonneesDepot {
  reference: string | null;
  bce: string | null;
  denomination: string | null;
  forme_juridique: string | null;
  code_modele: string | null;
  schema_comptes: "complet" | "abrege" | "micro" | null;
  langue: string | null;
  date_assemblee: string | null;
  version_taxonomie: string | null;
}

export interface ActionExercice {
  date_cloture: string;
  action:
    | "cree"
    | "remplace"
    | "complete"
    | "ignore_verrouille"
    | "ignore_moins_fiable";
  comparatif: boolean;
  lignes: number;
  duree_mois: number | null;
}

export interface EcartComparatif {
  code: string;
  valeur_depot_precedent: MontantStr | null;
  valeur_comparatif: MontantStr | null;
  ecart: MontantStr | null;
  arrondi: boolean;
}

export interface RapportImport {
  fichier_id: number;
  nom: string;
  format:
    | "xbrl"
    | "csv"
    | "excel"
    | "pdf"
    | "pdf_comptable"
    | "balance"
    | "inconnu";
  deja_importe: boolean;
  metadonnees: MetadonneesDepot;
  exercices: ActionExercice[];
  alertes: Alerte[];
  ecarts_comparatifs: Record<string, EcartComparatif[]>;
}

export interface ResultatImports {
  rapports: RapportImport[];
  erreurs: { nom: string; erreur: string }[];
}

export interface FichierImport {
  id: number;
  nom: string;
  format: string;
  taille: number;
  importe_le: string;
  pages: number | null;
  rapport: RapportImport | null;
}

export interface PageInfo {
  numero: number;
  largeur: MontantStr;
  hauteur: MontantStr;
}

export interface LigneVue {
  code: string;
  libelle: string | null;
  section: string | null;
  valeur: MontantStr | null;
  valeur_origine: MontantStr | null;
  statut: "extrait" | "corrige" | "saisi";
  confiance: MontantStr;
  douteuse: boolean;
  source: Source;
  commentaire: string | null;
}

export interface ResultatIdentite {
  id: string;
  description: string;
  total: string;
  valeur_publiee: MontantStr | null;
  valeur_calculee: MontantStr | null;
  ecart: MontantStr | null;
  tolerance: MontantStr | null;
  conforme: boolean;
  codes: string[];
}

export interface ExerciceVue {
  date_debut: string | null;
  date_cloture: string;
  duree_mois: number;
  schema_comptes: "complet" | "abrege" | "micro" | null;
  code_modele: string | null;
  verrouille: boolean;
  comparatif: boolean;
  reference_depot: string | null;
  fichier_id: number | null;
  fichier_nom: string | null;
  fichier_format: string | null;
  lignes: LigneVue[];
  controles: ResultatIdentite[];
  codes_manquants: string[];
}

// --- Analyse (phase 3) ------------------------------------------------------------------------
export interface Calcul {
  valeur: MontantStr | null;
  formule: string;
  entrees: Record<string, MontantStr | null>;
  notes: string[];
}

export type Couleur = "vert" | "orange" | "rouge";

export interface SerieRatio {
  id: string;
  libelle: string;
  famille: string;
  formule: string;
  codes: string[];
  interpretation: string;
  seuil: string | null;
  source: string;
  unite:
    | "pourcentage"
    | "multiple"
    | "jours"
    | "euros"
    | "annees"
    | "score"
    | "euros_etp";
  sens: string | null;
  valeurs: { date_cloture: string; calcul: Calcul; couleur: Couleur | null }[];
  tendance: "hausse" | "baisse" | "stable" | null;
}

export type NiveauRetraitement =
  | "exploitation"
  | "amortissements"
  | "financier"
  | "bilan";
export type CategorieRetraitement =
  | "remuneration_dirigeant"
  | "avantages_nature"
  | "loyers_parties_liees"
  | "non_recurrent"
  | "hors_exploitation"
  | "bfr_normatif"
  | "dette_assimilee"
  | "impot_normatif"
  | "autre";

export interface Retraitement {
  id: string | null;
  exercice: string;
  categorie: CategorieRetraitement;
  niveau: NiveauRetraitement | null;
  libelle: string;
  code_bnb: string | null;
  montant: MontantStr;
  impact_fiscal: boolean;
  justification: string;
  nature?: NatureAjustement | null;
  valeur_comptable?: MontantStr | null;
  valeur_normative?: MontantStr | null;
  modele?: string | null;
  /** alerte de normalisation à l'origine du retraitement */
  piste?: string | null;
  /** origine (analyse « quality of earnings ») : direction ou analyste */
  origine?: OrigineAjustement | null;
  piece_justificative?: string | null;
  /** option du moteur de retraitement acceptée (supprimé si l'alerte est rouverte) */
  option?: string | null;
}

export type OrigineAjustement = "direction" | "analyste";

export interface DecisionPiste {
  statut: "ecartee" | "verifiee";
  justification: string;
  le: string | null;
  /** option « ne pas retraiter » acceptée (moteur de retraitement) */
  option?: string | null;
}

export interface PropositionExercice {
  valeur_comptable: MontantStr | null;
  valeur_normative: MontantStr | null;
  effet: MontantStr | null;
}

export type StatutPiste =
  | "a_traiter"
  | "retraitee"
  | "ecartee"
  | "verifiee"
  | "automatique";

export type FamilleQoE =
  | "A"
  | "B"
  | "C"
  | "D"
  | "E"
  | "F"
  | "G"
  | "H"
  | "I"
  | "J"
  | "K"
  | "L"
  | "M"
  | "N";
export type Defendabilite = "A" | "B" | "C" | "D";
export type StatutSuggestion =
  | "recommande"
  | "a_valider"
  | "information_requise"
  | "deconseille"
  | "automatique";

/** Où trouver le chiffre dans les comptes déposés. */
export interface Localisation {
  exercice: string;
  code: string;
  libelle: string;
  emplacement: string;
  montant: MontantStr | null;
}

/** Montants de la rubrique concernée, reportés dans l'éditeur pour chaque exercice. */
export interface SeriePubliee {
  code: string | null;
  libelle: string;
  emplacement: string;
  source: "comptes" | "questionnaire";
  valeurs: Record<string, MontantStr | null>;
}

/** Option de retraitement proposée par le moteur (au moins deux par anomalie). */
export interface OptionRetraitement {
  id: string;
  libelle: string;
  methode_calcul: string;
  montants: Record<string, MontantStr | null>;
  proposition: Record<string, PropositionExercice>;
  nature: NatureAjustement | null;
  sens: "hausse_ebitda" | "baisse_ebitda" | "neutre";
  defendabilite: Defendabilite;
  avantages: string;
  risques: string;
  contrepartie: string | null;
  hypotheses: string[];
  modele: string | null;
  niveau: NiveauRetraitement;
  pro_forma: boolean;
  ne_pas_retraiter: boolean;
}

export interface RechercheSuggeree {
  objet: string;
  sites: string[];
  consigne: string;
}

export interface QuestionClient {
  priorite: number;
  piste: string;
  code: string;
  question: string;
  document: string;
  impact: "eleve" | "moyen" | "faible";
  recherche: RechercheSuggeree | null;
  /** identifiant de base (réponses libres du questionnaire) */
  cle?: string;
  /** ce que montrent les comptes (chiffres et rubriques d'origine) */
  constat?: string | null;
  localisations?: Localisation[];
  repondue?: boolean;
  reponse?: string | null;
  document_recu?: boolean;
}

/** Questionnaire client (phase 13), non contraignant. Montants en chaîne. */
export interface Dirigeant {
  fonction: string;
  statut: "salarie" | "mandataire" | "societe_management";
  temps_consacre: MontantStr | null;
  actionnaire_passif: boolean;
  cout_total: Record<string, MontantStr>;
  remuneration_marche_brute: MontantStr | null;
  source_marche: string | null;
  compte: string | null;
}

export interface ReponseQuestion {
  texte: string;
  document_recu: boolean;
}

/** Paramètre de marché publié par une source (phase 16). */
export interface PropositionMarche {
  cle: string;
  libelle: string;
  valeur_actuelle: MontantStr | null;
  source_actuelle: string | null;
  valeur_proposee: MontantStr | null;
  periode: string | null;
  date_source: string | null;
  source: string | null;
  lien: string | null;
  avertissement: string | null;
  erreur: string | null;
}

export interface ParametreAVerifier {
  cle: string;
  description: string;
  valeur: MontantStr | null;
  date_valeur: string | null;
  source: string;
  lien: string;
  motif: string;
}

export interface PropositionsMarche {
  date_reference: string;
  date_evaluation: boolean;
  propositions: PropositionMarche[];
  a_verifier: ParametreAVerifier[];
}

/** Société à patrimoine important (phase 16). */
/** Valeur de marché de l'immobilier et du mobilier dans l'actif net corrigé (M2). */
export type PreuveValeur =
  | "expertise_independante"
  | "estimation_societe"
  | "estimation_analyste";

export interface LigneValeurMarche {
  code: string;
  libelle: string;
  categorie: "immobilier" | "mobilier" | "mixte";
  valeur_comptable: string;
  taux_amortissement: string | null;
  valeur_marche: string | null;
  source: string | null;
  preuve: PreuveValeur | null;
  demande: string;
}

export interface ValeursMarche {
  methode_patrimoniale_retenue: boolean;
  instances: string[];
  lignes: LigneValeurMarche[];
  plus_value: string;
  manquantes: number;
}

export interface SaisieValeurMarche {
  code: string;
  valeur_marche: string | null;
  source: string | null;
  preuve: PreuveValeur | null;
}

export interface ProfilPatrimonial {
  detecte: boolean;
  methode_patrimoniale_retenue?: boolean;
  signaux: { code: string; constat: string }[];
  expertise_recommandee: boolean;
  recommandation: string | null;
}

/** Résultat de la suppression d'un fichier importé. */
export interface SuppressionImport {
  fichier: string;
  exercices_recalcules: string[];
  exercices_supprimes: string[];
  alertes: Alerte[];
}

/** Information comptable absente des documents importés (phase 14). */
export interface DonneeManquante {
  id: string;
  categorie: "exercices" | "etats" | "rubriques" | "actualite" | "documents";
  exercices: string[];
  libelle: string;
  impact: string;
  document: string;
  question: string;
  priorite: "eleve" | "moyen" | "faible";
  localisations: Localisation[];
  incluse: boolean;
  repondue: boolean;
}

export interface Questionnaire {
  dirigeants: Dirigeant[];
  dirigeants_piece: boolean;
  locaux: "proprietaire" | "location_tiers" | "location_partie_liee" | null;
  surface_m2: MontantStr | null;
  loyer_partie_liee: Record<string, MontantStr>;
  loyer_piece: boolean;
  frais_groupe: Record<string, MontantStr>;
  frais_groupe_service_reel: boolean | null;
  frais_groupe_piece: boolean;
  depenses_privees: Record<string, MontantStr>;
  depenses_privees_piece: boolean;
  depenses_non_admises: Record<string, MontantStr>;
  subsides: "recurrents" | "ponctuels" | "mixtes" | null;
  part_cinq_clients: MontantStr | null;
  reponses: Record<string, ReponseQuestion>;
  /** informations comptables manquantes ajoutées aux questions (écran Import) */
  demandes_comptables?: string[];
  contact_email: string | null;
  mis_a_jour_le?: string | null;
}

export interface BrouillonCourriel {
  destinataire: string | null;
  objet: string;
  corps: string;
  questions: number;
  documents: number;
}

/** Anomalie ou point de contrôle (GET /dossiers/{id}/analyse → pistes). */
export interface PisteNormalisation {
  id: string;
  detecteur: string;
  type: "anomalie" | "controle";
  famille: FamilleQoE | null;
  code: string;
  localisations: Localisation[];
  serie_publiee?: SeriePubliee | null;
  /** pourquoi le retraitement est suggéré, et sur quel fondement */
  pourquoi?: string;
  fondements?: string[];
  preuves: string[];
  recurrence: string | null;
  options: OptionRetraitement[];
  option_recommandee: string | null;
  justification_recommandation: string | null;
  statut_suggestion: StatutSuggestion;
  materialite: MontantStr | null;
  questions: QuestionClient[];
  niveau: NiveauAlerte;
  titre: string;
  constat: string;
  a_verifier: string;
  codes_bnb: string[];
  exercices: string[];
  observations: Record<string, MontantStr | null>;
  reference: MontantStr | null;
  nature: NatureAjustement | null;
  proposition: Record<string, PropositionExercice>;
  modele: string | null;
  modeles_alternatifs: string[];
  lien: "bfr" | "poids" | null;
  source: string;
  statut: StatutPiste;
  decision: DecisionPiste | null;
  retraitements: string[];
}

export interface PointMineur {
  piste: string;
  famille: FamilleQoE | null;
  description: string;
  montant: MontantStr | null;
  exercice: string;
}

export interface RevueFamille {
  famille: FamilleQoE;
  libelle: string;
  resultat: "anomalie_detectee" | "aucune_anomalie" | "non_verifiable";
  commentaire: string;
}

export interface ControleDonnees {
  exercice: string;
  controle: string;
  statut: "ok" | "ecart" | "non_verifiable";
  detail: string;
}

export interface LigneFamille {
  famille: string;
  libelle: string;
  montant: MontantStr;
  automatique: boolean;
}

/** EBITDA publié → retraitements acceptés par famille → EBITDA normalisé (un exercice). */
export interface PontFamillesExercice {
  exercice: string;
  ebitda_publie: MontantStr | null;
  lignes: LigneFamille[];
  ebitda_normalise: MontantStr | null;
  a_valider: LigneFamille[];
  ebitda_avec_a_valider: MontantStr | null;
  pro_forma: LigneFamille[];
  ebitda_avec_pro_forma: MontantStr | null;
}

export interface AlerteQoE {
  type:
    | "ajustements_excessifs"
    | "ebitda_negatif_devenu_positif"
    | "donnees_incompletes"
    | "incoherence";
  niveau: NiveauAlerte;
  message: string;
}

/** Moteur de retraitement de l'EBITDA (GET /dossiers/{id}/analyse → qoe). */
export interface AnalyseQoE {
  niveau_confiance: "eleve" | "moyen" | "faible";
  raison_confiance: string;
  convention: "pre_ifrs16" | "post_ifrs16";
  base_valeur: string;
  controles: ControleDonnees[];
  revue: RevueFamille[];
  points_mineurs: PointMineur[];
  pont: PontFamillesExercice[];
  alertes: AlerteQoE[];
  questions: QuestionClient[];
  recommandations_en_attente: number;
}

export interface ResultatAcceptations {
  acceptees: string[];
  retraitements: number;
  ignorees: string[];
}

export type NatureAjustement = "charge" | "produit";
export type ModeNormalisation = "ecart" | "neutraliser" | "bilan";

/** Modèle de la bibliothèque des normalisations (GET /referentiel/normalisations). */
export interface ModeleNormalisation {
  id: string;
  groupe: string;
  libelle: string;
  categorie: CategorieRetraitement;
  niveau: NiveauRetraitement;
  mode: ModeNormalisation;
  nature: NatureAjustement | null;
  impact_fiscal: boolean;
  aide: string;
  justification: string;
  exemple: string | null;
}

export type CleAgregatSaisissable =
  | "chiffre_affaires"
  | "activite"
  | "ebitda"
  | "amortissements"
  | "resultat_financier"
  | "capex"
  | "variation_bfr";

export interface ValeurRetenue {
  valeur: MontantStr;
  justification: string;
}

export type BaseEvaluation = "moyenne_ponderee" | "dernier_exercice";

/** Paramètres de normalisation pluriannuelle du dossier (PUT /dossiers/{id}/normalisation). */
export interface ParametresNormalisation {
  poids: Record<string, MontantStr>;
  /** méthodes de rendement (rendement, praticiens, rente de goodwill, DCF) */
  base_evaluation: BaseEvaluation;
  /** méthodes de multiples (comparables, transactions, capacité de reprise) */
  base_multiples?: BaseEvaluation;
  valeurs_retenues: Partial<Record<CleAgregatSaisissable, ValeurRetenue>>;
}

export interface LigneNormalisee {
  cle: string;
  libelle: string;
  valeurs: Record<string, MontantStr | null>;
  moyenne: Calcul;
  manuelle: ValeurRetenue | null;
  retenue: Calcul;
  saisissable: boolean;
  derivee: boolean;
}

export interface LigneMoyenne {
  cle: string;
  libelle: string;
  niveau: NiveauRetraitement | null;
  automatique: boolean;
  valeurs: Record<string, MontantStr | null>;
  moyenne: Calcul;
}

/** Base d'EBITDA recommandée (moyenne simple si stable, pondérée sinon) et sa justification. */
export interface RecommandationBase {
  methode: "moyenne_simple" | "moyenne_ponderee";
  justification: string;
  ecart_max: MontantStr | null;
  seuil: MontantStr;
  appliquee: boolean;
}

export interface NormalisationRetenue {
  poids: Record<string, MontantStr>;
  poids_par_defaut: boolean;
  base_evaluation: BaseEvaluation;
  base_multiples?: BaseEvaluation;
  recommandation?: RecommandationBase | null;
  lignes: LigneNormalisee[];
  detail: LigneMoyenne[];
  alertes: Alerte[];
}

export interface LignePont {
  libelle: string;
  montant: MontantStr | null;
  niveau: NiveauRetraitement;
  automatique: boolean;
  code_bnb: string | null;
  retraitement_id: string | null;
  justification: string | null;
  impact_fiscal: boolean;
}

export interface PontExercice {
  date_cloture: string;
  ebitda_comptable: Calcul;
  lignes: LignePont[];
  ebitda_normatif: Calcul;
  amortissements_et_provisions: Calcul;
  ebit_normatif: Calcul;
  resultat_financier_normatif: Calcul;
  resultat_avant_impot_normatif: Calcul;
  impot_normatif: Calcul;
  resultat_net_normatif: Calcul;
  capex: Calcul;
  variation_bfr: Calcul;
  fcf_normatif: Calcul;
}

export interface ElementBilan {
  libelle: string;
  montant: MontantStr | null;
  code_bnb: string | null;
  automatique: boolean;
  retraitement_id: string | null;
  justification: string | null;
}

/** Dette assimilée proposée (phase 15) : à vérifier, incluse ou écartée par l'analyste. */
export interface PropositionPont {
  id: string;
  libelle: string;
  code_bnb: string | null;
  montant_propose: MontantStr | null;
  motif: string;
  statut: "a_verifier" | "inclus" | "ecarte";
  montant_retenu: MontantStr | null;
  justification: string | null;
}

export interface DecisionPont {
  statut: "inclus" | "ecarte";
  montant?: MontantStr | null;
  justification: string;
}

export interface ParametresPont {
  jours_tresorerie_minimale: MontantStr | null;
  justification_tresorerie: string | null;
  decisions: Record<string, DecisionPont>;
}

/** Sensibilité de la valeur des titres, un paramètre à la fois. */
export interface LigneSensibilite {
  id: string;
  libelle: string;
  variation: string;
  parametre: string | null;
  valeur_moins: MontantStr | null;
  valeur_plus: MontantStr | null;
  amplitude: MontantStr | null;
  motif: string | null;
}

export interface Sensibilite {
  reference: MontantStr | null;
  lignes: LigneSensibilite[];
}

export interface SyntheseNormative {
  taux_impot: {
    normal: MontantStr;
    reduit: MontantStr;
    tranche: MontantStr;
    regime_pme: boolean;
  };
  ponts: PontExercice[];
  date_reference: string | null;
  dette_financiere_nette: Calcul | null;
  /** trésorerie d'exploitation laissée dans la société (phase 15) */
  tresorerie_minimale?: Calcul | null;
  dettes_assimilees: ElementBilan[];
  propositions_pont?: PropositionPont[];
  dette_nette_ajustee: Calcul | null;
  actifs_hors_exploitation: ElementBilan[];
  pistes_hors_exploitation: ElementBilan[];
  total_hors_exploitation: Calcul | null;
  bfr: Calcul | null;
  bfr_normatif: Calcul | null;
  ecart_bfr: Calcul | null;
  bfr_historique: PointBfr[];
  bfr_reference_jours: Calcul | null;
  seuil_anomalie_bfr: MontantStr | null;
  bfr_saisie_requise: boolean;
  bfr_proposition: MontantStr | null;
  alertes: Alerte[];
}

/** BFR d'un exercice comparé à la référence historique (médiane en jours d'activité). */
export interface PointBfr {
  date_cloture: string;
  bfr: MontantStr | null;
  activite: MontantStr | null;
  jours: MontantStr | null;
  ecart_relatif: MontantStr | null;
  anomalie: boolean;
}

export interface ControlesExercice {
  date_cloture: string;
  identites: ResultatIdentite[];
  actif_net: Calcul | null;
  marge_distribuable: Calcul | null;
  variation_capitaux_propres: Calcul | null;
  alertes: Alerte[];
}

export interface HypotheseEffective {
  cle: string;
  valeur: MontantStr | null;
  source: string;
  surchargee: boolean;
  a_verifier: boolean;
}

export interface Analyse {
  exercices: {
    date_cloture: string;
    duree_mois: number;
    schema_comptes: "complet" | "abrege" | "micro" | null;
    comparatif: boolean;
    verrouille: boolean;
  }[];
  agregats: Record<string, Record<string, Calcul>>;
  controles: ControlesExercice[];
  normatif: SyntheseNormative | null;
  normalisation?: NormalisationRetenue | null;
  pistes?: PisteNormalisation[];
  qoe?: AnalyseQoE | null;
  donnees_manquantes?: DonneeManquante[];
  patrimoine?: ProfilPatrimonial;
  ratios: SerieRatio[];
  hypotheses: Record<string, HypotheseEffective>;
  alertes: Alerte[];
}

// --- Phase 4 : moteur de méthodes ----------------------------------------------------------

export type Prereglage =
  | "patrimonial"
  | "holding_immobiliere"
  | "pme_operationnelle"
  | "croissance"
  | "difficulte"
  | "minoritaire"
  | "personnalise";
export type Famille =
  | "patrimoniale"
  | "rendement"
  | "flux"
  | "marche"
  | "mixte"
  | "acheteur"
  | "fiscale";
export type NiveauPertinence = "recommandee" | "possible" | "deconseillee";
export type UniteMethode =
  | "euros"
  | "pourcentage"
  | "multiple"
  | "jours"
  | "annees";

export interface MethodeConfig {
  instance: string;
  methode_id: string;
  active: boolean;
  poids: MontantStr;
  parametres: Record<string, unknown>;
  justification_exclusion: string | null;
}

export interface EntreeCatalogue {
  methode_id: string;
  nom: string;
  famille: Famille;
  description: string;
  dependances: string[];
  implementee: boolean;
  phase: number | null;
  prerequis: {
    disponible: boolean;
    donnees_manquantes: string[];
    lien_champ: string | null;
  } | null;
  pertinence: { niveau: NiveauPertinence; raison: string } | null;
  parametres_defaut: Record<string, unknown>;
}

export interface EtapeMethode extends Calcul {
  id: string;
  libelle: string;
  unite: UniteMethode;
}

export interface LigneTableau {
  libelle: string;
  valeurs: (MontantStr | null)[];
  detail: string | null;
  total: boolean;
}

export interface Tableau {
  id: string;
  titre: string;
  colonnes: string[];
  lignes: LigneTableau[];
  unite: UniteMethode;
  unites: UniteMethode[] | null;
  note: string | null;
}

export interface RatioCle {
  id: string;
  libelle: string;
  valeur: MontantStr | null;
  unite: UniteMethode;
  interpretation: string | null;
}

export interface MethodResult {
  instance: string;
  methode_id: string;
  nom: string;
  famille: Famille;
  basse: MontantStr | null;
  centrale: MontantStr | null;
  haute: MontantStr | null;
  etapes: EtapeMethode[];
  tableaux: Tableau[];
  ratios_cles: RatioCle[];
  alertes: Alerte[];
  intermediaire: boolean;
  active: boolean;
  poids: MontantStr | null;
  poids_normalise: MontantStr | null;
}

export interface Evaluation {
  catalogue: EntreeCatalogue[];
  configs: MethodeConfig[];
  configs_enregistrees: boolean;
  prereglage: Prereglage | null;
  prereglage_propose: Prereglage;
  resultats: MethodResult[];
  alertes: Alerte[];
}

export interface Secteur {
  secteur: string;
  nombre_societes: number | null;
  beta: MontantStr | null;
  dette_sur_fonds_propres: MontantStr | null;
  taux_impot_effectif: MontantStr | null;
  beta_desendette: MontantStr | null;
  beta_desendette_hors_tresorerie: MontantStr | null;
  ev_ebitda: MontantStr | null;
  ev_ebit: MontantStr | null;
}

export interface ReferentielSecteurs {
  source: string;
  date_mise_a_jour: string | null;
  secteurs: Secteur[];
}

// --- Phase 6 : synthèse -----------------------------------------------------------------------

export interface FourchetteValeur {
  basse: MontantStr | null;
  centrale: MontantStr | null;
  haute: MontantStr | null;
}

export interface LigneSynthese extends FourchetteValeur {
  instance: string;
  methode_id: string;
  nom: string;
  famille: Famille;
  poids: MontantStr;
  facteur_contexte: MontantStr;
  motif_facteur: string;
  facteur_applique: boolean;
  facteur_propose: boolean;
  facteur_saisi: boolean;
  renvoi: string | null;
}

export type ContexteSynthese = "controle" | "minoritaire";

export interface ResultatSynthese {
  contexte: ContexteSynthese;
  motif_contexte: string;
  contexte_propose: ContexteSynthese;
  contexte_saisi: boolean;
  quote_part: MontantStr;
  nombre_actions: number | null;
  lignes: LigneSynthese[];
  valeur_100: FourchetteValeur;
  valeur_quote_part: FourchetteValeur;
  valeur_par_action: FourchetteValeur;
  etapes: Calcul[];
  ecarts: {
    instance_a: string;
    instance_b: string;
    ecart: MontantStr;
    causes: string;
  }[];
  seuil_ecart: MontantStr;
  alertes: Alerte[];
}

/** Immeuble utilisé par la société, propriété du dirigeant (valorisé à part). */
export interface ImmeubleDirigeant {
  present: boolean;
  proprietaire: "dirigeant" | "societe_liee";
  description: string | null;
  cede_avec_la_societe: boolean;
  surface_m2: MontantStr | null;
  loyer_marche_annuel: MontantStr | null;
  source_loyer: string | null;
  valeur_expertise: MontantStr | null;
  source_expertise: string | null;
  date_expertise: string | null;
  taux_rendement: MontantStr | null;
  source_taux: string | null;
}

export interface ValeurImmeuble {
  methode:
    | "expertise"
    | "capitalisation"
    | "expertise_et_capitalisation"
    | null;
  valeur: FourchetteValeur;
  loyer_marche: Calcul | null;
  etapes: Calcul[];
  cede: boolean;
  description: string | null;
  alertes: Alerte[];
}

export interface EnsembleCede {
  titres: FourchetteValeur;
  immeuble: FourchetteValeur;
  total: FourchetteValeur;
}

export interface SyntheseSortie {
  synthese: ResultatSynthese;
  immeuble?: ValeurImmeuble | null;
  ensemble?: EnsembleCede | null;
  justification_ponderation: string | null;
  commentaire: string | null;
  contexte_retenu: ContexteSynthese | null;
  facteurs_appliques: Record<string, boolean>;
  trame_commentaire: string;
  llm_disponible: boolean;
}

export interface VersionDossier {
  id: number;
  horodatage: string;
  libelle: string;
  resume: {
    basse: MontantStr | null;
    centrale: MontantStr | null;
    haute: MontantStr | null;
    contexte: ContexteSynthese | null;
    methodes: string[];
  };
}

export interface Emetteur {
  societe: string;
  nom: string | null;
  fonction: string | null;
  email: string | null;
  telephone: string | null;
}

/** Repères de transmission de PME wallonnes (GET /referentiel/marche-wallon). */
export interface ReperesMarcheWallon {
  source: string;
  annee: number;
  multiple_moyen: MontantStr;
  multiple_vlerick_belgique: MontantStr;
  par_tranche: {
    tranche: string;
    m2022: MontantStr;
    m2023: MontantStr;
    m2024: MontantStr;
  }[];
  par_secteur: { secteur: string; multiple: MontantStr }[];
  effort_propre: { type_acquereur: string; part: MontantStr }[];
  apport_recommande_banques: string;
  part_credit_vendeur: MontantStr;
  part_earn_out: MontantStr;
}

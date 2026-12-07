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
export type Profil = "holding" | "immobiliere" | "pme_operationnelle" | "croissance" | "difficulte";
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
}

export interface Dossier {
  id: number;
  societe: Societe;
  contexte: Contexte;
  exercices: unknown[];
  normalisation?: ParametresNormalisation;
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

export type TypeSource = "xbrl" | "csv" | "excel" | "pdf" | "ocr" | "llm" | "balance" | "saisie" | "hypothese" | "calcul";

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
  action: "cree" | "remplace" | "complete" | "ignore_verrouille" | "ignore_moins_fiable";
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
  format: "xbrl" | "csv" | "excel" | "pdf" | "balance" | "inconnu";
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
  unite: "pourcentage" | "multiple" | "jours" | "euros" | "annees" | "score" | "euros_etp";
  sens: string | null;
  valeurs: { date_cloture: string; calcul: Calcul; couleur: Couleur | null }[];
  tendance: "hausse" | "baisse" | "stable" | null;
}

export type NiveauRetraitement = "exploitation" | "amortissements" | "financier" | "bilan";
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
}

export type OrigineAjustement = "direction" | "analyste";

export interface DecisionPiste {
  statut: "ecartee" | "verifiee";
  justification: string;
  le: string | null;
}

export interface PropositionExercice {
  valeur_comptable: MontantStr | null;
  valeur_normative: MontantStr | null;
  effet: MontantStr | null;
}

export type StatutPiste = "a_traiter" | "retraitee" | "ecartee" | "verifiee";

/** Alerte de normalisation (retraitement à envisager), GET /dossiers/{id}/analyse → pistes. */
export interface PisteNormalisation {
  id: string;
  detecteur: string;
  type: "anomalie" | "controle";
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
  base_evaluation: BaseEvaluation;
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

export interface NormalisationRetenue {
  poids: Record<string, MontantStr>;
  poids_par_defaut: boolean;
  base_evaluation: BaseEvaluation;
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

export interface SyntheseNormative {
  taux_impot: { normal: MontantStr; reduit: MontantStr; tranche: MontantStr; regime_pme: boolean };
  ponts: PontExercice[];
  date_reference: string | null;
  dette_financiere_nette: Calcul | null;
  dettes_assimilees: ElementBilan[];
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
  ratios: SerieRatio[];
  hypotheses: Record<string, HypotheseEffective>;
  alertes: Alerte[];
}

// --- Phase 4 : moteur de méthodes ----------------------------------------------------------

export type Prereglage =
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
export type UniteMethode = "euros" | "pourcentage" | "multiple" | "jours" | "annees";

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
  prerequis: { disponible: boolean; donnees_manquantes: string[]; lien_champ: string | null } | null;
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
  ecarts: { instance_a: string; instance_b: string; ecart: MontantStr; causes: string }[];
  seuil_ecart: MontantStr;
  alertes: Alerte[];
}

export interface SyntheseSortie {
  synthese: ResultatSynthese;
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
  par_tranche: { tranche: string; m2022: MontantStr; m2023: MontantStr; m2024: MontantStr }[];
  par_secteur: { secteur: string; multiple: MontantStr }[];
  effort_propre: { type_acquereur: string; part: MontantStr }[];
  apport_recommande_banques: string;
  part_credit_vendeur: MontantStr;
  part_earn_out: MontantStr;
}

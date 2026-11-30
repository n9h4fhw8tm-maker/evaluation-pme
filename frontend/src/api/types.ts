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
}

export interface Dossier {
  id: number;
  societe: Societe;
  contexte: Contexte;
  exercices: unknown[];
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

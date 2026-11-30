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

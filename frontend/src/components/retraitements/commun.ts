import type {
  CategorieRetraitement,
  NiveauRetraitement,
  Retraitement,
} from "@/api/types";

export const CATEGORIES: Record<CategorieRetraitement, string> = {
  remuneration_dirigeant: "Rémunération du dirigeant",
  avantages_nature: "Avantages de toute nature, frais privés",
  loyers_parties_liees: "Loyers à des parties liées",
  non_recurrent: "Élément non récurrent",
  hors_exploitation: "Actif hors exploitation",
  bfr_normatif: "BFR normatif",
  dette_assimilee: "Dette assimilée",
  impot_normatif: "Impôt",
  autre: "Autre",
};

export const NIVEAUX: Record<NiveauRetraitement, string> = {
  exploitation: "Exploitation (EBITDA)",
  amortissements: "Amortissements (EBIT)",
  financier: "Financier (résultat net)",
  bilan: "Bilan (dette nette, hors exploitation, BFR)",
};

/** Niveau par défaut de chaque catégorie (miroir de NIVEAU_PAR_DEFAUT côté serveur). */
export const NIVEAU_PAR_DEFAUT: Record<
  CategorieRetraitement,
  NiveauRetraitement
> = {
  remuneration_dirigeant: "exploitation",
  avantages_nature: "exploitation",
  loyers_parties_liees: "exploitation",
  non_recurrent: "exploitation",
  hors_exploitation: "bilan",
  bfr_normatif: "bilan",
  dette_assimilee: "bilan",
  impot_normatif: "financier",
  autre: "exploitation",
};

export const niveauEffectif = (r: Retraitement): NiveauRetraitement =>
  r.niveau ?? NIVEAU_PAR_DEFAUT[r.categorie];

/** Clé d'une série de normalisation : même clé que les lignes du pont (« niveau|libellé »). */
export const cleSerie = (r: Retraitement) =>
  `${niveauEffectif(r)}|${r.libelle}`;

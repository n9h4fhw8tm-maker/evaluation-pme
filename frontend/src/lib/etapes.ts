import { t } from "@/i18n/fr";

/** Parcours en étapes (SPEC §12). `phase` = phase du plan de travail qui livre l'étape. */
export const ETAPES = [
  { chemin: "identite", libelle: t.etapes.identite, phase: 1 },
  { chemin: "import", libelle: t.etapes.import, phase: 2 },
  { chemin: "validation", libelle: t.etapes.validation, phase: 2 },
  { chemin: "retraitements", libelle: t.etapes.retraitements, phase: 3 },
  { chemin: "ratios", libelle: t.etapes.ratios, phase: 3 },
  { chemin: "choix-methodes", libelle: t.etapes.choixMethodes, phase: 4 },
  { chemin: "methodes", libelle: t.etapes.methodes, phase: 4 },
  { chemin: "synthese", libelle: t.etapes.synthese, phase: 6 },
  { chemin: "rapport", libelle: t.etapes.rapport, phase: 6 },
] as const;

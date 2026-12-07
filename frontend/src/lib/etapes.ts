import { t } from "@/i18n/fr";

/** Parcours en étapes (SPEC §12). */
export const ETAPES = [
  { chemin: "identite", libelle: t.etapes.identite },
  { chemin: "import", libelle: t.etapes.import },
  { chemin: "validation", libelle: t.etapes.validation },
  { chemin: "questionnaire", libelle: t.etapes.questionnaire },
  { chemin: "retraitements", libelle: t.etapes.retraitements },
  { chemin: "ratios", libelle: t.etapes.ratios },
  { chemin: "choix-methodes", libelle: t.etapes.choixMethodes },
  { chemin: "methodes", libelle: t.etapes.methodes },
  { chemin: "synthese", libelle: t.etapes.synthese },
  { chemin: "rapport", libelle: t.etapes.rapport },
] as const;

import type { Prereglage } from "@/api/types";

export const LIBELLES_PREREGLAGES: Record<Prereglage, string> = {
  patrimonial: "Évaluation patrimoniale (patrimoine important)",
  holding_immobiliere: "Holding / immobilière",
  pme_operationnelle: "PME opérationnelle",
  croissance: "Croissance",
  difficulte: "Difficulté / liquidation",
  minoritaire: "Minoritaire",
  personnalise: "Personnalisé",
};
export const LIBELLES_FAMILLES: Record<string, string> = {
  patrimoniale: "Patrimoniale",
  rendement: "Rendement",
  flux: "Flux",
  marche: "Marché",
  mixte: "Mixte",
  acheteur: "Acheteur",
  fiscale: "Fiscale (art. 102 CIR)",
};

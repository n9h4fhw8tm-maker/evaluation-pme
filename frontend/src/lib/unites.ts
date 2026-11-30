import type { SerieRatio, UniteMethode } from "@/api/types";
import { formatMontant, formatNombre, formatTaux, VIDE } from "./format";

/** Affichage d'une valeur de ratio selon son unité (chaînes décimales, aucun calcul). */
export function formatRatio(valeur: string | null, unite: SerieRatio["unite"]): string {
  if (valeur === null) return VIDE;
  switch (unite) {
    case "pourcentage":
      return formatTaux(valeur, 1);
    case "multiple":
      return `${formatNombre(valeur, 2)}×`;
    case "jours":
      return `${formatNombre(valeur, 0)} j`;
    case "annees":
      return `${formatNombre(valeur, 1)} ans`;
    case "score":
      return formatNombre(valeur, 3);
    case "euros":
    case "euros_etp":
      return formatMontant(valeur, 0);
  }
}

export const LIBELLES_FAMILLES: Record<string, string> = {
  rentabilite: "Rentabilité",
  croissance: "Croissance et stabilité",
  liquidite: "Liquidité",
  activite: "Activité",
  solvabilite: "Solvabilité",
  investissement: "Investissement",
  defaillance: "Risque de défaillance",
};

/** Formatage selon l'unité déclarée par le backend pour une méthode (aucun calcul). */
export function formatUnite(valeur: string | null, unite: UniteMethode): string {
  return formatRatio(valeur, unite);
}

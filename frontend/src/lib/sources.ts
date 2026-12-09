import type { ActionExercice, NiveauAlerte, Source } from "@/api/types";

/** Libellé court d'une source pour les badges de traçabilité. */
export function libelleSource(s: Source): string {
  const base: Record<Source["type"], string> = {
    xbrl: "XBRL",
    csv: "CSV BNB",
    excel: "Excel",
    pdf: "PDF",
    ocr: "OCR",
    llm: "IA",
    balance: "Balance",
    document_comptable: "Document comptable",
    saisie: "Saisie",
    hypothese: "Hypothèse",
    calcul: "Calcul",
  };
  return s.page ? `${base[s.type]} p.${s.page}` : base[s.type];
}

/** Libellé du format d'un fichier importé. */
export function libelleFormat(format: string): string {
  const libelles: Record<string, string> = {
    xbrl: "XBRL",
    csv: "CSV BNB",
    excel: "EXCEL",
    pdf: "PDF BNB",
    pdf_comptable: "PDF COMPTABLE",
    balance: "BALANCE",
  };
  return libelles[format] ?? format.toUpperCase();
}

export const tonNiveau: Record<NiveauAlerte, "neutre" | "attention" | "critique"> = {
  info: "neutre",
  attention: "attention",
  critique: "critique",
};

export const libelleAction: Record<ActionExercice["action"], string> = {
  cree: "créé",
  remplace: "remplacé (source plus fiable)",
  complete: "complété",
  ignore_verrouille: "ignoré (exercice verrouillé)",
  ignore_moins_fiable: "déjà couvert par une source plus fiable",
};

export const libelleSchema = { complet: "complet", abrege: "abrégé", micro: "micro" } as const;

/** Sections du référentiel BNB → titres des groupes de l'écran de validation. */
export function groupeSection(section: string | null): string {
  if (section === "3.1") return "Actif";
  if (section === "3.2") return "Passif";
  if (section === "4") return "Compte de résultats";
  if (section === "5") return "Affectations et prélèvements";
  if (section?.startsWith("6") || section?.startsWith("8") || section?.startsWith("9")) return "Annexe";
  return "Autres données (bilan social…)";
}

/** Chiffres clés affichés dès l'import (SPEC §12). */
export const CHIFFRES_CLES = [
  { code: "20/58", libelle: "Total du bilan" },
  { code: "10/15", libelle: "Capitaux propres" },
  { code: "70", libelle: "Chiffre d'affaires" },
  { code: "9900", libelle: "Marge brute" },
  { code: "9901", libelle: "Résultat d'exploitation" },
  { code: "9904", libelle: "Résultat de l'exercice" },
  { code: "54/58", libelle: "Valeurs disponibles" },
] as const;

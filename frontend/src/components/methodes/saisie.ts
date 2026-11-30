import type { MethodResult } from "@/api/types";
import { lireSaisieMontant } from "@/lib/format";
import { lireSaisieTaux } from "@/lib/taux";

export interface ProprietesEditeur {
  parametres: Record<string, unknown>;
  defaut: Record<string, unknown>;
  resultat: MethodResult;
  enCours: boolean;
  onEnregistrer: (parametres: Record<string, unknown>) => void;
}

/** Erreur de saisie collectée pendant la conversion d'un formulaire. */
export class SaisieInvalide extends Error {}

export function montant(saisie: string, libelle: string): string | null {
  const v = lireSaisieMontant(saisie);
  if (v === undefined)
    throw new SaisieInvalide(`${libelle} : montant illisible (« ${saisie} »).`);
  return v;
}

export function taux(saisie: string, libelle: string): string | null {
  const v = lireSaisieTaux(saisie);
  if (v === undefined)
    throw new SaisieInvalide(
      `${libelle} : pourcentage illisible (« ${saisie} »).`,
    );
  return v;
}

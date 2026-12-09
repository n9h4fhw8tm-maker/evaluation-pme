import type { QueryClient } from "@tanstack/react-query";

/**
 * Données dérivées du dossier, recalculées par le backend à chaque lecture (D6). Toute
 * modification (import, correction d'une valeur, contexte, retraitement, hypothèse, méthode)
 * les invalide toutes : l'écran affiché se met à jour immédiatement (SPEC §12, recalcul
 * instantané), quel que soit le délai de fraîcheur du cache.
 */
const DERIVEES = [
  "analyse",
  "retraitements",
  "evaluation",
  "synthese",
  "courriel",
  "sensibilite",
  "valeurs-marche",
] as const;

export function recalculerDossier(qc: QueryClient, did: number): void {
  for (const cle of DERIVEES)
    void qc.invalidateQueries({ queryKey: [cle, did] });
}

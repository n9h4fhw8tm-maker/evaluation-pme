import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import { cles } from "./dossiers";
import type { Dossier, Evaluation, MethodeConfig, Prereglage, ReferentielSecteurs } from "./types";

export const clesMethodes = {
  evaluation: (did: number) => ["evaluation", did] as const,
  secteurs: ["referentiel", "secteurs"] as const,
};

export function useEvaluation(did: number) {
  return useQuery({
    queryKey: clesMethodes.evaluation(did),
    queryFn: () => api.get<Evaluation>(`/dossiers/${did}/evaluation`),
  });
}

export function useSecteurs() {
  return useQuery({
    queryKey: clesMethodes.secteurs,
    queryFn: () => api.get<ReferentielSecteurs>("/referentiel/secteurs"),
    staleTime: Infinity,
  });
}

/** Toute modification renvoie l'évaluation recalculée (SPEC §9.2 : recalcul instantané). */
export function useMutationsMethodes(did: number) {
  const qc = useQueryClient();
  const maj = (ev: Evaluation) => {
    qc.setQueryData(clesMethodes.evaluation(did), ev);
    void qc.invalidateQueries({ queryKey: cles.dossier(did) });
    void qc.invalidateQueries({ queryKey: ["synthese", did] });
  };
  const enregistrer = useMutation({
    mutationFn: (corps: { configs: MethodeConfig[]; prereglage: Prereglage | null }) =>
      api.put<Evaluation>(`/dossiers/${did}/methodes`, corps),
    onSuccess: maj,
  });
  const prereglage = useMutation({
    mutationFn: (p: Prereglage) =>
      api.post<Evaluation>(`/dossiers/${did}/methodes/prereglage`, { prereglage: p }),
    onSuccess: maj,
  });
  return { enregistrer, prereglage };
}

export function useMettreAJourContexte(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (contexte: Dossier["contexte"]) => api.patch<Dossier>(`/dossiers/${did}`, { contexte }),
    onSuccess: (d) => {
      qc.setQueryData(cles.dossier(did), d);
      void qc.invalidateQueries({ queryKey: clesMethodes.evaluation(did) });
      void qc.invalidateQueries({ queryKey: ["analyse", did] });
    },
  });
}

export interface ResultatImportCsv {
  lignes: Record<string, unknown>[];
  erreurs: string[];
}

/** Lecture d'un CSV de comparables (M5) ou de transactions (M6) ; rien n'est enregistré. */
export function useImportCsv(methodeId: "M5" | "M6") {
  return useMutation({
    mutationFn: (fichier: File) => {
      const formulaire = new FormData();
      formulaire.append("fichier", fichier);
      return api.envoyer<ResultatImportCsv>(`/methodes/${methodeId}/import-csv`, formulaire);
    },
  });
}

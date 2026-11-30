import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { Analyse, HypotheseEffective, Retraitement } from "./types";

export const clesAnalyse = {
  analyse: (did: number) => ["analyse", did] as const,
  retraitements: (did: number) => ["retraitements", did] as const,
};

export function useAnalyse(did: number) {
  return useQuery({ queryKey: clesAnalyse.analyse(did), queryFn: () => api.get<Analyse>(`/dossiers/${did}/analyse`) });
}

export function useRetraitements(did: number) {
  return useQuery({
    queryKey: clesAnalyse.retraitements(did),
    queryFn: () => api.get<Retraitement[]>(`/dossiers/${did}/retraitements`),
  });
}

/** Toute modification déclenche le recalcul de l'analyse (SPEC §12 : recalcul instantané). */
export function useMutationsAnalyse(did: number) {
  const qc = useQueryClient();
  const recalculer = () => {
    void qc.invalidateQueries({ queryKey: clesAnalyse.analyse(did) });
    void qc.invalidateQueries({ queryKey: clesAnalyse.retraitements(did) });
    void qc.invalidateQueries({ queryKey: ["evaluation", did] });
    void qc.invalidateQueries({ queryKey: ["synthese", did] });
  };
  const creer = useMutation({
    mutationFn: (r: Retraitement) => api.post<Retraitement[]>(`/dossiers/${did}/retraitements`, r),
    onSuccess: recalculer,
  });
  const supprimer = useMutation({
    mutationFn: (id: string) => api.delete(`/dossiers/${did}/retraitements/${id}`),
    onSuccess: recalculer,
  });
  const hypothese = useMutation({
    mutationFn: async (p: { cle: string; valeur: string | null; source: string } | { cle: string; retablir: true }) => {
      if ("retablir" in p) await api.delete(`/dossiers/${did}/hypotheses/${p.cle}`);
      else
        await api.put<Record<string, HypotheseEffective>>(`/dossiers/${did}/hypotheses/${p.cle}`, {
          valeur: p.valeur,
          source: p.source,
        });
    },
    onSuccess: recalculer,
  });
  return { creer, supprimer, hypothese };
}

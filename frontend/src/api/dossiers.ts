import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { Dossier, DossierCreation, DossierResume, Sante } from "./types";

export const cles = {
  dossiers: (q?: string) => ["dossiers", q ?? ""] as const,
  dossier: (id: number) => ["dossier", id] as const,
  sante: ["sante"] as const,
};

export function useSante() {
  return useQuery({ queryKey: cles.sante, queryFn: () => api.get<Sante>("/health") });
}

export function useDossiers(recherche: string) {
  const q = recherche.trim();
  return useQuery({
    queryKey: cles.dossiers(q),
    queryFn: () => api.get<DossierResume[]>(`/dossiers${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  });
}

export function useDossier(id: number) {
  return useQuery({ queryKey: cles.dossier(id), queryFn: () => api.get<Dossier>(`/dossiers/${id}`) });
}

export function useCreerDossier() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (corps: DossierCreation) => api.post<Dossier>("/dossiers", corps),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dossiers"] }),
  });
}

export function useDupliquerDossier() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.post<Dossier>(`/dossiers/${id}/dupliquer`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dossiers"] }),
  });
}

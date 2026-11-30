import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { Dossier, VersionDossier } from "./types";

export const cleVersions = (did: number) => ["versions", did] as const;

export function useVersions(did: number) {
  return useQuery({
    queryKey: cleVersions(did),
    queryFn: () => api.get<VersionDossier[]>(`/dossiers/${did}/versions`),
  });
}

export function useMutationsVersions(did: number) {
  const qc = useQueryClient();
  const creer = useMutation({
    mutationFn: (libelle: string) =>
      api.post<VersionDossier>(`/dossiers/${did}/versions`, { libelle }),
    onSuccess: () => qc.invalidateQueries({ queryKey: cleVersions(did) }),
  });
  const restaurer = useMutation({
    mutationFn: (id: number) =>
      api.post<Dossier>(`/dossiers/${did}/versions/${id}/restaurer`),
    // tout le dossier change : identité, comptes, méthodes, synthèse
    onSuccess: () => qc.invalidateQueries(),
  });
  return { creer, restaurer };
}

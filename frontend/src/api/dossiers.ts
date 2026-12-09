import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { Dossier, DossierCreation, DossierResume, Sante } from "./types";

export const cles = {
  dossiers: (q?: string, archives = false) =>
    ["dossiers", q ?? "", archives] as const,
  dossier: (id: number) => ["dossier", id] as const,
  sante: ["sante"] as const,
};

export function useSante() {
  return useQuery({
    queryKey: cles.sante,
    queryFn: () => api.get<Sante>("/health"),
  });
}

export function useDossiers(recherche: string, archives = false) {
  const q = recherche.trim();
  return useQuery({
    queryKey: cles.dossiers(q, archives),
    queryFn: () => {
      const p = new URLSearchParams();
      if (q) p.set("q", q);
      if (archives) p.set("archives", "true");
      const s = p.toString();
      return api.get<DossierResume[]>(`/dossiers${s ? `?${s}` : ""}`);
    },
  });
}

export function useNombreArchives() {
  return useQuery({
    queryKey: ["dossiers", "archives-nombre"],
    queryFn: () => api.get<{ nombre: number }>("/dossiers/archives/nombre"),
  });
}

/** Archive (masque de l'accueil) ou restaure une valorisation ; son contenu est conservé. */
export function useArchiverDossier() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, archiver }: { id: number; archiver: boolean }) =>
      api.post(`/dossiers/${id}/${archiver ? "archiver" : "desarchiver"}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dossiers"] }),
  });
}

/** Suppression définitive (exercices, fichiers importés, versions, paramètres). */
export function useSupprimerDossier() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.delete(`/dossiers/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dossiers"] }),
  });
}

export function useDossier(id: number) {
  return useQuery({
    queryKey: cles.dossier(id),
    queryFn: () => api.get<Dossier>(`/dossiers/${id}`),
  });
}

export function useCreerDossier() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (corps: DossierCreation) =>
      api.post<Dossier>("/dossiers", corps),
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

/** Rechargement d'une sauvegarde JSON : crée toujours un nouveau dossier. */
export function useImporterSauvegarde() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (fichier: File) => {
      const formulaire = new FormData();
      formulaire.append("fichier", fichier);
      return api.envoyer<Dossier>("/dossiers/import-json", formulaire);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dossiers"] }),
  });
}

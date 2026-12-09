import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import { recalculerDossier } from "./recalcul";
import type {
  ContexteSynthese,
  ImmeubleDirigeant,
  Sensibilite,
  SyntheseSortie,
} from "./types";

export const cleSynthese = (did: number) => ["synthese", did] as const;

export function useSynthese(did: number) {
  return useQuery({
    queryKey: cleSynthese(did),
    queryFn: () => api.get<SyntheseSortie>(`/dossiers/${did}/synthese`),
  });
}

export function useMutationsSynthese(did: number) {
  const qc = useQueryClient();
  const enregistrer = useMutation({
    mutationFn: (corps: {
      justification_ponderation?: string | null;
      commentaire?: string | null;
      contexte_retenu?: ContexteSynthese | null;
      facteurs_appliques?: Record<string, boolean>;
    }) => api.put<SyntheseSortie>(`/dossiers/${did}/synthese`, corps),
    onSuccess: (s) => qc.setQueryData(cleSynthese(did), s),
  });
  const proposer = useMutation({
    mutationFn: () =>
      api.post<{ texte: string; origine: "llm" | "trame" }>(
        `/dossiers/${did}/synthese/commentaire`,
      ),
  });
  return { enregistrer, proposer };
}

/** Immeuble du dirigeant (valorisé à part, ajouté à la valeur de l'ensemble cédé). */
export function useImmeuble(did: number) {
  return useQuery({
    queryKey: ["immeuble", did],
    queryFn: () =>
      api.get<ImmeubleDirigeant>(`/dossiers/${did}/immeuble-dirigeant`),
  });
}

export function useEnregistrerImmeuble(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (corps: ImmeubleDirigeant) =>
      api.put<ImmeubleDirigeant>(`/dossiers/${did}/immeuble-dirigeant`, corps),
    onSuccess: (r) => {
      qc.setQueryData(["immeuble", did], r);
      recalculerDossier(qc, did);
    },
  });
}

/** Sensibilité de la valeur des titres (un paramètre à la fois), calculée à la demande. */
export function useSensibilite(did: number) {
  return useQuery({
    queryKey: ["sensibilite", did],
    queryFn: () => api.get<Sensibilite>(`/dossiers/${did}/sensibilite`),
  });
}

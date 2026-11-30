import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { ContexteSynthese, SyntheseSortie } from "./types";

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

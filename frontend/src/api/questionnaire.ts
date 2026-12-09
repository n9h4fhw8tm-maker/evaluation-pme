import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import { recalculerDossier } from "./recalcul";
import type { BrouillonCourriel, Questionnaire } from "./types";

/** Questionnaire client du dossier (réponses facultatives). */
export function useQuestionnaire(did: number) {
  return useQuery({
    queryKey: ["questionnaire", did],
    queryFn: () => api.get<Questionnaire>(`/dossiers/${did}/questionnaire`),
  });
}

/** Brouillon d'e-mail au client (questions sans réponse, pièces attendues). */
export function useCourriel(did: number) {
  return useQuery({
    queryKey: ["courriel", did],
    queryFn: () =>
      api.get<BrouillonCourriel>(`/dossiers/${did}/questionnaire/courriel`),
  });
}

export function useEnregistrerQuestionnaire(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (q: Questionnaire) =>
      api.put<Questionnaire>(`/dossiers/${did}/questionnaire`, q),
    onSuccess: (q) => {
      qc.setQueryData(["questionnaire", did], q);
      recalculerDossier(qc, did);
    },
  });
}

/** Informations comptables manquantes à inclure dans les questions au client (écran Import). */
export function useDemandesComptables(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ids: string[]) =>
      api.put<Questionnaire>(
        `/dossiers/${did}/questionnaire/demandes-comptables`,
        { ids },
      ),
    onSuccess: (q) => {
      qc.setQueryData(["questionnaire", did], q);
      recalculerDossier(qc, did);
    },
  });
}

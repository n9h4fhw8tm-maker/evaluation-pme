import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import { recalculerDossier } from "./recalcul";
import type {
  ExerciceVue,
  FichierImport,
  PageInfo,
  ResultatImports,
  SuppressionImport,
} from "./types";

export const clesImport = {
  imports: (did: number) => ["imports", did] as const,
  exercices: (did: number) => ["exercices", did] as const,
  pages: (fid: number) => ["pages", fid] as const,
};

export function useImports(did: number) {
  return useQuery({
    queryKey: clesImport.imports(did),
    queryFn: () => api.get<FichierImport[]>(`/dossiers/${did}/imports`),
  });
}

export function useExercices(did: number) {
  return useQuery({
    queryKey: clesImport.exercices(did),
    queryFn: () => api.get<ExerciceVue[]>(`/dossiers/${did}/exercices`),
  });
}

export function usePages(fid: number | null) {
  return useQuery({
    queryKey: clesImport.pages(fid ?? 0),
    queryFn: () => api.get<PageInfo[]>(`/imports/${fid}/pages`),
    enabled: fid !== null,
    staleTime: Infinity,
  });
}

export function useImporter(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (fichiers: File[]) => {
      const f = new FormData();
      fichiers.forEach((x) => f.append("fichiers", x, x.name));
      return api.envoyer<ResultatImports>(`/dossiers/${did}/imports`, f);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: clesImport.imports(did) });
      void qc.invalidateQueries({ queryKey: clesImport.exercices(did) });
      void qc.invalidateQueries({ queryKey: ["dossier", did] });
      void qc.invalidateQueries({ queryKey: ["dossiers"] });
      recalculerDossier(qc, did);
    },
  });
}

/** Retire un fichier importé de l'analyse (exercices reconstitués à partir des autres). */
export function useSupprimerImport(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (fid: number) =>
      api.delete<SuppressionImport>(`/dossiers/${did}/imports/${fid}`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: clesImport.imports(did) });
      void qc.invalidateQueries({ queryKey: clesImport.exercices(did) });
      void qc.invalidateQueries({ queryKey: ["dossier", did] });
      void qc.invalidateQueries({ queryKey: ["dossiers"] });
      recalculerDossier(qc, did);
    },
  });
}

/** Mutations de validation : la réponse est la liste des exercices à jour. */
export function useValidation(did: number) {
  const qc = useQueryClient();
  const maj = (exercices: ExerciceVue[]) => {
    qc.setQueryData(clesImport.exercices(did), exercices);
    recalculerDossier(qc, did);
  };
  const corriger = useMutation({
    mutationFn: (p: {
      date: string;
      code: string;
      valeur: string | null;
      commentaire?: string;
    }) =>
      api.patch<ExerciceVue[]>(
        `/dossiers/${did}/exercices/${p.date}/lignes/${p.code}`,
        {
          valeur: p.valeur,
          commentaire: p.commentaire ?? null,
        },
      ),
    onSuccess: maj,
  });
  const verrouiller = useMutation({
    mutationFn: (p: { date: string; etat: boolean }) =>
      api.post<ExerciceVue[]>(
        `/dossiers/${did}/exercices/${p.date}/verrouiller?etat=${p.etat}`,
      ),
    onSuccess: maj,
  });
  return { corriger, verrouiller };
}

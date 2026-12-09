import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import { recalculerDossier } from "./recalcul";
import type {
  Analyse,
  ParametresPont,
  DecisionPiste,
  HypotheseEffective,
  ModeleNormalisation,
  ParametresNormalisation,
  ResultatAcceptations,
  Retraitement,
} from "./types";

export const clesAnalyse = {
  analyse: (did: number) => ["analyse", did] as const,
  retraitements: (did: number) => ["retraitements", did] as const,
};

export function useAnalyse(did: number) {
  return useQuery({
    queryKey: clesAnalyse.analyse(did),
    queryFn: () => api.get<Analyse>(`/dossiers/${did}/analyse`),
  });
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
  const recalculer = () => recalculerDossier(qc, did);
  const creer = useMutation({
    mutationFn: (r: Retraitement) =>
      api.post<Retraitement[]>(`/dossiers/${did}/retraitements`, r),
    onSuccess: recalculer,
  });
  const supprimer = useMutation({
    mutationFn: (id: string) =>
      api.delete(`/dossiers/${did}/retraitements/${id}`),
    onSuccess: recalculer,
  });
  const hypothese = useMutation({
    mutationFn: async (
      p:
        | { cle: string; valeur: string | null; source: string }
        | { cle: string; retablir: true },
    ) => {
      if ("retablir" in p)
        await api.delete(`/dossiers/${did}/hypotheses/${p.cle}`);
      else
        await api.put<Record<string, HypotheseEffective>>(
          `/dossiers/${did}/hypotheses/${p.cle}`,
          {
            valeur: p.valeur,
            source: p.source,
          },
        );
    },
    onSuccess: recalculer,
  });
  const modifier = useMutation({
    mutationFn: (r: Retraitement & { id: string }) =>
      api.put<Retraitement[]>(`/dossiers/${did}/retraitements/${r.id}`, r),
    onSuccess: recalculer,
  });
  /** Série : crée, modifie et supprime en une fois les retraitements d'une normalisation. */
  const serie = useMutation({
    mutationFn: async (p: {
      enregistrer: Retraitement[];
      supprimer: string[];
    }) => {
      for (const id of p.supprimer)
        await api.delete(`/dossiers/${did}/retraitements/${id}`);
      for (const r of p.enregistrer)
        if (r.id)
          await api.put<Retraitement[]>(
            `/dossiers/${did}/retraitements/${r.id}`,
            r,
          );
        else
          await api.post<Retraitement[]>(`/dossiers/${did}/retraitements`, r);
    },
    onSettled: recalculer,
  });
  const normalisation = useMutation({
    mutationFn: (p: ParametresNormalisation) =>
      api.put<ParametresNormalisation>(`/dossiers/${did}/normalisation`, p),
    onSuccess: () => {
      recalculer();
      void qc.invalidateQueries({ queryKey: ["dossier", did] });
    },
  });
  /** Trésorerie minimale et décisions sur les dettes assimilées (phase 15). */
  const pont = useMutation({
    mutationFn: (p: ParametresPont) =>
      api.put<ParametresPont>(`/dossiers/${did}/pont-titres`, p),
    onSuccess: () => {
      recalculer();
      void qc.invalidateQueries({ queryKey: ["dossier", did] });
    },
  });
  /** Décision sur une alerte de normalisation (écartée / vérifiée), ou réouverture (null). */
  const decision = useMutation({
    mutationFn: async (p: {
      piste: string;
      decision: {
        statut: "ecartee" | "verifiee";
        justification: string;
      } | null;
    }) => {
      const url = `/dossiers/${did}/pistes/${encodeURIComponent(p.piste)}`;
      if (p.decision) await api.put<DecisionPiste>(url, p.decision);
      else await api.delete(url);
    },
    onSuccess: recalculer,
  });
  /** Acceptation d'une option du moteur de retraitement (retraitements ou « ne pas retraiter »). */
  const accepter = useMutation({
    mutationFn: (p: {
      piste: string;
      option: string;
      justification?: string;
    }) =>
      api.post<unknown>(
        `/dossiers/${did}/pistes/${encodeURIComponent(p.piste)}/accepter`,
        { option: p.option, justification: p.justification ?? null },
      ),
    onSuccess: recalculer,
  });
  /** Acceptation de toutes les recommandations d'un coup. */
  const accepterTout = useMutation({
    mutationFn: () =>
      api.post<ResultatAcceptations>(
        `/dossiers/${did}/pistes/accepter-recommandations`,
        {},
      ),
    onSuccess: recalculer,
  });
  return {
    creer,
    supprimer,
    hypothese,
    modifier,
    serie,
    normalisation,
    pont,
    decision,
    accepter,
    accepterTout,
  };
}

export function useBibliotheque() {
  return useQuery({
    queryKey: ["referentiel", "normalisations"],
    queryFn: () =>
      api.get<ModeleNormalisation[]>("/referentiel/normalisations"),
    staleTime: Infinity,
  });
}

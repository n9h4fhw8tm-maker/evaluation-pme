import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import { recalculerDossier } from "./recalcul";
import { cles } from "./dossiers";
import type {
  SaisieValeurMarche,
  ValeursMarche,
  Dossier,
  Evaluation,
  HypotheseEffective,
  PropositionsMarche,
  MethodeConfig,
  Prereglage,
  ReferentielSecteurs,
  ReperesMarcheWallon,
} from "./types";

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
    mutationFn: (corps: {
      configs: MethodeConfig[];
      prereglage: Prereglage | null;
    }) => api.put<Evaluation>(`/dossiers/${did}/methodes`, corps),
    onSuccess: maj,
  });
  const prereglage = useMutation({
    mutationFn: (p: Prereglage) =>
      api.post<Evaluation>(`/dossiers/${did}/methodes/prereglage`, {
        prereglage: p,
      }),
    onSuccess: maj,
  });
  return { enregistrer, prereglage };
}

export function useMettreAJourContexte(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (contexte: Dossier["contexte"]) =>
      api.patch<Dossier>(`/dossiers/${did}`, { contexte }),
    onSuccess: (d) => {
      qc.setQueryData(cles.dossier(did), d);
      recalculerDossier(qc, did);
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
      return api.envoyer<ResultatImportCsv>(
        `/methodes/${methodeId}/import-csv`,
        formulaire,
      );
    },
  });
}

export function useMarcheWallon() {
  return useQuery({
    queryKey: ["referentiel", "marche-wallon"],
    queryFn: () => api.get<ReperesMarcheWallon>("/referentiel/marche-wallon"),
    staleTime: Infinity,
  });
}

/** Paramètres de marché publiés (BCE, Damodaran) : chargés à la demande (accès internet). */
export function useParametresMarche(did: number, actif: boolean) {
  return useQuery({
    queryKey: ["parametres-marche", did],
    queryFn: () =>
      api.get<PropositionsMarche>(`/dossiers/${did}/parametres-marche`),
    enabled: actif,
    staleTime: 10 * 60 * 1000,
  });
}

export function useAppliquerParametresMarche(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cles: string[]) =>
      api.post<Record<string, HypotheseEffective>>(
        `/dossiers/${did}/parametres-marche/appliquer`,
        { cles },
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["parametres-marche", did] });
      recalculerDossier(qc, did);
    },
  });
}

export function useValeursMarche(did: number) {
  return useQuery({
    queryKey: ["valeurs-marche", did],
    queryFn: () => api.get<ValeursMarche>(`/dossiers/${did}/valeurs-marche`),
  });
}

export function useEnregistrerValeursMarche(did: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (saisies: SaisieValeurMarche[]) =>
      api.put<ValeursMarche>(`/dossiers/${did}/valeurs-marche`, { saisies }),
    onSuccess: (vm) => {
      qc.setQueryData(["valeurs-marche", did], vm);
      recalculerDossier(qc, did);
    },
  });
}

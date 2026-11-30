import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { Emetteur } from "./types";

const cleEmetteur = ["reglages", "emetteur"] as const;

/** Coordonnées de l'émetteur (conseiller) de la présentation client : réglage global. */
export function useEmetteur() {
  return useQuery({
    queryKey: cleEmetteur,
    queryFn: () => api.get<Emetteur>("/reglages/emetteur"),
  });
}

export function useEnregistrerEmetteur() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (e: Emetteur) => api.put<Emetteur>("/reglages/emetteur", e),
    onSuccess: (e) => qc.setQueryData(cleEmetteur, e),
  });
}

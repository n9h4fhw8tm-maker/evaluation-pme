import type {
  Defendabilite,
  OptionRetraitement,
  StatutSuggestion,
} from "@/api/types";
import { formatMontant } from "@/lib/format";

type Ton = "neutre" | "succes" | "attention" | "critique";

/** Libellés du moteur de retraitement de l'EBITDA (familles, statuts, défendabilité). */
export const SUGGESTIONS: Record<StatutSuggestion, { libelle: string; ton: Ton }> = {
  recommande: { libelle: "Recommandé", ton: "succes" },
  a_valider: { libelle: "À valider", ton: "attention" },
  information_requise: { libelle: "Information requise", ton: "attention" },
  deconseille: { libelle: "Déconseillé", ton: "critique" },
  automatique: { libelle: "Automatique", ton: "neutre" },
};

export const DEFENDABILITE: Record<Defendabilite, { libelle: string; ton: Ton }> = {
  A: { libelle: "A — factuel", ton: "succes" },
  B: { libelle: "B — normatif étayé", ton: "succes" },
  C: { libelle: "C — jugement / pro forma", ton: "attention" },
  D: { libelle: "D — non défendable", ton: "critique" },
};

export const LIBELLES_FAMILLES: Record<string, string> = {
  A: "Rémunération des dirigeants et de la famille",
  B: "Éléments non récurrents",
  C: "Immobilier et loyers",
  D: "Location-financement et convention IFRS 16",
  E: "Parties liées et intragroupe",
  F: "Charges personnelles ou non opérationnelles",
  G: "Personnel et run-rate",
  H: "Subsides et aides publiques",
  I: "Provisions et réductions de valeur",
  J: "Stocks, production immobilisée et activation de charges",
  K: "Cut-off, erreurs et méthodes comptables",
  L: "Périmètre : activités arrêtées, nouvelles ou cédées",
  M: "Autres produits d'exploitation (74)",
  N: "Contrôles de cohérence des données",
  V: "Hors EBITDA : résultat financier et passage à la valeur des fonds propres",
};

export const CONFIANCE = { eleve: "élevé", moyen: "moyen", faible: "faible" } as const;

/** « 2023 : +45 € ; 2024 : à chiffrer » (montants formatés, aucun calcul). */
export function texteMontants(o: OptionRetraitement): string {
  const parts = Object.entries(o.montants)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(
      ([d, v]) =>
        `${d.slice(0, 4)} : ${
          v === null ? "à chiffrer" : `${v.startsWith("-") ? "" : "+"}${formatMontant(v, 0)}`
        }`,
    );
  return parts.length ? parts.join(" ; ") : "aucun montant";
}

/**
 * Action manuelle requise pour une alerte à traiter (limites de l'automatisation) :
 * « information_requise » → montant absent des comptes publiés ; « a_valider » → exclue de
 * l'acceptation en masse (nature à vérifier sur pièce). `null` : rien de manuel à signaler.
 */
export function actionManuelle(
  statut: StatutSuggestion,
  type: "anomalie" | "controle",
): string | null {
  if (statut === "information_requise")
    return type === "controle"
      ? "Retraitement manuel nécessaire si le point est confirmé : le montant n'est pas publié dans les comptes. Répondez au questionnaire client (reporté automatiquement) ou saisissez les montants avec « Retraiter », sinon marquez « Vérifié, rien à retraiter »."
      : "Retraitement manuel nécessaire : le montant n'est pas disponible dans les comptes publiés. Répondez au questionnaire client ou saisissez le repère de marché (reporté automatiquement), ou saisissez les montants avec « Retraiter »."
  if (statut === "a_valider")
    return "Validation manuelle nécessaire : cette alerte n'est pas incluse dans « Accepter les recommandations » (nature à vérifier sur pièce). Après vérification, cliquez « Accepter », ajustez avec « Retraiter » ou rejetez-la."
  return null;
}


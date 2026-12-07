import { ReperesWallons } from "./ReperesWallons";
import { EditeurSimple } from "./EditeurSimple";
import type { ProprietesEditeur } from "./saisie";

export function EditeurM7(p: ProprietesEditeur) {
  return (
    <EditeurSimple
      {...p}
      champs={[{ cle: "poids_ancc", libelle: "Poids de l'ANCC", type: "taux" }]}
      aide="Valeur = poids × ANCC (M2) + (1 − poids) × valeur de rendement (M3). 50 % par défaut."
    />
  );
}

export function EditeurM8(p: ProprietesEditeur) {
  return (
    <EditeurSimple
      {...p}
      champs={[
        {
          cle: "duree_annees",
          libelle: "Durée de la rente",
          type: "entier",
          suffixe: "ans",
        },
        {
          cle: "taux_remuneration",
          libelle: "Rémunération normale r",
          type: "taux",
          vide: "OLO 10 ans",
        },
        {
          cle: "taux_actualisation",
          libelle: "Taux d'actualisation k",
          type: "taux",
          vide: "taux de M3",
        },
        {
          cle: "ecart_fourchette_k",
          libelle: "Écart de fourchette sur k",
          type: "taux",
        },
      ]}
    />
  );
}

export function EditeurM9(p: ProprietesEditeur) {
  return (
    <div className="space-y-3">
      <ReperesWallons vue="effort" />
      <EditeurSimple
        {...p}
        champs={[
          {
            cle: "taux_credit",
            libelle: "Taux du crédit d'acquisition",
            type: "taux",
          },
          {
            cle: "duree_annees",
            libelle: "Durée du crédit",
            type: "entier",
            suffixe: "ans",
            vide: "7 ans (dossier)",
          },
          {
            cle: "dscr_minimum",
            libelle: "DSCR minimum",
            type: "nombre",
            suffixe: "×",
            vide: "1,25× (dossier)",
          },
          {
            cle: "part_apport",
            libelle: "Apport (part du prix)",
            type: "taux",
          },
          {
            cle: "apport_montant",
            libelle: "ou apport (montant)",
            type: "nombre",
            suffixe: "€",
          },
          {
            cle: "base_flux",
            libelle: "Flux de trésorerie retenu",
            type: "choix",
            options: {
              moyenne: "Valeur retenue (années de référence)",
              dernier: "Dernier exercice",
            },
          },
          {
            cle: "ecart_fourchette_taux",
            libelle: "Écart de fourchette sur le taux",
            type: "taux",
          },
        ]}
        aide="Saisissez l'apport soit en part du prix, soit en montant (le montant prime)."
      />
    </div>
  );
}

export function EditeurM10(p: ProprietesEditeur) {
  return (
    <EditeurSimple
      {...p}
      champs={[
        {
          cle: "base_dividende",
          libelle: "Dividende de référence",
          type: "choix",
          options: {
            dernier: "Dernier exercice",
            moyenne: "Moyenne des exercices",
          },
        },
        {
          cle: "croissance",
          libelle: "Croissance g",
          type: "taux",
          vide: "g du dossier",
        },
        {
          cle: "taux",
          libelle: "Rendement exigé k",
          type: "taux",
          vide: "taux de M3",
        },
        {
          cle: "ecart_fourchette_g",
          libelle: "Écart de fourchette sur g",
          type: "taux",
        },
        {
          cle: "net_de_precompte",
          libelle: "Dividendes nets de précompte mobilier",
          type: "booleen",
        },
      ]}
    />
  );
}

export function EditeurM11(p: ProprietesEditeur) {
  return (
    <EditeurSimple
      {...p}
      champs={[
        {
          cle: "ebitda_fiscal",
          libelle: "EBITDA (art. 275⁹ CIR 92)",
          type: "nombre",
          suffixe: "€",
          vide: "EBITDA comptable publié",
        },
        {
          cle: "fonds_propres",
          libelle: "Fonds propres",
          type: "nombre",
          suffixe: "€",
          vide: "10/15 publié",
        },
        {
          cle: "valeur_transaction_2025",
          libelle: "Prix d'une transaction en 2025",
          type: "nombre",
          suffixe: "€",
          vide: "aucune",
        },
        {
          cle: "valeur_formule_contractuelle",
          libelle: "Formule contractuelle au 01/01/2026",
          type: "nombre",
          suffixe: "€",
          vide: "aucune",
        },
      ]}
      aide="Valeur = fonds propres + 4 × EBITDA du dernier exercice clôturé avant le 01/01/2026 (fonds propres seuls si l'EBITDA est négatif). Montants pour 100 % des actions : la loi retient la plus élevée de la formule, du prix d'une cession à des tiers, d'une constitution ou d'une augmentation de capital en 2025, et d'une formule contractuelle en vigueur au 01/01/2026."
    />
  );
}

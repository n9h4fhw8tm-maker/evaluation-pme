import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ExerciceVue, FichierImport, LigneVue } from "@/api/types";
import { Validation } from "./Validation";

const source = (page: number | null) => ({
  type: page ? ("pdf" as const) : ("xbrl" as const),
  fichier: "depot.pdf",
  page,
  bbox: page
    ? (["437", "172", "466", "180"] as [string, string, string, string])
    : null,
  code_bnb: null,
  exercice: null,
  texte_brut: "161.824",
  precision: page ? "1" : null,
  detail: "colonne exercice",
});

const ligne = (
  code: string,
  valeur: string | null,
  page: number | null,
  douteuse = false,
): LigneVue => ({
  code,
  libelle: code === "20/58" ? "TOTAL DE L'ACTIF" : "ACTIFS IMMOBILISÉS",
  section: "3.1",
  valeur,
  valeur_origine: null,
  statut: "extrait",
  confiance: douteuse ? "0.5" : "0.95",
  douteuse,
  source: source(page),
  commentaire: null,
});

const EXERCICE: ExerciceVue = {
  date_debut: "2025-01-01",
  date_cloture: "2025-12-31",
  duree_mois: 12,
  schema_comptes: "abrege",
  code_modele: "m01-f",
  verrouille: false,
  comparatif: false,
  reference_depot: "2026-00000001",
  fichier_id: 3,
  fichier_nom: "depot.pdf",
  fichier_format: "pdf",
  lignes: [ligne("20/58", "1234567", 4), ligne("21/28", "161824", 4, true)],
  controles: [
    {
      id: "total_actif",
      description: "Total de l'actif",
      total: "20/58",
      valeur_publiee: "1234567",
      valeur_calculee: "1234567",
      ecart: "0",
      tolerance: "2",
      conforme: true,
      codes: [],
    },
  ],
  codes_manquants: ["9904"],
};

const FICHIERS: FichierImport[] = [
  {
    id: 3,
    nom: "depot.pdf",
    format: "pdf",
    taille: 1,
    importe_le: "2026-11-30",
    pages: 10,
    rapport: null,
  },
];

function repondre(corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: 200 }));
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "PATCH") return repondre([EXERCICE]);
      if (url.endsWith("/exercices")) return repondre([EXERCICE]);
      if (url.endsWith("/imports")) return repondre(FICHIERS);
      if (url.endsWith("/pages"))
        return repondre([{ numero: 4, largeur: "595", hauteur: "842" }]);
      return repondre({});
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function rendre() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/dossiers/1/validation"]}>
        <Routes>
          <Route path="/dossiers/:id/validation" element={<Validation />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Écran de validation", () => {
  it("affiche valeurs, contrôles et rubriques manquantes", async () => {
    rendre();
    expect(await screen.findByText("TOTAL DE L'ACTIF")).toBeInTheDocument();
    expect(screen.getByText("1.234.567,00 €")).toBeInTheDocument();
    expect(screen.getByText("Total de l'actif")).toBeInTheDocument();
    expect(screen.getByLabelText("Saisir le code 9904")).toBeInTheDocument();
    expect(screen.getAllByText("PDF p.4")).toHaveLength(2);
  });

  it("un clic sur une valeur surligne sa source dans la page du PDF", async () => {
    rendre();
    await userEvent.click(await screen.findByText("ACTIFS IMMOBILISÉS"));
    expect(await screen.findByTestId("zone-source")).toBeInTheDocument();
    expect(screen.getByAltText("Page 4 du dépôt")).toHaveAttribute(
      "src",
      "/api/imports/3/pages/4.png",
    );
    expect(
      screen.getByText(/montant publié arrondi à l'euro/),
    ).toBeInTheDocument();
  });

  it("filtre les valeurs à vérifier et envoie une correction en chaîne", async () => {
    rendre();
    await userEvent.click(
      await screen.findByLabelText("Valeurs à vérifier seulement"),
    );
    expect(screen.queryByText("TOTAL DE L'ACTIF")).not.toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Corriger le code 21/28"));
    const champ = screen.getByLabelText("Nouvelle valeur du code 21/28");
    await userEvent.clear(champ);
    await userEvent.type(champ, "161.825,50{Enter}");
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, init]) => init?.method === "PATCH");
      expect(appel?.[0]).toBe(
        "/api/dossiers/1/exercices/2025-12-31/lignes/21/28",
      );
      expect(JSON.parse(String(appel?.[1]?.body)).valeur).toBe("161825.50");
    });
  });
});

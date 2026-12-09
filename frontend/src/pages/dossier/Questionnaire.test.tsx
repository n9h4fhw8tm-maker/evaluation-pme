import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Analyse, BrouillonCourriel, Questionnaire as Q } from "@/api/types";
import ANALYSE_JSON from "@/test-fixtures/analyse.json";
import { Questionnaire } from "./Questionnaire";

const ANALYSE = ANALYSE_JSON as unknown as Analyse;
const QUESTIONNAIRE: Q = {
  dirigeants: [],
  dirigeants_piece: false,
  locaux: null,
  surface_m2: null,
  loyer_partie_liee: {},
  loyer_piece: false,
  frais_groupe: {},
  frais_groupe_service_reel: null,
  frais_groupe_piece: false,
  depenses_privees: {},
  depenses_privees_piece: false,
  depenses_non_admises: {},
  subsides: null,
  part_cinq_clients: null,
  reponses: {},
  contact_email: null,
  mis_a_jour_le: null,
};
const COURRIEL: BrouillonCourriel = {
  destinataire: "contact@exemple.be",
  objet: "Société fictive — informations complémentaires pour l'évaluation",
  corps: "Madame, Monsieur,\n\n1. Question ?\n",
  questions: 1,
  documents: 0,
};

function repondre(corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: 200 }));
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "PUT")
        return repondre({ ...JSON.parse(String(init.body)), mis_a_jour_le: "2026-12-07T10:00:00" });
      if (url.endsWith("/courriel")) return repondre(COURRIEL);
      if (url.endsWith("/questionnaire")) return repondre(QUESTIONNAIRE);
      if (url.endsWith("/analyse")) return repondre(ANALYSE);
      return repondre({});
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function rendre() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/dossiers/1/questionnaire"]}>
        <Routes>
          <Route path="/dossiers/:id/questionnaire" element={<Questionnaire />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Écran Questionnaire client", () => {
  it("informations comptables demandées depuis l'écran Import", async () => {
    const comptable = {
      priorite: 1,
      piste: "comptes_bilan_2024-12-31",
      code: "Comptes",
      cle: "comptes_bilan_2024-12-31",
      question: "Pouvez-vous nous transmettre le bilan détaillé au 31/12/2024 ?",
      document: "Bilan détaillé au 31/12/2024.",
      impact: "eleve" as const,
      constat: "Bilan absent pour l'exercice clôturé le 31/12/2024.",
      localisations: [],
      repondue: false,
      document_recu: false,
    };
    const analyse = {
      ...ANALYSE,
      qoe: { ...ANALYSE.qoe!, questions: [comptable, ...(ANALYSE.qoe?.questions ?? [])] },
    };
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.endsWith("/courriel")) return repondre(COURRIEL);
        if (url.endsWith("/questionnaire")) return repondre(QUESTIONNAIRE);
        if (url.endsWith("/analyse")) return repondre(analyse);
        return repondre({});
      }),
    );
    rendre();
    expect(await screen.findByText("Informations comptables demandées")).toBeInTheDocument();
    expect(
      screen.getByLabelText("Réponse : Pouvez-vous nous transmettre le bilan détaillé au 31/12/2024 ?"),
    ).toBeInTheDocument();
  });

  it("saisie facultative d'un dirigeant et d'une réponse libre, montants en chaîne", async () => {
    rendre();
    expect(await screen.findByText("Questionnaire client")).toBeInTheDocument();
    // chaque question montre ce qui la motive dans les comptes (chiffres et rubriques)
    expect(
      screen.getAllByLabelText("Pourquoi cette question : ce que montrent les comptes annuels")
        .length,
    ).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: /Ajouter un dirigeant/ }));
    await userEvent.type(
      screen.getByLabelText("Coût total du dirigeant 1 31/12/2025"),
      "95.000",
    );
    await userEvent.type(screen.getByLabelText("Temps consacré du dirigeant 1"), "50");
    // montant illisible : enregistrement bloqué
    const surface = screen.getByLabelText("Surface exploitée");
    await userEvent.type(surface, "abc");
    expect(screen.getByRole("button", { name: "Enregistrer le questionnaire" })).toBeDisabled();
    await userEvent.clear(surface);
    await userEvent.type(surface, "250");
    // réponse libre à une question issue de l'analyse
    const reponse = screen.getAllByLabelText(/^Réponse :/)[0] as HTMLElement;
    await userEvent.type(reponse, "Aucun changement");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer le questionnaire" }));
    await waitFor(() => {
      const appel = vi.mocked(fetch).mock.calls.find(([, i]) => i?.method === "PUT");
      expect(appel?.[0]).toBe("/api/dossiers/1/questionnaire");
      const corps = JSON.parse(String(appel?.[1]?.body)) as Q;
      expect(corps.dirigeants[0]).toMatchObject({
        fonction: "Gérant",
        temps_consacre: "0.5",
        cout_total: { "2025-12-31": "95000" },
      });
      expect(corps.surface_m2).toBe("250");
      expect(Object.values(corps.reponses)[0]?.texte).toBe("Aucun changement");
    });
    expect(await screen.findByRole("status")).toHaveTextContent(/Enregistré/);
  });

  it("brouillon d'e-mail : objet, corps et lien vers la messagerie", async () => {
    rendre();
    const carte = (await screen.findByText("Brouillon d'e-mail au client")).closest(
      "#brouillon-courriel",
    ) as HTMLElement;
    expect(within(carte).getByText(/1 question\(s\) sans réponse/)).toBeInTheDocument();
    expect(within(carte).getByLabelText("Corps de l'e-mail")).toHaveValue(COURRIEL.corps);
    const lien = within(carte).getByRole("link", { name: /Ouvrir dans la messagerie/ });
    expect(lien.getAttribute("href")).toMatch(/^mailto:contact%40exemple\.be\?subject=/);
  });
});

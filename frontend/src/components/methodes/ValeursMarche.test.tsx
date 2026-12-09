import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ValeursMarche as Valeurs } from "@/api/types";
import { ValeursMarche } from "./ValeursMarche";

const VM: Valeurs = {
  methode_patrimoniale_retenue: true,
  instances: ["M2-continuite"],
  lignes: [
    {
      code: "22",
      libelle: "Terrains et constructions",
      categorie: "immobilier",
      valeur_comptable: "120000",
      taux_amortissement: "0.9",
      valeur_marche: null,
      source: null,
      preuve: null,
      demande: "comptes_expertise_immobiliere",
    },
    {
      code: "24",
      libelle: "Mobilier et matériel roulant",
      categorie: "mobilier",
      valeur_comptable: "0",
      taux_amortissement: "0.9",
      valeur_marche: "35000",
      source: "Cote de marché",
      preuve: "estimation_analyste",
      demande: "comptes_expertise_mobilier",
    },
  ],
  plus_value: "35000",
  manquantes: 1,
};
const ANALYSE = {
  donnees_manquantes: [
    { id: "comptes_expertise_immobiliere", incluse: false, repondue: false },
    { id: "comptes_expertise_mobilier", incluse: true, repondue: false },
  ],
};

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      Promise.resolve(
        new Response(
          JSON.stringify(
            url.endsWith("/valeurs-marche")
              ? VM
              : url.endsWith("/analyse")
                ? ANALYSE
                : {},
          ),
          { status: 200 },
        ),
      ),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

function rendre() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ValeursMarche did={5} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Valeur de marché de l'immobilier et du mobilier", () => {
  it("saisit la valeur d'expertise et demande l'inventaire au client", async () => {
    rendre();
    expect(
      await screen.findByText("Méthode patrimoniale retenue"),
    ).toBeInTheDocument();
    expect(screen.getByText("1 valeur(s) à saisir")).toBeInTheDocument();
    expect(screen.getByText("Valeur comptable utilisée")).toBeInTheDocument();
    expect(screen.getByText(/amorties à 90 %/)).toBeInTheDocument();
    expect(screen.getByLabelText("Valeur de marché 24")).toHaveValue("35000");

    await userEvent.type(
      screen.getByLabelText("Valeur de marché 22"),
      "450.000",
    );
    await userEvent.type(
      screen.getByLabelText("Source 22"),
      "Expertise du 31/12/2025",
    );
    await userEvent.selectOptions(
      screen.getByLabelText("Preuve 22"),
      "expertise_independante",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Enregistrer les valeurs de marché" }),
    );
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, i]) => i?.method === "PUT");
      expect(appel?.[0]).toBe("/api/dossiers/5/valeurs-marche");
      expect(JSON.parse(String(appel?.[1]?.body))).toEqual({
        saisies: [
          {
            code: "22",
            valeur_marche: "450000",
            source: "Expertise du 31/12/2025",
            preuve: "expertise_independante",
          },
          {
            code: "24",
            valeur_marche: "35000",
            source: "Cote de marché",
            preuve: "estimation_analyste",
          },
        ],
      });
    });

    // demande du rapport immobilier au client (questionnaire et e-mail)
    await userEvent.click(
      screen.getByLabelText(/Rapport d'expertise de l'immobilier/),
    );
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([u]) => String(u).endsWith("/demandes-comptables"));
      expect(JSON.parse(String(appel?.[1]?.body))).toEqual({
        ids: ["comptes_expertise_mobilier", "comptes_expertise_immobiliere"],
      });
    });
  });
});

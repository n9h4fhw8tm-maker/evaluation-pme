import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Sensibilite, SyntheseNormative } from "@/api/types";
import { SensibiliteValeur } from "./SensibiliteValeur";
import { PontTitres } from "./retraitements/PontTitres";

const SYNTHESE = {
  tresorerie_minimale: {
    valeur: "26712.33",
    formule: "min(trésorerie ; jours ÷ 365 × (activité − EBITDA))",
    entrees: { jours: "30" },
    notes: [
      "30 jours de charges décaissées (paramètre jours_tresorerie_minimale)",
    ],
  },
  propositions_pont: [
    {
      id: "autres_dettes_long_terme",
      libelle: "Autres dettes à plus d'un an",
      code_bnb: "178/9",
      montant_propose: "40000",
      motif: "Bilan, rubrique 178/9 : 40.000 €.",
      statut: "a_verifier",
      montant_retenu: null,
      justification: null,
    },
  ],
} as unknown as SyntheseNormative;

const SENSIBILITE: Sensibilite = {
  reference: "1000000",
  lignes: [
    {
      id: "ebitda",
      libelle: "EBITDA normatif",
      variation: "± 10 %",
      parametre: "tel que retenu",
      valeur_moins: "900000",
      valeur_plus: "1100000",
      amplitude: "200000",
      motif: null,
    },
    {
      id: "rf_olo_10_ans",
      libelle: "Taux sans risque (OLO 10 ans)",
      variation: "± 0,5 point",
      parametre: null,
      valeur_moins: null,
      valeur_plus: null,
      amplitude: null,
      motif: "paramètre non renseigné",
    },
  ],
};

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) =>
      Promise.resolve(
        new Response(
          init?.method === "PUT"
            ? String(init.body)
            : JSON.stringify(url.endsWith("/sensibilite") ? SENSIBILITE : {}),
          { status: 200 },
        ),
      ),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

function rendre(enfant: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{enfant}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Passage à la valeur des titres", () => {
  it("inclut une dette assimilée proposée avec sa justification", async () => {
    rendre(<PontTitres did={3} synthese={SYNTHESE} parametres={undefined} />);
    expect(
      screen.getByText("Passage à la valeur des titres"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/30 jours \(paramètre par défaut\)/),
    ).toBeInTheDocument();
    const carte = screen.getByLabelText("Autres dettes à plus d'un an");
    expect(within(carte).getByText("à vérifier")).toBeInTheDocument();
    await userEvent.click(
      within(carte).getByRole("button", { name: "Inclure dans la dette" }),
    );
    await userEvent.click(
      within(carte).getByRole("button", { name: "Inclure" }),
    );
    expect(
      within(carte).getByText("Justification obligatoire."),
    ).toBeInTheDocument();
    await userEvent.type(
      within(carte).getByLabelText(
        "Justification — Autres dettes à plus d'un an",
      ),
      "Prêt d'associé remboursable",
    );
    await userEvent.click(
      within(carte).getByRole("button", { name: "Inclure" }),
    );
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, i]) => i?.method === "PUT");
      expect(appel?.[0]).toBe("/api/dossiers/3/pont-titres");
      expect(JSON.parse(String(appel?.[1]?.body))).toMatchObject({
        decisions: {
          autres_dettes_long_terme: {
            statut: "inclus",
            montant: "40000",
            justification: "Prêt d'associé remboursable",
          },
        },
      });
    });
  });

  it("modifie le nombre de jours de trésorerie minimale", async () => {
    rendre(<PontTitres did={3} synthese={SYNTHESE} parametres={undefined} />);
    await userEvent.type(
      screen.getByLabelText("Jours de trésorerie minimale"),
      "45",
    );
    await userEvent.click(screen.getByRole("button", { name: "Appliquer" }));
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, i]) => i?.method === "PUT");
      expect(JSON.parse(String(appel?.[1]?.body))).toMatchObject({
        jours_tresorerie_minimale: "45",
      });
    });
  });
});

describe("Sensibilité de la valeur", () => {
  it("affiche les valeurs par paramètre et le motif des paramètres non testés", async () => {
    rendre(<SensibiliteValeur did={3} />);
    const tableau = await screen.findByRole("table", {
      name: "Sensibilité de la valeur",
    });
    expect(within(tableau).getByText("EBITDA normatif")).toBeInTheDocument();
    expect(within(tableau).getByText("900.000 €")).toBeInTheDocument();
    expect(within(tableau).getByText("1.100.000 €")).toBeInTheDocument();
    expect(
      within(tableau).getByText("paramètre non renseigné"),
    ).toBeInTheDocument();
  });
});

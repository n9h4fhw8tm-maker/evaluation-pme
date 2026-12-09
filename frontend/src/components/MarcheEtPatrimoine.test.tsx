import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PropositionsMarche } from "@/api/types";
import { ProfilPatrimonial } from "./ProfilPatrimonial";
import { MiseAJourMarche } from "./methodes/MiseAJourMarche";

const MARCHE: PropositionsMarche = {
  date_reference: "2025-12-31",
  date_evaluation: true,
  propositions: [
    {
      cle: "rf_olo_10_ans",
      libelle: "Taux sans risque (OLO 10 ans)",
      valeur_actuelle: null,
      source_actuelle: "À saisir",
      valeur_proposee: "0.0332",
      periode: "2025-12",
      date_source: "2025-12-31",
      source: "BCE, série IRS.M.BE.L.L40.CI.0000.EUR.N.Z, 2025-12",
      lien: "https://data.ecb.europa.eu/data/datasets/IRS/IRS.M.BE.L.L40.CI.0000.EUR.N.Z",
      avertissement: null,
      erreur: null,
    },
    {
      cle: "taux_credit_entreprises",
      libelle: "Coût du crédit aux entreprises",
      valeur_actuelle: null,
      source_actuelle: null,
      valeur_proposee: null,
      periode: null,
      date_source: null,
      source: null,
      lien: null,
      avertissement: null,
      erreur: "BCE : source injoignable (ConnectError)",
    },
  ],
  a_verifier: [
    {
      cle: "isoc_taux_normal",
      description: "Taux normal de l'impôt des sociétés.",
      valeur: "0.25",
      date_valeur: "2026-11-30",
      source: "CIR 92, art. 215",
      lien: "https://finances.belgium.be/fr/entreprises/impot_des_societes/taux_d_imposition",
      motif: "marqué « à vérifier »",
    },
  ],
};

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) =>
      Promise.resolve(
        new Response(
          JSON.stringify(
            init?.method === "POST"
              ? {}
              : url.endsWith("/parametres-marche")
                ? MARCHE
                : {},
          ),
          {
            status: 200,
          },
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

describe("Mise à jour des paramètres de marché", () => {
  it("ne télécharge qu'à la demande puis applique la sélection", async () => {
    rendre(<MiseAJourMarche did={5} />);
    expect(vi.mocked(fetch)).not.toHaveBeenCalled();
    await userEvent.click(
      screen.getByRole("button", { name: /Vérifier les sources/ }),
    );
    const tableau = await screen.findByRole("table", {
      name: "Paramètres de marché publiés",
    });
    expect(within(tableau).getByText("3,32 %")).toBeInTheDocument();
    expect(within(tableau).getByText(/source injoignable/)).toBeInTheDocument();
    expect(
      screen.getByLabelText("Appliquer Coût du crédit aux entreprises"),
    ).toBeDisabled();
    expect(
      screen.getByRole("link", { name: /source officielle/ }),
    ).toHaveAttribute(
      "href",
      "https://finances.belgium.be/fr/entreprises/impot_des_societes/taux_d_imposition",
    );
    await userEvent.click(
      screen.getByLabelText("Appliquer Taux sans risque (OLO 10 ans)"),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Appliquer au dossier (1)" }),
    );
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, i]) => i?.method === "POST");
      expect(appel?.[0]).toBe("/api/dossiers/5/parametres-marche/appliquer");
      expect(JSON.parse(String(appel?.[1]?.body))).toEqual({
        cles: ["rf_olo_10_ans"],
      });
    });
  });
});

describe("Patrimoine important", () => {
  it("affiche les signaux et applique le préréglage patrimonial", async () => {
    rendre(
      <ProfilPatrimonial
        did={5}
        profil={{
          detecte: true,
          signaux: [
            {
              code: "immeuble_amorti",
              constat: "Immobilisations corporelles 2025 amorties à 90 %.",
            },
          ],
          expertise_recommandee: true,
          recommandation: "Société à patrimoine important.",
        }}
      />,
    );
    expect(
      screen.getByText("Patrimoine important détecté"),
    ).toBeInTheDocument();
    expect(screen.getByText(/amorties à 90 %/)).toBeInTheDocument();
    // cahiers de mission d'expertise préremplis (phase 17)
    expect(
      screen.getByRole("link", { name: /Cahier de mission — immobilier/ }),
    ).toHaveAttribute(
      "href",
      "/api/dossiers/5/mission-expertise-immobilier.docx",
    );
    expect(
      screen.getByRole("link", { name: /matériel et mobilier/ }),
    ).toHaveAttribute(
      "href",
      "/api/dossiers/5/mission-expertise-mobilier.docx",
    );
    await userEvent.click(
      screen.getByRole("button", { name: /Appliquer le préréglage/ }),
    );
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, i]) => i?.method === "POST");
      expect(appel?.[0]).toBe("/api/dossiers/5/methodes/prereglage");
      expect(JSON.parse(String(appel?.[1]?.body))).toEqual({
        prereglage: "patrimonial",
      });
    });
  });

  it("n'affiche rien sans détection", () => {
    const { container } = rendre(
      <ProfilPatrimonial
        did={5}
        profil={{
          detecte: false,
          signaux: [],
          expertise_recommandee: false,
          recommandation: null,
        }}
      />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Analyse, Dossier, Evaluation, MethodeConfig, ReferentielSecteurs } from "@/api/types";
// Réponses réelles du backend sur le dossier fictif (tools/generer_analyse_frontend.py)
import ANALYSE_JSON from "@/test-fixtures/analyse.json";
import EVALUATION_JSON from "@/test-fixtures/evaluation.json";
import { ChoixMethodes } from "./ChoixMethodes";
import { Methodes } from "./Methodes";

const EVALUATION = EVALUATION_JSON as unknown as Evaluation;
const ANALYSE = ANALYSE_JSON as unknown as Analyse;
const DOSSIER = {
  id: 1,
  societe: { denomination: "Société fictive SRL" },
  contexte: {
    date_evaluation: null,
    objet: null,
    profil: "pme_operationnelle",
    quote_part_evaluee: "1",
    nombre_actions: null,
    secteur_reference: "Machinery",
    prereglage: null,
  },
} as unknown as Dossier;
const SECTEURS: ReferentielSecteurs = {
  source: "Damodaran",
  date_mise_a_jour: "2026-01-05",
  secteurs: [
    {
      secteur: "Machinery",
      nombre_societes: 300,
      beta: "1",
      dette_sur_fonds_propres: "0.2",
      taux_impot_effectif: "0.2",
      beta_desendette: "0.9",
      beta_desendette_hors_tresorerie: "0.95",
      ev_ebitda: "11.5",
      ev_ebit: "15",
    },
  ],
};

function repondre(corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: 200 }));
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "PUT" && url.includes("/methodes")) return repondre(EVALUATION);
      if (init?.method === "PUT") return repondre({});
      if (url.endsWith("/evaluation")) return repondre(EVALUATION);
      if (url.endsWith("/analyse")) return repondre(ANALYSE);
      if (url.endsWith("/referentiel/secteurs")) return repondre(SECTEURS);
      if (url.endsWith("/dossiers/1")) return repondre(DOSSIER);
      return repondre({});
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function rendre(chemin: string, element: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/dossiers/1/${chemin}`]}>
        <Routes>
          <Route path={`/dossiers/:id/${chemin}`} element={element} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function dernierPut(): { configs: MethodeConfig[]; prereglage: string | null } {
  const appel = vi
    .mocked(fetch)
    .mock.calls.filter(([url, init]) => init?.method === "PUT" && String(url).endsWith("/methodes"))
    .at(-1);
  if (!appel) throw new Error("aucun PUT /methodes");
  return JSON.parse(String(appel[1]?.body)) as { configs: MethodeConfig[]; prereglage: string | null };
}

describe("Écran Choix des méthodes", () => {
  it("affiche une carte par méthode, la pertinence et les méthodes à venir", async () => {
    rendre("choix-methodes", <ChoixMethodes />);
    expect(await screen.findByText(/M4 — Flux de trésorerie actualisés/)).toBeInTheDocument();
    expect(screen.getByText(/M1 — Actif net comptable/)).toBeInTheDocument();
    expect(screen.getAllByText("Recommandée").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Livrée en phase 5/)).toHaveLength(6);
    expect(screen.getByRole("button", { name: "Enregistrer la sélection proposée" })).toBeInTheDocument();
    expect(screen.getByLabelText("Préréglage")).toHaveValue("pme_operationnelle");
    // poids renormalisés affichés : 40 % → 57 %
    expect(screen.getByText("57 %")).toBeInTheDocument();
  });

  it("activer une méthode enregistre la sélection en préréglage personnalisé", async () => {
    rendre("choix-methodes", <ChoixMethodes />);
    await userEvent.click(await screen.findByLabelText("Activer Actif net comptable (ANC)"));
    await waitFor(() => {
      const corps = dernierPut();
      expect(corps.prereglage).toBe("personnalise");
      expect(corps.configs.find((c) => c.instance === "M1")?.active).toBe(true);
    });
  });

  it("le poids saisi en pourcentage part en chaîne décimale", async () => {
    rendre("choix-methodes", <ChoixMethodes />);
    const champ = await screen.findByLabelText("Poids (%)", { selector: "#poids-M3" });
    await userEvent.clear(champ);
    await userEvent.type(champ, "20");
    await userEvent.tab();
    await waitFor(() => expect(dernierPut().configs.find((c) => c.instance === "M3")?.poids).toBe("0.2"));
  });
});

describe("Écran Méthodes", () => {
  it("affiche fourchette, étapes, ratios clés et tableaux de chaque méthode active", async () => {
    rendre("methodes", <Methodes />);
    const m4 = (await screen.findByText(/M4 — Flux de trésorerie actualisés/)).closest("[id='M4']") as HTMLElement;
    expect(within(m4).getByText("Coût moyen pondéré du capital (WACC)")).toBeInTheDocument();
    expect(within(m4).getByText("Sensibilité WACC × croissance terminale")).toBeInTheDocument();
    expect(within(m4).getByText(/Multiple de sortie implicite/)).toBeInTheDocument();
    expect(within(m4).getAllByText("1.294 €").length).toBeGreaterThan(0); // centrale 1.293,60 €
    expect(screen.getByText(/Pont ANC → ANCC/)).toBeInTheDocument();
  });

  it("le taux sans risque se saisit en pourcentage avec sa source", async () => {
    rendre("methodes", <Methodes />);
    const champ = await screen.findByLabelText("Taux sans risque (OLO 10 ans) (%)");
    await userEvent.type(champ, "3,1");
    await userEvent.type(screen.getByLabelText("Source — Taux sans risque (OLO 10 ans)"), "OLO 10 ans du 28/11/2026");
    const ligne = champ.closest("tr") as HTMLElement;
    await userEvent.click(within(ligne).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => {
      const appel = vi.mocked(fetch).mock.calls.find(([url]) => String(url).endsWith("/hypotheses/rf_olo_10_ans"));
      expect(JSON.parse(String(appel?.[1]?.body))).toEqual({ valeur: "0.031", source: "OLO 10 ans du 28/11/2026" });
    });
  });

  it("les paramètres de M3 se modifient et sont renvoyés en chaînes", async () => {
    rendre("methodes", <Methodes />);
    const m3 = (await screen.findByText(/M3 — Valeur de rendement/)).closest("[id='M3']") as HTMLElement;
    await userEvent.click(within(m3).getByRole("button", { name: /Paramètres de la méthode/ }));
    const poids = within(m3).getByLabelText("Poids 31/12/2024");
    await userEvent.clear(poids);
    await userEvent.type(poids, "0,5");
    await userEvent.click(within(m3).getByRole("button", { name: "Enregistrer et recalculer" }));
    await waitFor(() => {
      const p = dernierPut().configs.find((c) => c.instance === "M3")?.parametres as {
        poids_exercices: Record<string, string>;
        ecart_fourchette_k: string;
      };
      expect(p.poids_exercices["2024-12-31"]).toBe("0.5");
      expect(p.ecart_fourchette_k).toBe("0.01");
    });
  });

  it("le plan du DCF s'édite par scénario et refuse une saisie illisible", async () => {
    rendre("methodes", <Methodes />);
    const m4 = (await screen.findByText(/M4 — Flux de trésorerie actualisés/)).closest("[id='M4']") as HTMLElement;
    await userEvent.click(within(m4).getByRole("button", { name: /Paramètres de la méthode/ }));
    await userEvent.click(within(m4).getByRole("tab", { name: "Optimiste" }));
    const marge = within(m4).getByLabelText("Marge d'EBITDA, année 1");
    await userEvent.clear(marge);
    await userEvent.type(marge, "abc");
    await userEvent.click(within(m4).getByRole("button", { name: "Enregistrer et recalculer" }));
    expect(within(m4).getByText(/Optimiste, année 1 — Marge d'EBITDA : pourcentage illisible/)).toBeInTheDocument();
    await userEvent.clear(marge);
    await userEvent.type(marge, "30");
    await userEvent.click(within(m4).getByRole("button", { name: "Enregistrer et recalculer" }));
    await waitFor(() => {
      const p = dernierPut().configs.find((c) => c.instance === "M4")?.parametres as {
        plan: Record<string, { marge_ebitda: string }[]>;
      };
      expect(p.plan.optimiste?.[0]?.marge_ebitda).toBe("0.3");
    });
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type {
  Analyse,
  Dossier,
  Evaluation,
  MethodeConfig,
  MethodResult,
  ReferentielSecteurs,
} from "@/api/types";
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
      if (init?.method === "PUT" && url.includes("/methodes"))
        return repondre(EVALUATION);
      if (url.endsWith("/import-csv"))
        return repondre({
          lignes: [
            {
              date: "2025-06-15",
              cible: "Exemple SRL",
              acquereur: "Acheteur SA",
              secteur: null,
              pays: "BE",
              type_multiple: "ev_ebitda",
              multiple: "6.5",
              source: "Presse",
            },
          ],
          erreurs: [],
        });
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
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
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
    .mock.calls.filter(
      ([url, init]) =>
        init?.method === "PUT" && String(url).endsWith("/methodes"),
    )
    .at(-1);
  if (!appel) throw new Error("aucun PUT /methodes");
  return JSON.parse(String(appel[1]?.body)) as {
    configs: MethodeConfig[];
    prereglage: string | null;
  };
}

describe("Écran Choix des méthodes", () => {
  it("affiche une carte par méthode, la pertinence et les méthodes à venir", async () => {
    rendre("choix-methodes", <ChoixMethodes />);
    expect(
      await screen.findByText(/M4 — Flux de trésorerie actualisés/),
    ).toBeInTheDocument();
    expect(screen.getByText(/M1 — Actif net comptable/)).toBeInTheDocument();
    expect(screen.getAllByText("Recommandée").length).toBeGreaterThan(0);
    expect(screen.queryByText(/Livrée en phase/)).not.toBeInTheDocument();
    // M5 active sans comparable : données manquantes signalées sur la carte
    expect(
      screen.getAllByText("aucun comparable saisi").length,
    ).toBeGreaterThan(0);
    expect(
      screen.getByRole("button", { name: "Enregistrer la sélection proposée" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Préréglage")).toHaveValue(
      "pme_operationnelle",
    );
    // poids renormalisés affichés : 40 % → 57 %
    expect(screen.getByText("57 %")).toBeInTheDocument();
  });

  it("activer une méthode enregistre la sélection en préréglage personnalisé", async () => {
    rendre("choix-methodes", <ChoixMethodes />);
    await userEvent.click(
      await screen.findByLabelText("Activer Actif net comptable (ANC)"),
    );
    await waitFor(() => {
      const corps = dernierPut();
      expect(corps.prereglage).toBe("personnalise");
      expect(corps.configs.find((c) => c.instance === "M1")?.active).toBe(true);
    });
  });

  it("le poids saisi en pourcentage part en chaîne décimale", async () => {
    rendre("choix-methodes", <ChoixMethodes />);
    const champ = await screen.findByLabelText("Poids (%)", {
      selector: "#poids-M3",
    });
    await userEvent.clear(champ);
    await userEvent.type(champ, "20");
    await userEvent.tab();
    await waitFor(() =>
      expect(dernierPut().configs.find((c) => c.instance === "M3")?.poids).toBe(
        "0.2",
      ),
    );
  });
});

describe("Écran Méthodes", () => {
  it("affiche fourchette, étapes, ratios clés et tableaux de chaque méthode active", async () => {
    rendre("methodes", <Methodes />);
    const m4 = (
      await screen.findByText(/M4 — Flux de trésorerie actualisés/)
    ).closest("[id='M4']") as HTMLElement;
    expect(
      within(m4).getByText("Coût moyen pondéré du capital (WACC)"),
    ).toBeInTheDocument();
    expect(
      within(m4).getByText("Sensibilité WACC × croissance terminale"),
    ).toBeInTheDocument();
    expect(
      within(m4).getByText(/Multiple de sortie implicite/),
    ).toBeInTheDocument();
    expect(within(m4).getAllByText("1.271 €").length).toBeGreaterThan(0); // centrale 1.271,00 €
    expect(screen.getByText(/Pont ANC → ANCC/)).toBeInTheDocument();
  });

  it("le taux sans risque se saisit en pourcentage avec sa source", async () => {
    rendre("methodes", <Methodes />);
    const champ = await screen.findByLabelText(
      "Taux sans risque (OLO 10 ans) (%)",
    );
    await userEvent.type(champ, "3,1");
    await userEvent.type(
      screen.getByLabelText("Source — Taux sans risque (OLO 10 ans)"),
      "OLO 10 ans du 28/11/2026",
    );
    const ligne = champ.closest("tr") as HTMLElement;
    await userEvent.click(
      within(ligne).getByRole("button", { name: "Enregistrer" }),
    );
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([url]) =>
          String(url).endsWith("/hypotheses/rf_olo_10_ans"),
        );
      expect(JSON.parse(String(appel?.[1]?.body))).toEqual({
        valeur: "0.031",
        source: "OLO 10 ans du 28/11/2026",
      });
    });
  });

  it("les paramètres de M3 se modifient et sont renvoyés en chaînes", async () => {
    rendre("methodes", <Methodes />);
    const m3 = (await screen.findByText(/M3 — Valeur de rendement/)).closest(
      "[id='M3']",
    ) as HTMLElement;
    await userEvent.click(
      within(m3).getByRole("button", { name: /Paramètres de la méthode/ }),
    );
    // par défaut : poids des années de référence du dossier ; décocher pour les saisir
    await userEvent.click(
      within(m3).getByLabelText(
        /Pondérer les exercices comme les années de référence/,
      ),
    );
    const poids = within(m3).getByLabelText("Poids 31/12/2024");
    await userEvent.clear(poids);
    await userEvent.type(poids, "0,5");
    await userEvent.click(
      within(m3).getByRole("button", { name: "Enregistrer et recalculer" }),
    );
    await waitFor(() => {
      const p = dernierPut().configs.find((c) => c.instance === "M3")
        ?.parametres as {
        poids_exercices: Record<string, string>;
        ecart_fourchette_k: string;
      };
      expect(p.poids_exercices["2024-12-31"]).toBe("0.5");
      expect(p.ecart_fourchette_k).toBe("0.01");
    });
  });

  it("le plan du DCF s'édite par scénario et refuse une saisie illisible", async () => {
    rendre("methodes", <Methodes />);
    const m4 = (
      await screen.findByText(/M4 — Flux de trésorerie actualisés/)
    ).closest("[id='M4']") as HTMLElement;
    await userEvent.click(
      within(m4).getByRole("button", { name: /Paramètres de la méthode/ }),
    );
    await userEvent.click(within(m4).getByRole("tab", { name: "Optimiste" }));
    const marge = within(m4).getByLabelText("Marge d'EBITDA, année 1");
    await userEvent.clear(marge);
    await userEvent.type(marge, "abc");
    await userEvent.click(
      within(m4).getByRole("button", { name: "Enregistrer et recalculer" }),
    );
    expect(
      within(m4).getByText(
        /Optimiste, année 1 — Marge d'EBITDA : pourcentage illisible/,
      ),
    ).toBeInTheDocument();
    await userEvent.clear(marge);
    await userEvent.type(marge, "30");
    await userEvent.click(
      within(m4).getByRole("button", { name: "Enregistrer et recalculer" }),
    );
    await waitFor(() => {
      const p = dernierPut().configs.find((c) => c.instance === "M4")
        ?.parametres as {
        plan: Record<string, { marge_ebitda: string }[]>;
      };
      expect(p.plan.optimiste?.[0]?.marge_ebitda).toBe("0.3");
    });
  });

  it("M5 : un comparable saisi part avec son multiple en chaîne", async () => {
    rendre("methodes", <Methodes />);
    const m5 = (
      await screen.findByText(/M5 — Multiples de sociétés cotées/)
    ).closest("[id='M5']") as HTMLElement;
    await userEvent.click(
      within(m5).getByRole("button", { name: /Paramètres de la méthode/ }),
    );
    await userEvent.click(
      within(m5).getByRole("button", { name: /Ajouter un comparable/ }),
    );
    await userEvent.type(
      within(m5).getByLabelText("Comparable 1 nom"),
      "Alpha NV",
    );
    await userEvent.click(
      within(m5).getByRole("button", { name: "Enregistrer et recalculer" }),
    );
    expect(
      within(m5).getByText("Alpha NV : source obligatoire."),
    ).toBeInTheDocument();
    await userEvent.type(
      within(m5).getByLabelText("Comparable 1 source"),
      "Bloomberg",
    );
    await userEvent.type(
      within(m5).getByLabelText("Comparable 1 EV/EBITDA saisi"),
      "8,5",
    );
    await userEvent.click(
      within(m5).getByRole("button", { name: "Enregistrer et recalculer" }),
    );
    await waitFor(() => {
      const p = dernierPut().configs.find((c) => c.instance === "M5")
        ?.parametres as {
        comparables: Record<string, unknown>[];
        decote_illiquidite: string | null;
      };
      expect(p.comparables[0]).toMatchObject({
        nom: "Alpha NV",
        source: "Bloomberg",
        ev_ebitda: "8.5",
        ebitda: null,
      });
      expect(p.decote_illiquidite).toBeNull();
    });
  });

  it("M6 : les transactions importées en CSV s'ajoutent au tableau", async () => {
    rendre("methodes", <Methodes />);
    const m6 = (
      await screen.findByText(/M6 — Multiples de transactions/)
    ).closest("[id='M6']") as HTMLElement;
    await userEvent.click(
      within(m6).getByRole("button", { name: /Paramètres de la méthode/ }),
    );
    const fichier = new File(["Date;Cible\n"], "transactions.csv", {
      type: "text/csv",
    });
    await userEvent.upload(
      within(m6).getByLabelText("Importer un CSV (M6)"),
      fichier,
    );
    expect(
      await within(m6).findByDisplayValue("Exemple SRL"),
    ).toBeInTheDocument();
    expect(within(m6).getByDisplayValue("6,5")).toBeInTheDocument();
    expect(
      within(m6).getByText(/1 ligne\(s\) ajoutée\(s\)/),
    ).toBeInTheDocument();
  });

  it("une méthode inactive se paramètre avant activation (M9)", async () => {
    rendre("methodes", <Methodes />);
    const m9 = (await screen.findByText(/M9 — Capacité de reprise/)).closest(
      "details",
    ) as HTMLElement;
    await userEvent.click(within(m9).getByText(/M9 — Capacité de reprise/));
    await userEvent.type(
      within(m9).getByLabelText("Taux du crédit d'acquisition"),
      "5",
    );
    await userEvent.type(
      within(m9).getByLabelText("Apport (part du prix)"),
      "30",
    );
    await userEvent.click(
      within(m9).getByRole("button", { name: "Enregistrer et recalculer" }),
    );
    await waitFor(() => {
      const p = dernierPut().configs.find((c) => c.instance === "M9")
        ?.parametres as Record<string, unknown>;
      expect(p).toMatchObject({
        taux_credit: "0.05",
        part_apport: "0.3",
        base_flux: "moyenne",
        duree_annees: null,
      });
    });
  });
});

describe("M11 — valeur fiscale forfaitaire (art. 102 CIR 92)", () => {
  it("sélectionnée, la carte affiche les limites constatées sur le bilan publié", async () => {
    const m11: MethodResult = {
      ...(EVALUATION.resultats[0] as MethodResult),
      instance: "M11",
      methode_id: "M11",
      nom: "Valeur fiscale forfaitaire (art. 102 CIR 92)",
      famille: "fiscale",
      basse: "300",
      centrale: "300",
      haute: "300",
      etapes: [],
      tableaux: [],
      ratios_cles: [],
      active: true,
      poids: "0",
      poids_normalise: null,
      alertes: [
        {
          code: "art102_ebitda_negatif",
          niveau: "attention",
          message: "EBITDA négatif : la formule se réduit aux fonds propres.",
        },
        {
          code: "art102_valeur_fiscale",
          niveau: "info",
          message: "Valeur fiscale forfaitaire, pas une valeur économique.",
        },
      ],
    };
    const evaluation: Evaluation = {
      ...EVALUATION,
      configs: EVALUATION.configs.map((c) =>
        c.instance === "M11" ? { ...c, active: true, poids: "0" } : c,
      ),
      resultats: [...EVALUATION.resultats, m11],
    };
    const fetchBase = vi.mocked(fetch).getMockImplementation();
    vi.mocked(fetch).mockImplementation((url, init) =>
      String(url).endsWith("/evaluation")
        ? repondre(evaluation)
        : fetchBase!(url, init),
    );
    rendre("choix-methodes", <ChoixMethodes />);
    expect(
      await screen.findByText(/M11 — Valeur fiscale forfaitaire/),
    ).toBeInTheDocument();
    expect(screen.getByText("Fiscale (art. 102 CIR)")).toBeInTheDocument();
    const limites = screen.getByRole("note", {
      name: "Limites de la formule",
    });
    expect(
      within(limites).getByText(/EBITDA négatif : la formule se réduit/),
    ).toBeInTheDocument();
    // l'avertissement d'information reste sur l'écran Méthodes
    expect(within(limites).queryByText(/pas une valeur économique/)).toBeNull();
  });

  it("l'éditeur M11 envoie l'EBITDA fiscal saisi en chaîne", async () => {
    rendre("methodes", <Methodes />);
    const m11 = (
      await screen.findByText(/M11 — Valeur fiscale forfaitaire/)
    ).closest("details") as HTMLElement;
    await userEvent.click(within(m11).getByText(/M11 — Valeur fiscale/));
    await userEvent.type(
      within(m11).getByLabelText("EBITDA (art. 275⁹ CIR 92)"),
      "150000",
    );
    await userEvent.click(
      within(m11).getByRole("button", { name: "Enregistrer et recalculer" }),
    );
    await waitFor(() => {
      const p = dernierPut().configs.find((c) => c.instance === "M11")
        ?.parametres as Record<string, unknown>;
      expect(p).toMatchObject({
        ebitda_fiscal: "150000",
        valeur_transaction_2025: null,
      });
    });
  });
});


import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Analyse, Retraitement } from "@/api/types";
// Réponse réelle du backend sur le dossier fictif des tests unitaires (tools/generer_analyse_frontend.py)
import ANALYSE_JSON from "@/test-fixtures/analyse.json";
import { AnalyseRatios } from "./AnalyseRatios";
import { Retraitements } from "./Retraitements";

const ANALYSE = ANALYSE_JSON as unknown as Analyse;
const RETRAITEMENTS: Retraitement[] = [
  {
    id: "1",
    exercice: "2025-12-31",
    categorie: "remuneration_dirigeant",
    niveau: null,
    libelle: "Rémunération du gérant ramenée au marché",
    code_bnb: null,
    montant: "60",
    impact_fiscal: true,
    justification: "150 payés, marché 90",
  },
];

function repondre(corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: 200 }));
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method && init.method !== "GET") return repondre(RETRAITEMENTS);
      if (url.endsWith("/analyse")) return repondre(ANALYSE);
      if (url.endsWith("/retraitements")) return repondre(RETRAITEMENTS);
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

describe("Écran Analyse et ratios", () => {
  it("affiche chaque ratio par famille avec sa valeur formatée et sa couleur", async () => {
    rendre("ratios", <AnalyseRatios />);
    expect(await screen.findByText("Rentabilité")).toBeInTheDocument();
    expect(screen.getByText("Risque de défaillance")).toBeInTheDocument();
    for (const r of ANALYSE.ratios) expect(screen.getAllByText(r.libelle).length).toBeGreaterThan(0);
    const ligne = screen.getByText(/^Solvabilité \(fonds propres/).closest("tr");
    expect(ligne).not.toBeNull();
    expect(within(ligne as HTMLElement).getByText("40,0 %")).toBeInTheDocument();
  });

  it("l'infobulle d'un ratio donne formule, interprétation, codes BNB et source", async () => {
    rendre("ratios", <AnalyseRatios />);
    await userEvent.hover(await screen.findByText(/^Solvabilité \(fonds propres/));
    const bulle = screen.getByRole("tooltip");
    expect(bulle).toHaveTextContent("Codes BNB");
    expect(bulle).toHaveTextContent("Source");
  });

  it("l'infobulle d'une valeur détaille le calcul et ses entrées", async () => {
    rendre("ratios", <AnalyseRatios />);
    const ligne = (await screen.findByText(/^Solvabilité \(fonds propres/)).closest("tr") as HTMLElement;
    await userEvent.hover(within(ligne).getByText("40,0 %"));
    const bulle = screen.getByRole("tooltip");
    expect(bulle).toHaveTextContent("10/15 ÷ 10/49");
    expect(bulle).toHaveTextContent("10/49 =");
  });
});

describe("Écran Retraitements", () => {
  it("affiche le pont comptable → normatif avec les ajustements automatiques et saisis", async () => {
    rendre("retraitements", <Retraitements />);
    expect(await screen.findByText("Pont comptable → normatif")).toBeInTheDocument();
    expect(screen.getByText("Produits d'exploitation non récurrents")).toBeInTheDocument();
    expect(screen.getAllByText("Rémunération du gérant ramenée au marché").length).toBe(2);
    expect(screen.getByText("Dette nette ajustée")).toBeInTheDocument();
  });

  it("enregistre un retraitement avec un montant en chaîne et une justification", async () => {
    rendre("retraitements", <Retraitements />);
    await userEvent.type(await screen.findByLabelText("Libellé"), "Loyer de l'immeuble du gérant");
    await userEvent.type(screen.getByLabelText(/Effet sur le résultat/), "-12.000,50");
    const bouton = screen.getByRole("button", { name: /Ajouter/ });
    expect(bouton).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Justification (obligatoire)"), "Bail au prix du marché");
    await userEvent.click(bouton);
    await waitFor(() => {
      const appel = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === "POST");
      expect(appel?.[0]).toBe("/api/dossiers/1/retraitements");
      const corps = JSON.parse(String(appel?.[1]?.body)) as Retraitement;
      expect(corps.montant).toBe("-12000.50");
      expect(corps.exercice).toBe("2025-12-31");
    });
  });

  it("une piste hors exploitation préremplit le formulaire", async () => {
    rendre("retraitements", <Retraitements />);
    await userEvent.click(await screen.findByRole("button", { name: /Autres créances/ }));
    expect(screen.getByLabelText("Catégorie")).toHaveValue("hors_exploitation");
    expect(screen.getByLabelText("Libellé")).toHaveValue(
      "Autres créances (dont comptes courants d'associés débiteurs)",
    );
  });

  it("BFR anormal : saisie exigée, bouton qui préremplit la catégorie « BFR normatif »", async () => {
    const n = ANALYSE.normatif;
    if (!n) throw new Error("fixture sans normatif");
    const anormale: Analyse = {
      ...ANALYSE,
      normatif: {
        ...n,
        bfr_saisie_requise: true,
        bfr_proposition: "12193253.4",
        bfr_normatif: { valeur: null, formule: "saisie de l'analyste requise", entrees: {}, notes: [] },
        ecart_bfr: null,
        bfr_historique: n.bfr_historique.map((p, i) =>
          i === n.bfr_historique.length - 1 ? { ...p, anomalie: true, ecart_relatif: "1.857" } : p,
        ),
      },
    };
    vi.mocked(fetch).mockImplementation((url) =>
      repondre(String(url).endsWith("/analyse") ? anormale : RETRAITEMENTS),
    );
    rendre("retraitements", <Retraitements />);
    expect(await screen.findByText(/BFR normatif : saisie requise/)).toBeInTheDocument();
    expect(screen.getByText(/12\.193\.253 €/)).toBeInTheDocument();
    expect(screen.getByLabelText("anomalie")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Saisir" }));
    expect(screen.getByLabelText("Catégorie")).toHaveValue("bfr_normatif");
  });

  it("le régime PME de l'ISOC passe par une surcharge d'hypothèse", async () => {
    rendre("retraitements", <Retraitements />);
    await userEvent.click(await screen.findByLabelText(/taux réduit PME/));
    await waitFor(() => {
      const appel = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === "PUT");
      expect(appel?.[0]).toBe("/api/dossiers/1/hypotheses/isoc_regime_pme");
      expect(JSON.parse(String(appel?.[1]?.body)).valeur).toBe("1");
    });
  });
});

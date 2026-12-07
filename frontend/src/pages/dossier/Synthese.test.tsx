import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Analyse, SyntheseSortie } from "@/api/types";
import ANALYSE_JSON from "@/test-fixtures/analyse.json";
// Réponse réelle du backend sur le dossier fictif (tools/generer_analyse_frontend.py)
import SYNTHESE_JSON from "@/test-fixtures/synthese.json";
import { Synthese } from "./Synthese";

const SYNTHESE = SYNTHESE_JSON as unknown as SyntheseSortie;

function repondre(corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: 200 }));
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "POST" && url.endsWith("/commentaire"))
        return repondre({
          texte: SYNTHESE.trame_commentaire,
          origine: "trame",
        });
      if (init?.method === "PUT")
        return repondre({ ...SYNTHESE, justification_ponderation: "Justifié" });
      return repondre(SYNTHESE);
    }),
  );
  vi.stubGlobal("confirm", () => true);
});
afterEach(() => vi.unstubAllGlobals());

function rendre() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/dossiers/1/synthese"]}>
        <Routes>
          <Route path="/dossiers/:id/synthese" element={<Synthese />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Écran Synthèse", () => {
  it("affiche la fourchette, le football field, la pondération et les écarts", async () => {
    rendre();
    expect(
      (await screen.findAllByText("Valeur de 100 % des fonds propres")).length,
    ).toBe(2); // en tête et ligne de total du tableau
    expect(screen.getAllByText("1.001 €").length).toBeGreaterThan(0); // centrale 1.001,00 €
    expect(
      screen.getByRole("img", {
        name: /Fourchettes par méthode et fourchette finale/,
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Contrôle")).toBeInTheDocument();
    expect(screen.getAllByText(/s'écartent de/).length).toBe(3);
    expect(screen.getAllByText("57 %").length).toBeGreaterThan(0); // poids de M4
    expect(
      screen.getByText(/renseignez le nombre d'actions/),
    ).toBeInTheDocument();
  });

  it("enregistre le contexte et l'application de la prime par méthode", async () => {
    rendre();
    const choix = await screen.findByLabelText("Contexte de l'évaluation");
    expect(screen.getAllByText("à confirmer").length).toBeGreaterThan(1);
    await userEvent.selectOptions(choix, "minoritaire");
    const instance = SYNTHESE.synthese.lignes[0]?.instance ?? "";
    const caseM = screen.getAllByRole("checkbox")[0] as HTMLInputElement;
    await userEvent.click(caseM);
    await waitFor(() => {
      const corps = vi
        .mocked(fetch)
        .mock.calls.filter(([, init]) => init?.method === "PUT")
        .map(
          ([, init]) =>
            JSON.parse(String(init?.body)) as Record<string, unknown>,
        );
      expect(corps).toContainEqual({ contexte_retenu: "minoritaire" });
      expect(corps).toContainEqual({
        facteurs_appliques: { [instance]: !caseM.checked },
      });
    });
  });

  it("propose la trame du commentaire puis enregistre justification et commentaire", async () => {
    rendre();
    await userEvent.click(
      await screen.findByRole("button", { name: /Proposer la trame/ }),
    );
    const commentaire = screen.getByLabelText(
      /Commentaire analytique/,
    ) as HTMLTextAreaElement;
    await waitFor(() =>
      expect(commentaire.value).toMatch(/^Facteurs de valeur/),
    );
    await userEvent.type(
      screen.getByLabelText(/Justification de la pondération/),
      "PME rentable : DCF prépondérant",
    );
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, init]) => init?.method === "PUT");
      const corps = JSON.parse(String(appel?.[1]?.body)) as {
        justification_ponderation: string;
        commentaire: string;
      };
      expect(corps.justification_ponderation).toBe(
        "PME rentable : DCF prépondérant",
      );
      expect(corps.commentaire).toMatch(/^Facteurs de valeur/);
    });
  });

  it("résume la normalisation de l'EBITDA et les décisions justifiées", async () => {
    const analyse = ANALYSE_JSON as unknown as Analyse;
    const pistes = (analyse.pistes ?? []).map((p) =>
      p.detecteur === "frais_prives"
        ? {
            ...p,
            statut: "ecartee" as const,
            decision: {
              statut: "ecartee" as const,
              justification: "Grand livre revu, aucune dépense privée",
              le: null,
            },
          }
        : p,
    );
    vi.mocked(fetch).mockImplementation((url) =>
      String(url).endsWith("/analyse")
        ? repondre({ ...analyse, pistes })
        : String(url).endsWith("/retraitements")
          ? repondre([])
          : repondre(SYNTHESE),
    );
    rendre();
    expect(
      await screen.findByText("Normalisation de l'EBITDA (retraitements)"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/: Grand livre revu, aucune dépense privée/),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voir les retraitements" })).toHaveAttribute(
      "href",
      "/dossiers/1/retraitements",
    );
  });
});

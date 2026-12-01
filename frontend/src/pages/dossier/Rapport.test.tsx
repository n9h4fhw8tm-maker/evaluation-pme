import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ANALYSE_JSON from "@/test-fixtures/analyse.json";
import EVALUATION_JSON from "@/test-fixtures/evaluation.json";
import SYNTHESE_JSON from "@/test-fixtures/synthese.json";
import { Rapport } from "./Rapport";

const VERSION = {
  id: 7,
  horodatage: "2026-11-30T09:05:00Z",
  libelle: "Avant revue",
  resume: {
    basse: "900",
    centrale: "985.63",
    haute: "1100",
    contexte: "controle",
    methodes: ["M3 (43%)", "M4 (57%)"],
  },
};

function corps(url: string, init?: RequestInit): unknown {
  if (url.endsWith("/synthese")) return SYNTHESE_JSON;
  if (url.endsWith("/analyse")) return ANALYSE_JSON;
  if (url.endsWith("/versions"))
    return init?.method === "POST" ? VERSION : [VERSION];
  if (url.endsWith("/restaurer")) return {};
  if (url.endsWith("/reglages/emetteur"))
    return {
      societe: "Optivy",
      nom: "Jean Exemple",
      fonction: null,
      email: null,
      telephone: null,
    };
  return EVALUATION_JSON;
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) =>
      Promise.resolve(
        new Response(JSON.stringify(corps(url, init)), { status: 200 }),
      ),
    ),
  );
  vi.stubGlobal("confirm", () => true);
});
afterEach(() => vi.unstubAllGlobals());

function rendre() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/dossiers/1/rapport"]}>
        <Routes>
          <Route path="/dossiers/:id/rapport" element={<Rapport />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Écran Rapport", () => {
  it("liste les points avant diffusion et propose les trois exports", async () => {
    rendre();
    expect(
      await screen.findByText(/Valeur de 100 % des fonds propres : 1.001 €/),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Justification de la pondération"),
    ).toBeInTheDocument();
    expect(screen.getAllByLabelText("à compléter").length).toBeGreaterThan(0);
    expect(
      await screen.findByText(/8 alerte\(s\) de normalisation à traiter/),
    ).toBeInTheDocument();
    const liens = screen
      .getAllByRole("link", { name: "Télécharger" })
      .map((a) => a.getAttribute("href"));
    expect(
      await screen.findByText(/Optivy — Jean Exemple/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "PowerPoint" }).getAttribute("href"),
    ).toBe("/api/dossiers/1/presentation.pptx");
    expect(screen.getByRole("link", { name: "PDF" }).getAttribute("href")).toBe(
      "/api/dossiers/1/presentation.pdf",
    );
    expect(liens).toEqual([
      "/api/dossiers/1/export.pdf",
      "/api/dossiers/1/export.xlsx",
      "/api/dossiers/1/export.json",
    ]);
  });

  it("enregistre et restaure une version", async () => {
    rendre();
    expect(await screen.findByText("Avant revue")).toBeInTheDocument();
    expect(screen.getByText("M3 (43%), M4 (57%)")).toBeInTheDocument();
    await userEvent.type(
      screen.getByLabelText("Libellé de la version"),
      "Version client",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Enregistrer une version" }),
    );
    await userEvent.click(screen.getByRole("button", { name: /Restaurer/ }));
    await waitFor(() => {
      const appels = vi
        .mocked(fetch)
        .mock.calls.filter(([, init]) => init?.method === "POST")
        .map(([url, init]) => [url, init?.body]);
      expect(appels).toContainEqual([
        "/api/dossiers/1/versions",
        JSON.stringify({ libelle: "Version client" }),
      ]);
      expect(appels).toContainEqual([
        "/api/dossiers/1/versions/7/restaurer",
        undefined,
      ]);
    });
  });
});

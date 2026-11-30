import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import EVALUATION_JSON from "@/test-fixtures/evaluation.json";
import SYNTHESE_JSON from "@/test-fixtures/synthese.json";
import { Rapport } from "./Rapport";

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      Promise.resolve(
        new Response(
          JSON.stringify(
            url.endsWith("/synthese") ? SYNTHESE_JSON : EVALUATION_JSON,
          ),
          { status: 200 },
        ),
      ),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

describe("Écran Rapport", () => {
  it("liste les points avant diffusion et propose les trois exports", async () => {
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
    expect(
      await screen.findByText(/Valeur de 100 % des fonds propres : 986 €/),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Justification de la pondération"),
    ).toBeInTheDocument();
    expect(screen.getAllByLabelText("à compléter").length).toBeGreaterThan(0);
    const liens = screen
      .getAllByRole("link", { name: "Télécharger" })
      .map((a) => a.getAttribute("href"));
    expect(liens).toEqual([
      "/api/dossiers/1/export.pdf",
      "/api/dossiers/1/export.xlsx",
      "/api/dossiers/1/export.json",
    ]);
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { FichierImport, SuppressionImport } from "@/api/types";
import { Import } from "./Import";

const FICHIERS: FichierImport[] = [
  { id: 4, nom: "bilan_2024.pdf", format: "pdf_comptable", taille: 1000, importe_le: "2026-12-09T10:00:00", pages: 4, rapport: null },
  { id: 3, nom: "depot.csv", format: "csv", taille: 500, importe_le: "2026-12-08T10:00:00", pages: null, rapport: null },
];
const SUPPRESSION: SuppressionImport = {
  fichier: "bilan_2024.pdf",
  exercices_recalcules: ["2024-12-31"],
  exercices_supprimes: [],
  alertes: [],
};

function repondre(corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: 200 }));
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "DELETE") return repondre(SUPPRESSION);
      if (url.endsWith("/imports")) return repondre(FICHIERS);
      if (url.endsWith("/exercices")) return repondre([]);
      if (url.endsWith("/analyse")) return repondre({ exercices: [], donnees_manquantes: [] });
      return repondre({});
    }),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function rendre() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/dossiers/1/import"]}>
        <Routes>
          <Route path="/dossiers/:id/import" element={<Import />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Écran Import — suppression d'un fichier", () => {
  it("demande confirmation puis retire le fichier de l'analyse", async () => {
    const confirmer = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    rendre();
    expect(await screen.findByText("PDF COMPTABLE")).toBeInTheDocument();
    const bouton = screen.getByRole("button", { name: "Supprimer bilan_2024.pdf de l'analyse" });
    await userEvent.click(bouton);
    expect(confirmer).toHaveBeenCalledTimes(1);
    expect(vi.mocked(fetch).mock.calls.some(([, i]) => i?.method === "DELETE")).toBe(false);
    await userEvent.click(bouton);
    await waitFor(() => {
      const appel = vi.mocked(fetch).mock.calls.find(([, i]) => i?.method === "DELETE");
      expect(appel?.[0]).toBe("/api/dossiers/1/imports/4");
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      "« bilan_2024.pdf » supprimé de l'analyse. Exercice(s) reconstitué(s) : 31/12/2024.",
    );
  });
});

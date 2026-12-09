import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DossierResume } from "@/api/types";
import { DossiersListe } from "./DossiersListe";

const resume = (
  id: number,
  nom: string,
  archive: string | null,
): DossierResume => ({
  id,
  denomination: nom,
  bce: null,
  forme_juridique: "SRL",
  date_evaluation: "2025-12-31",
  objet: null,
  profil: null,
  nombre_exercices: 3,
  modifie_le: "2026-12-01T10:00:00",
  archive_le: archive,
});

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      const corps =
        init?.method === "POST" || init?.method === "DELETE"
          ? null
          : url.endsWith("/archives/nombre")
            ? { nombre: 1 }
            : url.includes("archives=true")
              ? [resume(2, "Ancienne SRL", "2026-11-30T09:00:00")]
              : [resume(1, "En cours SA", null)];
      return Promise.resolve(
        corps === null
          ? new Response(null, { status: 204 })
          : new Response(JSON.stringify(corps), { status: 200 }),
      );
    }),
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
        <DossiersListe />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const appel = (methode: string) =>
  vi.mocked(fetch).mock.calls.find(([, i]) => i?.method === methode)?.[0];

describe("Écran d'accueil : archives et suppression", () => {
  it("archive une valorisation puis affiche et restaure les archives", async () => {
    rendre();
    expect(await screen.findByText("En cours SA")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Archiver En cours SA" }),
    );
    await waitFor(() => expect(appel("POST")).toBe("/api/dossiers/1/archiver"));

    await userEvent.click(
      await screen.findByRole("button", { name: /Archives \(1\)/ }),
    );
    expect(await screen.findByText("Ancienne SRL")).toBeInTheDocument();
    expect(screen.getByText("Valorisations archivées")).toBeInTheDocument();
    expect(screen.getByText("30/11/2026")).toBeInTheDocument();
    vi.mocked(fetch).mockClear();
    await userEvent.click(
      screen.getByRole("button", { name: "Restaurer Ancienne SRL" }),
    );
    await waitFor(() =>
      expect(appel("POST")).toBe("/api/dossiers/2/desarchiver"),
    );
    await userEvent.click(
      screen.getByRole("button", { name: /Retour aux valorisations en cours/ }),
    );
    expect(await screen.findByText("En cours SA")).toBeInTheDocument();
  });

  it("supprime définitivement après confirmation seulement", async () => {
    const confirmer = vi.spyOn(window, "confirm").mockReturnValueOnce(false);
    rendre();
    const bouton = await screen.findByRole("button", {
      name: "Supprimer En cours SA",
    });
    await userEvent.click(bouton);
    expect(confirmer).toHaveBeenCalledWith(
      expect.stringContaining("Supprimer définitivement « En cours SA »"),
    );
    expect(appel("DELETE")).toBeUndefined();
    confirmer.mockReturnValueOnce(true);
    await userEvent.click(bouton);
    await waitFor(() => expect(appel("DELETE")).toBe("/api/dossiers/1"));
    confirmer.mockRestore();
  });
});

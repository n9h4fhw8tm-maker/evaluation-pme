import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import type { DossierResume } from "./api/types";

const DOSSIERS: DossierResume[] = [
  {
    id: 1,
    denomination: "Alpha SRL",
    bce: "0123456749",
    forme_juridique: "SRL",
    date_evaluation: "2026-06-30",
    objet: "cession_100",
    profil: "pme_operationnelle",
    nombre_exercices: 5,
    modifie_le: "2026-11-30T09:00:00Z",
  },
];

function rendre(route: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function repondre(corps: unknown, statut = 200) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      if (url.startsWith("/api/health"))
        return repondre({ statut: "ok", version_parametres: "2026-11-30", llm_disponible: false });
      if (url.startsWith("/api/dossiers")) return repondre(DOSSIERS);
      return repondre({}, 404);
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

describe("Liste des dossiers", () => {
  it("affiche les dossiers au format belge", async () => {
    rendre("/");
    expect(await screen.findByText("Alpha SRL")).toBeInTheDocument();
    expect(screen.getByText("0123.456.749")).toBeInTheDocument();
    expect(screen.getByText("30/06/2026")).toBeInTheDocument();
    expect(screen.getByText("Cession à 100 %")).toBeInTheDocument();
    expect(await screen.findByText("IA de secours désactivée")).toBeInTheDocument();
  });

  it("transmet la recherche à l'API", async () => {
    rendre("/");
    await userEvent.type(screen.getByLabelText(/Rechercher/), "alpha");
    await waitFor(() =>
      expect(vi.mocked(fetch).mock.calls.some(([u]) => String(u).includes("q=alpha"))).toBe(true),
    );
  });
});

describe("Nouveau dossier", () => {
  it("refuse un BCE invalide sans appeler l'API", async () => {
    rendre("/dossiers/nouveau");
    await userEvent.type(screen.getByLabelText("Dénomination"), "Beta SA");
    await userEvent.type(screen.getByLabelText(/BCE/), "0123456748");
    await userEvent.click(screen.getByRole("button", { name: "Créer le dossier" }));
    expect(await screen.findByText(/clé de contrôle modulo 97/)).toBeInTheDocument();
    expect(vi.mocked(fetch).mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  });

  it("envoie la quote-part en chaîne décimale", async () => {
    vi.mocked(fetch).mockImplementation((url, init) => {
      if (init?.method === "POST") return repondre({ id: 7, societe: { denomination: "Beta SA" } }, 201);
      return repondre(String(url).startsWith("/api/dossiers") ? DOSSIERS : {});
    });
    rendre("/dossiers/nouveau");
    await userEvent.type(screen.getByLabelText("Dénomination"), "Beta SA");
    await userEvent.clear(screen.getByLabelText(/Quote-part/));
    await userEvent.type(screen.getByLabelText(/Quote-part/), "30,5");
    await userEvent.click(screen.getByRole("button", { name: "Créer le dossier" }));
    await waitFor(() => {
      const post = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === "POST");
      expect(post).toBeDefined();
      const corps = JSON.parse(String(post?.[1]?.body));
      expect(corps.contexte.quote_part_evaluee).toBe("0.305");
      expect(corps.societe.denomination).toBe("Beta SA");
    });
  });
});

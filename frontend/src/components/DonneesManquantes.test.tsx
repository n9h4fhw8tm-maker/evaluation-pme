import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DonneeManquante } from "@/api/types";
import { DonneesManquantes } from "./DonneesManquantes";

const ELEMENTS: DonneeManquante[] = [
  {
    id: "comptes_bilan_2024-12-31",
    categorie: "etats",
    exercices: ["2024-12-31"],
    libelle: "Bilan absent pour l'exercice clôturé le 31/12/2024 (seul le compte de résultats a été importé).",
    impact: "Fonds propres, dette nette, BFR inconnus pour cet exercice.",
    document: "Bilan détaillé au 31/12/2024.",
    question: "Pouvez-vous nous transmettre le bilan détaillé au 31/12/2024 ?",
    priorite: "eleve",
    localisations: [],
    incluse: false,
    repondue: false,
  },
  {
    id: "comptes_chiffre_affaires",
    categorie: "rubriques",
    exercices: ["2024-12-31"],
    libelle: "Chiffre d'affaires (70) non publié.",
    impact: "Marges sur ventes indisponibles.",
    document: "Compte de résultats détaillé.",
    question: "Pouvez-vous nous communiquer le chiffre d'affaires ?",
    priorite: "moyen",
    localisations: [
      {
        exercice: "2024-12-31",
        code: "9900",
        libelle: "Marge brute d'exploitation",
        emplacement: "Compte de résultats",
        montant: "235000.00",
      },
    ],
    incluse: true,
    repondue: false,
  },
];

let corps: unknown[] = [];

beforeEach(() => {
  corps = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === "PUT") corps.push(JSON.parse(String(init.body)));
      return Promise.resolve(new Response(JSON.stringify({ reponses: {} }), { status: 200 }));
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function rendre(elements = ELEMENTS) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DonneesManquantes did={7} elements={elements} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DonneesManquantes", () => {
  it("liste ce qui manque, son effet, le document et les chiffres publiés", () => {
    rendre();
    expect(screen.getByText("2 information(s) manquante(s)")).toBeInTheDocument();
    expect(screen.getByText(/Bilan absent pour l'exercice clôturé le 31\/12\/2024/)).toBeInTheDocument();
    expect(screen.getByText(/Effet sur les calculs : Fonds propres/)).toBeInTheDocument();
    expect(screen.getByText(/rubrique 9900 « Marge brute d'exploitation »/)).toBeInTheDocument();
    expect(screen.getByText("Demandée au client")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Voir le questionnaire client/ })).toHaveAttribute(
      "href",
      "/dossiers/7/questionnaire",
    );
  });

  it("ajoute une information aux questions au client", async () => {
    rendre();
    const cases = screen.getAllByRole("checkbox", { name: "Inclure dans les questions au client" });
    await userEvent.click(cases[0]!);
    await waitFor(() =>
      expect(corps).toEqual([{ ids: ["comptes_chiffre_affaires", "comptes_bilan_2024-12-31"] }]),
    );
    await userEvent.click(screen.getByRole("button", { name: "Tout inclure dans les questions au client" }));
    await waitFor(() => expect(corps).toHaveLength(2));
  });

  it("n'affiche rien sans information manquante", () => {
    const { container } = rendre([]);
    expect(container).toBeEmptyDOMElement();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReperesMarcheWallon } from "@/api/types";
import { ReperesWallons } from "./ReperesWallons";

const REPERES: ReperesMarcheWallon = {
  source: "Wallonie Entreprendre (2025)",
  annee: 2024,
  multiple_moyen: "5.7",
  multiple_vlerick_belgique: "6.5",
  par_tranche: [
    { tranche: "0 à 1 M€", m2022: "5.2", m2023: "5.4", m2024: "5.1" },
  ],
  par_secteur: [{ secteur: "Commerce de détail alimentaire", multiple: "5.5" }],
  effort_propre: [{ type_acquereur: "Acquéreur financier", part: "0.57" }],
  apport_recommande_banques: "25 à 30 % du prix pour les reprises externes",
  part_credit_vendeur: "0.29",
  part_earn_out: "0.14",
};

beforeEach(() =>
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(new Response(JSON.stringify(REPERES), { status: 200 })),
    ),
  ),
);
afterEach(() => vi.unstubAllGlobals());

function rendre(element: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>{element}</QueryClientProvider>,
  );
}

describe("Repères de marché wallons", () => {
  it("ajoute le multiple moyen d'un secteur comme transaction de référence (M6)", async () => {
    const ajouter = vi.fn();
    rendre(<ReperesWallons vue="multiples" onAjouterSecteur={ajouter} />);
    await userEvent.click(await screen.findByText(/Repères de marché/));
    expect(screen.getByText("5,1×")).toBeInTheDocument();
    await userEvent.selectOptions(
      screen.getByLabelText("Secteur (Wallonie Entreprendre 2024)"),
      "Commerce de détail alimentaire",
    );
    await userEvent.click(
      screen.getByRole("button", {
        name: "Ajouter comme transaction de référence",
      }),
    );
    expect(ajouter).toHaveBeenCalledWith(
      "Commerce de détail alimentaire",
      "5.5",
      "Wallonie Entreprendre (2025), p. 15",
    );
  });

  it("affiche l'effort propre par type d'acquéreur (M9)", async () => {
    rendre(<ReperesWallons vue="effort" />);
    await userEvent.click(await screen.findByText(/Repères de marché/));
    expect(screen.getByText("Acquéreur financier")).toBeInTheDocument();
    expect(screen.getByText("57 %")).toBeInTheDocument();
  });
});

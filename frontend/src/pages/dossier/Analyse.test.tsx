import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type {
  OptionRetraitement,
  Analyse,
  ModeleNormalisation,
  PisteNormalisation,
  Retraitement,
} from "@/api/types";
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

const BIBLIOTHEQUE: ModeleNormalisation[] = [
  {
    id: "remuneration_dirigeant",
    groupe: "Rémunérations et personnel",
    libelle: "Rémunération du dirigeant au niveau de marché",
    categorie: "remuneration_dirigeant",
    niveau: "exploitation",
    mode: "ecart",
    nature: "charge",
    impact_fiscal: true,
    aide: "Remplace la rémunération comptabilisée par le coût d'un dirigeant de marché.",
    justification: "Rémunération du management établie à un niveau de marché.",
    exemple: "Rémunération portée au coût d'un directeur salarié de marché.",
  },
];

const OPTION: OptionRetraitement = {
  id: "autres_charges_exploitation:2025#1",
  libelle: "Ramener le poste à son niveau habituel (médiane)",
  methode_calcul: "Retraitement = écart entre 640/8 publié et la médiane.",
  montants: { "2025-12-31": "45" },
  proposition: {
    "2025-12-31": {
      valeur_comptable: "60",
      valeur_normative: "15",
      effet: "45",
    },
  },
  nature: "charge",
  sens: "hausse_ebitda",
  defendabilite: "B",
  avantages: "Montant identifiable dans les comptes publiés.",
  risques: "Nature à documenter.",
  contrepartie: null,
  hypotheses: [],
  modele: "remuneration_dirigeant",
  niveau: "exploitation",
  pro_forma: false,
  ne_pas_retraiter: false,
};

const ANOMALIE: PisteNormalisation = {
  id: "autres_charges_exploitation:2025",
  a_verifier: "Détail du compte 64.",
  codes_bnb: ["640/8"],
  exercices: ["2025-12-31"],
  observations: {},
  reference: "15",
  source: "Quality of Earnings",
  detecteur: "autres_charges_exploitation",
  type: "anomalie",
  famille: "B",
  code: "B-01",
  niveau: "attention",
  titre: "Autres charges d'exploitation inhabituelles (640/8)",
  constat: "2025 : 60 € contre une médiane de 15 €.",
  nature: "charge",
  proposition: OPTION.proposition,
  localisations: [
    {
      exercice: "2025-12-31",
      code: "640/8",
      libelle: "Autres charges d'exploitation",
      emplacement: "Compte de résultats",
      montant: "60",
    },
  ],
  preuves: ["comptes_publies"],
  recurrence:
    "Présent dans 1 des 3 derniers exercices : non récurrent au sens du test P3.",
  options: [
    OPTION,
    {
      ...OPTION,
      id: "autres_charges_exploitation:2025#2",
      libelle: "Ne pas retraiter",
      montants: {},
      proposition: {},
      defendabilite: "C",
      modele: null,
      ne_pas_retraiter: true,
    },
  ],
  option_recommandee: OPTION.id,
  justification_recommandation: "Montant identifiable.",
  pourquoi: "Une charge ponctuelle n'est pas récurrente.",
  fondements: ["Avis CNC 2016/24 (produits et charges non récurrents)"],
  statut_suggestion: "recommande",
  materialite: "0.3",
  questions: [],
  modele: "remuneration_dirigeant",
  modeles_alternatifs: [],
  lien: null,
  statut: "a_traiter",
  decision: null,
  retraitements: [],
};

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
      if (url.endsWith("/referentiel/normalisations"))
        return repondre(BIBLIOTHEQUE);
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

describe("Écran Analyse et ratios", () => {
  it("affiche chaque ratio par famille avec sa valeur formatée et sa couleur", async () => {
    rendre("ratios", <AnalyseRatios />);
    expect(await screen.findByText("Rentabilité")).toBeInTheDocument();
    expect(screen.getByText("Risque de défaillance")).toBeInTheDocument();
    for (const r of ANALYSE.ratios)
      expect(screen.getAllByText(r.libelle).length).toBeGreaterThan(0);
    const ligne = screen
      .getByText(/^Solvabilité \(fonds propres/)
      .closest("tr");
    expect(ligne).not.toBeNull();
    expect(
      within(ligne as HTMLElement).getByText("40,0 %"),
    ).toBeInTheDocument();
  });

  it("l'infobulle d'un ratio donne formule, interprétation, codes BNB et source", async () => {
    rendre("ratios", <AnalyseRatios />);
    await userEvent.hover(
      await screen.findByText(/^Solvabilité \(fonds propres/),
    );
    const bulle = screen.getByRole("tooltip");
    expect(bulle).toHaveTextContent("Codes BNB");
    expect(bulle).toHaveTextContent("Source");
  });

  it("l'infobulle d'une valeur détaille le calcul et ses entrées", async () => {
    rendre("ratios", <AnalyseRatios />);
    const ligne = (
      await screen.findByText(/^Solvabilité \(fonds propres/)
    ).closest("tr") as HTMLElement;
    await userEvent.hover(within(ligne).getByText("40,0 %"));
    const bulle = screen.getByRole("tooltip");
    expect(bulle).toHaveTextContent("10/15 ÷ 10/49");
    expect(bulle).toHaveTextContent("10/49 =");
  });
});

describe("Écran Retraitements", () => {
  it("affiche le compte de résultats normalisé, la moyenne pondérée et la base retenue", async () => {
    rendre("retraitements", <Retraitements />);
    expect(
      await screen.findByText("Compte de résultats normalisé"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Base normative retenue pour l'évaluation"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Produits d'exploitation non récurrents"),
    ).toBeInTheDocument();
    // ligne du tableau (cliquable) et détail des retraitements saisis
    expect(
      screen.getAllByText("Rémunération du gérant ramenée au marché").length,
    ).toBe(2);
    expect(screen.getAllByText("Moyenne pondérée").length).toBe(2); // badge et colonne
    expect(screen.getAllByText(/^poids 60(,0)? %$/).length).toBeGreaterThan(0); // 1 / 2 / 3 sur 2 exercices
    expect(screen.getByText("Dette nette ajustée")).toBeInTheDocument();
  });

  it("ajoute une normalisation de la bibliothèque sur plusieurs exercices (écart au marché)", async () => {
    rendre("retraitements", <Retraitements />);
    await userEvent.click(
      await screen.findByRole("button", { name: /Ajouter une normalisation/ }),
    );
    await userEvent.click(
      await screen.findByRole("button", {
        name: /Rémunération du dirigeant au niveau de marché/,
      }),
    );
    expect(screen.getByLabelText("Libellé")).toHaveValue(
      "Rémunération du dirigeant au niveau de marché",
    );
    await userEvent.type(screen.getByLabelText("Montant 31/12/2024"), "65.000");
    await userEvent.type(screen.getByLabelText("Montant 31/12/2025"), "70.000");
    await userEvent.type(
      screen.getByLabelText(/Montant normatif \(marché\), chaque exercice/),
      "120.000",
    );
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => {
      const corps = vi
        .mocked(fetch)
        .mock.calls.filter(([, init]) => init?.method === "POST")
        .map(([, init]) => JSON.parse(String(init?.body)) as Retraitement);
      expect(corps).toHaveLength(2);
      expect(corps[0]).toMatchObject({
        exercice: "2024-12-31",
        nature: "charge",
        valeur_comptable: "65000",
        valeur_normative: "120000",
        modele: "remuneration_dirigeant",
      });
      expect(corps[1]?.valeur_comptable).toBe("70000");
    });
  });

  it("base recommandée justifiée et base distincte pour les méthodes de multiples", async () => {
    rendre("retraitements", <Retraitements />);
    const encadre = await screen.findByLabelText("Base recommandée");
    expect(encadre).toHaveTextContent(
      "Base recommandée : moyenne pondérée (1 / 2 / 3)",
    );
    expect(encadre).toHaveTextContent("appliquée");
    expect(encadre).toHaveTextContent(/Tendance continue à la hausse/);
    expect(
      screen.getByRole("radio", { name: /Dernier exercice normalisé/ }),
    ).toBeChecked();
    const multiples = screen.getAllByRole("radio", {
      name: /Moyenne pondérée des années de référence/,
    })[1]!;
    await userEvent.click(multiples);
    await waitFor(() => {
      const corps = vi
        .mocked(fetch)
        .mock.calls.filter(
          ([url, init]) =>
            init?.method === "PUT" && String(url).endsWith("/normalisation"),
        )
        .map(
          ([, init]) =>
            JSON.parse(String(init?.body)) as Record<string, unknown>,
        );
      expect(corps[0]).toMatchObject({ base_multiples: "moyenne_ponderee" });
    });
  });

  it("les préréglages de poids et la valeur fixée passent par les paramètres de normalisation", async () => {
    rendre("retraitements", <Retraitements />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Poids égaux" }),
    );
    await userEvent.click(
      screen.getByLabelText("Fixer Amortissements normatifs"),
    );
    await userEvent.type(
      screen.getByLabelText("Valeur retenue — Amortissements normatifs"),
      "54.000",
    );
    await userEvent.type(
      screen.getByLabelText("Justification — Amortissements normatifs"),
      "Investissement annuel moyen",
    );
    await userEvent.click(screen.getByRole("button", { name: "Fixer" }));
    await waitFor(() => {
      const corps = vi
        .mocked(fetch)
        .mock.calls.filter(
          ([url, init]) =>
            init?.method === "PUT" && String(url).endsWith("/normalisation"),
        )
        .map(
          ([, init]) =>
            JSON.parse(String(init?.body)) as Record<string, unknown>,
        );
      expect(corps[0]).toMatchObject({
        poids: { "2024-12-31": "1", "2025-12-31": "1" },
      });
      expect(corps[1]).toMatchObject({
        valeurs_retenues: {
          amortissements: {
            valeur: "54000",
            justification: "Investissement annuel moyen",
          },
        },
      });
    });
  });

  it("une piste hors exploitation préremplit l'éditeur (élément de bilan)", async () => {
    rendre("retraitements", <Retraitements />);
    await userEvent.click(
      await screen.findByRole("button", { name: /Autres créances/ }),
    );
    expect(screen.getByLabelText("Catégorie")).toHaveValue("hors_exploitation");
    expect(screen.getByLabelText("Mode de saisie")).toHaveValue("bilan");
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
        bfr_normatif: {
          valeur: null,
          formule: "saisie de l'analyste requise",
          entrees: {},
          notes: [],
        },
        ecart_bfr: null,
        bfr_historique: n.bfr_historique.map((p, i) =>
          i === n.bfr_historique.length - 1
            ? { ...p, anomalie: true, ecart_relatif: "1.857" }
            : p,
        ),
      },
    };
    vi.mocked(fetch).mockImplementation((url) =>
      repondre(String(url).endsWith("/analyse") ? anormale : RETRAITEMENTS),
    );
    rendre("retraitements", <Retraitements />);
    expect(
      await screen.findByText(/BFR normatif : saisie requise/),
    ).toBeInTheDocument();
    expect(screen.getByText(/12\.193\.253 €/)).toBeInTheDocument();
    expect(screen.getByLabelText("anomalie")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Saisir" }));
    expect(screen.getByLabelText("Catégorie")).toHaveValue("bfr_normatif");
  });

  it("alertes de normalisation : point de contrôle marqué vérifié avec justification", async () => {
    rendre("retraitements", <Retraitements />);
    expect(
      await screen.findByText(
        "Retraitements de l'EBITDA : anomalies détectées",
      ),
    ).toBeInTheDocument();
    const ligne = screen
      .getByText("Dépenses personnelles ou non opérationnelles")
      .closest("li") as HTMLElement;
    // montant non publié : retraitement manuel signalé sur l'alerte et dans l'en-tête
    expect(
      within(ligne).getByText(
        /^Retraitement manuel nécessaire si le point est confirmé/,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /alerte\(s\) nécessitent un retraitement ou une validation manuelle/,
      ),
    ).toBeInTheDocument();
    await userEvent.click(
      within(ligne).getByRole("button", { name: "Vérifié, rien à retraiter" }),
    );
    const confirmer = within(ligne).getByRole("button", { name: "Confirmer" });
    expect(confirmer).toBeDisabled(); // justification obligatoire
    await userEvent.type(
      within(ligne).getByLabelText(/^Justification/),
      "Grand livre revu",
    );
    await userEvent.click(confirmer);
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, init]) => init?.method === "PUT");
      expect(appel?.[0]).toBe("/api/dossiers/1/pistes/frais_prives");
      expect(JSON.parse(String(appel?.[1]?.body))).toEqual({
        statut: "verifiee",
        justification: "Grand livre revu",
      });
    });
  });

  it("alerte chiffrée : « Retraiter » préremplit l'éditeur et rattache le retraitement", async () => {
    const anomalie = ANOMALIE;
    const avecAnomalie: Analyse = { ...ANALYSE, pistes: [anomalie] };
    vi.mocked(fetch).mockImplementation((url, init) => {
      if (init?.method && init.method !== "GET") return repondre(RETRAITEMENTS);
      if (String(url).endsWith("/analyse")) return repondre(avecAnomalie);
      if (String(url).endsWith("/referentiel/normalisations"))
        return repondre(BIBLIOTHEQUE);
      return repondre(RETRAITEMENTS);
    });
    rendre("retraitements", <Retraitements />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Retraiter" }),
    );
    expect(screen.getByText(/^Alerte : Autres charges/)).toBeInTheDocument();
    expect(screen.getByLabelText("Montant 31/12/2025")).toHaveValue("60");
    expect(screen.getByLabelText("Montant normatif 31/12/2025")).toHaveValue(
      "15",
    );
    await userEvent.selectOptions(
      screen.getByLabelText("Origine de l'ajustement"),
      "direction",
    );
    await userEvent.type(
      screen.getByLabelText("Pièce justificative"),
      "Facture",
    );
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, init]) => init?.method === "POST");
      const corps = JSON.parse(String(appel?.[1]?.body)) as Retraitement;
      expect(corps).toMatchObject({
        exercice: "2025-12-31",
        piste: "autres_charges_exploitation:2025",
        origine: "direction",
        piece_justificative: "Facture",
        valeur_comptable: "60",
        valeur_normative: "15",
      });
    });
  });

  it("le régime PME de l'ISOC passe par une surcharge d'hypothèse", async () => {
    rendre("retraitements", <Retraitements />);
    await userEvent.click(await screen.findByLabelText(/taux réduit PME/));
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([, init]) => init?.method === "PUT");
      expect(appel?.[0]).toBe("/api/dossiers/1/hypotheses/isoc_regime_pme");
      expect(JSON.parse(String(appel?.[1]?.body)).valeur).toBe("1");
    });
  });

  it("moteur : accepter la recommandation, tout accepter, pont et questions", async () => {
    const avecAnomalie: Analyse = {
      ...ANALYSE,
      pistes: [ANOMALIE, ...(ANALYSE.pistes ?? [])],
      qoe: ANALYSE.qoe
        ? { ...ANALYSE.qoe, recommandations_en_attente: 1 }
        : null,
    };
    vi.mocked(fetch).mockImplementation((url, init) => {
      if (String(url).endsWith("/accepter-recommandations"))
        return repondre({
          acceptees: ["B-01"],
          retraitements: 1,
          ignorees: [],
        });
      if (init?.method && init.method !== "GET") return repondre({});
      if (String(url).endsWith("/analyse")) return repondre(avecAnomalie);
      if (String(url).endsWith("/referentiel/normalisations"))
        return repondre(BIBLIOTHEQUE);
      return repondre(RETRAITEMENTS);
    });
    rendre("retraitements", <Retraitements />);
    const ligne = (await screen.findByText(ANOMALIE.titre)).closest(
      "li",
    ) as HTMLElement;
    expect(within(ligne).getByText("Recommandé")).toBeInTheDocument();
    expect(within(ligne).queryByLabelText("Action manuelle (B-01)")).toBeNull();
    const pourquoi = within(ligne).getByLabelText("Pourquoi (B-01)");
    expect(pourquoi).toHaveTextContent(/Pourquoi ce retraitement est suggéré/);
    expect(pourquoi).toHaveTextContent(/Fondements : Avis CNC 2016\/24/);
    expect(within(ligne).getByText(/2025 : \+45 €/)).toBeInTheDocument();
    // localisation et options dans le détail
    await userEvent.click(
      within(ligne).getByRole("button", { name: /Options, localisation/ }),
    );
    expect(
      within(ligne).getByText(/Compte de résultats, rubrique 640\/8/),
    ).toBeInTheDocument();
    expect(within(ligne).getAllByText("B — normatif étayé")).toHaveLength(2);
    await userEvent.click(
      within(ligne).getByRole("button", {
        name: "Accepter la recommandation (B-01)",
      }),
    );
    await waitFor(() => {
      const appel = vi
        .mocked(fetch)
        .mock.calls.find(([url]) => String(url).endsWith("/accepter"));
      expect(appel?.[0]).toBe(
        "/api/dossiers/1/pistes/autres_charges_exploitation%3A2025/accepter",
      );
      expect(JSON.parse(String(appel?.[1]?.body))).toEqual({
        option: OPTION.id,
        justification: null,
      });
    });
    await userEvent.click(
      screen.getByRole("button", { name: /Accepter les 1 recommandation/ }),
    );
    expect(
      await screen.findByText(/1 recommandation\(s\) acceptée\(s\) \(B-01\)/),
    ).toBeInTheDocument();
    // pont par famille et questions au client
    const pont = screen.getByRole("table", {
      name: "Pont de l'EBITDA publié à l'EBITDA normalisé",
    });
    expect(
      within(pont).getByText(/76A \/ 66A exclus automatiquement/),
    ).toBeInTheDocument();
    expect(
      within(pont).getByText("EBITDA normalisé (retraitements acceptés)"),
    ).toBeInTheDocument();
    expect(screen.getByText(/^Questions au client/)).toBeInTheDocument();
  });

  it("l'éditeur reporte les montants publiés de chaque exercice et n'enregistre que l'écart", async () => {
    const proposition = {
      "2023-12-31": {
        valeur_comptable: "15",
        valeur_normative: "15",
        effet: "0",
      },
      "2024-12-31": {
        valeur_comptable: "15",
        valeur_normative: "15",
        effet: "0",
      },
      "2025-12-31": {
        valeur_comptable: "60",
        valeur_normative: "15",
        effet: "45",
      },
    };
    const anomalie: PisteNormalisation = {
      ...ANOMALIE,
      proposition,
      options: [{ ...OPTION, proposition }, ...ANOMALIE.options.slice(1)],
      serie_publiee: {
        code: "640/8",
        libelle: "Autres charges d'exploitation",
        emplacement: "Compte de résultats",
        source: "comptes",
        valeurs: { "2023-12-31": "15", "2024-12-31": "15", "2025-12-31": "60" },
      },
    };
    vi.mocked(fetch).mockImplementation((url, init) => {
      if (init?.method && init.method !== "GET") return repondre(RETRAITEMENTS);
      if (String(url).endsWith("/analyse"))
        return repondre({ ...ANALYSE, pistes: [anomalie] });
      if (String(url).endsWith("/referentiel/normalisations"))
        return repondre(BIBLIOTHEQUE);
      return repondre(RETRAITEMENTS);
    });
    rendre("retraitements", <Retraitements />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Retraiter" }),
    );
    expect(
      screen.getByText(/^Publié — 640\/8 « Autres charges d'exploitation »/),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Montant 31/12/2024")).toHaveValue("15");
    expect(screen.getByLabelText("Montant normatif 31/12/2024")).toHaveValue(
      "15",
    );
    expect(screen.getByLabelText("Montant 31/12/2025")).toHaveValue("60");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => {
      const posts = vi
        .mocked(fetch)
        .mock.calls.filter(([, init]) => init?.method === "POST");
      expect(posts).toHaveLength(1); // 2023 et 2024 sans écart : non enregistrés
      expect(JSON.parse(String(posts[0]?.[1]?.body))).toMatchObject({
        exercice: "2025-12-31",
        valeur_comptable: "60",
        valeur_normative: "15",
      });
    });
  });
});

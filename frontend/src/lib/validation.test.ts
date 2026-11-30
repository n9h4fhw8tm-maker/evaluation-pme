import { describe, expect, it } from "vitest";
import { bceValide, pourcentVersFraction, schemaNouveauDossier } from "./validation";

// Numéro fictif construit avec la clé modulo 97 : 01234567 → clé 97 − (1234567 mod 97) = 49
const BCE_FICTIF = "0123456749";

describe("bceValide", () => {
  it("accepte un numéro valide, avec ou sans ponctuation", () => {
    expect(bceValide(BCE_FICTIF)).toBe(true);
    expect(bceValide("BE 0123.456.749")).toBe(true);
  });
  it("refuse une clé erronée ou une longueur incorrecte", () => {
    expect(bceValide("0123456748")).toBe(false);
    expect(bceValide("123")).toBe(false);
  });
});

describe("pourcentVersFraction", () => {
  it.each([
    ["100", "1.00"],
    ["30", "0.30"],
    ["30,5", "0.305"],
    ["5", "0.05"],
    ["33.33", "0.3333"],
  ])("%s %% → %s", (entree, attendu) => {
    expect(pourcentVersFraction(entree)).toBe(attendu);
  });
});

describe("schemaNouveauDossier", () => {
  const base = {
    denomination: "Alpha SRL",
    bce: "",
    forme_juridique: "",
    region: "" as const,
    date_evaluation: "",
    objet: "",
    profil: "",
    quote_part: "100",
  };
  it("valide un dossier minimal", () => {
    expect(schemaNouveauDossier.safeParse(base).success).toBe(true);
  });
  it("refuse dénomination vide, BCE invalide et quote-part hors bornes", () => {
    expect(schemaNouveauDossier.safeParse({ ...base, denomination: " " }).success).toBe(false);
    expect(schemaNouveauDossier.safeParse({ ...base, bce: "0123456748" }).success).toBe(false);
    expect(schemaNouveauDossier.safeParse({ ...base, quote_part: "0" }).success).toBe(false);
    expect(schemaNouveauDossier.safeParse({ ...base, quote_part: "150" }).success).toBe(false);
    expect(schemaNouveauDossier.safeParse({ ...base, quote_part: "100,5" }).success).toBe(false);
  });
});

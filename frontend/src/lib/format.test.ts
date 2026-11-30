import { describe, expect, it } from "vitest";
import {
  arrondirChaine,
  formatBce,
  formatDate,
  formatMontant,
  formatNombre,
  formatTaux,
  lireSaisieMontant,
  VIDE,
} from "./format";

describe("formatMontant (format belge, sans float)", () => {
  it.each([
    ["1234567.89", "1.234.567,89 €"],
    ["1234567.885", "1.234.567,89 €"], // arrondi demi supérieur
    ["0", "0,00 €"],
    ["-210574.23", "-210.574,23 €"],
    ["999.995", "1.000,00 €"],
    ["12", "12,00 €"],
    ["-0.004", "0,00 €"], // pas de « -0,00 »
    ["123456789012345678901234.5", "123.456.789.012.345.678.901.234,50 €"], // au-delà des float
  ])("%s → %s", (entree, attendu) => {
    expect(formatMontant(entree)).toBe(attendu);
  });

  it("donnée absente affichée comme telle, jamais 0", () => {
    expect(formatMontant(null)).toBe(VIDE);
    expect(formatMontant(undefined)).toBe(VIDE);
    expect(formatMontant("")).toBe(VIDE);
  });

  it("refuse une chaîne illisible", () => {
    expect(() => formatMontant("1,5")).toThrow();
  });

  it("arrondi sans décimales", () => {
    expect(formatNombre("1234.5", 0)).toBe("1.235");
    expect(arrondirChaine("0.125", 2)).toBe("0.13");
  });
});

describe("formatTaux", () => {
  it.each([
    ["0.25", "25,00 %"],
    ["0.2575", "25,75 %"],
    ["0.055", "5,50 %"],
    ["1", "100,00 %"],
    ["-0.012", "-1,20 %"],
    ["0", "0,00 %"],
  ])("%s → %s", (entree, attendu) => {
    expect(formatTaux(entree)).toBe(attendu);
  });
});

describe("dates et BCE", () => {
  it("JJ/MM/AAAA", () => {
    expect(formatDate("2026-06-30")).toBe("30/06/2026");
    expect(formatDate("2026-11-30T09:12:00Z")).toBe("30/11/2026");
    expect(formatDate(null)).toBe(VIDE);
  });
  it("BCE groupé", () => {
    expect(formatBce("0123456749")).toBe("0123.456.749");
  });
});

describe("lireSaisieMontant", () => {
  it.each([
    ["1.234.567,89", "1234567.89"],
    ["1.234.567", "1234567"],
    ["-944", "-944"],
    ["1 234,5", "1234.5"],
    ["1234.5", "1234.5"],
    ["0,30", "0.30"],
    ["12 € ", "12"],
    ["007", "7"],
  ])("%s → %s", (entree, attendu) => {
    expect(lireSaisieMontant(entree)).toBe(attendu);
  });
  it("vide → null, illisible → undefined", () => {
    expect(lireSaisieMontant("  ")).toBeNull();
    expect(lireSaisieMontant("abc")).toBeUndefined();
    expect(lireSaisieMontant("1,2,3")).toBeUndefined();
    expect(lireSaisieMontant("12.34.5")).toBeUndefined();
  });
});

describe("formatRatio", () => {
  it("formate selon l'unité", async () => {
    const { formatRatio } = await import("./unites");
    expect(formatRatio("0.123", "pourcentage")).toBe("12,3 %");
    expect(formatRatio("1.5", "multiple")).toBe("1,50×");
    expect(formatRatio("73.4", "jours")).toBe("73 j");
    expect(formatRatio("2.14", "annees")).toBe("2,1 ans");
    expect(formatRatio("1.7822392", "score")).toBe("1,782");
    expect(formatRatio("150", "euros")).toBe("150 €");
    expect(formatRatio(null, "euros")).toBe("—");
  });
});

describe("taux saisis en pourcentage", () => {
  it("convertit sans flottant", async () => {
    const { decalerVirgule, lireSaisieTaux, tauxEnSaisie } = await import("./taux");
    expect(lireSaisieTaux("3,1")).toBe("0.031");
    expect(lireSaisieTaux("3,1 %")).toBe("0.031");
    expect(lireSaisieTaux("-0,5")).toBe("-0.005");
    expect(lireSaisieTaux("120")).toBe("1.2");
    expect(lireSaisieTaux("")).toBeNull();
    expect(lireSaisieTaux("abc")).toBeUndefined();
    expect(tauxEnSaisie("0.0575")).toBe("5,75");
    expect(tauxEnSaisie("0.25")).toBe("25");
    expect(decalerVirgule("0.1", 1)).toBe("1");
    expect(decalerVirgule("1234.5", -2)).toBe("12.345");
  });
});

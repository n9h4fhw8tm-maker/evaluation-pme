import { lireSaisieMontant } from "./format";

/** Déplace la virgule d'une chaîne décimale machine de `n` rangs (n > 0 : × 10ⁿ), sans calcul. */
export function decalerVirgule(valeur: string, n: number): string {
  const negatif = valeur.startsWith("-");
  const [entier = "0", decimales = ""] = valeur.replace(/^[-+]/, "").split(".");
  let chiffres = entier + decimales;
  let point = entier.length + n;
  if (point < 0) {
    chiffres = "0".repeat(-point) + chiffres;
    point = 0;
  }
  if (point > chiffres.length)
    chiffres = chiffres + "0".repeat(point - chiffres.length);
  const e = chiffres.slice(0, point).replace(/^0+(?=\d)/, "") || "0";
  const d = chiffres.slice(point).replace(/0+$/, "");
  const resultat = d ? `${e}.${d}` : e;
  return negatif && /[1-9]/.test(resultat) ? `-${resultat}` : resultat;
}

/** Saisie d'un pourcentage (« 3,1 » ou « 3,1 % ») → taux machine (« 0.031 »). `null` si vide,
 * `undefined` si illisible. */
export function lireSaisieTaux(saisie: string): string | null | undefined {
  const montant = lireSaisieMontant(saisie.replace("%", ""));
  return montant == null ? montant : decalerVirgule(montant, -2);
}

/** Taux machine (« 0.031 ») → texte de saisie en pourcentage (« 3,1 »). */
export function tauxEnSaisie(valeur: string | null | undefined): string {
  if (valeur == null || valeur === "") return "";
  return decalerVirgule(valeur, 2).replace(".", ",");
}

/** Montant machine → texte de saisie (« 1234.5 » → « 1234,5 »). */
export function montantEnSaisie(valeur: string | null | undefined): string {
  return valeur == null ? "" : valeur.replace(".", ",");
}

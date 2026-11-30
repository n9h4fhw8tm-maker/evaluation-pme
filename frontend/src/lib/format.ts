/**
 * Formatage belge des montants, taux et dates — À PARTIR DES CHAÎNES renvoyées par l'API.
 *
 * Règle du projet : le frontend ne fait aucun calcul financier et ne convertit jamais un montant
 * en `number` (float). L'arrondi d'affichage est fait en arithmétique entière (BigInt).
 *   formatMontant("1234567.885")  → "1.234.567,89 €"
 *   formatTaux("0.2575")          → "25,75 %"
 *   formatDate("2026-06-30")      → "30/06/2026"
 */

const MOTIF_DECIMAL = /^([+-])?(\d+)(?:\.(\d+))?$/;
export const VIDE = "—";

/** Arrondit une chaîne décimale à `decimales` chiffres (demi supérieur, comme le backend). */
export function arrondirChaine(valeur: string, decimales: number): string {
  const m = MOTIF_DECIMAL.exec(valeur.trim());
  if (!m) throw new Error(`Montant illisible : ${valeur}`);
  const [, signe = "", entier = "0", fraction = ""] = m;
  const negatif = signe === "-";
  const garde = fraction.padEnd(decimales + 1, "0");
  const conserve = BigInt(entier + garde.slice(0, decimales));
  const suivant = Number(garde.charAt(decimales)); // un seul chiffre : conversion sûre
  const arrondi = suivant >= 5 ? conserve + 1n : conserve;
  const texte = arrondi.toString().padStart(decimales + 1, "0");
  const partieEntiere = decimales > 0 ? texte.slice(0, -decimales) : texte;
  const partieDecimale = decimales > 0 ? texte.slice(-decimales) : "";
  const estNul = arrondi === 0n;
  return `${negatif && !estNul ? "-" : ""}${partieEntiere}${partieDecimale ? "." + partieDecimale : ""}`;
}

function grouperMilliers(entier: string): string {
  return entier.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

/** Nombre au format belge : séparateur de milliers « . », décimales « , ». */
export function formatNombre(valeur: string | null | undefined, decimales = 2): string {
  if (valeur === null || valeur === undefined || valeur === "") return VIDE;
  const arrondi = arrondirChaine(valeur, decimales);
  const negatif = arrondi.startsWith("-");
  const [entier = "0", fraction] = (negatif ? arrondi.slice(1) : arrondi).split(".");
  return `${negatif ? "-" : ""}${grouperMilliers(entier)}${fraction ? "," + fraction : ""}`;
}

export function formatMontant(valeur: string | null | undefined, decimales = 2): string {
  const n = formatNombre(valeur, decimales);
  return n === VIDE ? VIDE : `${n} €`;
}

/** Taux exprimé en fraction ("0.25") affiché en pourcentage ("25,00 %"). */
export function formatTaux(valeur: string | null | undefined, decimales = 2): string {
  if (valeur === null || valeur === undefined || valeur === "") return VIDE;
  const m = MOTIF_DECIMAL.exec(valeur.trim());
  if (!m) throw new Error(`Taux illisible : ${valeur}`);
  const [, signe = "", entier = "0", fraction = ""] = m;
  // ×100 par décalage de la virgule (aucune multiplication flottante)
  const f = fraction.padEnd(2, "0");
  const pourcent = `${signe}${(entier + f.slice(0, 2)).replace(/^0+(?=\d)/, "")}${f.length > 2 ? "." + f.slice(2) : ""}`;
  return `${formatNombre(pourcent, decimales)} %`;
}

/** Date ISO (AAAA-MM-JJ, éventuellement suivie d'une heure) → JJ/MM/AAAA. */
export function formatDate(valeur: string | null | undefined): string {
  if (!valeur) return VIDE;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(valeur);
  if (!m) throw new Error(`Date illisible : ${valeur}`);
  return `${m[3]}/${m[2]}/${m[1]}`;
}

/** Horodatage ISO (UTC) → « JJ/MM/AAAA HH:MM » à l'heure locale. */
export function formatDateHeure(valeur: string | null | undefined): string {
  if (!valeur) return VIDE;
  const d = new Date(/[zZ]|[+-]\d{2}:\d{2}$/.test(valeur) ? valeur : `${valeur}Z`);
  if (Number.isNaN(d.getTime())) throw new Error(`Horodatage illisible : ${valeur}`);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** Numéro BCE 0123456749 → 0123.456.749 */
export function formatBce(valeur: string | null | undefined): string {
  if (!valeur) return VIDE;
  return valeur.length === 10 ? `${valeur.slice(0, 4)}.${valeur.slice(4, 7)}.${valeur.slice(7)}` : valeur;
}

/**
 * Saisie d'un montant par l'analyste → chaîne décimale machine (« 1234567.89 »), sans float.
 * Accepte le format belge (« 1.234.567,89 », « -944 », « 1 234,5 ») et le point décimal seul
 * (« 1234.5 »). Renvoie `null` si la saisie est vide, `undefined` si elle est illisible.
 */
export function lireSaisieMontant(saisie: string): string | null | undefined {
  const t = saisie.trim().replace(/[\s\u00a0€]/g, "");
  if (t === "") return null;
  const negatif = /^[-−]/.test(t);
  const corps = t.replace(/^[-−+]/, "");
  let entier: string;
  let decimales = "";
  if (corps.includes(",")) {
    const [e = "", d = "", ...reste] = corps.split(",");
    if (reste.length || !/^\d{1,3}(\.\d{3})*$|^\d+$/.test(e) || !/^\d*$/.test(d)) return undefined;
    entier = e.replace(/\./g, "");
    decimales = d;
  } else if (/^\d{1,3}(\.\d{3})+$/.test(corps)) {
    entier = corps.replace(/\./g, ""); // « 1.234.567 » : séparateurs de milliers
  } else if (/^\d+(\.\d+)?$/.test(corps)) {
    [entier = "", decimales = ""] = corps.split(".");
  } else {
    return undefined;
  }
  const normal = entier.replace(/^0+(?=\d)/, "") || "0";
  return `${negatif ? "-" : ""}${normal}${decimales ? "." + decimales : ""}`;
}

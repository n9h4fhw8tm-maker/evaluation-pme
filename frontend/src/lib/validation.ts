import { z } from "zod";
import { t } from "@/i18n/fr";

/** Contrôle du numéro d'entreprise belge : 10 chiffres, clé = 97 − (8 premiers mod 97). */
export function bceValide(saisie: string): boolean {
  let chiffres = saisie.replace(/\D/g, "");
  if (chiffres.length === 9) chiffres = "0" + chiffres;
  if (chiffres.length !== 10) return false;
  return 97 - (Number(chiffres.slice(0, 8)) % 97) === Number(chiffres.slice(8));
}

/** Quote-part saisie en pourcentage ("30" ou "30,5") → fraction en chaîne ("0.30", "0.305"). */
export function pourcentVersFraction(saisie: string): string {
  const m = /^(\d{1,3})(?:[.,](\d+))?$/.exec(saisie.trim());
  if (!m) throw new Error("Pourcentage illisible");
  const entier = m[1] ?? "0";
  const decimales = m[2] ?? "";
  const chiffres = entier.padStart(3, "0") + decimales; // décalage de 2 rangs, sans float
  const fraction = `${chiffres.slice(0, chiffres.length - decimales.length - 2)}.${chiffres.slice(-decimales.length - 2)}`;
  return fraction.replace(/^0+(?=\d)/, "");
}

const pourcentValide = (v: string) => {
  const m = /^(\d{1,3})(?:[.,](\d+))?$/.exec(v.trim());
  if (!m) return false;
  const fraction = pourcentVersFraction(v);
  return !/^0\.?0*$/.test(fraction) && (Number(m[1]) < 100 || /^100(?:[.,]0*)?$/.test(v.trim()));
};

export const schemaNouveauDossier = z.object({
  denomination: z.string().trim().min(1, t.erreurs.obligatoire),
  bce: z
    .string()
    .trim()
    .refine((v) => v === "" || bceValide(v), t.erreurs.bce),
  forme_juridique: z.string().trim(),
  region: z.enum(["", "bruxelles", "wallonie", "flandre"]),
  date_evaluation: z.string(),
  objet: z.string(),
  profil: z.string(),
  quote_part: z.string().refine(pourcentValide, t.erreurs.quotePart),
});

export type FormNouveauDossier = z.infer<typeof schemaNouveauDossier>;

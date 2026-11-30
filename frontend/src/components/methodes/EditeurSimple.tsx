import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { montantEnSaisie, tauxEnSaisie } from "@/lib/taux";
import { ChampNombre, Option } from "./commun";
import {
  montant,
  type ProprietesEditeur,
  SaisieInvalide,
  taux,
} from "./saisie";

/** Description d'un paramètre simple (scalaire) d'une méthode. */
export type Champ =
  | { cle: string; libelle: string; type: "taux"; vide?: string }
  | {
      cle: string;
      libelle: string;
      type: "nombre";
      vide?: string;
      suffixe?: string;
    }
  | {
      cle: string;
      libelle: string;
      type: "entier";
      vide?: string;
      suffixe?: string;
    }
  | { cle: string; libelle: string; type: "booleen" }
  | {
      cle: string;
      libelle: string;
      type: "choix";
      options: Record<string, string>;
    };

/** Éditeur générique : un formulaire par liste de champs, valeurs envoyées en chaînes. */
export function EditeurSimple({
  champs,
  aide,
  parametres,
  defaut,
  enCours,
  onEnregistrer,
}: ProprietesEditeur & { champs: Champ[]; aide?: string }) {
  const p = Object.keys(parametres).length
    ? { ...defaut, ...parametres }
    : defaut;
  const [valeurs, setValeurs] = useState<Record<string, string | boolean>>(() =>
    Object.fromEntries(
      champs.map((c) => {
        const v = p[c.cle];
        if (c.type === "booleen") return [c.cle, Boolean(v)];
        if (c.type === "taux") return [c.cle, tauxEnSaisie(v as string | null)];
        if (c.type === "choix") return [c.cle, String(v ?? "")];
        return [c.cle, v == null ? "" : montantEnSaisie(String(v))];
      }),
    ),
  );
  const [erreur, setErreur] = useState<string | null>(null);
  const maj = (cle: string, v: string | boolean) =>
    setValeurs({ ...valeurs, [cle]: v });

  const envoyer = () => {
    try {
      const corps: Record<string, unknown> = { ...p };
      for (const c of champs) {
        const v = valeurs[c.cle];
        if (c.type === "booleen" || c.type === "choix") corps[c.cle] = v;
        else if (c.type === "taux") corps[c.cle] = taux(String(v), c.libelle);
        else if (c.type === "entier") {
          const texte = String(v).trim();
          if (texte && !/^\d+$/.test(texte))
            throw new SaisieInvalide(`${c.libelle} : nombre entier attendu.`);
          corps[c.cle] = texte ? Number.parseInt(texte, 10) : null;
        } else corps[c.cle] = montant(String(v), c.libelle);
      }
      setErreur(null);
      onEnregistrer(corps);
    } catch (e) {
      if (e instanceof SaisieInvalide) setErreur(e.message);
      else throw e;
    }
  };

  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap items-end gap-4">
        {champs.map((c) =>
          c.type === "booleen" ? (
            <Option
              key={c.cle}
              checked={Boolean(valeurs[c.cle])}
              onChange={(e) => maj(c.cle, e.target.checked)}
            >
              {c.libelle}
            </Option>
          ) : c.type === "choix" ? (
            <label key={c.cle} className="w-56 text-xs text-attenue">
              {c.libelle}
              <Select
                aria-label={c.libelle}
                className="h-8 text-xs"
                value={String(valeurs[c.cle])}
                onChange={(e) => maj(c.cle, e.target.value)}
              >
                {Object.entries(c.options).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </Select>
            </label>
          ) : (
            <label key={c.cle} className="w-44 text-xs text-attenue">
              {c.libelle}
              <ChampNombre
                libelle={c.libelle}
                valeur={String(valeurs[c.cle])}
                onChange={(v) => maj(c.cle, v)}
                suffixe={c.type === "taux" ? "%" : c.suffixe}
              />
              {"vide" in c && c.vide && (
                <span className="mt-0.5 block text-[11px]">
                  vide : {c.vide}
                </span>
              )}
            </label>
          ),
        )}
      </div>
      {aide && <p className="text-xs text-attenue">{aide}</p>}
      {erreur && <p className="text-critique">{erreur}</p>}
      <Button taille="petit" disabled={enCours} onClick={envoyer}>
        Enregistrer et recalculer
      </Button>
    </div>
  );
}

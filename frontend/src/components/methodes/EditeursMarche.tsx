import { ReperesWallons } from "./ReperesWallons";
import { FileDown, Plus, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { useDossier } from "@/api/dossiers";
import { useImportCsv, useSecteurs } from "@/api/methodes";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { formatDate } from "@/lib/format";
import { montantEnSaisie, tauxEnSaisie } from "@/lib/taux";
import { ChampNombre, Option } from "./commun";
import {
  montant,
  type ProprietesEditeur,
  SaisieInvalide,
  taux,
} from "./saisie";

type TypeMultiple = "ev_ca" | "ev_ebitda" | "ev_ebit" | "pe";
const MULTIPLES: Record<TypeMultiple, string> = {
  ev_ca: "EV / CA",
  ev_ebitda: "EV / EBITDA",
  ev_ebit: "EV / EBIT",
  pe: "P / E",
};
type Ligne = Record<string, string>;

/** Colonnes saisissables d'un comparable (montants en euros ou multiples). */
const COLONNES_COMPARABLE: { cle: string; libelle: string; taux?: boolean }[] =
  [
    { cle: "valeur_entreprise", libelle: "EV" },
    { cle: "capitalisation", libelle: "Capitalisation" },
    { cle: "chiffre_affaires", libelle: "CA" },
    { cle: "ebitda", libelle: "EBITDA" },
    { cle: "ebit", libelle: "EBIT" },
    { cle: "resultat_net", libelle: "Résultat net" },
    { cle: "dette_nette", libelle: "Dette nette" },
    { cle: "croissance", libelle: "Croissance %", taux: true },
    { cle: "ev_ebitda", libelle: "EV/EBITDA saisi" },
    { cle: "ev_ebit", libelle: "EV/EBIT saisi" },
    { cle: "pe", libelle: "P/E saisi" },
  ];

const NUMERIQUES = new Set([
  ...COLONNES_COMPARABLE.map((c) => c.cle),
  "multiple",
]);

/** Objet de l'API → valeurs de saisie (nombres au format belge, taux en %, textes inchangés). */
function versSaisie(
  obj: Record<string, unknown>,
  tauxCles: string[] = [],
): Ligne {
  return Object.fromEntries(
    Object.entries(obj).map(([k, v]) => {
      if (v == null) return [k, ""];
      if (tauxCles.includes(k)) return [k, tauxEnSaisie(String(v))];
      return [k, NUMERIQUES.has(k) ? montantEnSaisie(String(v)) : String(v)];
    }),
  );
}

function ImportCsv({
  methode,
  modele,
  onLignes,
}: {
  methode: "M5" | "M6";
  modele: string;
  onLignes: (lignes: Record<string, unknown>[]) => void;
}) {
  const champ = useRef<HTMLInputElement>(null);
  const importer = useImportCsv(methode);
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      <input
        ref={champ}
        type="file"
        accept=".csv,.txt"
        className="hidden"
        aria-label={`Importer un CSV (${methode})`}
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) importer.mutate(f, { onSuccess: (r) => onLignes(r.lignes) });
          e.target.value = "";
        }}
      />
      <Button
        variant="secondaire"
        taille="petit"
        onClick={() => champ.current?.click()}
        disabled={importer.isPending}
      >
        <Upload className="size-3.5" /> Importer un CSV
      </Button>
      <a
        className="inline-flex items-center gap-1 text-primaire underline"
        href={`/modeles/${modele}`}
        download
      >
        <FileDown className="size-3.5" /> Modèle CSV
      </a>
      {importer.data && (
        <span
          className={
            importer.data.erreurs.length ? "text-attention" : "text-succes"
          }
        >
          {importer.data.lignes.length} ligne(s) ajoutée(s)
          {importer.data.erreurs.length > 0 &&
            ` — ${importer.data.erreurs.join(" ; ")}`}
        </span>
      )}
      {importer.isError && (
        <span className="text-critique">{importer.error.message}</span>
      )}
    </div>
  );
}

function MultiplesRetenus({
  retenus,
  onChange,
}: {
  retenus: TypeMultiple[];
  onChange: (r: TypeMultiple[]) => void;
}) {
  return (
    <fieldset className="flex flex-wrap gap-4">
      <legend className="mb-1 text-xs text-attenue">Multiples retenus</legend>
      {(Object.keys(MULTIPLES) as TypeMultiple[]).map((t) => (
        <Option
          key={t}
          checked={retenus.includes(t)}
          onChange={(e) =>
            onChange(
              e.target.checked
                ? [...retenus, t]
                : retenus.filter((x) => x !== t),
            )
          }
        >
          {MULTIPLES[t]}
        </Option>
      ))}
    </fieldset>
  );
}

export function EditeurM5({
  parametres,
  defaut,
  enCours,
  onEnregistrer,
}: ProprietesEditeur) {
  const p = { ...defaut, ...parametres } as {
    comparables: Record<string, unknown>[];
    multiples_retenus: TypeMultiple[];
    decote_taille: string;
    decote_illiquidite: string | null;
    justification_decotes: string | null;
  };
  const did = Number(useParams().id);
  const { data: dossier } = useDossier(did);
  const { data: secteurs } = useSecteurs();
  const [lignes, setLignes] = useState<Ligne[]>(
    p.comparables.map((c) => versSaisie(c, ["croissance"])),
  );
  const [retenus, setRetenus] = useState(p.multiples_retenus);
  const [taille, setTaille] = useState(tauxEnSaisie(p.decote_taille));
  const [illiquidite, setIlliquidite] = useState(
    tauxEnSaisie(p.decote_illiquidite),
  );
  const [justif, setJustif] = useState(p.justification_decotes ?? "");
  const [erreur, setErreur] = useState<string | null>(null);
  const maj = (i: number, cle: string, v: string) =>
    setLignes(lignes.map((l, j) => (j === i ? { ...l, [cle]: v } : l)));
  const secteur = secteurs?.secteurs.find(
    (s) => s.secteur === dossier?.contexte.secteur_reference,
  );

  const envoyer = () => {
    try {
      const comparables = lignes.map((l, i) => {
        const nom = l.nom?.trim() || `Comparable ${i + 1}`;
        if (!l.source?.trim())
          throw new SaisieInvalide(`${nom} : source obligatoire.`);
        const c: Record<string, unknown> = {
          nom,
          source: l.source.trim(),
          pays: l.pays?.trim() || null,
          date: l.date || null,
        };
        for (const col of COLONNES_COMPARABLE)
          c[col.cle] = col.taux
            ? taux(l[col.cle] ?? "", `${nom} ${col.libelle}`)
            : montant(l[col.cle] ?? "", `${nom} ${col.libelle}`);
        return c;
      });
      setErreur(null);
      onEnregistrer({
        comparables,
        multiples_retenus: retenus,
        decote_taille: taux(taille, "Décote de taille") ?? "0",
        decote_illiquidite: taux(illiquidite, "Décote d'illiquidité"),
        justification_decotes: justif.trim() || null,
      });
    } catch (e) {
      if (e instanceof SaisieInvalide) setErreur(e.message);
      else throw e;
    }
  };

  return (
    <div className="space-y-3 text-sm">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[72rem] text-xs">
          <thead className="text-attenue">
            <tr className="border-b border-bordure">
              <th className="py-1 text-left font-medium">Comparable</th>
              <th className="font-medium">Source</th>
              {COLONNES_COMPARABLE.map((c) => (
                <th key={c.cle} className="px-1 text-right font-medium">
                  {c.libelle}
                </th>
              ))}
              <th />
            </tr>
          </thead>
          <tbody>
            {lignes.map((l, i) => (
              <tr key={i} className="border-b border-bordure last:border-0">
                <td className="w-36 py-1 pr-1">
                  <Input
                    aria-label={`Comparable ${i + 1} nom`}
                    className="h-8 text-xs"
                    value={l.nom ?? ""}
                    onChange={(e) => maj(i, "nom", e.target.value)}
                  />
                </td>
                <td className="w-36 pr-1">
                  <Input
                    aria-label={`Comparable ${i + 1} source`}
                    className="h-8 text-xs"
                    value={l.source ?? ""}
                    onChange={(e) => maj(i, "source", e.target.value)}
                  />
                </td>
                {COLONNES_COMPARABLE.map((c) => (
                  <td key={c.cle} className="w-24 px-1">
                    <ChampNombre
                      libelle={`Comparable ${i + 1} ${c.libelle}`}
                      valeur={l[c.cle] ?? ""}
                      onChange={(v) => maj(i, c.cle, v)}
                    />
                  </td>
                ))}
                <td>
                  <Button
                    variant="fantome"
                    taille="petit"
                    aria-label={`Retirer le comparable ${i + 1}`}
                    onClick={() => setLignes(lignes.filter((_, j) => j !== i))}
                  >
                    <Trash2 className="size-3.5" />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="fantome"
          taille="petit"
          onClick={() => setLignes([...lignes, { nom: "", source: "" }])}
        >
          <Plus className="size-3.5" /> Ajouter un comparable
        </Button>
        {secteur?.ev_ebitda && (
          <Button
            variant="fantome"
            taille="petit"
            onClick={() =>
              setLignes([
                ...lignes,
                {
                  nom: `Secteur ${secteur.secteur} (agrégat Damodaran Europe)`,
                  source: `Damodaran, EV multiples Europe, ${formatDate(secteurs?.date_mise_a_jour)}`,
                  ev_ebitda: montantEnSaisie(secteur.ev_ebitda),
                  ev_ebit: montantEnSaisie(secteur.ev_ebit),
                },
              ])
            }
          >
            <Plus className="size-3.5" /> Ajouter le multiple sectoriel
            Damodaran
          </Button>
        )}
        <ImportCsv
          methode="M5"
          modele="comparables.csv"
          onLignes={(ls) =>
            setLignes([
              ...lignes,
              ...ls.map((c) => versSaisie(c, ["croissance"])),
            ])
          }
        />
      </div>
      <p className="text-xs text-attenue">
        Saisissez les agrégats (EV, EBITDA…) ou directement les multiples ; un
        multiple saisi prime sur le calcul.
      </p>
      <MultiplesRetenus retenus={retenus} onChange={setRetenus} />
      <div className="flex flex-wrap items-end gap-4">
        <label className="w-36 text-xs text-attenue">
          Décote de taille
          <ChampNombre
            libelle="Décote de taille"
            valeur={taille}
            onChange={setTaille}
            suffixe="%"
          />
        </label>
        <label className="w-36 text-xs text-attenue">
          Décote d'illiquidité
          <ChampNombre
            libelle="Décote d'illiquidité"
            valeur={illiquidite}
            onChange={setIlliquidite}
            suffixe="%"
          />
          <span className="mt-0.5 block text-[11px]">
            vide : paramètre du dossier
          </span>
        </label>
        <label className="min-w-64 flex-1 text-xs text-attenue">
          Justification des décotes
          <Input
            className="h-8 text-xs"
            value={justif}
            onChange={(e) => setJustif(e.target.value)}
          />
        </label>
      </div>
      {erreur && <p className="text-critique">{erreur}</p>}
      <Button taille="petit" disabled={enCours} onClick={envoyer}>
        Enregistrer et recalculer
      </Button>
    </div>
  );
}

export function EditeurM6({
  parametres,
  defaut,
  enCours,
  onEnregistrer,
}: ProprietesEditeur) {
  const p = { ...defaut, ...parametres } as {
    transactions: Record<string, unknown>[];
    multiples_retenus: TypeMultiple[];
    anciennete_max_annees: number | null;
  };
  const [lignes, setLignes] = useState<Ligne[]>(
    p.transactions.map((t) => versSaisie(t)),
  );
  const [retenus, setRetenus] = useState(p.multiples_retenus);
  const [anciennete, setAnciennete] = useState(
    p.anciennete_max_annees ? String(p.anciennete_max_annees) : "",
  );
  const [erreur, setErreur] = useState<string | null>(null);
  const maj = (i: number, cle: string, v: string) =>
    setLignes(lignes.map((l, j) => (j === i ? { ...l, [cle]: v } : l)));

  const envoyer = () => {
    try {
      const transactions = lignes.map((l, i) => {
        const cible = l.cible?.trim() || "";
        if (!cible || !l.source?.trim())
          throw new SaisieInvalide(
            `Transaction ${i + 1} : cible et source obligatoires.`,
          );
        const multiple = montant(
          l.multiple ?? "",
          `Transaction ${i + 1} multiple`,
        );
        if (!multiple)
          throw new SaisieInvalide(
            `Transaction ${i + 1} : multiple obligatoire.`,
          );
        return {
          date: l.date || null,
          cible,
          acquereur: l.acquereur?.trim() || null,
          secteur: l.secteur?.trim() || null,
          pays: l.pays?.trim() || null,
          type_multiple: l.type_multiple || "ev_ebitda",
          multiple,
          source: l.source.trim(),
        };
      });
      if (anciennete && !/^\d+$/.test(anciennete))
        throw new SaisieInvalide(
          "Ancienneté maximale : nombre entier d'années.",
        );
      setErreur(null);
      onEnregistrer({
        transactions,
        multiples_retenus: retenus,
        anciennete_max_annees: anciennete
          ? Number.parseInt(anciennete, 10)
          : null,
      });
    } catch (e) {
      if (e instanceof SaisieInvalide) setErreur(e.message);
      else throw e;
    }
  };

  const texte = (i: number, cle: string, libelle: string, type = "text") => (
    <Input
      aria-label={`Transaction ${i + 1} ${libelle}`}
      type={type}
      className="h-8 text-xs"
      value={lignes[i]?.[cle] ?? ""}
      onChange={(e) => maj(i, cle, e.target.value)}
    />
  );
  return (
    <div className="space-y-3 text-sm">
      <ReperesWallons
        vue="multiples"
        onAjouterSecteur={(secteur, multiple, source) =>
          setLignes([
            ...lignes,
            {
              date: "2024-12-31",
              cible: `Moyenne sectorielle wallonne — ${secteur}`,
              acquereur: "",
              secteur,
              pays: "BE",
              type_multiple: "ev_ebitda",
              multiple: montantEnSaisie(multiple),
              source,
            },
          ])
        }
      />
      <div className="overflow-x-auto">
        <table className="w-full min-w-[56rem] text-xs">
          <thead className="text-attenue">
            <tr className="border-b border-bordure">
              {[
                "Date",
                "Cible",
                "Acquéreur",
                "Secteur",
                "Type",
                "Multiple",
                "Source",
                "",
              ].map((c) => (
                <th key={c} className="px-1 py-1 text-left font-medium">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lignes.map((l, i) => (
              <tr key={i} className="border-b border-bordure last:border-0">
                <td className="w-36 px-1 py-1">
                  {texte(i, "date", "date", "date")}
                </td>
                <td className="px-1">{texte(i, "cible", "cible")}</td>
                <td className="px-1">{texte(i, "acquereur", "acquéreur")}</td>
                <td className="px-1">{texte(i, "secteur", "secteur")}</td>
                <td className="w-32 px-1">
                  <Select
                    aria-label={`Transaction ${i + 1} type`}
                    className="h-8 text-xs"
                    value={l.type_multiple || "ev_ebitda"}
                    onChange={(e) => maj(i, "type_multiple", e.target.value)}
                  >
                    {Object.entries(MULTIPLES).map(([v, lib]) => (
                      <option key={v} value={v}>
                        {lib}
                      </option>
                    ))}
                  </Select>
                </td>
                <td className="w-24 px-1">
                  <ChampNombre
                    libelle={`Transaction ${i + 1} multiple`}
                    valeur={l.multiple ?? ""}
                    onChange={(v) => maj(i, "multiple", v)}
                  />
                </td>
                <td className="px-1">{texte(i, "source", "source")}</td>
                <td>
                  <Button
                    variant="fantome"
                    taille="petit"
                    aria-label={`Retirer la transaction ${i + 1}`}
                    onClick={() => setLignes(lignes.filter((_, j) => j !== i))}
                  >
                    <Trash2 className="size-3.5" />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="fantome"
          taille="petit"
          onClick={() => setLignes([...lignes, { type_multiple: "ev_ebitda" }])}
        >
          <Plus className="size-3.5" /> Ajouter une transaction
        </Button>
        <ImportCsv
          methode="M6"
          modele="transactions.csv"
          onLignes={(ls) =>
            setLignes([...lignes, ...ls.map((t) => versSaisie(t))])
          }
        />
      </div>
      <MultiplesRetenus retenus={retenus} onChange={setRetenus} />
      <label className="block w-48 text-xs text-attenue">
        Ancienneté maximale des transactions
        <ChampNombre
          libelle="Ancienneté maximale des transactions"
          valeur={anciennete}
          onChange={setAnciennete}
          suffixe="ans"
        />
      </label>
      <p className="text-xs text-attenue">
        Prime de contrôle incluse dans les prix : aucune prime ni décote
        d'illiquidité n'est appliquée.
      </p>
      {erreur && <p className="text-critique">{erreur}</p>}
      <Button taille="petit" disabled={enCours} onClick={envoyer}>
        Enregistrer et recalculer
      </Button>
    </div>
  );
}

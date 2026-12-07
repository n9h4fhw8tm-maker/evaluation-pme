import { BookOpen, Trash2, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useBibliotheque, useMutationsAnalyse } from "@/api/analyse";
import type {
  CategorieRetraitement,
  ModeleNormalisation,
  ModeNormalisation,
  NatureAjustement,
  NiveauRetraitement,
  OrigineAjustement,
  PisteNormalisation,
  Retraitement,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatDate, formatMontant, lireSaisieMontant } from "@/lib/format";
import { montantEnSaisie } from "@/lib/taux";
import { CATEGORIES, NIVEAUX, NIVEAU_PAR_DEFAUT } from "./commun";

type Mode = ModeNormalisation | "montant";

/** Ce que l'éditeur ouvre : un modèle de la bibliothèque, une série existante ou un préremplissage. */
export interface Ouverture {
  modele?: ModeleNormalisation;
  existants?: Retraitement[];
  prerempli?: Partial<Retraitement>;
  /** alerte de normalisation traitée : montants proposés et rattachement */
  piste?: PisteNormalisation;
}

const MODES: Record<Mode, { libelle: string; aide: string }> = {
  ecart: {
    libelle: "Écart à une valeur de marché",
    aide: "Par exercice : montant comptabilisé et montant normatif ; l'effet est calculé.",
  },
  neutraliser: {
    libelle: "Neutraliser un montant",
    aide: "Par exercice : montant comptabilisé à éliminer du résultat normatif.",
  },
  montant: {
    libelle: "Effet direct (+ / −)",
    aide: "Par exercice : effet sur le résultat normatif (positif = hausse).",
  },
  bilan: {
    libelle: "Élément de bilan",
    aide: "Valeur de l'élément au dernier exercice (dette assimilée, actif hors exploitation, BFR).",
  },
};

/** Bibliothèque : modèles groupés, avec aide et exemple. */
export function Bibliotheque({
  onChoisir,
  onFermer,
}: {
  onChoisir: (o: Ouverture) => void;
  onFermer: () => void;
}) {
  const { data: modeles } = useBibliotheque();
  const groupes = [...new Set((modeles ?? []).map((m) => m.groupe))];
  return (
    <Card id="bibliotheque-normalisations">
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle className="flex items-center gap-2">
          <BookOpen className="size-4" aria-hidden /> Bibliothèque des
          normalisations
        </CardTitle>
        <Button
          variant="fantome"
          taille="petit"
          aria-label="Fermer la bibliothèque"
          onClick={onFermer}
        >
          <X className="size-4" />
        </Button>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        {groupes.map((g) => (
          <section key={g}>
            <h3 className="mb-2 text-xs font-semibold text-attenue uppercase">
              {g}
            </h3>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
              {(modeles ?? [])
                .filter((m) => m.groupe === g)
                .map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className="rounded-md border border-bordure p-3 text-left hover:border-primaire hover:bg-fond"
                    onClick={() => onChoisir({ modele: m })}
                  >
                    <span className="font-medium text-primaire">
                      {m.libelle}
                    </span>
                    <span className="mt-0.5 block text-xs text-attenue">
                      {m.aide}
                    </span>
                    {m.exemple && (
                      <span className="mt-1 block text-xs italic text-attenue">
                        Ex. : {m.exemple}
                      </span>
                    )}
                    <span className="mt-1 flex gap-1">
                      <Badge>{MODES[m.mode].libelle}</Badge>
                      <Badge>{NIVEAUX[m.niveau].split(" (")[0]}</Badge>
                    </span>
                  </button>
                ))}
            </div>
          </section>
        ))}
        <Button variant="secondaire" onClick={() => onChoisir({})}>
          Normalisation libre
        </Button>
      </CardContent>
    </Card>
  );
}

function modeInitial(o: Ouverture): Mode {
  if (o.modele) return o.modele.mode;
  const r = o.existants?.[0] ?? o.prerempli;
  if (!r) return "montant";
  const niveau =
    r.niveau ?? (r.categorie ? NIVEAU_PAR_DEFAUT[r.categorie] : "exploitation");
  if (niveau === "bilan") return "bilan";
  if (r.nature && r.valeur_comptable != null)
    return r.valeur_normative === "0" ? "neutraliser" : "ecart";
  return "montant";
}

/**
 * Éditeur d'une normalisation sur plusieurs exercices : un retraitement par exercice renseigné
 * (créé, modifié ou supprimé à l'enregistrement). Les montants sont calculés par le serveur.
 */
export function EditeurNormalisation({
  did,
  dates,
  ouverture: o,
  onFermer,
}: {
  did: number;
  dates: string[];
  ouverture: Ouverture;
  onFermer: () => void;
}) {
  const { serie } = useMutationsAnalyse(did);
  const premier = o.existants?.[0] ?? o.prerempli;
  const [mode, setMode] = useState<Mode>(modeInitial(o));
  const [libelle, setLibelle] = useState(
    o.modele?.libelle ?? premier?.libelle ?? "",
  );
  const [categorie, setCategorie] = useState<CategorieRetraitement>(
    o.modele?.categorie ?? premier?.categorie ?? "autre",
  );
  const [niveau, setNiveau] = useState<NiveauRetraitement | "">(
    o.modele?.niveau ?? premier?.niveau ?? "",
  );
  const [nature, setNature] = useState<NatureAjustement>(
    o.piste?.nature ?? o.modele?.nature ?? premier?.nature ?? "charge",
  );
  const [origine, setOrigine] = useState<OrigineAjustement | "">(
    premier?.origine ?? "",
  );
  const [piece, setPiece] = useState(premier?.piece_justificative ?? "");
  const proposition = o.piste?.proposition ?? {};
  const avecProposition = Object.keys(proposition).length > 0;
  const [justification, setJustification] = useState(
    o.modele?.justification ?? premier?.justification ?? "",
  );
  const [fiscal, setFiscal] = useState(
    o.modele?.impact_fiscal ?? premier?.impact_fiscal ?? true,
  );
  const parDate = Object.fromEntries(
    (o.existants ?? []).map((r) => [r.exercice, r]),
  );
  const [comptable, setComptable] = useState<Record<string, string>>(
    Object.fromEntries(
      dates.map((d) => {
        const r = parDate[d];
        const v = r
          ? (r.valeur_comptable ?? r.montant)
          : proposition[d]
            ? (proposition[d].valeur_comptable ?? "")
            : d === dates.at(-1)
              ? (o.prerempli?.montant ?? "")
              : "";
        return [d, montantEnSaisie(v)];
      }),
    ),
  );
  const normatifsExistants = (o.existants ?? []).map(
    (r) => r.valeur_normative ?? "",
  );
  const [normatifCommun, setNormatifCommun] = useState(
    montantEnSaisie(normatifsExistants[0] || ""),
  );
  const [normatifs, setNormatifs] = useState<Record<string, string>>(
    Object.fromEntries(
      dates.map((d) => [
        d,
        montantEnSaisie(
          parDate[d]?.valeur_normative ??
            proposition[d]?.valeur_normative ??
            "",
        ),
      ]),
    ),
  );
  const [parExercice, setParExercice] = useState(
    new Set(normatifsExistants).size > 1 || avecProposition,
  );
  const [erreur, setErreur] = useState<string | null>(null);
  const bilan = mode === "bilan";
  const datesSaisie = bilan ? dates.slice(-1) : dates;
  const niveauRetenu: NiveauRetraitement = bilan
    ? "bilan"
    : niveau || NIVEAU_PAR_DEFAUT[categorie];

  const enregistrer = () => {
    if (!libelle.trim() || !justification.trim()) {
      setErreur("Libellé et justification obligatoires.");
      return;
    }
    const aEnregistrer: Retraitement[] = [];
    for (const d of datesSaisie) {
      const brut = comptable[d] ?? "";
      if (!brut.trim()) continue;
      const v = lireSaisieMontant(brut);
      const norm =
        mode === "ecart"
          ? lireSaisieMontant(
              (parExercice ? normatifs[d] : normatifCommun) ?? "",
            )
          : "0";
      if (mode === "ecart" && norm === null) {
        setErreur(`Saisissez le montant normatif (marché) pour ${formatDate(d)}.`);
        return;
      }
      if (typeof v !== "string" || typeof norm !== "string") {
        setErreur(`Montant illisible pour ${formatDate(d)}.`);
        return;
      }
      // exercice reporté sans écart (publié = normatif, ou rien à neutraliser) : pas de
      // retraitement à enregistrer
      const sansEffet =
        mode === "ecart" ? v === norm : mode !== "bilan" && /^-?0+(\.0+)?$/.test(v);
      if (sansEffet) continue;
      const avecEcart = mode === "ecart" || mode === "neutraliser";
      aEnregistrer.push({
        id: parDate[d]?.id ?? null,
        exercice: d,
        categorie,
        niveau: niveauRetenu,
        libelle: libelle.trim(),
        code_bnb: parDate[d]?.code_bnb ?? o.prerempli?.code_bnb ?? null,
        montant: avecEcart ? "0" : v,
        impact_fiscal: fiscal,
        justification: justification.trim(),
        nature: avecEcart ? nature : null,
        valeur_comptable: avecEcart ? v : null,
        valeur_normative: avecEcart ? norm : null,
        modele: o.modele?.id ?? parDate[d]?.modele ?? null,
        piste: o.piste?.id ?? parDate[d]?.piste ?? premier?.piste ?? null,
        origine: origine || null,
        piece_justificative: piece.trim() || null,
      });
    }
    if (aEnregistrer.length === 0) {
      setErreur("Renseignez au moins un exercice.");
      return;
    }
    const gardes = new Set(aEnregistrer.map((r) => r.exercice));
    const supprimer = (o.existants ?? [])
      .filter((r) => r.id && !gardes.has(r.exercice))
      .map((r) => r.id as string);
    setErreur(null);
    serie.mutate(
      { enregistrer: aEnregistrer, supprimer },
      { onSuccess: onFermer },
    );
  };
  const toutSupprimer = () => {
    const ids = (o.existants ?? []).flatMap((r) => (r.id ? [r.id] : []));
    if (
      window.confirm(
        `Supprimer la normalisation « ${libelle} » sur tous les exercices ?`,
      )
    )
      serie.mutate(
        { enregistrer: [], supprimer: ids },
        { onSuccess: onFermer },
      );
  };

  return (
    <Card id="editeur-normalisation" className="border-primaire">
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>
          {o.existants?.length
            ? "Modifier la normalisation"
            : "Nouvelle normalisation"}
        </CardTitle>
        <Button
          variant="fantome"
          taille="petit"
          aria-label="Fermer l'éditeur"
          onClick={onFermer}
        >
          <X className="size-4" />
        </Button>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        {o.piste && (
          <div className="rounded-md border border-attention/40 bg-attention/5 p-3">
            <p className="font-medium">Alerte : {o.piste.titre}</p>
            <p className="mt-0.5 text-attenue">{o.piste.constat}</p>
            {avecProposition && (
              <p className="mt-1 text-xs text-attenue">
                Montants reportés pour chaque exercice ; seuls les exercices
                dont le montant normatif diffère du montant comptabilisé sont
                enregistrés. À ajuster selon les pièces.
              </p>
            )}
            {!o.piste.serie_publiee && (
              <p className="mt-1 text-xs text-attention">
                Montant non publié dans les comptes annuels : complétez le{" "}
                <Link
                  className="underline"
                  to={`/dossiers/${did}/questionnaire`}
                >
                  questionnaire client
                </Link>{" "}
                (il sera reporté ici automatiquement) ou saisissez-le à partir
                des pièces.
              </p>
            )}
          </div>
        )}
        {o.modele && (
          <p className="rounded-md bg-fond p-3 text-attenue">
            {o.modele.aide}
            {o.modele.exemple && (
              <span className="mt-1 block italic">
                Ex. : {o.modele.exemple}
              </span>
            )}
          </p>
        )}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <div className="md:col-span-2">
            <Label htmlFor="nz-libelle">Libellé</Label>
            <Input
              id="nz-libelle"
              value={libelle}
              onChange={(e) => setLibelle(e.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="nz-mode">Mode de saisie</Label>
            <Select
              id="nz-mode"
              value={mode}
              onChange={(e) => setMode(e.target.value as Mode)}
            >
              {Object.entries(MODES).map(([v, m]) => (
                <option key={v} value={v}>
                  {m.libelle}
                </option>
              ))}
            </Select>
          </div>
          {(mode === "ecart" || mode === "neutraliser") && (
            <div>
              <Label htmlFor="nz-nature">Nature</Label>
              <Select
                id="nz-nature"
                value={nature}
                onChange={(e) => setNature(e.target.value as NatureAjustement)}
              >
                <option value="charge">Charge</option>
                <option value="produit">Produit</option>
              </Select>
            </div>
          )}
          <div>
            <Label htmlFor="nz-categorie">Catégorie</Label>
            <Select
              id="nz-categorie"
              value={categorie}
              onChange={(e) =>
                setCategorie(e.target.value as CategorieRetraitement)
              }
            >
              {Object.entries(CATEGORIES).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          </div>
          {!bilan && (
            <div>
              <Label htmlFor="nz-niveau">Niveau</Label>
              <Select
                id="nz-niveau"
                value={niveau}
                onChange={(e) =>
                  setNiveau(e.target.value as NiveauRetraitement | "")
                }
              >
                <option value="">Par défaut de la catégorie</option>
                {Object.entries(NIVEAUX)
                  .filter(([v]) => v !== "bilan")
                  .map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
              </Select>
            </div>
          )}
        </div>
        <p className="text-xs text-attenue">{MODES[mode].aide}</p>
        <table className="text-sm">
          <thead className="text-xs text-attenue">
            <tr>
              <th className="py-1 pr-4 text-left font-medium" />
              {datesSaisie.map((d) => (
                <th
                  key={d}
                  className="chiffres px-2 py-1 text-right font-medium"
                >
                  {formatDate(d)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {o.piste?.serie_publiee && (
              <tr className="text-xs text-attenue">
                <td className="py-1 pr-4">
                  {o.piste.serie_publiee.source === "comptes"
                    ? `Publié — ${o.piste.serie_publiee.code} « ${o.piste.serie_publiee.libelle} » (${o.piste.serie_publiee.emplacement})`
                    : o.piste.serie_publiee.libelle}
                </td>
                {datesSaisie.map((d) => (
                  <td key={d} className="chiffres px-2 py-1 text-right">
                    {formatMontant(o.piste?.serie_publiee?.valeurs[d] ?? null, 0)}
                  </td>
                ))}
              </tr>
            )}
            <tr>
              <td className="py-1 pr-4 text-attenue">
                {mode === "ecart"
                  ? "Montant comptabilisé"
                  : mode === "neutraliser"
                    ? "Montant à neutraliser"
                    : mode === "bilan"
                      ? "Valeur de l'élément"
                      : "Effet sur le résultat"}
              </td>
              {datesSaisie.map((d) => (
                <td key={d} className="px-2 py-1">
                  <Input
                    aria-label={`Montant ${formatDate(d)}`}
                    className="chiffres h-8 w-32 text-right"
                    value={comptable[d] ?? ""}
                    onChange={(e) =>
                      setComptable({ ...comptable, [d]: e.target.value })
                    }
                  />
                </td>
              ))}
            </tr>
            {mode === "ecart" && parExercice && (
              <tr>
                <td className="py-1 pr-4 text-attenue">
                  Montant normatif (marché)
                </td>
                {datesSaisie.map((d) => (
                  <td key={d} className="px-2 py-1">
                    <Input
                      aria-label={`Montant normatif ${formatDate(d)}`}
                      className="chiffres h-8 w-32 text-right"
                      value={normatifs[d] ?? ""}
                      onChange={(e) =>
                        setNormatifs({ ...normatifs, [d]: e.target.value })
                      }
                    />
                  </td>
                ))}
              </tr>
            )}
            {o.existants && o.existants.length > 0 && (
              <tr className="text-xs text-attenue">
                <td className="py-1 pr-4">Effet enregistré</td>
                {datesSaisie.map((d) => (
                  <td key={d} className="chiffres px-2 py-1 text-right">
                    {parDate[d] ? formatMontant(parDate[d].montant, 0) : ""}
                  </td>
                ))}
              </tr>
            )}
          </tbody>
        </table>
        {mode === "ecart" && (
          <div className="flex flex-wrap items-center gap-3">
            {!parExercice && (
              <>
                <Label htmlFor="nz-normatif">
                  Montant normatif (marché), chaque exercice
                </Label>
                <Input
                  id="nz-normatif"
                  className="chiffres h-8 w-36 text-right"
                  placeholder="120.000"
                  value={normatifCommun}
                  onChange={(e) => setNormatifCommun(e.target.value)}
                />
              </>
            )}
            <label className="flex items-center gap-2 text-xs">
              <input
                type="checkbox"
                checked={parExercice}
                onChange={(e) => setParExercice(e.target.checked)}
              />
              Montant normatif différent par exercice
            </label>
          </div>
        )}
        <div>
          <Label htmlFor="nz-justification">Justification (obligatoire)</Label>
          <Input
            id="nz-justification"
            value={justification}
            onChange={(e) => setJustification(e.target.value)}
          />
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div>
            <Label htmlFor="nz-origine">Origine de l'ajustement</Label>
            <Select
              id="nz-origine"
              value={origine}
              onChange={(e) =>
                setOrigine(e.target.value as OrigineAjustement | "")
              }
            >
              <option value="">Non précisée</option>
              <option value="direction">
                Proposé par la direction (à vérifier)
              </option>
              <option value="analyste">Diligences de l'analyste</option>
            </Select>
          </div>
          <div className="md:col-span-2">
            <Label htmlFor="nz-piece">Pièce justificative</Label>
            <Input
              id="nz-piece"
              placeholder="Facture, registre du personnel, convention, grand livre…"
              value={piece}
              onChange={(e) => setPiece(e.target.value)}
            />
          </div>
        </div>
        {!bilan && (
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={fiscal}
              onChange={(e) => setFiscal(e.target.checked)}
            />
            Impact fiscal (l'ajustement modifie la base de l'impôt normatif)
          </label>
        )}
        <div className="flex items-center gap-3">
          <Button disabled={serie.isPending} onClick={enregistrer}>
            Enregistrer
          </Button>
          <Button variant="secondaire" onClick={onFermer}>
            Annuler
          </Button>
          {o.existants && o.existants.length > 0 && (
            <Button
              variant="fantome"
              className="ml-auto text-critique"
              onClick={toutSupprimer}
            >
              <Trash2 className="size-4" /> Supprimer la normalisation
            </Button>
          )}
          {erreur && <span className="text-critique">{erreur}</span>}
          {serie.isError && (
            <span className="text-critique">{serie.error.message}</span>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

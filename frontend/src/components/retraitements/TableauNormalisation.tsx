import { Pencil, Plus, RotateCcw } from "lucide-react";
import { useState } from "react";
import { useMutationsAnalyse } from "@/api/analyse";
import type {
  Calcul,
  CleAgregatSaisissable,
  LigneMoyenne,
  LigneNormalisee,
  NiveauRetraitement,
  NormalisationRetenue,
  ParametresNormalisation,
} from "@/api/types";
import { DetailCalcul, Infobulle } from "@/components/Infobulle";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  formatDate,
  formatMontant,
  formatTaux,
  lireSaisieMontant,
} from "@/lib/format";
import { cn } from "@/lib/utils";

function Montant({
  calcul,
  valeur,
}: {
  calcul?: Calcul;
  valeur?: string | null;
}) {
  if (calcul)
    return (
      <Infobulle contenu={<DetailCalcul calcul={calcul} />}>
        <span>{formatMontant(calcul.valeur, 0)}</span>
      </Infobulle>
    );
  return <>{valeur === undefined ? "" : formatMontant(valeur, 0)}</>;
}

/** Synthèse « Sur base de ce qui précède » : agrégats normatifs retenus pour l'évaluation. */
export function SyntheseRetenue({
  n,
  description,
}: {
  n: NormalisationRetenue;
  description: string;
}) {
  const tuiles: [string, string][] = [
    ["activite", "Activité normalisée"],
    ["ebitda", "EBITDA normalisé"],
    ["ebit", "EBIT normalisé"],
    ["resultat_net", "Résultat net normalisé"],
    ["fcf", "Flux de trésorerie disponible"],
  ];
  const dernier = n.base_evaluation === "dernier_exercice";
  return (
    <Card>
      <CardHeader>
        <CardTitle>Base normative retenue pour l'évaluation</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm">
          <Badge ton={dernier ? "neutre" : "succes"}>
            {dernier ? "Dernier exercice" : "Moyenne pondérée"}
          </Badge>{" "}
          <span className="text-attenue">{description}</span>
        </p>
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {tuiles.map(([cle, libelle]) => {
            const lg = n.lignes.find((l) => l.cle === cle);
            const dates = Object.keys(lg?.valeurs ?? {});
            const valeur = dernier
              ? lg?.valeurs[dates.at(-1) ?? ""]
              : undefined;
            return (
              <div
                key={cle}
                className="rounded-md border border-bordure px-3 py-2"
              >
                <dt className="text-xs text-attenue">{libelle}</dt>
                <dd className="chiffres text-lg font-semibold text-primaire">
                  {lg ? (
                    dernier ? (
                      <Montant valeur={valeur ?? null} />
                    ) : (
                      <Montant calcul={lg.retenue} />
                    )
                  ) : (
                    "—"
                  )}
                </dd>
                {lg?.manuelle && !dernier && (
                  <dd className="text-xs text-attention">valeur fixée</dd>
                )}
              </div>
            );
          })}
        </dl>
      </CardContent>
    </Card>
  );
}

type Ligne =
  | { genre: "agregat"; ligne: LigneNormalisee; gras?: boolean }
  | { genre: "detail"; ligne: LigneMoyenne; serie?: boolean };

/**
 * Tableau de normalisation (présentation usuelle des rapports d'évaluation) : une colonne par exercice, la moyenne pondérée
 * et la valeur retenue (moyenne ou valeur fixée par l'analyste, justifiée). Les lignes de
 * normalisation saisies s'ouvrent dans l'éditeur ; les lignes « auto » sont les éléments non
 * récurrents publiés, exclus automatiquement.
 */
export function TableauNormalisation({
  did,
  n,
  parametres,
  onEditer,
  onAjouter,
}: {
  did: number;
  n: NormalisationRetenue;
  parametres: ParametresNormalisation;
  onEditer: (cle: string) => void;
  onAjouter: () => void;
}) {
  const dates = Object.keys(n.poids);
  const agregat = (cle: string, gras = false): Ligne[] => {
    const lg = n.lignes.find((l) => l.cle === cle);
    return lg ? [{ genre: "agregat", ligne: lg, gras }] : [];
  };
  const detail = (cle: string): Ligne[] => {
    const lg = n.detail.find((l) => l.cle === cle);
    return lg ? [{ genre: "detail", ligne: lg }] : [];
  };
  const ajustements = (niveau: NiveauRetraitement): Ligne[] =>
    n.detail
      .filter((l) => l.niveau === niveau)
      .map((l) => ({ genre: "detail", ligne: l, serie: !l.automatique }));
  const lignes: Ligne[] = [
    ...agregat("activite"),
    ...detail("ebitda_comptable"),
    ...ajustements("exploitation"),
    ...agregat("ebitda", true),
    ...detail("amortissements_comptables"),
    ...ajustements("amortissements"),
    ...agregat("amortissements"),
    ...agregat("ebit", true),
    ...detail("resultat_financier_comptable"),
    ...ajustements("financier"),
    ...agregat("resultat_financier"),
    ...agregat("resultat_avant_impot"),
    ...agregat("impot"),
    ...agregat("resultat_net", true),
    ...agregat("capex"),
    ...agregat("variation_bfr"),
    ...agregat("fcf", true),
  ];
  const exclu = (d: string) => (n.poids[d] ?? "0") === "0";

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle>Compte de résultats normalisé</CardTitle>
        <Button taille="petit" onClick={onAjouter}>
          <Plus className="size-4" /> Ajouter une normalisation
        </Button>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0">
        <table className="w-full min-w-[56rem] text-sm">
          <thead className="border-b border-bordure text-xs text-attenue">
            <tr>
              <th className="px-5 py-2 text-left font-medium">Rubrique</th>
              {dates.map((d) => (
                <th
                  key={d}
                  className={cn(
                    "chiffres px-3 py-2 text-right font-medium",
                    exclu(d) && "opacity-50",
                  )}
                >
                  {formatDate(d)}
                  <span className="block font-normal">
                    poids {formatTaux(n.poids[d], 1)}
                  </span>
                </th>
              ))}
              <th className="chiffres bg-fond px-3 py-2 text-right font-medium">
                Moyenne pondérée
              </th>
              <th className="chiffres bg-primaire-clair px-3 py-2 text-right font-medium">
                Retenu
              </th>
            </tr>
          </thead>
          <tbody>
            {lignes.map((l) =>
              l.genre === "agregat" ? (
                <LigneAgregat
                  key={`a-${l.ligne.cle}`}
                  did={did}
                  ligne={l.ligne}
                  gras={l.gras}
                  dates={dates}
                  exclu={exclu}
                  parametres={parametres}
                />
              ) : (
                <tr
                  key={`d-${l.ligne.cle}`}
                  className={cn(
                    "border-b border-bordure",
                    l.ligne.niveau ? "text-attenue" : "",
                    l.serie && "cursor-pointer hover:bg-fond",
                  )}
                  onClick={l.serie ? () => onEditer(l.ligne.cle) : undefined}
                >
                  <td
                    className={cn(
                      "py-1.5 pr-3",
                      l.ligne.niveau ? "pl-8" : "px-5",
                    )}
                  >
                    {l.ligne.libelle}{" "}
                    {l.ligne.niveau &&
                      (l.ligne.automatique ? (
                        <Badge>auto</Badge>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-primaire">
                          <Badge ton="attention">normalisation</Badge>
                          <Pencil className="size-3" aria-label="modifier" />
                        </span>
                      ))}
                  </td>
                  {dates.map((d) => (
                    <td
                      key={d}
                      className={cn(
                        "chiffres px-3 py-1.5 text-right",
                        exclu(d) && "opacity-50",
                      )}
                    >
                      <Montant valeur={l.ligne.valeurs[d] ?? null} />
                    </td>
                  ))}
                  <td className="chiffres bg-fond px-3 py-1.5 text-right">
                    <Montant calcul={l.ligne.moyenne} />
                  </td>
                  <td className="bg-primaire-clair/40" />
                </tr>
              ),
            )}
          </tbody>
        </table>
        <p className="px-5 py-2 text-xs text-attenue">
          Cliquez une ligne « normalisation » pour la modifier. Lignes « auto »
          : éléments non récurrents publiés (76A/66A, 76B/66B), exclus
          automatiquement. « Fixer » remplace la moyenne par une valeur
          justifiée (ex. amortissements = investissement annuel moyen) ; EBIT,
          impôt, résultat net et FCF en découlent.
        </p>
      </CardContent>
    </Card>
  );
}

function LigneAgregat({
  did,
  ligne: l,
  gras,
  dates,
  exclu,
  parametres,
}: {
  did: number;
  ligne: LigneNormalisee;
  gras?: boolean;
  dates: string[];
  exclu: (d: string) => boolean;
  parametres: ParametresNormalisation;
}) {
  const { normalisation } = useMutationsAnalyse(did);
  const [edition, setEdition] = useState(false);
  const [valeur, setValeur] = useState("");
  const [justification, setJustification] = useState("");
  const cle = l.cle as CleAgregatSaisissable;
  const fixer = () => {
    const v = lireSaisieMontant(valeur);
    if (typeof v !== "string" || !justification.trim()) return;
    normalisation.mutate(
      {
        ...parametres,
        valeurs_retenues: {
          ...parametres.valeurs_retenues,
          [cle]: { valeur: v, justification: justification.trim() },
        },
      },
      { onSuccess: () => setEdition(false) },
    );
  };
  const retablir = () => {
    const autres = Object.fromEntries(
      Object.entries(parametres.valeurs_retenues).filter(([k]) => k !== cle),
    );
    normalisation.mutate({ ...parametres, valeurs_retenues: autres });
  };
  return (
    <>
      <tr
        className={cn(
          "border-b border-bordure",
          gras && "bg-primaire-clair/30",
        )}
      >
        <td
          className={cn("px-5 py-1.5", gras && "font-semibold text-primaire")}
        >
          {l.libelle}
        </td>
        {dates.map((d) => (
          <td
            key={d}
            className={cn(
              "chiffres px-3 py-1.5 text-right",
              gras && "font-semibold",
              exclu(d) && "opacity-50",
            )}
          >
            <Montant valeur={l.valeurs[d] ?? null} />
          </td>
        ))}
        <td className="chiffres bg-fond px-3 py-1.5 text-right">
          {l.derivee ? "" : <Montant calcul={l.moyenne} />}
        </td>
        <td
          className={cn(
            "chiffres bg-primaire-clair/40 px-3 py-1.5 text-right whitespace-nowrap",
            gras && "font-semibold text-primaire",
          )}
        >
          <Montant calcul={l.retenue} />
          {l.saisissable &&
            (l.manuelle ? (
              <button
                type="button"
                className="ml-1 text-attention"
                title={`Valeur fixée : ${l.manuelle.justification} — revenir à la moyenne`}
                aria-label={`Revenir à la moyenne pour ${l.libelle}`}
                onClick={retablir}
              >
                <RotateCcw className="inline size-3.5" />
              </button>
            ) : (
              <button
                type="button"
                className="ml-1 text-xs text-primaire underline"
                aria-label={`Fixer ${l.libelle}`}
                onClick={() => setEdition(!edition)}
              >
                fixer
              </button>
            ))}
        </td>
      </tr>
      {edition && (
        <tr className="border-b border-bordure bg-fond">
          <td colSpan={dates.length + 3} className="px-5 py-2">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-medium">{l.libelle} retenu :</span>
              <Input
                aria-label={`Valeur retenue — ${l.libelle}`}
                className="chiffres h-8 w-36 text-right"
                placeholder="54.000"
                value={valeur}
                onChange={(e) => setValeur(e.target.value)}
              />
              <Input
                aria-label={`Justification — ${l.libelle}`}
                className="h-8 min-w-80 flex-1"
                placeholder="Justification (ex. investissement annuel moyen 2016-2024)"
                value={justification}
                onChange={(e) => setJustification(e.target.value)}
              />
              <Button
                taille="petit"
                disabled={
                  typeof lireSaisieMontant(valeur) !== "string" ||
                  !justification.trim() ||
                  normalisation.isPending
                }
                onClick={fixer}
              >
                Fixer
              </Button>
              <Button
                taille="petit"
                variant="fantome"
                onClick={() => setEdition(false)}
              >
                Annuler
              </Button>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

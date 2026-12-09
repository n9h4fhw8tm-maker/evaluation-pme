import { useState } from "react";
import { useMutationsAnalyse } from "@/api/analyse";
import type {
  BaseEvaluation,
  NormalisationRetenue,
  ParametresNormalisation,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatDate, formatTaux, lireSaisieMontant } from "@/lib/format";
import { montantEnSaisie } from "@/lib/taux";
import { cn } from "@/lib/utils";

const PREREGLAGES = [
  {
    id: "bdo",
    libelle: "1 / 2 / 3",
    aide: "Trois derniers exercices (≈ 17 / 33 / 50 %), le plus récent pèse le plus (pratique la plus citée).",
  },
  { id: "egaux", libelle: "Poids égaux", aide: "Tous les exercices analysés." },
  {
    id: "dernier",
    libelle: "Dernier exercice",
    aide: "100 % sur le dernier exercice.",
  },
] as const;

/**
 * Années de référence de la normalisation (poids par exercice) et base de l'évaluation : les
 * méthodes utilisent la moyenne pondérée des agrégats normatifs ou le seul dernier exercice.
 * Les poids saisis sont relatifs : le serveur les ramène à 100 % (poids effectifs affichés).
 */
export function AnneesReference({
  did,
  dates,
  parametres,
  retenue,
}: {
  did: number;
  dates: string[];
  parametres: ParametresNormalisation;
  retenue: NormalisationRetenue;
}) {
  const { normalisation } = useMutationsAnalyse(did);
  const saisis = (p: ParametresNormalisation) =>
    Object.fromEntries(
      dates.map((d) => [
        d,
        montantEnSaisie(
          Object.keys(p.poids ?? {}).length
            ? (p.poids[d] ?? "0")
            : (retenue.poids[d] ?? "0"),
        ),
      ]),
    );
  const [poids, setPoids] = useState<Record<string, string>>(
    saisis(parametres),
  );
  const [erreur, setErreur] = useState<string | null>(null);

  const envoyer = (p: Partial<ParametresNormalisation>) =>
    normalisation.mutate(
      { ...parametres, ...p },
      { onSuccess: (r) => setPoids(saisis(r)) },
    );
  const appliquer = (id: (typeof PREREGLAGES)[number]["id"]) => {
    if (id === "bdo") envoyer({ poids: {} });
    else if (id === "egaux")
      envoyer({ poids: Object.fromEntries(dates.map((d) => [d, "1"])) });
    else
      envoyer({
        poids: Object.fromEntries(
          dates.map((d, i) => [d, i === dates.length - 1 ? "1" : "0"]),
        ),
      });
  };
  const enregistrer = () => {
    const lus = Object.entries(poids).map(
      ([d, v]) => [d, lireSaisieMontant(v)] as const,
    );
    if (lus.some(([, v]) => typeof v !== "string" || v.startsWith("-"))) {
      setErreur("Poids : nombres positifs (0 = exercice exclu).");
      return;
    }
    setErreur(null);
    envoyer({ poids: Object.fromEntries(lus) as Record<string, string> });
  };
  const base = (b: BaseEvaluation) => envoyer({ base_evaluation: b });
  const baseMultiples = (b: BaseEvaluation) => envoyer({ base_multiples: b });
  const reco = retenue.recommandation;
  /** années de référence actuelles (poids non nul) */
  const references = dates.filter((d) => (retenue.poids[d] ?? "0") !== "0");
  const appliquerRecommandation = () => {
    if (!reco) return;
    if (reco.methode === "moyenne_simple")
      envoyer({ poids: Object.fromEntries(references.map((d) => [d, "1"])) });
    else envoyer({ poids: {} });
  };

  return (
    <Card id="annees-reference">
      <CardHeader>
        <CardTitle>Années de référence et base de l'évaluation</CardTitle>
      </CardHeader>
      <CardContent className="grid grid-cols-1 gap-6 text-sm lg:grid-cols-[3fr_2fr]">
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-attenue">Préréglages :</span>
            {PREREGLAGES.map((p) => (
              <Button
                key={p.id}
                variant="secondaire"
                taille="petit"
                title={p.aide}
                disabled={normalisation.isPending}
                onClick={() => appliquer(p.id)}
              >
                {p.libelle}
              </Button>
            ))}
            {retenue.poids_par_defaut && <Badge>par défaut : 1 / 2 / 3</Badge>}
          </div>
          {reco && (
            <div
              className={cn(
                "rounded-md border p-3 text-xs",
                reco.appliquee
                  ? "border-bordure bg-fond"
                  : "border-attention/40 bg-attention/5",
              )}
              aria-label="Base recommandée"
            >
              <p className="font-medium">
                Base recommandée :{" "}
                {reco.methode === "moyenne_simple"
                  ? "moyenne simple des années de référence"
                  : "moyenne pondérée (1 / 2 / 3)"}
                {reco.appliquee && (
                  <Badge ton="succes" className="ml-2">
                    appliquée
                  </Badge>
                )}
              </p>
              <p className="mt-1 text-attenue">{reco.justification}</p>
              {!reco.appliquee && (
                <Button
                  variant="secondaire"
                  taille="petit"
                  className="mt-2"
                  disabled={normalisation.isPending}
                  onClick={appliquerRecommandation}
                >
                  {reco.methode === "moyenne_simple"
                    ? "Appliquer la moyenne simple"
                    : "Appliquer la pondération 1 / 2 / 3"}
                </Button>
              )}
            </div>
          )}
          <table className="w-full">
            <thead className="text-xs text-attenue">
              <tr>
                <th className="py-1 text-left font-medium">Exercice</th>
                {dates.map((d) => (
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
              <tr>
                <td className="py-1 text-attenue">Poids saisi</td>
                {dates.map((d) => (
                  <td key={d} className="px-2 py-1">
                    <Input
                      aria-label={`Poids ${formatDate(d)}`}
                      className="chiffres h-8 text-right"
                      value={poids[d] ?? ""}
                      onChange={(e) =>
                        setPoids({ ...poids, [d]: e.target.value })
                      }
                    />
                  </td>
                ))}
              </tr>
              <tr>
                <td className="py-1 text-attenue">Poids effectif</td>
                {dates.map((d) => (
                  <td
                    key={d}
                    className={cn(
                      "chiffres px-2 py-1 text-right font-semibold text-primaire",
                      (retenue.poids[d] ?? "0") === "0" &&
                        "font-normal text-attenue",
                    )}
                  >
                    {formatTaux(retenue.poids[d] ?? "0", 1)}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
          <div className="flex items-center gap-3">
            <Button
              taille="petit"
              disabled={normalisation.isPending}
              onClick={enregistrer}
            >
              Appliquer les poids
            </Button>
            <span className="text-xs text-attenue">
              Poids relatifs, ramenés à 100 % ; 0 exclut l'exercice de la
              moyenne.
            </span>
            {erreur && <span className="text-critique">{erreur}</span>}
          </div>
        </div>
        <div className="space-y-4">
          <fieldset className="space-y-2">
            <legend className="text-xs font-medium text-attenue">
              Méthodes de rendement (rendement, praticiens, rente de goodwill,
              DCF)
            </legend>
            {(
              [
                [
                  "moyenne_ponderee",
                  "Moyenne pondérée des années de référence",
                  "Niveau récurrent « soutenable » ; lisse une année atypique (recommandé).",
                ],
                [
                  "dernier_exercice",
                  "Dernier exercice",
                  "Agrégats normatifs du seul dernier exercice.",
                ],
              ] as const
            ).map(([v, libelle, aide]) => (
              <label key={v} className="flex cursor-pointer items-start gap-2">
                <input
                  type="radio"
                  name="base-evaluation"
                  className="mt-1"
                  checked={parametres.base_evaluation === v}
                  disabled={normalisation.isPending}
                  onChange={() => base(v)}
                />
                <span>
                  {libelle}
                  <span className="block text-xs text-attenue">{aide}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <fieldset className="space-y-2">
            <legend className="text-xs font-medium text-attenue">
              Méthodes de multiples (comparables, transactions, capacité de
              reprise)
            </legend>
            {(
              [
                [
                  "dernier_exercice",
                  "Dernier exercice normalisé",
                  "Le multiple s'applique à l'EBITDA récent, normalisé (pratique des transactions ; recommandé).",
                ],
                [
                  "moyenne_ponderee",
                  "Moyenne pondérée des années de référence",
                  "À réserver aux activités cycliques ou à un dernier exercice atypique, justification à l'appui.",
                ],
              ] as const
            ).map(([v, libelle, aide]) => (
              <label key={v} className="flex cursor-pointer items-start gap-2">
                <input
                  type="radio"
                  name="base-multiples"
                  className="mt-1"
                  checked={
                    (parametres.base_multiples ?? "dernier_exercice") === v
                  }
                  disabled={normalisation.isPending}
                  onChange={() => baseMultiples(v)}
                />
                <span>
                  {libelle}
                  <span className="block text-xs text-attenue">{aide}</span>
                </span>
              </label>
            ))}
          </fieldset>
          {normalisation.isError && (
            <p className="text-critique">{normalisation.error.message}</p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

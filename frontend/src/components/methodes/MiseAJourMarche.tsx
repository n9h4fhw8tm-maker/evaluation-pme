import { ExternalLink, RefreshCw } from "lucide-react";
import { useState } from "react";
import {
  useAppliquerParametresMarche,
  useParametresMarche,
} from "@/api/methodes";
import type { PropositionMarche } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDate, formatMontant, formatTaux } from "@/lib/format";

function valeur(cle: string, v: string | null): string {
  if (v === null) return "—";
  return cle.startsWith("isoc_tranche") || cle.includes("remuneration")
    ? formatMontant(v, 0)
    : formatTaux(v, 2);
}

/**
 * Paramètres de marché mis à jour en un clic (phase 16) : valeurs publiées par la BCE et
 * Damodaran à la date d'évaluation, comparées à celles du dossier ; rien n'est appliqué sans
 * validation. Taux légaux sans source téléchargeable : à vérifier, lien officiel.
 */
export function MiseAJourMarche({ did }: { did: number }) {
  const [actif, setActif] = useState(false);
  const { data, isFetching, isError, error, refetch } = useParametresMarche(
    did,
    actif,
  );
  const appliquer = useAppliquerParametresMarche(did);
  const [choix, setChoix] = useState<Set<string>>(new Set());
  const disponibles = (data?.propositions ?? []).filter(
    (p) =>
      p.valeur_proposee !== null && p.valeur_proposee !== p.valeur_actuelle,
  );
  const basculer = (cle: string) => {
    const s = new Set(choix);
    if (s.has(cle)) s.delete(cle);
    else s.add(cle);
    setChoix(s);
  };
  return (
    <Card id="maj-marche">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle>Mise à jour des paramètres de marché</CardTitle>
        <Button
          taille="petit"
          variant="secondaire"
          disabled={isFetching}
          onClick={() => (actif ? void refetch() : setActif(true))}
        >
          <RefreshCw className="size-3.5" aria-hidden />
          {isFetching ? "Téléchargement…" : "Vérifier les sources"}
        </Button>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p className="text-xs text-attenue">
          Taux sans risque (OLO 10 ans) et coût du crédit aux entreprises :
          Banque centrale européenne ; prime de risque du marché : A. Damodaran
          (NYU Stern). Valeurs de la période de la date d'évaluation (à défaut,
          les dernières publiées). Seules des données publiques sont
          téléchargées ; rien n'est envoyé.
        </p>
        {isError && <p className="text-critique">{error.message}</p>}
        {data && (
          <>
            <p className="text-xs">
              Période de référence : {formatDate(data.date_reference)}
              {data.date_evaluation
                ? " (date d'évaluation)"
                : " (aucune date d'évaluation : aujourd'hui)"}
            </p>
            <div className="overflow-x-auto">
              <table
                className="w-full text-xs"
                aria-label="Paramètres de marché publiés"
              >
                <thead className="text-attenue">
                  <tr className="border-b border-bordure">
                    <th className="w-8 py-1" />
                    <th className="py-1 text-left font-medium">Paramètre</th>
                    <th className="px-2 text-right font-medium">Dossier</th>
                    <th className="px-2 text-right font-medium">Publié</th>
                    <th className="px-2 text-left font-medium">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {data.propositions.map((p) => (
                    <Ligne
                      key={p.cle}
                      p={p}
                      coche={choix.has(p.cle)}
                      selectionnable={disponibles.includes(p)}
                      surBascule={() => basculer(p.cle)}
                    />
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                taille="petit"
                disabled={choix.size === 0 || appliquer.isPending}
                onClick={() =>
                  appliquer.mutate([...choix], {
                    onSuccess: () => setChoix(new Set()),
                  })
                }
              >
                Appliquer au dossier ({choix.size})
              </Button>
              {disponibles.length > 0 && (
                <Button
                  taille="petit"
                  variant="secondaire"
                  onClick={() =>
                    setChoix(new Set(disponibles.map((p) => p.cle)))
                  }
                >
                  Tout sélectionner
                </Button>
              )}
              {appliquer.isError && (
                <span className="text-xs text-critique">
                  {appliquer.error.message}
                </span>
              )}
              {appliquer.isSuccess && (
                <span role="status" className="text-xs text-succes">
                  Paramètres appliqués avec leur source ; l'évaluation est
                  recalculée.
                </span>
              )}
            </div>
            {data.a_verifier.length > 0 && (
              <div className="rounded-md bg-fond p-3 text-xs">
                <p className="font-medium">
                  Taux légaux à vérifier (aucune source téléchargeable :
                  consultez la source officielle)
                </p>
                <ul className="mt-1 space-y-1">
                  {data.a_verifier.map((x) => (
                    <li
                      key={x.cle}
                      className="flex flex-wrap items-center gap-2"
                    >
                      <span>
                        {x.description.split(".")[0]} :{" "}
                        <span className="chiffres">
                          {valeur(x.cle, x.valeur)}
                        </span>
                      </span>
                      <Badge ton="attention">{x.motif}</Badge>
                      <a
                        className="inline-flex items-center gap-1 text-primaire underline"
                        href={x.lien}
                        target="_blank"
                        rel="noreferrer"
                      >
                        source officielle{" "}
                        <ExternalLink className="size-3" aria-hidden />
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function Ligne({
  p,
  coche,
  selectionnable,
  surBascule,
}: {
  p: PropositionMarche;
  coche: boolean;
  selectionnable: boolean;
  surBascule: () => void;
}) {
  return (
    <tr className="border-b border-bordure align-top last:border-0">
      <td className="py-1.5">
        <input
          type="checkbox"
          aria-label={`Appliquer ${p.libelle}`}
          checked={coche}
          disabled={!selectionnable}
          onChange={surBascule}
        />
      </td>
      <td className="py-1.5">{p.libelle}</td>
      <td className="chiffres px-2 py-1.5 text-right">
        {valeur(p.cle, p.valeur_actuelle)}
      </td>
      <td className="chiffres px-2 py-1.5 text-right font-semibold text-primaire">
        {valeur(p.cle, p.valeur_proposee)}
      </td>
      <td className="px-2 py-1.5 text-attenue">
        {p.erreur ? (
          <span className="text-critique">{p.erreur}</span>
        ) : (
          <>
            {p.source}
            {p.lien && (
              <a
                className="ml-1 text-primaire underline"
                href={p.lien}
                target="_blank"
                rel="noreferrer"
              >
                voir
              </a>
            )}
            {p.avertissement && (
              <span className="block text-attention">{p.avertissement}</span>
            )}
          </>
        )}
      </td>
    </tr>
  );
}

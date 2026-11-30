import { AlertTriangle, ArrowDownRight, ArrowRight, ArrowUpRight, CheckCircle2, XCircle } from "lucide-react";
import { useParams } from "react-router-dom";
import { useAnalyse } from "@/api/analyse";
import type { Analyse, Couleur, SerieRatio } from "@/api/types";
import { GraphiqueEvolution } from "@/components/GraphiqueEvolution";
import { DetailCalcul, Infobulle } from "@/components/Infobulle";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDate, formatMontant } from "@/lib/format";
import { tonNiveau } from "@/lib/sources";
import { formatRatio, LIBELLES_FAMILLES } from "@/lib/unites";
import { cn } from "@/lib/utils";

const STYLE_COULEUR: Record<Couleur, { classe: string; icone: typeof CheckCircle2; texte: string }> = {
  vert: { classe: "text-succes", icone: CheckCircle2, texte: "favorable" },
  orange: { classe: "text-attention", icone: AlertTriangle, texte: "à surveiller" },
  rouge: { classe: "text-critique", icone: XCircle, texte: "défavorable" },
};

export function AnalyseRatios() {
  const did = Number(useParams().id);
  const { data, isLoading, isError } = useAnalyse(did);
  if (isLoading) return <p className="text-attenue">Calcul de l'analyse…</p>;
  if (isError || !data) return <p className="text-critique">Analyse indisponible.</p>;
  if (data.exercices.length === 0)
    return (
      <Card>
        <CardContent className="py-10 text-center text-attenue">Importez d'abord des comptes annuels.</CardContent>
      </Card>
    );
  const familles = [...new Set(data.ratios.map((r) => r.famille))];
  return (
    <div className="space-y-4">
      <Alertes analyse={data} />
      <Card>
        <CardHeader>
          <CardTitle>Évolution</CardTitle>
        </CardHeader>
        <CardContent>
          <GraphiqueEvolution analyse={data} />
        </CardContent>
      </Card>
      <IndicateursLegaux analyse={data} />
      {familles.map((f) => (
        <TableRatios key={f} titre={LIBELLES_FAMILLES[f] ?? f} series={data.ratios.filter((r) => r.famille === f)} analyse={data} />
      ))}
    </div>
  );
}

function Alertes({ analyse }: { analyse: Analyse }) {
  const parExercice = analyse.controles.flatMap((c) =>
    c.alertes.filter((a) => a.niveau !== "info").map((a) => ({ ...a, date: c.date_cloture })),
  );
  const infos = [...analyse.alertes, ...(analyse.controles.at(-1)?.alertes.filter((a) => a.niveau === "info") ?? [])];
  if (!parExercice.length && !infos.length) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Contrôles et alertes</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-1.5 text-sm">
          {parExercice.map((a, i) => (
            <li key={`${a.code}-${i}`} className="flex gap-2">
              <Badge ton={tonNiveau[a.niveau]}>{a.niveau}</Badge>
              <span className="chiffres text-attenue">{formatDate(a.date)}</span>
              <span>{a.message}</span>
            </li>
          ))}
          {infos.map((a, i) => (
            <li key={`info-${i}`} className="flex gap-2">
              <Badge ton={tonNiveau[a.niveau]}>{a.niveau}</Badge>
              <span>{a.message}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

function IndicateursLegaux({ analyse }: { analyse: Analyse }) {
  const lignes = [
    { cle: "actif_net" as const, libelle: "Actif net (art. 5:142 CSA)" },
    { cle: "marge_distribuable" as const, libelle: "Marge distribuable estimée" },
    { cle: "variation_capitaux_propres" as const, libelle: "Variation des CP non expliquée" },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Indicateurs légaux</CardTitle>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <EnteteExercices analyse={analyse} />
          <tbody>
            {lignes.map((l) => (
              <tr key={l.cle} className="border-b border-bordure last:border-0">
                <td className="px-5 py-2">{l.libelle}</td>
                {analyse.controles.map((c) => {
                  const calc = c[l.cle];
                  return (
                    <td key={c.date_cloture} className="chiffres px-3 py-2 text-right">
                      {calc ? (
                        <Infobulle contenu={<DetailCalcul calcul={calc} />}>{formatMontant(calc.valeur, 0)}</Infobulle>
                      ) : (
                        "—"
                      )}
                    </td>
                  );
                })}
                <td />
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

function EnteteExercices({ analyse }: { analyse: Analyse }) {
  return (
    <thead className="border-b border-bordure text-xs text-attenue">
      <tr>
        <th className="px-5 py-2 text-left font-medium">Indicateur</th>
        {analyse.exercices.map((e) => (
          <th key={e.date_cloture} className="chiffres px-3 py-2 text-right font-medium">
            {formatDate(e.date_cloture)}
            {e.comparatif && <span title="reconstitué depuis un comparatif"> *</span>}
            {e.duree_mois !== 12 && <span title="exercice annualisé"> ({e.duree_mois} m)</span>}
          </th>
        ))}
        <th className="w-10 px-3 py-2 font-medium" aria-label="Tendance" />
      </tr>
    </thead>
  );
}

const ICONES_TENDANCE = { hausse: ArrowUpRight, baisse: ArrowDownRight, stable: ArrowRight };

function TableRatios({ titre, series, analyse }: { titre: string; series: SerieRatio[]; analyse: Analyse }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{titre}</CardTitle>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <EnteteExercices analyse={analyse} />
          <tbody>
            {series.map((s) => {
              const Tendance = s.tendance ? ICONES_TENDANCE[s.tendance] : null;
              return (
                <tr key={s.id} className="border-b border-bordure last:border-0">
                  <td className="px-5 py-2">
                    <Infobulle
                      contenu={
                        <span className="block space-y-1">
                          <span className="block font-medium text-primaire">{s.libelle}</span>
                          <span className="block font-mono text-[11px]">{s.formule}</span>
                          <span className="block">{s.interpretation}</span>
                          {s.seuil && <span className="block">Repère : {s.seuil}</span>}
                          <span className="block text-attenue">Codes BNB : {s.codes.join(", ")}</span>
                          <span className="block text-attenue">Source : {s.source}</span>
                        </span>
                      }
                    >
                      <span className="border-b border-dotted border-attenue">{s.libelle}</span>
                    </Infobulle>
                  </td>
                  {s.valeurs.map((v) => {
                    const style = v.couleur ? STYLE_COULEUR[v.couleur] : null;
                    const Icone = style?.icone;
                    return (
                      <td key={v.date_cloture} className={cn("chiffres px-3 py-2 text-right", style?.classe)}>
                        <Infobulle className="justify-end" contenu={<DetailCalcul calcul={v.calcul} />}>
                          <span className="inline-flex items-center gap-1">
                            {formatRatio(v.calcul.valeur, s.unite)}
                            {Icone && <Icone className="size-3.5" aria-label={style.texte} />}
                          </span>
                        </Infobulle>
                      </td>
                    );
                  })}
                  <td className="px-3 py-2 text-attenue">
                    {Tendance && <Tendance className="size-4" aria-label={`tendance : ${s.tendance}`} />}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

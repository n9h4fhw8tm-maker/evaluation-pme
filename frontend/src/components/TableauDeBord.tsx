import type { Analyse } from "@/api/types";
import { GraphiqueEvolution } from "@/components/GraphiqueEvolution";
import { DetailCalcul, Infobulle } from "@/components/Infobulle";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDate, formatMontant } from "@/lib/format";

/** Indicateurs du tableau de bord (agrégats calculés par le backend, jamais par l'interface). */
const KPI = [
  { cle: "base_activite", libelle: "Activité" },
  { cle: "ebitda", libelle: "EBITDA" },
  { cle: "resultat_net", libelle: "Résultat net" },
  { cle: "capitaux_propres", libelle: "Capitaux propres" },
  { cle: "dette_financiere_nette", libelle: "Dette financière nette" },
  { cle: "tresorerie", libelle: "Trésorerie" },
] as const;

/**
 * Tableau de bord (SPEC §12) : chiffres clés du dernier exercice (et du précédent) et graphique
 * d'évolution, disponibles dès l'import. Chaque chiffre ouvre le détail de son calcul.
 */
export function TableauDeBord({ analyse }: { analyse: Analyse }) {
  const dates = analyse.exercices.map((e) => e.date_cloture);
  const n = dates.at(-1);
  const n1 = dates.at(-2);
  if (!n) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          Tableau de bord — exercice clôturé le {formatDate(n)}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          {KPI.map(({ cle, libelle }) => {
            const calc = analyse.agregats[n]?.[cle];
            const prec = n1 ? analyse.agregats[n1]?.[cle] : undefined;
            return (
              <div
                key={cle}
                className="rounded-md border border-bordure px-3 py-2"
              >
                <dt className="text-xs text-attenue">{libelle}</dt>
                <dd className="chiffres text-lg font-semibold text-primaire">
                  {calc ? (
                    <Infobulle contenu={<DetailCalcul calcul={calc} />}>
                      <span>{formatMontant(calc.valeur, 0)}</span>
                    </Infobulle>
                  ) : (
                    formatMontant(null, 0)
                  )}
                </dd>
                {n1 && (
                  <dd className="chiffres text-xs text-attenue">
                    {formatDate(n1)} : {formatMontant(prec?.valeur, 0)}
                  </dd>
                )}
              </div>
            );
          })}
        </dl>
        <GraphiqueEvolution analyse={analyse} />
      </CardContent>
    </Card>
  );
}

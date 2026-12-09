import { useSensibilite } from "@/api/synthese";
import type { LigneSensibilite } from "@/api/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMontant } from "@/lib/format";

/** Écart à la référence, en nombre, uniquement pour dessiner les barres. */
function ecart(v: string | null, reference: number): number | null {
  return v === null ? null : Number(v) - reference;
}

function Barre({ valeur, max }: { valeur: number | null; max: number }) {
  if (valeur === null || max === 0) return null;
  const largeur = `${(Math.abs(valeur) / max) * 50}%`;
  const style =
    valeur < 0
      ? { right: "50%", width: largeur }
      : { left: "50%", width: largeur };
  return (
    <span
      className={
        valeur < 0
          ? "absolute inset-y-1 rounded-l bg-critique/60"
          : "absolute inset-y-1 rounded-r bg-primaire/60"
      }
      style={style}
    />
  );
}

/**
 * Sensibilité de la valeur des titres (phase 15) : chaque paramètre clé varie seul, à la baisse
 * puis à la hausse ; les lignes sont classées par amplitude (graphique « en tornade »).
 */
export function SensibiliteValeur({ did }: { did: number }) {
  const { data, isLoading, isError } = useSensibilite(did);
  if (isLoading)
    return (
      <Card>
        <CardContent className="py-4 text-sm text-attenue">
          Calcul de la sensibilité…
        </CardContent>
      </Card>
    );
  if (isError || !data?.lignes?.length || data.reference == null) return null;
  const reference = Number(data.reference);
  const ecarts = (l: LigneSensibilite) => [
    ecart(l.valeur_moins, reference),
    ecart(l.valeur_plus, reference),
  ];
  const max = Math.max(
    0,
    ...data.lignes.flatMap((l) => ecarts(l).map((e) => Math.abs(e ?? 0))),
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle>Sensibilité de la valeur des titres</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        <p className="text-xs text-attenue">
          Valeur de référence {formatMontant(data.reference, 0)}, recalculée en
          faisant varier un seul paramètre à la fois. Les paramètres du haut
          sont ceux dont la justification pèse le plus. Barre rouge : valeur
          inférieure à la référence ; barre bleue : valeur supérieure.
        </p>
        <div className="overflow-x-auto">
          <table
            className="w-full text-sm"
            aria-label="Sensibilité de la valeur"
          >
            <thead className="text-xs text-attenue">
              <tr>
                <th className="py-1 text-left font-medium">Paramètre</th>
                <th className="px-2 py-1 text-left font-medium">Référence</th>
                <th className="px-2 py-1 text-right font-medium">
                  Paramètre −
                </th>
                <th className="w-1/3 px-2 py-1" />
                <th className="px-2 py-1 text-right font-medium">
                  Paramètre +
                </th>
              </tr>
            </thead>
            <tbody>
              {data.lignes.map((l) => {
                const [moins, plus] = ecarts(l);
                return (
                  <tr key={l.id} className="border-t border-bordure">
                    <td className="py-1.5">
                      {l.libelle}
                      <span className="block text-xs text-attenue">
                        {l.variation}
                      </span>
                    </td>
                    <td className="px-2 py-1.5 text-xs text-attenue">
                      {l.parametre ?? "—"}
                    </td>
                    {l.amplitude === null ? (
                      <td
                        colSpan={3}
                        className="px-2 py-1.5 text-xs text-attenue"
                      >
                        {l.motif}
                      </td>
                    ) : (
                      <>
                        <td className="chiffres px-2 py-1.5 text-right">
                          {formatMontant(l.valeur_moins, 0)}
                        </td>
                        <td className="px-2 py-1.5">
                          <span className="relative block h-5" aria-hidden>
                            <span className="absolute inset-y-0 left-1/2 w-px bg-bordure" />
                            <Barre valeur={moins ?? null} max={max} />
                            <Barre valeur={plus ?? null} max={max} />
                          </span>
                          {l.motif && (
                            <span className="block text-xs text-attenue">
                              {l.motif}
                            </span>
                          )}
                        </td>
                        <td className="chiffres px-2 py-1.5 text-right">
                          {formatMontant(l.valeur_plus, 0)}
                        </td>
                      </>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

import { useState } from "react";
import { useMarcheWallon } from "@/api/methodes";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { formatNombre, formatTaux } from "@/lib/format";

const multiple = (v: string) => `${formatNombre(v, 1)}×`;

/**
 * Repères de marché wallons (Wallonie Entreprendre, transmissions 2024) : multiples EV/EBITDA par
 * taille de transaction et par secteur (M6), effort propre des repreneurs (M9). Indicatifs,
 * toujours cités avec leur source.
 */
export function ReperesWallons({
  vue,
  onAjouterSecteur,
}: {
  vue: "multiples" | "effort";
  onAjouterSecteur?: (
    secteur: string,
    multiple: string,
    source: string,
  ) => void;
}) {
  const { data } = useMarcheWallon();
  const [secteur, setSecteur] = useState("");
  if (!data?.par_tranche || !data.par_secteur) return null;
  return (
    <details className="rounded-md border border-bordure bg-fond px-3 py-2 text-xs">
      <summary className="cursor-pointer font-medium text-primaire">
        Repères de marché — transmissions de PME en Wallonie ({data.annee})
      </summary>
      <div className="mt-2 space-y-2">
        {vue === "multiples" ? (
          <>
            <p>
              Multiple EV/EBITDA moyen : <b>{multiple(data.multiple_moyen)}</b>{" "}
              (Belgique, M&amp;A Monitor Vlerick :{" "}
              {multiple(data.multiple_vlerick_belgique)}).
            </p>
            <table className="w-full max-w-md">
              <thead className="text-attenue">
                <tr>
                  <th className="text-left font-medium">
                    Valeur de la transaction
                  </th>
                  <th className="text-right font-medium">2022</th>
                  <th className="text-right font-medium">2023</th>
                  <th className="text-right font-medium">2024</th>
                </tr>
              </thead>
              <tbody>
                {data.par_tranche.map((t) => (
                  <tr key={t.tranche}>
                    <td>{t.tranche}</td>
                    <td className="chiffres text-right">{multiple(t.m2022)}</td>
                    <td className="chiffres text-right">{multiple(t.m2023)}</td>
                    <td className="chiffres text-right font-semibold">
                      {multiple(t.m2024)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {onAjouterSecteur && (
              <div className="flex flex-wrap items-center gap-2">
                <Select
                  aria-label="Secteur (Wallonie Entreprendre 2024)"
                  className="h-8 max-w-sm text-xs"
                  value={secteur}
                  onChange={(e) => setSecteur(e.target.value)}
                >
                  <option value="">— Multiple moyen d'un secteur —</option>
                  {data.par_secteur.map((s) => (
                    <option key={s.secteur} value={s.secteur}>
                      {s.secteur} : {multiple(s.multiple)}
                    </option>
                  ))}
                </Select>
                <Button
                  variant="secondaire"
                  taille="petit"
                  disabled={!secteur}
                  onClick={() => {
                    const s = data.par_secteur.find(
                      (x) => x.secteur === secteur,
                    );
                    if (s)
                      onAjouterSecteur(
                        s.secteur,
                        s.multiple,
                        `${data.source}, p. 15`,
                      );
                  }}
                >
                  Ajouter comme transaction de référence
                </Button>
              </div>
            )}
            <p className="text-attenue">
              Moyennes déclaratives (échantillons sectoriels parfois réduits) :
              à compléter par des transactions comparables documentées.
            </p>
          </>
        ) : (
          <>
            <table className="w-full max-w-md">
              <thead className="text-attenue">
                <tr>
                  <th className="text-left font-medium">Type d'acquéreur</th>
                  <th className="text-right font-medium">
                    Effort propre moyen
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.effort_propre.map((e) => (
                  <tr key={e.type_acquereur}>
                    <td>{e.type_acquereur}</td>
                    <td className="chiffres text-right">
                      {formatTaux(e.part, 0)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              Banques : {data.apport_recommande_banques}. Crédit vendeur dans{" "}
              {formatTaux(data.part_credit_vendeur, 0)} des transactions,
              earn-out dans {formatTaux(data.part_earn_out, 0)}.
            </p>
          </>
        )}
        <p className="text-attenue">Source : {data.source}.</p>
      </div>
    </details>
  );
}

import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Analyse } from "@/api/types";
import { formatDate, formatMontant } from "@/lib/format";

/**
 * Palette catégorielle de la charte Optivy (cyan de marque #3EB8EB, orange, violet), validée par
 * validate_palette.js en mode clair sur toutes les paires. Contraste < 3:1 pour le cyan et
 * l'orange : compensé par la légende, l'infobulle et le tableau des ratios (valeurs en clair).
 */
const SERIES = [
  { cle: "base_activite", libelle: "Activité", couleur: "#3eb8eb" },
  { cle: "ebitda", libelle: "EBITDA", couleur: "#f47230" },
  { cle: "resultat_net", libelle: "Résultat net", couleur: "#7b5cd6" },
] as const;

/** Conversion en nombre réservée au tracé (règle du projet : jamais pour un calcul). */
function pourTrace(valeur: string | null | undefined): number | null {
  return valeur === null || valeur === undefined ? null : Number(valeur);
}

function formatAxe(v: number): string {
  const abs = Math.abs(v);
  if (abs >= 1_000_000) return `${(v / 1_000_000).toLocaleString("fr-BE", { maximumFractionDigits: 1 })} M€`;
  if (abs >= 1_000) return `${(v / 1_000).toLocaleString("fr-BE", { maximumFractionDigits: 0 })} k€`;
  return `${v} €`;
}

export function GraphiqueEvolution({ analyse }: { analyse: Analyse }) {
  const donnees = analyse.exercices.map((e) => {
    const a = analyse.agregats[e.date_cloture] ?? {};
    return {
      exercice: formatDate(e.date_cloture),
      ...Object.fromEntries(SERIES.map((s) => [s.cle, pourTrace(a[s.cle]?.valeur)])),
      texte: Object.fromEntries(SERIES.map((s) => [s.cle, a[s.cle]?.valeur ?? null])),
    };
  });
  const bascule = analyse.exercices.some(
    (e) => analyse.agregats[e.date_cloture]?.chiffre_affaires?.valeur === null,
  );
  return (
    <figure>
      <div className="h-64 w-full" role="img" aria-label="Évolution de l'activité, de l'EBITDA et du résultat net">
        <ResponsiveContainer>
          <LineChart data={donnees} margin={{ top: 8, right: 16, bottom: 0, left: 8 }}>
            <CartesianGrid stroke="var(--color-bordure)" strokeDasharray="0" vertical={false} />
            <XAxis dataKey="exercice" tick={{ fill: "var(--color-attenue)", fontSize: 12 }} axisLine={false} tickLine={false} />
            <YAxis
              tickFormatter={formatAxe}
              tick={{ fill: "var(--color-attenue)", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              width={64}
            />
            <Tooltip
              formatter={(_v, nom, item) => {
                const serie = SERIES.find((s) => s.libelle === nom);
                const texte = serie ? (item.payload as { texte: Record<string, string | null> }).texte[serie.cle] : null;
                return [formatMontant(texte, 0), nom];
              }}
              contentStyle={{ borderRadius: 6, borderColor: "var(--color-bordure)", fontSize: 12 }}
            />
            <Legend
              iconType="plainline"
              wrapperStyle={{ fontSize: 12 }}
              formatter={(nom: string) => <span style={{ color: "var(--color-texte)" }}>{nom}</span>}
            />
            {SERIES.map((s) => (
              <Line
                key={s.cle}
                dataKey={s.cle}
                name={s.libelle}
                stroke={s.couleur}
                strokeWidth={2}
                dot={{ r: 4, strokeWidth: 2, stroke: "#ffffff", fill: s.couleur }}
                activeDot={{ r: 5 }}
                connectNulls={false}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-1 text-xs text-attenue">
        Montants publiés, annualisés si besoin. Valeurs détaillées dans le tableau des ratios et à l'étape Import.
        {bascule && " Activité = marge brute (9900) quand le chiffre d'affaires n'est pas publié."}
      </figcaption>
    </figure>
  );
}

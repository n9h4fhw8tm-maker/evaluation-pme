import type { FourchetteValeur, LigneSynthese } from "@/api/types";
import { formatMontant, formatTaux } from "@/lib/format";

/** Conversion en nombre réservée au tracé (règle du projet : jamais pour un calcul). */
const n = (v: string | null | undefined) => (v == null ? null : Number(v));

function pas(etendue: number): number {
  const brut = etendue / 5;
  const puissance = 10 ** Math.floor(Math.log10(brut || 1));
  return (
    [1, 2, 2.5, 5, 10].map((m) => m * puissance).find((p) => p >= brut) ?? brut
  );
}

function etiquetteAxe(v: number): string {
  const abs = Math.abs(v);
  if (abs >= 1_000_000)
    return `${(v / 1_000_000).toLocaleString("fr-BE", { maximumFractionDigits: 1 })} M€`;
  if (abs >= 1_000)
    return `${(v / 1_000).toLocaleString("fr-BE", { maximumFractionDigits: 1 })} k€`;
  return `${v.toLocaleString("fr-BE")} €`;
}

const LARGEUR = 820;
const GAUCHE = 230;
const DROITE = 24;
const HAUT = 16;
const LIGNE = 36;
const BAS = 34;

/**
 * Graphique « football field » (SPEC §10) : une barre basse–haute par méthode pondérée, la valeur
 * centrale en pastille, la fourchette finale en bande verticale superposée.
 */
export function FootballField({
  lignes,
  finale,
}: {
  lignes: LigneSynthese[];
  finale: FourchetteValeur;
}) {
  const valeurs = [
    ...lignes.flatMap((l) => [
      n(l.basse) ?? n(l.centrale),
      n(l.haute) ?? n(l.centrale),
    ]),
    n(finale.basse),
    n(finale.haute),
  ].filter((v): v is number => v !== null);
  if (valeurs.length === 0) return null;
  const p = pas(
    Math.max(...valeurs) - Math.min(...valeurs) || Math.abs(valeurs[0] ?? 1),
  );
  const min = Math.floor(Math.min(...valeurs, 0) / p) * p;
  const max = Math.ceil(Math.max(...valeurs) / p) * p;
  const hauteur = HAUT + lignes.length * LIGNE + BAS;
  const x = (v: number) =>
    GAUCHE + ((v - min) / (max - min || 1)) * (LARGEUR - GAUCHE - DROITE);
  const graduations: number[] = [];
  for (let v = min; v <= max + p / 2; v += p) graduations.push(v);
  const fb = n(finale.basse);
  const fh = n(finale.haute);
  const fc = n(finale.centrale);
  return (
    <svg
      viewBox={`0 0 ${LARGEUR} ${hauteur}`}
      className="h-auto w-full"
      role="img"
      aria-label={`Fourchettes par méthode et fourchette finale de ${formatMontant(finale.basse, 0)} à ${formatMontant(finale.haute, 0)}`}
    >
      {graduations.map((g) => (
        <g key={g}>
          <line
            x1={x(g)}
            x2={x(g)}
            y1={HAUT - 6}
            y2={hauteur - BAS}
            stroke="var(--color-bordure)"
            strokeWidth={1}
          />
          <text
            x={x(g)}
            y={hauteur - BAS + 16}
            textAnchor="middle"
            fontSize={11}
            fill="var(--color-attenue)"
          >
            {etiquetteAxe(g)}
          </text>
        </g>
      ))}
      {fb !== null && fh !== null && (
        <g>
          <rect
            x={x(fb)}
            y={HAUT - 6}
            width={Math.max(x(fh) - x(fb), 2)}
            height={lignes.length * LIGNE + 6}
            fill="var(--color-marque)"
            fillOpacity={0.16}
            stroke="var(--color-marque)"
            strokeDasharray="4 3"
          >
            <title>{`Fourchette finale : ${formatMontant(finale.basse, 0)} – ${formatMontant(finale.haute, 0)}`}</title>
          </rect>
          {fc !== null && (
            <line
              x1={x(fc)}
              x2={x(fc)}
              y1={HAUT - 6}
              y2={HAUT + lignes.length * LIGNE}
              stroke="var(--color-primaire)"
              strokeWidth={2}
            />
          )}
        </g>
      )}
      {lignes.map((l, i) => {
        const y = HAUT + i * LIGNE + LIGNE / 2;
        const c = n(l.centrale) ?? 0;
        const b = n(l.basse) ?? c;
        const h = n(l.haute) ?? c;
        return (
          <g key={l.instance}>
            <text
              x={GAUCHE - 10}
              y={y - 2}
              textAnchor="end"
              fontSize={12}
              fill="var(--color-texte)"
            >
              {l.methode_id} —{" "}
              {l.nom.length > 26 ? `${l.nom.slice(0, 25)}…` : l.nom}
              {l.renvoi ? "*" : ""}
            </text>
            <text
              x={GAUCHE - 10}
              y={y + 12}
              textAnchor="end"
              fontSize={10.5}
              fill="var(--color-attenue)"
            >
              poids {formatTaux(l.poids, 0)}
            </text>
            <rect
              x={x(b)}
              y={y - 6}
              width={Math.max(x(h) - x(b), 3)}
              height={12}
              rx={3}
              fill="var(--color-primaire)"
              fillOpacity={0.85}
            >
              <title>{`${l.nom} : ${formatMontant(l.basse, 0)} · ${formatMontant(l.centrale, 0)} · ${formatMontant(l.haute, 0)}`}</title>
            </rect>
            <circle
              cx={x(c)}
              cy={y}
              r={5}
              fill="var(--color-surface)"
              stroke="var(--color-primaire)"
              strokeWidth={2}
            />
          </g>
        );
      })}
    </svg>
  );
}

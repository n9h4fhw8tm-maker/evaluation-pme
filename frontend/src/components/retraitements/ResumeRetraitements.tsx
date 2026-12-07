import { AlertTriangle } from "lucide-react";
import { Link } from "react-router-dom";
import { useAnalyse, useRetraitements } from "@/api/analyse";
import type { PisteNormalisation } from "@/api/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMontant } from "@/lib/format";

const DECISIONS: Record<string, string> = {
  retraitee: "Retraitée",
  ecartee: "Non retraitée",
  verifiee: "Vérifiée",
};

/**
 * Résumé de la normalisation de l'EBITDA pour la synthèse : EBITDA publié et normalisé par
 * exercice, décisions de l'analyste et leur justification, alertes globales.
 */
export function ResumeRetraitements({ did }: { did: number }) {
  const { data: analyse } = useAnalyse(did);
  const { data: retraitements } = useRetraitements(did);
  const qoe = analyse?.qoe;
  const pistes: PisteNormalisation[] = Array.isArray(analyse?.pistes) ? analyse.pistes : [];
  if (!qoe || !Array.isArray(qoe.pont)) return null;
  const decidees = pistes.filter((p) => p.statut in DECISIONS);
  const ouvertes = pistes.filter((p) => p.statut === "a_traiter");
  const justification = (p: PisteNormalisation) => {
    if (p.decision) return p.decision.justification;
    const r = (retraitements ?? []).find((x) => x.id !== null && p.retraitements.includes(x.id));
    return r?.justification ?? "";
  };
  return (
    <Card id="resume-retraitements">
      <CardHeader>
        <CardTitle>Normalisation de l'EBITDA (retraitements)</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <table className="w-full max-w-xl">
          <caption className="sr-only">EBITDA publié et normalisé par exercice</caption>
          <thead>
            <tr className="text-xs text-attenue">
              <th className="py-1 text-left font-medium">Exercice</th>
              <th className="py-1 text-right font-medium">EBITDA publié</th>
              <th className="py-1 text-right font-medium">EBITDA normalisé</th>
            </tr>
          </thead>
          <tbody className="chiffres">
            {qoe.pont.map((p) => (
              <tr key={p.exercice} className="border-t border-bordure">
                <td className="py-1">{p.exercice.slice(0, 4)}</td>
                <td className="py-1 text-right">{formatMontant(p.ebitda_publie, 0)}</td>
                <td className="py-1 text-right font-medium">
                  {formatMontant(p.ebitda_normalise, 0)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {qoe.alertes
          .filter((a) => a.niveau !== "info")
          .map((a, i) => (
            <p key={i} className="flex items-start gap-1.5 text-xs text-attention">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              {a.message}
            </p>
          ))}
        <p className="text-xs text-attenue">
          {decidees.length} alerte(s) décidée(s), {ouvertes.length} à traiter.{" "}
          <Link className="text-primaire underline" to={`/dossiers/${did}/retraitements`}>
            Voir les retraitements
          </Link>
        </p>
        {decidees.length > 0 && (
          <ul className="space-y-1 text-xs">
            {decidees.map((p) => (
              <li key={p.id}>
                <span className="font-semibold text-primaire">{p.code}</span> {p.titre} —{" "}
                <span className="font-medium">{DECISIONS[p.statut]}</span>
                {justification(p) && (
                  <span className="text-attenue"> : {justification(p)}</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

import {
  AlertTriangle,
  CheckCircle2,
  FileJson,
  FileSpreadsheet,
  FileText,
} from "lucide-react";
import { useParams } from "react-router-dom";
import { useEvaluation } from "@/api/methodes";
import { useSynthese } from "@/api/synthese";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMontant } from "@/lib/format";

const EXPORTS = [
  {
    ext: "pdf",
    icone: FileText,
    titre: "Rapport d'évaluation (PDF)",
    texte:
      "Identification, contexte, analyse et ratios, retraitements, méthodes retenues et écartées, synthèse, hypothèses et sources, limites.",
  },
  {
    ext: "xlsx",
    icone: FileSpreadsheet,
    titre: "Classeur Excel",
    texte:
      "Toutes les données et tous les calculs, avec les formules visibles (comptes, agrégats, ratios, pont normatif, méthodes, synthèse).",
  },
  {
    ext: "json",
    icone: FileJson,
    titre: "Sauvegarde JSON",
    texte:
      "Dossier complet (comptes tracés, retraitements, paramètres, méthodes, synthèse et fichiers importés) à recharger depuis la liste des dossiers.",
  },
] as const;

export function Rapport() {
  const did = Number(useParams().id);
  const { data: synthese } = useSynthese(did);
  const { data: evaluation } = useEvaluation(did);
  const points: { ok: boolean; texte: string }[] = [];
  if (synthese) {
    points.push({
      ok: synthese.synthese.valeur_100.centrale !== null,
      texte:
        synthese.synthese.valeur_100.centrale !== null
          ? `Valeur de 100 % des fonds propres : ${formatMontant(synthese.synthese.valeur_100.centrale, 0)}`
          : "Aucune méthode pondérée chiffrée : la synthèse est vide",
    });
    const aConfirmer = synthese.synthese.lignes.filter((l) => !l.facteur_saisi);
    points.push({
      ok: synthese.synthese.contexte_saisi && aConfirmer.length === 0,
      texte:
        synthese.synthese.contexte_saisi && aConfirmer.length === 0
          ? "Contexte et prime / décote par méthode confirmés"
          : "Contexte ou prime / décote par méthode à confirmer (écran Synthèse)",
    });
    points.push({
      ok: !!synthese.justification_ponderation,
      texte: "Justification de la pondération",
    });
    points.push({
      ok: !!synthese.commentaire,
      texte: "Commentaire analytique relu et enregistré",
    });
  }
  if (evaluation) {
    const ecartees = evaluation.configs.filter(
      (c) => !c.active && !c.justification_exclusion,
    );
    points.push({
      ok: ecartees.length === 0,
      texte:
        ecartees.length === 0
          ? "Méthodes écartées justifiées"
          : `Justification manquante pour ${ecartees.map((c) => c.instance).join(", ")}`,
    });
    const nonChiffrees = evaluation.resultats.filter(
      (r) => r.active && r.centrale === null,
    );
    points.push({
      ok: nonChiffrees.length === 0,
      texte:
        nonChiffrees.length === 0
          ? "Toutes les méthodes actives sont chiffrées"
          : `Méthodes actives non chiffrées : ${nonChiffrees.map((r) => r.instance).join(", ")}`,
    });
  }
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Avant diffusion</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="space-y-1.5 text-sm">
            {points.map((p) => (
              <li key={p.texte} className="flex items-center gap-2">
                {p.ok ? (
                  <CheckCircle2
                    className="size-4 text-succes"
                    aria-label="fait"
                  />
                ) : (
                  <AlertTriangle
                    className="size-4 text-attention"
                    aria-label="à compléter"
                  />
                )}
                {p.texte}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-attenue">
            Les exports restent possibles : les points ouverts figurent dans le
            rapport.
          </p>
        </CardContent>
      </Card>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {EXPORTS.map(({ ext, icone: Icone, titre, texte }) => (
          <Card key={ext} className="flex flex-col">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 normal-case tracking-normal">
                <Icone className="size-4" aria-hidden /> {titre}
              </CardTitle>
            </CardHeader>
            <CardContent className="flex flex-1 flex-col justify-between gap-4 text-sm text-attenue">
              <p>{texte}</p>
              <Button asChild>
                <a href={`/api/dossiers/${did}/export.${ext}`} download>
                  Télécharger
                </a>
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}

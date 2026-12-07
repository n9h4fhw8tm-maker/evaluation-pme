import {
  AlertTriangle,
  CheckCircle2,
  FileJson,
  FileSpreadsheet,
  FileText,
} from "lucide-react";
import { History, Presentation, RotateCcw } from "lucide-react";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { useAnalyse } from "@/api/analyse";
import { useEvaluation } from "@/api/methodes";
import { useEmetteur } from "@/api/reglages";
import { useSynthese } from "@/api/synthese";
import { cleVersions, useMutationsVersions, useVersions } from "@/api/versions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDateHeure, formatMontant } from "@/lib/format";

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

/** Présentation client « prête à remettre » : PowerPoint modifiable et PDF. */
function PresentationClient({ did }: { did: number }) {
  const { data: emetteur } = useEmetteur();
  const qc = useQueryClient();
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Presentation className="size-4" aria-hidden /> Présentation client
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center justify-between gap-4 text-sm">
        <div className="max-w-2xl space-y-1 text-attenue">
          <p>
            Présentation au format 16:9, de type banque d'affaires : synthèse,
            société, normalisation, une page par méthode, football field,
            conclusion et annexes. Graphiques modifiables dans PowerPoint.
          </p>
          <p>
            Émetteur :{" "}
            {emetteur?.nom
              ? `${emetteur.societe} — ${emetteur.nom}`
              : `${emetteur?.societe ?? "Optivy"} (aucun conseiller renseigné)`}{" "}
            ·{" "}
            <Link className="text-primaire underline" to="/reglages">
              modifier
            </Link>
          </p>
        </div>
        <div className="flex gap-2">
          <Button asChild>
            <a href={`/api/dossiers/${did}/presentation.pptx`} download>
              PowerPoint
            </a>
          </Button>
          <Button asChild variant="secondaire">
            <a
              href={`/api/dossiers/${did}/presentation.pdf`}
              download
              onClick={() =>
                // la présentation PDF enregistre une version côté serveur
                setTimeout(
                  () =>
                    void qc.invalidateQueries({ queryKey: cleVersions(did) }),
                  3000,
                )
              }
            >
              PDF
            </a>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

/** Historique des versions (SPEC §12) : instantanés horodatés, restauration non destructive. */
function Versions({ did }: { did: number }) {
  const { data: versions } = useVersions(did);
  const { creer, restaurer } = useMutationsVersions(did);
  const [libelle, setLibelle] = useState("");
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <History className="size-4" aria-hidden /> Historique des versions
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            creer.mutate(libelle.trim() || "Version", {
              onSuccess: () => setLibelle(""),
            });
          }}
        >
          <div className="flex flex-col">
            <label htmlFor="libelle-version" className="text-xs text-attenue">
              Libellé de la version
            </label>
            <input
              id="libelle-version"
              className="w-80 rounded-md border border-bordure bg-surface px-2 py-1"
              placeholder="Ex. : avant revue par l'associé"
              value={libelle}
              onChange={(e) => setLibelle(e.target.value)}
            />
          </div>
          <Button type="submit" variant="secondaire" disabled={creer.isPending}>
            Enregistrer une version
          </Button>
          {creer.isError && (
            <span className="text-critique">{creer.error.message}</span>
          )}
        </form>
        <p className="text-xs text-attenue">
          Une version est aussi enregistrée à chaque téléchargement du rapport
          PDF. Restaurer une version enregistre d'abord l'état actuel : rien
          n'est perdu.
        </p>
        {versions && versions.length > 0 ? (
          <table className="w-full">
            <thead className="border-b border-bordure text-xs text-attenue">
              <tr>
                <th className="py-1.5 text-left font-medium">Date</th>
                <th className="text-left font-medium">Libellé</th>
                <th className="text-right font-medium">Valeur de 100 %</th>
                <th className="pl-4 text-left font-medium">Méthodes (poids)</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {versions.map((v) => (
                <tr
                  key={v.id}
                  className="border-b border-bordure last:border-0"
                >
                  <td className="chiffres py-1.5 whitespace-nowrap">
                    {formatDateHeure(v.horodatage)}
                  </td>
                  <td>
                    {v.libelle}
                    {v.resume.contexte === "minoritaire" && (
                      <Badge ton="attention" className="ml-2">
                        minoritaire
                      </Badge>
                    )}
                  </td>
                  <td className="chiffres text-right">
                    {formatMontant(v.resume.centrale, 0)}
                  </td>
                  <td className="pl-4 text-xs text-attenue">
                    {v.resume.methodes.join(", ") || "—"}
                  </td>
                  <td className="text-right">
                    <Button
                      variant="secondaire"
                      taille="petit"
                      disabled={restaurer.isPending}
                      onClick={() => {
                        if (
                          window.confirm(
                            `Restaurer la version « ${v.libelle} » ? L'état actuel sera enregistré comme nouvelle version.`,
                          )
                        )
                          restaurer.mutate(v.id);
                      }}
                    >
                      <RotateCcw className="size-3.5" aria-hidden /> Restaurer
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="text-attenue">Aucune version enregistrée.</p>
        )}
        {restaurer.isError && (
          <p className="text-critique">{restaurer.error.message}</p>
        )}
        {restaurer.isSuccess && (
          <p className="text-succes">Version restaurée.</p>
        )}
      </CardContent>
    </Card>
  );
}

export function Rapport() {
  const did = Number(useParams().id);
  const { data: synthese } = useSynthese(did);
  const { data: evaluation } = useEvaluation(did);
  const { data: analyse } = useAnalyse(did);
  const qc = useQueryClient();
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
  if (analyse?.pistes) {
    const ouvertes = analyse.pistes.filter((p) => p.statut === "a_traiter");
    points.push({
      ok: ouvertes.length === 0,
      texte:
        ouvertes.length === 0
          ? "Alertes de retraitement traitées (acceptées, non retraitées ou vérifiées)"
          : `${ouvertes.length} alerte(s) de retraitement à traiter (écran Retraitements)`,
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
      <PresentationClient did={did} />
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
                <a
                  href={`/api/dossiers/${did}/export.${ext}`}
                  download
                  onClick={() => {
                    // le rapport PDF enregistre une version côté serveur
                    if (ext === "pdf")
                      setTimeout(
                        () =>
                          void qc.invalidateQueries({
                            queryKey: cleVersions(did),
                          }),
                        3000,
                      );
                  }}
                >
                  Télécharger
                </a>
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>
      <Versions did={did} />
    </div>
  );
}

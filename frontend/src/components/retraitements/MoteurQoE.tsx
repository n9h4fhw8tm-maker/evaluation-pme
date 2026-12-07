import { HelpCircle, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutationsAnalyse } from "@/api/analyse";
import type {
  AnalyseQoE,
  HypotheseEffective,
  LigneFamille,
  PontFamillesExercice,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatMontant, lireSaisieMontant } from "@/lib/format";
import { lireSaisieTaux, montantEnSaisie, tauxEnSaisie } from "@/lib/taux";
import { cn } from "@/lib/utils";
import { ChiffresComptes } from "./ChiffresComptes";

const RESULTATS = {
  anomalie_detectee: { libelle: "Anomalie détectée", ton: "attention" },
  aucune_anomalie: { libelle: "Aucune anomalie", ton: "succes" },
  non_verifiable: { libelle: "Non vérifiable", ton: "neutre" },
} as const;

const IMPACTS = {
  eleve: { libelle: "Impact élevé", ton: "critique" },
  moyen: { libelle: "Impact moyen", ton: "attention" },
  faible: { libelle: "Impact faible", ton: "neutre" },
} as const;

/** Pont « EBITDA publié → EBITDA normalisé » par exercice et par famille. */
export function PontFamilles({ pont }: { pont: PontFamillesExercice[] }) {
  if (pont.length === 0) return null;
  const dates = pont.map((p) => p.exercice);
  const cle = (l: LigneFamille) => `${l.famille}|${l.automatique ? 1 : 0}`;
  const lignes = new Map<string, string>();
  for (const p of pont) for (const l of p.lignes) lignes.set(cle(l), l.libelle);
  const aValider = new Map<string, string>();
  for (const p of pont) for (const l of p.a_valider) aValider.set(cle(l), l.libelle);
  const proForma = pont.some((p) => p.pro_forma.length > 0);
  const montant = (p: PontFamillesExercice, k: string, champ: "lignes" | "a_valider") =>
    p[champ].find((l) => cle(l) === k)?.montant ?? null;
  const signe = (v: string | null) =>
    v === null ? "—" : `${v.startsWith("-") ? "" : "+"}${formatMontant(v, 0)}`;
  return (
    <Card id="pont-familles">
      <CardHeader>
        <CardTitle>Pont de l'EBITDA publié à l'EBITDA normalisé, par famille</CardTitle>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0 pb-2">
        <table className="w-full text-sm">
          <caption className="sr-only">
            Pont de l'EBITDA publié à l'EBITDA normalisé
          </caption>
          <thead>
            <tr className="border-b border-bordure text-xs text-attenue">
              <th className="px-5 py-2 text-left font-medium">Ligne</th>
              {dates.map((d) => (
                <th key={d} className="px-3 py-2 text-right font-medium">
                  {d.slice(0, 4)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="chiffres">
            <tr className="border-b border-bordure font-medium">
              <td className="px-5 py-1.5">EBITDA publié (9901 + 630 + 631/4 + 635/8)</td>
              {pont.map((p) => (
                <td key={p.exercice} className="px-3 py-1.5 text-right">
                  {formatMontant(p.ebitda_publie, 0)}
                </td>
              ))}
            </tr>
            {[...lignes.entries()].map(([k, libelle]) => (
              <tr key={k} className="border-b border-bordure">
                <td className="px-5 py-1.5">
                  {k.split("|")[0] !== "saisi" ? `${k.split("|")[0]}. ` : ""}
                  {libelle}
                </td>
                {pont.map((p) => (
                  <td key={p.exercice} className="px-3 py-1.5 text-right">
                    {signe(montant(p, k, "lignes"))}
                  </td>
                ))}
              </tr>
            ))}
            <tr className="border-b border-bordure bg-primaire-clair font-semibold">
              <td className="px-5 py-1.5">EBITDA normalisé (retraitements acceptés)</td>
              {pont.map((p) => (
                <td key={p.exercice} className="px-3 py-1.5 text-right">
                  {formatMontant(p.ebitda_normalise, 0)}
                </td>
              ))}
            </tr>
            {[...aValider.entries()].map(([k, libelle]) => (
              <tr key={`v${k}`} className="border-b border-bordure text-attenue">
                <td className="px-5 py-1.5">
                  Suggestion non acceptée — {k.split("|")[0]}. {libelle}
                </td>
                {pont.map((p) => (
                  <td key={p.exercice} className="px-3 py-1.5 text-right">
                    {signe(montant(p, k, "a_valider"))}
                  </td>
                ))}
              </tr>
            ))}
            {aValider.size > 0 && (
              <tr className="border-b border-bordure text-attenue">
                <td className="px-5 py-1.5">
                  Variante : EBITDA avec les suggestions à valider
                </td>
                {pont.map((p) => (
                  <td key={p.exercice} className="px-3 py-1.5 text-right">
                    {formatMontant(p.ebitda_avec_a_valider, 0)}
                  </td>
                ))}
              </tr>
            )}
            {proForma && (
              <tr className="text-attenue">
                <td className="px-5 py-1.5">Variante : avec les pro forma (présentés à part)</td>
                {pont.map((p) => (
                  <td key={p.exercice} className="px-3 py-1.5 text-right">
                    {formatMontant(p.ebitda_avec_pro_forma, 0)}
                  </td>
                ))}
              </tr>
            )}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

/** Revue des familles A à N et contrôles de cohérence. */
export function RevueFamilles({ qoe }: { qoe: AnalyseQoE }) {
  const [ouvert, setOuvert] = useState(false);
  const anomalies = qoe.revue.filter((r) => r.resultat === "anomalie_detectee").length;
  return (
    <Card id="revue-familles">
      <CardHeader className="flex flex-row items-center justify-between gap-3">
        <CardTitle>Revue des familles de retraitements (A à N)</CardTitle>
        <Button taille="petit" variant="fantome" onClick={() => setOuvert(!ouvert)}>
          {ouvert ? "Masquer" : `Afficher (${anomalies} famille(s) avec anomalie)`}
        </Button>
      </CardHeader>
      {ouvert && (
        <CardContent className="p-0 pb-2 text-sm">
          <ul>
            {qoe.revue.map((r) => (
              <li key={r.famille} className="flex gap-3 border-t border-bordure px-5 py-2">
                <span className="w-5 font-semibold text-primaire">{r.famille}</span>
                <div className="min-w-0 flex-1">
                  <span className="font-medium">{r.libelle}</span>{" "}
                  <Badge ton={RESULTATS[r.resultat].ton}>{RESULTATS[r.resultat].libelle}</Badge>
                  <p className="text-xs text-attenue">{r.commentaire}</p>
                </div>
              </li>
            ))}
          </ul>
        </CardContent>
      )}
    </Card>
  );
}

/** Questions au client, priorisées par impact, avec la recherche en ligne suggérée. */
export function QuestionsClient({ qoe, did }: { qoe: AnalyseQoE; did?: number }) {
  if (qoe.questions.length === 0) return null;
  const ouvertes = qoe.questions.filter((q) => !q.repondue).length;
  return (
    <Card id="questions-client">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle className="flex items-center gap-2">
          <HelpCircle className="size-4 text-primaire" aria-hidden />
          Questions au client ({qoe.questions.length}, dont {ouvertes} sans réponse)
        </CardTitle>
        {did !== undefined && (
          <Link
            className="text-xs text-primaire underline"
            to={`/dossiers/${did}/questionnaire`}
          >
            Compléter le questionnaire client
          </Link>
        )}
      </CardHeader>
      <CardContent className="p-0 pb-2 text-sm">
        <ol>
          {qoe.questions.map((q) => (
            <li
              key={`${q.piste}-${q.priorite}`}
              className="flex gap-3 border-t border-bordure px-5 py-2"
            >
              <span className="chiffres w-6 text-right text-attenue">{q.priorite}.</span>
              <div className="min-w-0 flex-1">
                <p>
                  {q.code && (
                    <span className="mr-1 text-xs font-semibold text-primaire">{q.code}</span>
                  )}
                  {q.question}{" "}
                  <Badge ton={IMPACTS[q.impact].ton}>{IMPACTS[q.impact].libelle}</Badge>
                  {q.repondue && (
                    <Badge ton="succes" className="ml-1">
                      {q.document_recu ? "Répondue, pièce reçue" : "Répondue"}
                    </Badge>
                  )}
                </p>
                {q.reponse && <p className="text-xs">Réponse : {q.reponse}</p>}
                <p className="text-xs text-attenue">Document demandé : {q.document}</p>
                {q.localisations && q.localisations.length > 0 && (
                  <ChiffresComptes localisations={q.localisations} />
                )}
                {q.recherche && (
                  <div className="mt-1 rounded-md bg-fond p-2 text-xs">
                    <p className="flex items-center gap-1 font-medium">
                      <Search className="size-3" aria-hidden /> Si nécessaire, recherche
                      en ligne : {q.recherche.objet}
                    </p>
                    <ul className="list-disc pl-5 text-attenue">
                      {q.recherche.sites.map((s) => (
                        <li key={s}>{s}</li>
                      ))}
                    </ul>
                    <p className="text-attenue">{q.recherche.consigne}</p>
                  </div>
                )}
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}

const REPERES: { cle: string; libelle: string; unite: "€" | "%" | "m²" }[] = [
  {
    cle: "benchmark_remuneration_dirigeant_brute",
    libelle: "Rémunération brute annuelle de marché du dirigeant",
    unite: "€",
  },
  {
    cle: "onss_taux_patronal_marchand",
    libelle: "Taux de cotisations patronales ONSS",
    unite: "%",
  },
  { cle: "benchmark_loyer_m2", libelle: "Loyer annuel de marché par m²", unite: "€" },
  { cle: "surface_exploitee_m2", libelle: "Surface exploitée", unite: "m²" },
];

/** Repères de marché utilisés par les options (familles A et C), saisis avec leur source. */
export function ReperesMarche({
  did,
  hypotheses,
}: {
  did: number;
  hypotheses: Record<string, HypotheseEffective>;
}) {
  return (
    <Card id="reperes-marche">
      <CardHeader>
        <CardTitle>Repères de marché (saisis avec leur source)</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1 text-sm">
        <p className="text-xs text-attenue">
          L'outil n'invente aucun repère. Sans saisie, les options concernées restent « à
          chiffrer » et une recherche en ligne est suggérée dans les questions.
        </p>
        <table className="w-full">
          <tbody>
            {REPERES.map((r) => (
              <LigneRepere key={r.cle} did={did} repere={r} h={hypotheses[r.cle]} />
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

function LigneRepere({
  did,
  repere,
  h,
}: {
  did: number;
  repere: (typeof REPERES)[number];
  h: HypotheseEffective | undefined;
}) {
  const { hypothese } = useMutationsAnalyse(did);
  const taux = repere.unite === "%";
  const [saisie, setSaisie] = useState(
    taux ? tauxEnSaisie(h?.valeur) : montantEnSaisie(h?.valeur ?? ""),
  );
  const [source, setSource] = useState(h?.surchargee ? h.source : "");
  const valeur = taux ? lireSaisieTaux(saisie) : lireSaisieMontant(saisie);
  const valide = typeof valeur === "string" && source.trim() !== "";
  return (
    <tr className={cn("border-b border-bordure last:border-0", h?.valeur == null && "bg-fond")}>
      <td className="py-2 pr-3">
        <span className="font-medium">{repere.libelle}</span>
        <span className="block text-xs text-attenue">
          {h?.surchargee ? "Saisi : " : "Défaut : "}
          {h?.source}
        </span>
      </td>
      <td className="w-36 py-2 pr-2">
        <Input
          aria-label={`${repere.libelle} (${repere.unite})`}
          className="chiffres text-right"
          value={saisie}
          placeholder={h?.valeur == null ? "à saisir" : ""}
          onChange={(e) => setSaisie(e.target.value)}
        />
      </td>
      <td className="w-56 py-2 pr-2">
        <Input
          aria-label={`Source — ${repere.libelle}`}
          value={source}
          placeholder="Source (obligatoire)"
          onChange={(e) => setSource(e.target.value)}
        />
      </td>
      <td className="w-32 py-2 text-right">
        <Button
          taille="petit"
          aria-label={`Enregistrer le repère : ${repere.libelle}`}
          disabled={!valide || hypothese.isPending}
          onClick={() =>
            typeof valeur === "string" &&
            hypothese.mutate({ cle: repere.cle, valeur, source: source.trim() })
          }
        >
          Enregistrer
        </Button>
      </td>
    </tr>
  );
}

import { SensibiliteValeur } from "@/components/SensibiliteValeur";
import { ImmeubleDirigeant } from "@/components/ImmeubleDirigeant";
import { Sparkles } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutationsSynthese, useSynthese } from "@/api/synthese";
import type {
  ContexteSynthese,
  FourchetteValeur,
  LigneSynthese,
  SyntheseSortie,
} from "@/api/types";
import { FootballField } from "@/components/FootballField";
import { DetailCalcul, Infobulle } from "@/components/Infobulle";
import { ResumeRetraitements } from "@/components/retraitements/ResumeRetraitements";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMontant, formatNombre, formatTaux } from "@/lib/format";
import { LIBELLES_FAMILLES } from "@/lib/methodes";
import { tonNiveau } from "@/lib/sources";
import { cn } from "@/lib/utils";

export function Synthese() {
  const did = Number(useParams().id);
  const { data, isLoading, isError } = useSynthese(did);
  if (isLoading) return <p className="text-attenue">Calcul de la synthèse…</p>;
  if (isError || !data)
    return <p className="text-critique">Synthèse indisponible.</p>;
  return <Contenu did={did} s={data} />;
}

function Valeur({
  titre,
  f,
  decimales = 0,
}: {
  titre: string;
  f: FourchetteValeur;
  decimales?: number;
}) {
  return (
    <div>
      <p className="text-xs text-attenue uppercase">{titre}</p>
      <p className="chiffres text-2xl font-semibold text-primaire">
        {formatMontant(f.centrale, decimales)}
      </p>
      <p className="chiffres text-xs text-attenue">
        {formatMontant(f.basse, decimales)} –{" "}
        {formatMontant(f.haute, decimales)}
      </p>
    </div>
  );
}

const LIBELLES_CONTEXTE: Record<ContexteSynthese, string> = {
  controle: "Contrôle",
  minoritaire: "Participation minoritaire",
};

/** Contexte de la synthèse, choisi par l'analyste (la proposition de l'outil est à confirmer). */
function ChoixContexte({ did, s: sortie }: { did: number; s: SyntheseSortie }) {
  const { enregistrer } = useMutationsSynthese(did);
  const s = sortie.synthese;
  return (
    <div className="flex flex-col items-end gap-1">
      <label
        htmlFor="contexte-synthese"
        className="text-xs font-medium text-attenue"
      >
        Contexte de l'évaluation
      </label>
      <select
        id="contexte-synthese"
        className="rounded-md border border-bordure bg-surface px-2 py-1"
        value={sortie.contexte_retenu ?? ""}
        disabled={enregistrer.isPending}
        onChange={(e) =>
          enregistrer.mutate({
            contexte_retenu: (e.target.value ||
              null) as ContexteSynthese | null,
          })
        }
      >
        <option value="">
          À confirmer (proposé : {LIBELLES_CONTEXTE[s.contexte_propose]})
        </option>
        <option value="controle">{LIBELLES_CONTEXTE.controle}</option>
        <option value="minoritaire">{LIBELLES_CONTEXTE.minoritaire}</option>
      </select>
      {!s.contexte_saisi && <Badge ton="attention">à confirmer</Badge>}
    </div>
  );
}

/** Enregistre en une fois les propositions affichées (contexte et cases) comme choix. */
function ConfirmerPropositions({
  did,
  sortie,
}: {
  did: number;
  sortie: SyntheseSortie;
}) {
  const { enregistrer } = useMutationsSynthese(did);
  const s = sortie.synthese;
  const aConfirmer =
    !s.contexte_saisi || s.lignes.some((l) => !l.facteur_saisi);
  if (!aConfirmer) return null;
  return (
    <div className="flex items-center gap-3 text-xs text-attenue">
      <Button
        variant="secondaire"
        taille="petit"
        disabled={enregistrer.isPending}
        onClick={() =>
          enregistrer.mutate({
            contexte_retenu: s.contexte,
            facteurs_appliques: Object.fromEntries(
              s.lignes.map((l) => [l.instance, l.facteur_applique]),
            ),
          })
        }
      >
        Confirmer les propositions
      </Button>
      Enregistre le contexte et la prime / décote affichés comme choix de
      l'analyste.
    </div>
  );
}

/** Application de la prime / décote de contexte à une méthode, cochée par l'analyste. */
function CaseFacteur({
  did,
  sortie,
  ligne: l,
}: {
  did: number;
  sortie: SyntheseSortie;
  ligne: LigneSynthese;
}) {
  const { enregistrer } = useMutationsSynthese(did);
  const id = `facteur-${l.instance}`;
  return (
    <div className="flex items-start gap-2">
      <input
        id={id}
        type="checkbox"
        className="mt-0.5"
        checked={l.facteur_applique}
        disabled={enregistrer.isPending}
        onChange={(e) =>
          enregistrer.mutate({
            facteurs_appliques: {
              ...sortie.facteurs_appliques,
              [l.instance]: e.target.checked,
            },
          })
        }
      />
      <label htmlFor={id} className="text-attenue">
        × {formatNombre(l.facteur_contexte, 2)} — {l.motif_facteur}
        {!l.facteur_saisi && (
          <Badge ton="attention" className="ml-1">
            à confirmer
          </Badge>
        )}
      </label>
    </div>
  );
}

function Contenu({ did, s: sortie }: { did: number; s: SyntheseSortie }) {
  const s = sortie.synthese;
  const { enregistrer, proposer } = useMutationsSynthese(did);
  const [justification, setJustification] = useState(
    sortie.justification_ponderation ?? "",
  );
  const [commentaire, setCommentaire] = useState(sortie.commentaire ?? "");
  const modifie =
    justification !== (sortie.justification_ponderation ?? "") ||
    commentaire !== (sortie.commentaire ?? "");
  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-end gap-10 py-5">
          <Valeur titre="Valeur de 100 % des fonds propres" f={s.valeur_100} />
          <Valeur
            titre={`Quote-part évaluée (${formatTaux(s.quote_part, 0)})`}
            f={s.valeur_quote_part}
          />
          {sortie.ensemble && (
            <Valeur
              titre="Ensemble cédé (titres + immeuble)"
              f={sortie.ensemble.total}
            />
          )}
          {s.nombre_actions ? (
            <Valeur
              titre={`Par action (${formatNombre(String(s.nombre_actions), 0)} actions)`}
              f={s.valeur_par_action}
              decimales={2}
            />
          ) : (
            <p className="text-xs text-attenue">
              Valeur par action : renseignez le nombre d'actions à l'étape{" "}
              <Link
                className="text-primaire underline"
                to={`/dossiers/${did}/identite`}
              >
                Dossier
              </Link>
              .
            </p>
          )}
          <div className="ml-auto text-right text-sm">
            <ChoixContexte did={did} s={sortie} />
            <p className="mt-1 text-xs text-attenue">{s.motif_contexte}</p>
            {s.etapes[0] && (
              <Infobulle contenu={<DetailCalcul calcul={s.etapes[0]} />}>
                <span className="text-xs text-primaire underline decoration-dotted">
                  Détail du calcul
                </span>
              </Infobulle>
            )}
          </div>
        </CardContent>
      </Card>

      <SensibiliteValeur did={did} />

      <ImmeubleDirigeant
        did={did}
        valeur={sortie.immeuble}
        ensemble={sortie.ensemble}
      />

      {s.alertes.length > 0 && (
        <Card>
          <CardContent className="space-y-1.5 py-3 text-sm">
            {s.alertes.map((a, i) => (
              <p key={i} className="flex gap-2">
                <Badge ton={tonNiveau[a.niveau]}>{a.niveau}</Badge>
                {a.message}
              </p>
            ))}
          </CardContent>
        </Card>
      )}

      {s.lignes.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Fourchettes par méthode (football field)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <FootballField lignes={s.lignes} finale={s.valeur_100} />
            <p className="text-xs text-attenue">
              Barres : valeurs basse à haute de chaque méthode (pastille :
              valeur centrale). Bande : fourchette finale pondérée ; trait :
              valeur centrale retenue.
            </p>
            <table className="w-full text-sm">
              <thead className="border-b border-bordure text-xs text-attenue">
                <tr>
                  <th className="py-1.5 text-left font-medium">Méthode</th>
                  <th className="text-right font-medium">Basse</th>
                  <th className="text-right font-medium">Centrale</th>
                  <th className="text-right font-medium">Haute</th>
                  <th className="text-right font-medium">Poids</th>
                  <th className="pl-4 text-left font-medium">
                    {s.contexte === "minoritaire"
                      ? "Décote minoritaire"
                      : "Prime de contrôle"}
                  </th>
                </tr>
              </thead>
              <tbody>
                {s.lignes.map((l) => (
                  <tr
                    key={l.instance}
                    className="border-b border-bordure last:border-0"
                  >
                    <td className="py-1.5">
                      {l.methode_id} — {l.nom}
                      {l.renvoi && <span title={l.renvoi}>*</span>}
                      <span className="block text-xs text-attenue">
                        {LIBELLES_FAMILLES[l.famille]}
                      </span>
                    </td>
                    <td className="chiffres text-right">
                      {formatMontant(l.basse, 0)}
                    </td>
                    <td className="chiffres text-right font-medium">
                      {formatMontant(l.centrale, 0)}
                    </td>
                    <td className="chiffres text-right">
                      {formatMontant(l.haute, 0)}
                    </td>
                    <td className="chiffres text-right">
                      {formatTaux(l.poids, 0)}
                    </td>
                    <td className="pl-4 text-xs">
                      <CaseFacteur did={did} sortie={sortie} ligne={l} />
                    </td>
                  </tr>
                ))}
                <tr className="font-semibold text-primaire">
                  <td className="py-1.5">Valeur de 100 % des fonds propres</td>
                  <td className="chiffres text-right">
                    {formatMontant(s.valeur_100.basse, 0)}
                  </td>
                  <td className="chiffres text-right">
                    {formatMontant(s.valeur_100.centrale, 0)}
                  </td>
                  <td className="chiffres text-right">
                    {formatMontant(s.valeur_100.haute, 0)}
                  </td>
                  <td className="chiffres text-right">100 %</td>
                  <td />
                </tr>
              </tbody>
            </table>
            <ConfirmerPropositions did={did} sortie={sortie} />
            {[
              ...new Set(s.lignes.flatMap((l) => (l.renvoi ? [l.renvoi] : []))),
            ].map((r) => (
              <p key={r} className="text-xs text-attenue">
                * {r}
              </p>
            ))}
          </CardContent>
        </Card>
      )}

      <ResumeRetraitements did={did} />

      <Card>
        <CardHeader>
          <CardTitle>Pondération et commentaire</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          <div>
            <label
              htmlFor="justification"
              className="text-xs font-medium text-attenue"
            >
              Justification de la pondération (les poids se modifient à l'étape{" "}
              <Link
                className="text-primaire underline"
                to={`/dossiers/${did}/choix-methodes`}
              >
                Choix des méthodes
              </Link>
              )
            </label>
            <textarea
              id="justification"
              rows={3}
              className="mt-1 w-full rounded-md border border-bordure bg-surface px-3 py-2"
              value={justification}
              onChange={(e) => setJustification(e.target.value)}
            />
          </div>
          <div>
            <div className="flex items-center justify-between">
              <label
                htmlFor="commentaire"
                className="text-xs font-medium text-attenue"
              >
                Commentaire analytique (facteurs de valeur, forces, faiblesses,
                points de due diligence)
              </label>
              <Button
                variant="secondaire"
                taille="petit"
                disabled={proposer.isPending}
                onClick={() =>
                  proposer.mutate(undefined, {
                    onSuccess: (p) => {
                      if (
                        !commentaire.trim() ||
                        window.confirm(
                          "Remplacer le commentaire actuel par la proposition ?",
                        )
                      )
                        setCommentaire(p.texte);
                    },
                  })
                }
              >
                <Sparkles className="size-3.5" />
                {sortie.llm_disponible
                  ? "Rédiger avec l'IA"
                  : "Proposer la trame"}
              </Button>
            </div>
            <textarea
              id="commentaire"
              rows={14}
              className={cn(
                "mt-1 w-full rounded-md border border-bordure bg-surface px-3 py-2 font-mono text-xs leading-relaxed",
              )}
              value={commentaire}
              placeholder={sortie.trame_commentaire}
              onChange={(e) => setCommentaire(e.target.value)}
            />
            {!sortie.llm_disponible && (
              <p className="text-xs text-attenue">
                IA désactivée : la trame est préremplie avec les faits du
                dossier, à compléter par l'analyste.
              </p>
            )}
            {proposer.isError && (
              <p className="text-critique">{proposer.error.message}</p>
            )}
          </div>
          <div className="flex items-center gap-3">
            <Button
              disabled={!modifie || enregistrer.isPending}
              onClick={() =>
                enregistrer.mutate(
                  {
                    justification_ponderation: justification || null,
                    commentaire: commentaire || null,
                  },
                  {
                    // textes alignés sur ce qui est enregistré (espaces de fin retirés)
                    onSuccess: (r) => {
                      setJustification(r.justification_ponderation ?? "");
                      setCommentaire(r.commentaire ?? "");
                    },
                  },
                )
              }
            >
              Enregistrer
            </Button>
            {enregistrer.isSuccess && !modifie && (
              <span className="text-succes">Enregistré.</span>
            )}
            {enregistrer.isError && (
              <span className="text-critique">{enregistrer.error.message}</span>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

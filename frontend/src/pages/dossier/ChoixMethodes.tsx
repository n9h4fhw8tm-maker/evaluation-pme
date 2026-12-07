import {
  AlertTriangle,
  CheckCircle2,
  CircleSlash,
  Lock,
  Plus,
} from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { tonNiveau } from "@/lib/sources";
import { useEvaluation, useMutationsMethodes } from "@/api/methodes";
import type {
  EntreeCatalogue,
  Evaluation,
  MethodeConfig,
  MethodResult,
  NiveauPertinence,
  Prereglage,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatMontant, formatTaux } from "@/lib/format";
import { lireSaisieTaux, tauxEnSaisie } from "@/lib/taux";
import { LIBELLES_FAMILLES, LIBELLES_PREREGLAGES } from "@/lib/methodes";
import { cn } from "@/lib/utils";

const PERTINENCE: Record<
  NiveauPertinence,
  { libelle: string; ton: "succes" | "neutre" | "attention" }
> = {
  recommandee: { libelle: "Recommandée", ton: "succes" },
  possible: { libelle: "Possible", ton: "neutre" },
  deconseillee: { libelle: "Déconseillée", ton: "attention" },
};

export function ChoixMethodes() {
  const did = Number(useParams().id);
  const { data: ev, isLoading, isError } = useEvaluation(did);
  if (isLoading) return <p className="text-attenue">Calcul des méthodes…</p>;
  if (isError || !ev)
    return <p className="text-critique">Évaluation indisponible.</p>;
  return <Selection did={did} ev={ev} />;
}

function Selection({ did, ev }: { did: number; ev: Evaluation }) {
  const { enregistrer, prereglage } = useMutationsMethodes(did);
  const [choix, setChoix] = useState<Prereglage>(
    ev.prereglage ?? ev.prereglage_propose,
  );
  const sauver = (configs: MethodeConfig[], personnalise = true) =>
    enregistrer.mutate({
      configs,
      prereglage: personnalise ? "personnalise" : ev.prereglage,
    });
  const modifier = (instance: string, modif: Partial<MethodeConfig>) =>
    sauver(
      ev.configs.map((c) => (c.instance === instance ? { ...c, ...modif } : c)),
    );
  const erreur = enregistrer.error ?? prereglage.error;

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-end gap-4 py-4">
          <div className="min-w-64">
            <Label htmlFor="prereglage">Préréglage</Label>
            <Select
              id="prereglage"
              value={choix}
              onChange={(e) => setChoix(e.target.value as Prereglage)}
            >
              {Object.entries(LIBELLES_PREREGLAGES).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                  {v === ev.prereglage_propose
                    ? " (proposé pour ce dossier)"
                    : ""}
                </option>
              ))}
            </Select>
          </div>
          <Button
            variant="secondaire"
            disabled={prereglage.isPending}
            onClick={() => {
              if (
                !ev.configs_enregistrees ||
                window.confirm(
                  "Remplacer la sélection et les paramètres des méthodes ?",
                )
              )
                prereglage.mutate(choix);
            }}
          >
            Appliquer le préréglage
          </Button>
          {!ev.configs_enregistrees && (
            <Button
              onClick={() => sauver(ev.configs, false)}
              disabled={enregistrer.isPending}
            >
              Enregistrer la sélection proposée
            </Button>
          )}
          <p className="text-sm text-attenue">
            {ev.configs_enregistrees
              ? `Sélection enregistrée — ${ev.prereglage ? LIBELLES_PREREGLAGES[ev.prereglage] : "personnalisée"}.`
              : "Sélection proposée, non enregistrée."}{" "}
            Les poids sont renormalisés sur les méthodes actives chiffrées.
          </p>
        </CardContent>
      </Card>

      {(ev.alertes.length > 0 || erreur) && (
        <Card>
          <CardContent className="space-y-1.5 py-3 text-sm">
            {erreur && <p className="text-critique">{erreur.message}</p>}
            {ev.alertes.map((a, i) => (
              <p key={i} className="flex gap-2">
                <Badge ton={tonNiveau[a.niveau]}>{a.niveau}</Badge>
                {a.message}
              </p>
            ))}
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {ev.catalogue.flatMap((m) => {
          if (!m.implementee) return [<CarteAVenir key={m.methode_id} m={m} />];
          const instances = ev.configs.filter(
            (c) => c.methode_id === m.methode_id,
          );
          return instances.map((c) => (
            <CarteMethode
              key={c.instance}
              did={did}
              m={m}
              config={c}
              resultat={ev.resultats.find((r) => r.instance === c.instance)}
              modifier={(modif) => modifier(c.instance, modif)}
              ajouterLiquidation={
                m.methode_id === "M2" &&
                !ev.configs.some((x) => x.instance === "M2-liquidation")
                  ? () =>
                      sauver([
                        ...ev.configs,
                        {
                          instance: "M2-liquidation",
                          methode_id: "M2",
                          active: false,
                          poids: "0",
                          parametres: {},
                          justification_exclusion: null,
                        },
                      ])
                  : undefined
              }
            />
          ));
        })}
      </div>
    </div>
  );
}

function CarteMethode({
  did,
  m,
  config: c,
  resultat,
  modifier,
  ajouterLiquidation,
}: {
  did: number;
  m: EntreeCatalogue;
  config: MethodeConfig;
  resultat: MethodResult | undefined;
  modifier: (modif: Partial<MethodeConfig>) => void;
  ajouterLiquidation?: () => void;
}) {
  const indisponible = m.prerequis?.disponible === false;
  const p = m.pertinence ? PERTINENCE[m.pertinence.niveau] : null;
  const variante = c.instance.endsWith("liquidation")
    ? " — valeur liquidative"
    : "";
  const [poids, setPoids] = useState(tauxEnSaisie(c.poids));
  const [justification, setJustification] = useState(
    c.justification_exclusion ?? "",
  );
  const idActive = `active-${c.instance}`;
  return (
    <Card
      className={cn("flex flex-col", indisponible && !c.active && "opacity-70")}
    >
      <CardHeader className="flex items-start justify-between gap-3">
        <div>
          <CardTitle className="normal-case tracking-normal">
            {m.methode_id} — {m.nom}
            {variante}
          </CardTitle>
          <p className="mt-1 text-xs text-attenue">
            {LIBELLES_FAMILLES[m.famille]}
          </p>
        </div>
        <label
          htmlFor={idActive}
          className="flex shrink-0 cursor-pointer items-center gap-2 text-sm"
        >
          <input
            id={idActive}
            type="checkbox"
            role="switch"
            className="size-4 accent-[var(--color-primaire)]"
            checked={c.active}
            disabled={indisponible && !c.active}
            onChange={(e) => modifier({ active: e.target.checked })}
            aria-label={`Activer ${m.nom}${variante}`}
          />
          {c.active ? "Active" : "Inactive"}
        </label>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-3 text-sm">
        <p className="text-attenue">{m.description}</p>
        {p && m.pertinence && (
          <p className="flex items-start gap-2">
            <Badge ton={p.ton}>{p.libelle}</Badge>
            <span className="text-xs text-attenue">{m.pertinence.raison}</span>
          </p>
        )}
        {indisponible && m.prerequis && (
          <div className="rounded-md bg-fond p-2 text-xs">
            <p className="flex items-center gap-1.5 font-medium text-attention">
              <Lock className="size-3.5" aria-hidden /> Données manquantes
            </p>
            <ul className="mt-1 list-disc pl-5 text-attenue">
              {m.prerequis.donnees_manquantes.map((d) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
            {m.prerequis.lien_champ && (
              <Link
                className="mt-1 inline-block text-primaire underline"
                to={`/dossiers/${did}/${m.prerequis.lien_champ}`}
              >
                Compléter
              </Link>
            )}
          </div>
        )}
        <div className="mt-auto space-y-2">
          {c.active ? (
            <div className="flex items-end gap-3">
              <div className="w-28">
                <Label htmlFor={`poids-${c.instance}`}>Poids (%)</Label>
                <Input
                  id={`poids-${c.instance}`}
                  className="chiffres text-right"
                  value={poids}
                  onChange={(e) => setPoids(e.target.value)}
                  onBlur={() => {
                    const v = lireSaisieTaux(poids);
                    if (typeof v === "string" && v !== c.poids)
                      modifier({ poids: v });
                  }}
                />
              </div>
              <div className="pb-2 text-xs text-attenue">
                {resultat?.poids_normalise ? (
                  <>
                    →{" "}
                    <span className="chiffres font-medium text-texte">
                      {formatTaux(resultat.poids_normalise, 0)}
                    </span>{" "}
                    après renormalisation
                  </>
                ) : (
                  "hors pondération"
                )}
              </div>
            </div>
          ) : (
            <div>
              <Label htmlFor={`justif-${c.instance}`}>
                Justification de l'exclusion
              </Label>
              <textarea
                id={`justif-${c.instance}`}
                rows={2}
                className="w-full rounded-md border border-bordure bg-surface px-3 py-2 text-sm"
                value={justification}
                onChange={(e) => setJustification(e.target.value)}
                onBlur={() => {
                  if (justification !== (c.justification_exclusion ?? ""))
                    modifier({
                      justification_exclusion: justification || null,
                    });
                }}
              />
            </div>
          )}
          <LimitesFormule r={resultat} />
          <EtatResultat r={resultat} />
          {ajouterLiquidation && (
            <Button
              variant="fantome"
              taille="petit"
              onClick={ajouterLiquidation}
            >
              <Plus className="size-3.5" /> Ajouter la variante liquidative
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

/** Limites de la formule fiscale constatées sur le bilan publié (méthode sélectionnée). */
function LimitesFormule({ r }: { r: MethodResult | undefined }) {
  const limites = (r?.alertes ?? []).filter((a) => a.niveau !== "info");
  if (!r || r.famille !== "fiscale" || !r.active || limites.length === 0)
    return null;
  return (
    <div
      role="note"
      aria-label="Limites de la formule"
      className="rounded-md border border-attention/40 bg-fond p-2 text-xs"
    >
      <p className="flex items-center gap-1.5 font-medium text-attention">
        <AlertTriangle className="size-3.5" aria-hidden /> Limites de la
        formule sur le bilan publié
      </p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-attenue">
        {limites.map((a) => (
          <li key={a.code}>{a.message}</li>
        ))}
      </ul>
    </div>
  );
}

function EtatResultat({ r }: { r: MethodResult | undefined }) {
  if (!r) return null;
  const critique = r.alertes.find((a) => a.niveau === "critique");
  if (r.centrale === null)
    return (
      <p className="flex items-center gap-1.5 text-xs text-critique">
        <AlertTriangle className="size-3.5" aria-hidden />{" "}
        {critique?.message ?? "Valeur non calculable."}
      </p>
    );
  return (
    <p className="flex items-center gap-1.5 text-xs">
      <CheckCircle2 className="size-3.5 text-succes" aria-hidden />
      <span className="chiffres">
        {formatMontant(r.basse, 0)} ·{" "}
        <strong>{formatMontant(r.centrale, 0)}</strong> ·{" "}
        {formatMontant(r.haute, 0)}
      </span>
    </p>
  );
}

function CarteAVenir({ m }: { m: EntreeCatalogue }) {
  return (
    <Card className="opacity-60">
      <CardHeader>
        <CardTitle className="normal-case tracking-normal">
          {m.methode_id} — {m.nom}
        </CardTitle>
        <p className="mt-1 text-xs text-attenue">
          {LIBELLES_FAMILLES[m.famille]}
        </p>
      </CardHeader>
      <CardContent className="space-y-2 text-sm text-attenue">
        <p>{m.description}</p>
        <p className="flex items-center gap-1.5 text-xs">
          <CircleSlash className="size-3.5" aria-hidden /> Livrée en phase{" "}
          {m.phase ?? 5}.
        </p>
      </CardContent>
    </Card>
  );
}

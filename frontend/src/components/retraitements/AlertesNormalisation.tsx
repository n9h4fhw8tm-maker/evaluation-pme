import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Info,
  MapPin,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import { useState } from "react";
import { useBibliotheque, useMutationsAnalyse } from "@/api/analyse";
import type {
  AnalyseQoE,
  ModeleNormalisation,
  OptionRetraitement,
  PisteNormalisation,
  StatutPiste,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatDate, formatMontant } from "@/lib/format";
import {
  actionManuelle,
  CONFIANCE,
  DEFENDABILITE,
  LIBELLES_FAMILLES,
  SUGGESTIONS,
  texteMontants,
} from "@/lib/qoe";
import { cn } from "@/lib/utils";

type Ton = "neutre" | "succes" | "attention" | "critique";

const STATUTS: Record<StatutPiste, { libelle: string; ton: Ton }> = {
  a_traiter: { libelle: "À traiter", ton: "attention" },
  retraitee: { libelle: "Retraitée", ton: "succes" },
  ecartee: { libelle: "Non retraitée", ton: "neutre" },
  verifiee: { libelle: "Vérifiée", ton: "succes" },
  automatique: { libelle: "Exclue automatiquement", ton: "succes" },
};

/**
 * Moteur de retraitement de l'EBITDA : anomalies par famille (A à N), options comparées
 * (défendabilité, avantages, risques, contrepartie), option recommandée, acceptation une à
 * une ou en masse, rejet justifié. Tous les calculs sont faits par le serveur.
 */
export function AlertesNormalisation({
  did,
  pistes,
  qoe,
  onModifier,
  onVoir,
}: {
  did: number;
  pistes: PisteNormalisation[];
  qoe: AnalyseQoE | null | undefined;
  onModifier: (
    piste: PisteNormalisation,
    option: OptionRetraitement | null,
    modele?: ModeleNormalisation,
  ) => void;
  onVoir: (piste: PisteNormalisation) => void;
}) {
  const [toutes, setToutes] = useState(false);
  const [bilanMasse, setBilanMasse] = useState<string | null>(null);
  const { data: modeles } = useBibliotheque();
  const { accepterTout } = useMutationsAnalyse(did);
  if (pistes.length === 0) return null;
  const ouvertes = pistes.filter((p) => p.statut === "a_traiter");
  const visibles = toutes ? pistes : ouvertes;
  const parId = new Map((modeles ?? []).map((m) => [m.id, m]));
  const familles = [...new Set(visibles.map((p) => p.famille ?? "V"))];
  const enAttente = qoe?.recommandations_en_attente ?? 0;
  const manuelles = ouvertes.filter(
    (p) => actionManuelle(p.statut_suggestion, p.type) !== null,
  ).length;
  return (
    <Card id="alertes-normalisation">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle className="flex items-center gap-2">
          <AlertTriangle className="size-4 text-attention" aria-hidden />
          Retraitements de l'EBITDA : anomalies détectées
          <Badge ton={ouvertes.length ? "attention" : "succes"}>
            {ouvertes.length} à traiter sur {pistes.length}
          </Badge>
        </CardTitle>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-xs text-attenue">
            <input
              type="checkbox"
              checked={toutes}
              onChange={(e) => setToutes(e.target.checked)}
            />
            Afficher les alertes traitées
          </label>
          <Button
            taille="petit"
            disabled={enAttente === 0 || accepterTout.isPending}
            onClick={() =>
              accepterTout.mutate(undefined, {
                onSuccess: (r) =>
                  setBilanMasse(
                    `${r.acceptees.length} recommandation(s) acceptée(s) (${r.acceptees.join(", ") || "aucune"}), ${r.retraitements} retraitement(s) créé(s).`,
                  ),
              })
            }
          >
            <Sparkles className="size-3.5" aria-hidden /> Accepter les {enAttente}{" "}
            recommandation(s)
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3 p-0 pb-2 text-sm">
        {qoe && (
          <div className="space-y-1 px-5 text-xs text-attenue">
            <p>
              Niveau de confiance {CONFIANCE[qoe.niveau_confiance]} :{" "}
              {qoe.raison_confiance} Convention de l'EBITDA :{" "}
              {qoe.convention === "post_ifrs16" ? "post-IFRS 16" : "pre-IFRS 16"}.
              Rien n'entre dans l'EBITDA des méthodes sans votre accord (sauf
              l'exclusion automatique des non-récurrents publiés).
            </p>
            {qoe.alertes.map((a, i) => (
              <p
                key={i}
                className={cn(
                  "flex items-start gap-1.5",
                  a.niveau === "critique"
                    ? "text-critique"
                    : a.niveau === "attention"
                      ? "text-attention"
                      : "",
                )}
              >
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                {a.message}
              </p>
            ))}
          </div>
        )}
        {bilanMasse && (
          <p role="status" className="px-5 text-xs text-succes">
            {bilanMasse}
          </p>
        )}
        {manuelles > 0 && (
          <p className="px-5 text-xs font-medium text-attention">
            {manuelles} alerte(s) nécessitent un retraitement ou une validation manuelle
            (non couvertes par « Accepter les recommandations ») : voir le message sur
            chaque alerte.
          </p>
        )}
        {visibles.length === 0 && (
          <p className="flex items-center gap-2 px-5 py-3 text-succes">
            <CheckCircle2 className="size-4" aria-hidden /> Toutes les alertes
            ont été traitées.
          </p>
        )}
        {familles.map((f) => (
          <section key={f} aria-label={`Famille ${f}`}>
            <h3 className="px-5 pt-2 text-xs font-semibold text-attenue uppercase">
              {f === "V" ? "" : `${f}. `}
              {LIBELLES_FAMILLES[f]}
            </h3>
            <ul>
              {visibles
                .filter((p) => (p.famille ?? "V") === f)
                .map((p) => (
                  <LignePiste
                    key={p.id}
                    did={did}
                    piste={p}
                    modeles={parId}
                    onModifier={onModifier}
                    onVoir={onVoir}
                  />
                ))}
            </ul>
          </section>
        ))}
        {qoe && qoe.points_mineurs.length > 0 && (
          <details className="px-5 text-xs text-attenue">
            <summary className="cursor-pointer">
              {qoe.points_mineurs.length} point(s) mineur(s) sous le seuil de
              matérialité (sans retraitement)
            </summary>
            <ul className="mt-1 list-disc pl-5">
              {qoe.points_mineurs.map((m, i) => (
                <li key={i}>
                  {m.exercice.slice(0, 4)} — {m.description} :{" "}
                  {formatMontant(m.montant, 0)}
                </li>
              ))}
            </ul>
          </details>
        )}
      </CardContent>
    </Card>
  );
}

function LignePiste({
  did,
  piste: p,
  modeles,
  onModifier,
  onVoir,
}: {
  did: number;
  piste: PisteNormalisation;
  modeles: Map<string, ModeleNormalisation>;
  onModifier: (
    piste: PisteNormalisation,
    option: OptionRetraitement | null,
    modele?: ModeleNormalisation,
  ) => void;
  onVoir: (piste: PisteNormalisation) => void;
}) {
  const { decision, accepter } = useMutationsAnalyse(did);
  const [detail, setDetail] = useState(false);
  const [saisie, setSaisie] = useState<"ecartee" | "verifiee" | null>(null);
  const [justification, setJustification] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const rec = p.options.find((o) => o.id === p.option_recommandee) ?? null;
  const acceptable = (o: OptionRetraitement) =>
    o.ne_pas_retraiter ||
    (Object.keys(o.montants).length > 0 &&
      Object.values(o.montants).every((v) => v !== null));
  const Icone =
    p.niveau === "info" ? Info : p.statut === "a_traiter" ? AlertTriangle : CheckCircle2;
  const valider = () => {
    if (!saisie || !justification.trim()) return;
    decision.mutate(
      { piste: p.id, decision: { statut: saisie, justification: justification.trim() } },
      { onSuccess: () => setSaisie(null) },
    );
  };
  const accepterOption = (o: OptionRetraitement) => {
    setErreur(null);
    accepter.mutate(
      { piste: p.id, option: o.id },
      { onError: (e) => setErreur(e instanceof Error ? e.message : String(e)) },
    );
  };
  const modifier = (o: OptionRetraitement | null) =>
    onModifier(p, o, o?.modele ? modeles.get(o.modele) : undefined);
  return (
    <li className="border-t border-bordure px-5 py-3">
      <div className="flex items-start gap-3">
        <Icone
          className={cn(
            "mt-0.5 size-4 shrink-0",
            p.statut !== "a_traiter"
              ? "text-succes"
              : p.niveau === "info"
                ? "text-attenue"
                : "text-attention",
          )}
          aria-hidden
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="chiffres text-xs font-semibold text-primaire">{p.code}</span>
            <span className="font-medium">{p.titre}</span>
            <Badge ton={STATUTS[p.statut].ton}>{STATUTS[p.statut].libelle}</Badge>
            {p.statut === "a_traiter" && (
              <Badge ton={SUGGESTIONS[p.statut_suggestion].ton}>
                {SUGGESTIONS[p.statut_suggestion].libelle}
              </Badge>
            )}
          </div>
          <p className="mt-0.5 text-attenue">{p.constat}</p>
          {p.pourquoi && (
            <div
              className="mt-1 rounded-md border border-bordure bg-white px-2 py-1 text-xs"
              aria-label={`Pourquoi (${p.code})`}
            >
              <p>
                <span className="font-medium">Pourquoi ce retraitement est suggéré :</span>{" "}
                {p.pourquoi}
              </p>
              {p.fondements && p.fondements.length > 0 && (
                <p className="mt-0.5 text-attenue">
                  Fondements : {p.fondements.join(" ; ")}.
                </p>
              )}
            </div>
          )}
          {p.statut === "a_traiter" &&
            actionManuelle(p.statut_suggestion, p.type) && (
              <p
                className="mt-1 rounded-md border border-attention/40 bg-attention/5 px-2 py-1 text-xs text-attention"
                aria-label={`Action manuelle (${p.code})`}
              >
                {actionManuelle(p.statut_suggestion, p.type)}
              </p>
            )}
          {rec && (
            <p className="mt-1 text-xs">
              <span className="font-medium">Recommandation :</span> {rec.libelle}{" "}
              <Badge ton={DEFENDABILITE[rec.defendabilite].ton}>
                {DEFENDABILITE[rec.defendabilite].libelle}
              </Badge>
              {!rec.ne_pas_retraiter && (
                <span className="chiffres text-attenue"> — {texteMontants(rec)}</span>
              )}
            </p>
          )}
          {p.decision && (
            <p className="mt-1 text-xs">
              <span className="font-medium">
                {p.decision.statut === "ecartee" ? "Non retraitée" : "Vérifiée"}
                {p.decision.le ? ` le ${formatDate(p.decision.le.slice(0, 10))}` : ""} :
              </span>{" "}
              {p.decision.justification}
            </p>
          )}
          <button
            type="button"
            className="mt-1 flex items-center gap-1 text-xs text-primaire hover:underline"
            onClick={() => setDetail(!detail)}
            aria-expanded={detail}
          >
            {detail ? (
              <ChevronDown className="size-3" aria-hidden />
            ) : (
              <ChevronRight className="size-3" aria-hidden />
            )}
            Options, localisation et questions
          </button>
          {detail && (
            <div className="mt-1 space-y-2 rounded-md bg-fond p-2 text-xs">
              {p.localisations.length > 0 && (
                <div>
                  <p className="flex items-center gap-1 font-medium">
                    <MapPin className="size-3" aria-hidden /> Où trouver le chiffre ?
                  </p>
                  <ul className="mt-0.5 list-disc pl-5 text-attenue">
                    {p.localisations.map((l, i) => (
                      <li key={i}>
                        {l.exercice.slice(0, 4)} — {l.emplacement}, rubrique {l.code} «{" "}
                        {l.libelle} » : {formatMontant(l.montant, 0)}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {p.recurrence && <p className="text-attenue">{p.recurrence}</p>}
              <div className="overflow-x-auto">
                <table className="w-full text-left">
                  <caption className="sr-only">Options de retraitement : {p.titre}</caption>
                  <thead className="text-attenue">
                    <tr>
                      <th className="py-1 pr-2 font-medium">Option</th>
                      <th className="py-1 pr-2 font-medium">Montants</th>
                      <th className="py-1 pr-2 font-medium">Défendabilité</th>
                      <th className="py-1 pr-2 font-medium">Avantages / risques</th>
                      <th className="py-1 font-medium" />
                    </tr>
                  </thead>
                  <tbody>
                    {p.options.map((o) => (
                      <tr key={o.id} className="border-t border-bordure align-top">
                        <td className="py-1 pr-2">
                          <span className="font-medium">{o.libelle}</span>
                          {o.id === p.option_recommandee && (
                            <Badge ton="succes" className="ml-1">
                              recommandée
                            </Badge>
                          )}
                          {o.pro_forma && (
                            <Badge ton="attention" className="ml-1">
                              pro forma
                            </Badge>
                          )}
                          <span className="block text-attenue">{o.methode_calcul}</span>
                          {o.contrepartie && (
                            <span className="block text-attenue">
                              Rappel — contrepartie : {o.contrepartie}
                            </span>
                          )}
                          {o.hypotheses.map((h) => (
                            <span key={h} className="block text-attenue italic">
                              {h}
                            </span>
                          ))}
                        </td>
                        <td className="chiffres py-1 pr-2">
                          {o.ne_pas_retraiter ? "—" : texteMontants(o)}
                          {!o.ne_pas_retraiter && !acceptable(o) && (
                            <span className="block text-attention">
                              À chiffrer : retraitement manuel
                            </span>
                          )}
                        </td>
                        <td className="py-1 pr-2">
                          <Badge ton={DEFENDABILITE[o.defendabilite].ton}>
                            {DEFENDABILITE[o.defendabilite].libelle}
                          </Badge>
                        </td>
                        <td className="py-1 pr-2 text-attenue">
                          <span className="block">+ {o.avantages}</span>
                          <span className="block">− {o.risques}</span>
                        </td>
                        <td className="py-1 whitespace-nowrap">
                          {p.statut === "a_traiter" && acceptable(o) && (
                            <Button
                              taille="petit"
                              variant="secondaire"
                              disabled={accepter.isPending}
                              onClick={() => accepterOption(o)}
                              aria-label={`Accepter ${o.libelle} (${p.code})`}
                            >
                              Accepter
                            </Button>
                          )}
                          {p.statut === "a_traiter" && !o.ne_pas_retraiter && o.modele && (
                            <Button
                              taille="petit"
                              variant="fantome"
                              onClick={() => modifier(o)}
                              aria-label={`Modifier ${o.libelle} (${p.code})`}
                            >
                              Modifier
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-attenue">{p.a_verifier}</p>
              {p.questions.map((q, i) => (
                <div key={i} className="rounded border border-bordure p-1.5">
                  <p>
                    <span className="font-medium">Question au client :</span> {q.question}
                  </p>
                  <p className="text-attenue">Document demandé : {q.document}</p>
                  {q.recherche && (
                    <p className="text-attenue">
                      Recherche suggérée ({q.recherche.objet}) :{" "}
                      {q.recherche.sites.join(" ; ")}. {q.recherche.consigne}
                    </p>
                  )}
                </div>
              ))}
              {p.codes_bnb.length > 0 && (
                <p className="text-attenue">Codes BNB : {p.codes_bnb.join(", ")}</p>
              )}
              <p className="text-attenue italic">Source : {p.source}</p>
            </div>
          )}
          {erreur && <p className="mt-1 text-xs text-critique">{erreur}</p>}
          {saisie && (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Input
                aria-label={`Justification : ${p.titre}`}
                className="h-8 min-w-64 flex-1"
                placeholder={
                  saisie === "ecartee"
                    ? "Pourquoi ne pas retraiter (élément normal, récurrent…) ?"
                    : "Diligence effectuée (pièce, entretien, grand livre…)"
                }
                value={justification}
                onChange={(e) => setJustification(e.target.value)}
              />
              <Button
                taille="petit"
                disabled={!justification.trim() || decision.isPending}
                onClick={valider}
              >
                Confirmer
              </Button>
              <Button taille="petit" variant="fantome" onClick={() => setSaisie(null)}>
                Annuler
              </Button>
            </div>
          )}
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1">
          {p.statut === "a_traiter" && !saisie && (
            <div className="flex flex-wrap justify-end gap-1">
              {rec && acceptable(rec) && (
                <Button
                  taille="petit"
                  disabled={accepter.isPending}
                  onClick={() => accepterOption(rec)}
                  aria-label={`Accepter la recommandation (${p.code})`}
                >
                  Accepter
                </Button>
              )}
              {p.modele && (
                <Button
                  taille="petit"
                  variant="secondaire"
                  onClick={() =>
                    modifier(
                      rec && !rec.ne_pas_retraiter
                        ? rec
                        : (p.options.find((o) => !o.ne_pas_retraiter && o.modele) ?? null),
                    )
                  }
                >
                  Retraiter
                </Button>
              )}
              {p.lien && (
                <Button taille="petit" variant="secondaire" onClick={() => onVoir(p)}>
                  {p.lien === "bfr" ? "Voir le BFR" : "Voir les poids"}
                </Button>
              )}
              <Button
                taille="petit"
                variant="secondaire"
                onClick={() => setSaisie(p.type === "controle" ? "verifiee" : "ecartee")}
              >
                {p.type === "controle" ? "Vérifié, rien à retraiter" : "Rejeter"}
              </Button>
            </div>
          )}
          {p.statut === "retraitee" && (
            <Button taille="petit" variant="secondaire" onClick={() => onVoir(p)}>
              Voir le retraitement
            </Button>
          )}
          {(p.statut === "ecartee" ||
            p.statut === "verifiee" ||
            p.statut === "retraitee") && (
            <Button
              taille="petit"
              variant="fantome"
              disabled={decision.isPending}
              onClick={() => decision.mutate({ piste: p.id, decision: null })}
            >
              <RotateCcw className="size-3.5" aria-hidden /> Rouvrir
            </Button>
          )}
        </div>
      </div>
    </li>
  );
}

import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Info,
  RotateCcw,
} from "lucide-react";
import { useState } from "react";
import { useBibliotheque, useMutationsAnalyse } from "@/api/analyse";
import type {
  ModeleNormalisation,
  PisteNormalisation,
  StatutPiste,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const STATUTS: Record<
  StatutPiste,
  { libelle: string; ton: "neutre" | "succes" | "attention" | "critique" }
> = {
  a_traiter: { libelle: "À traiter", ton: "attention" },
  retraitee: { libelle: "Retraitée", ton: "succes" },
  ecartee: { libelle: "Écartée", ton: "neutre" },
  verifiee: { libelle: "Vérifiée", ton: "succes" },
};

/**
 * Alertes de normalisation : chaque élément susceptible de fausser l'EBITDA récurrent est
 * signalé ; l'analyste le retraite (éditeur prérempli), l'écarte ou le marque vérifié, avec
 * une justification obligatoire. Les calculs et la détection sont faits par le serveur.
 */
export function AlertesNormalisation({
  did,
  pistes,
  onRetraiter,
  onVoir,
}: {
  did: number;
  pistes: PisteNormalisation[];
  onRetraiter: (piste: PisteNormalisation, modele?: ModeleNormalisation) => void;
  onVoir: (piste: PisteNormalisation) => void;
}) {
  const [toutes, setToutes] = useState(false);
  const { data: modeles } = useBibliotheque();
  if (pistes.length === 0) return null;
  const ouvertes = pistes.filter((p) => p.statut === "a_traiter");
  const visibles = toutes ? pistes : ouvertes;
  const anomalies = visibles.filter((p) => p.type === "anomalie");
  const controles = visibles.filter((p) => p.type === "controle");
  const parId = new Map((modeles ?? []).map((m) => [m.id, m]));
  const section = (titre: string, aide: string, liste: PisteNormalisation[]) =>
    liste.length > 0 && (
      <section>
        <h3 className="px-5 pt-3 text-xs font-semibold text-attenue uppercase">
          {titre}
        </h3>
        <p className="px-5 pb-1 text-xs text-attenue">{aide}</p>
        <ul>
          {liste.map((p) => (
            <LignePiste
              key={p.id}
              did={did}
              piste={p}
              modeles={parId}
              onRetraiter={onRetraiter}
              onVoir={onVoir}
            />
          ))}
        </ul>
      </section>
    );
  return (
    <Card id="alertes-normalisation">
      <CardHeader className="flex flex-row items-center justify-between gap-3">
        <CardTitle className="flex items-center gap-2">
          <AlertTriangle className="size-4 text-attention" aria-hidden />
          Alertes de normalisation
          <Badge ton={ouvertes.length ? "attention" : "succes"}>
            {ouvertes.length} à traiter sur {pistes.length}
          </Badge>
        </CardTitle>
        <label className="flex items-center gap-2 text-xs text-attenue">
          <input
            type="checkbox"
            checked={toutes}
            onChange={(e) => setToutes(e.target.checked)}
          />
          Afficher les alertes traitées
        </label>
      </CardHeader>
      <CardContent className="p-0 pb-2 text-sm">
        {visibles.length === 0 && (
          <p className="flex items-center gap-2 px-5 py-3 text-succes">
            <CheckCircle2 className="size-4" aria-hidden /> Toutes les alertes
            ont été traitées.
          </p>
        )}
        {section(
          "Anomalies détectées dans les comptes",
          "Postes des années de référence qui s'écartent de leur niveau habituel : un montant ponctuel serait multiplié par le multiple d'évaluation.",
          anomalies,
        )}
        {section(
          "Points de contrôle (diligences)",
          "Normalisations usuelles que les comptes publiés ne permettent pas de détecter : à confirmer auprès de la direction et sur pièces.",
          controles,
        )}
      </CardContent>
    </Card>
  );
}

function LignePiste({
  did,
  piste: p,
  modeles,
  onRetraiter,
  onVoir,
}: {
  did: number;
  piste: PisteNormalisation;
  modeles: Map<string, ModeleNormalisation>;
  onRetraiter: (piste: PisteNormalisation, modele?: ModeleNormalisation) => void;
  onVoir: (piste: PisteNormalisation) => void;
}) {
  const { decision } = useMutationsAnalyse(did);
  const [detail, setDetail] = useState(false);
  const [saisie, setSaisie] = useState<"ecartee" | "verifiee" | null>(null);
  const [justification, setJustification] = useState("");
  const modele = p.modele ? modeles.get(p.modele) : undefined;
  const alternatifs = p.modeles_alternatifs.flatMap((id) => {
    const m = modeles.get(id);
    return m ? [m] : [];
  });
  const Icone =
    p.niveau === "info" ? Info : p.statut === "a_traiter" ? AlertTriangle : CheckCircle2;
  const valider = () => {
    if (!saisie || !justification.trim()) return;
    decision.mutate(
      { piste: p.id, decision: { statut: saisie, justification: justification.trim() } },
      { onSuccess: () => setSaisie(null) },
    );
  };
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
            <span className="font-medium">{p.titre}</span>
            <Badge ton={STATUTS[p.statut].ton}>{STATUTS[p.statut].libelle}</Badge>
            {p.exercices.length > 0 && p.type === "anomalie" && (
              <span className="text-xs text-attenue">
                {p.exercices.map((d) => d.slice(0, 4)).join(", ")}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-attenue">{p.constat}</p>
          {p.decision && (
            <p className="mt-1 text-xs">
              <span className="font-medium">
                {p.decision.statut === "ecartee" ? "Écartée" : "Vérifiée"}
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
            Que vérifier ?
          </button>
          {detail && (
            <div className="mt-1 rounded-md bg-fond p-2 text-xs text-attenue">
              <p>{p.a_verifier}</p>
              {p.codes_bnb.length > 0 && (
                <p className="mt-1">Codes BNB : {p.codes_bnb.join(", ")}</p>
              )}
              <p className="mt-1 italic">Source : {p.source}</p>
            </div>
          )}
          {saisie && (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Input
                aria-label={`Justification : ${p.titre}`}
                className="h-8 min-w-64 flex-1"
                placeholder={
                  saisie === "ecartee"
                    ? "Pourquoi l'élément est-il normal ou récurrent ?"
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
              {modele && (
                <Button taille="petit" onClick={() => onRetraiter(p, modele)}>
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
                {p.type === "controle" ? "Vérifié, rien à retraiter" : "Écarter"}
              </Button>
            </div>
          )}
          {p.statut === "a_traiter" && !saisie && alternatifs.length > 0 && (
            <div className="flex max-w-72 flex-wrap justify-end gap-x-2 text-xs">
              <span className="text-attenue">Ou :</span>
              {alternatifs.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  className="text-primaire hover:underline"
                  onClick={() => onRetraiter(p, m)}
                >
                  {m.libelle}
                </button>
              ))}
            </div>
          )}
          {p.statut === "retraitee" && (
            <Button taille="petit" variant="secondaire" onClick={() => onVoir(p)}>
              Voir le retraitement
            </Button>
          )}
          {(p.statut === "ecartee" || p.statut === "verifiee") && (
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

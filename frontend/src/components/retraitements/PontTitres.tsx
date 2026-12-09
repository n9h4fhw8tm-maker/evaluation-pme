import { useState } from "react";
import { useMutationsAnalyse } from "@/api/analyse";
import type {
  ParametresPont,
  PropositionPont,
  SyntheseNormative,
} from "@/api/types";
import { DetailCalcul, Infobulle } from "@/components/Infobulle";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatMontant, lireSaisieMontant } from "@/lib/format";
import { montantEnSaisie } from "@/lib/taux";

const VIDE: ParametresPont = {
  jours_tresorerie_minimale: null,
  justification_tresorerie: null,
  decisions: {},
};

const STATUT: Record<
  PropositionPont["statut"],
  { libelle: string; ton: "attention" | "succes" | "neutre" }
> = {
  a_verifier: { libelle: "à vérifier", ton: "attention" },
  inclus: { libelle: "incluse", ton: "succes" },
  ecarte: { libelle: "écartée", ton: "neutre" },
};

/**
 * Passage de la valeur d'entreprise à la valeur des titres (phase 15) : trésorerie minimale
 * d'exploitation (jours de charges décaissées) et dettes assimilées proposées par l'outil,
 * incluses ou écartées une par une par l'analyste, avec justification.
 */
export function PontTitres({
  did,
  synthese: s,
  parametres,
}: {
  did: number;
  synthese: SyntheseNormative;
  parametres: ParametresPont | undefined;
}) {
  const { pont } = useMutationsAnalyse(did);
  const p = { ...VIDE, ...parametres };
  const t = s.tresorerie_minimale;
  const joursEffectifs =
    t?.entrees?.jours ?? p.jours_tresorerie_minimale ?? "0";
  const [jours, setJours] = useState(
    montantEnSaisie(p.jours_tresorerie_minimale),
  );
  const [justif, setJustif] = useState(p.justification_tresorerie ?? "");
  const [erreur, setErreur] = useState<string | null>(null);
  const propositions = s.propositions_pont ?? [];

  const envoyer = (m: Partial<ParametresPont>) => pont.mutate({ ...p, ...m });
  const enregistrerJours = () => {
    const v = lireSaisieMontant(jours);
    if (
      v === undefined ||
      (v !== null && (v.startsWith("-") || Number(v) > 365))
    ) {
      setErreur(
        "Nombre de jours entre 0 et 365 (vide = paramètre par défaut).",
      );
      return;
    }
    setErreur(null);
    envoyer({
      jours_tresorerie_minimale: v,
      justification_tresorerie: justif.trim() || null,
    });
  };
  const decider = (
    id: string,
    d: ParametresPont["decisions"][string] | null,
  ) => {
    const decisions = { ...p.decisions };
    if (d === null) delete decisions[id];
    else decisions[id] = d;
    envoyer({ decisions });
  };

  return (
    <Card id="pont-titres">
      <CardHeader>
        <CardTitle>Passage à la valeur des titres</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <p className="text-xs text-attenue">
          Valeur des titres = valeur d'entreprise − dette nette ajustée + actifs
          hors exploitation + écart de BFR. La dette nette ajustée comprend la
          trésorerie minimale d'exploitation (non distribuable) et les dettes
          assimilées retenues.
        </p>
        <div className="space-y-2 rounded-md border border-bordure p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium">
              Trésorerie minimale d'exploitation
            </span>
            <span className="chiffres">
              {t ? (
                <Infobulle contenu={<DetailCalcul calcul={t} />}>
                  {formatMontant(t.valeur, 0)}
                </Infobulle>
              ) : (
                "aucune"
              )}
            </span>
          </div>
          <p className="text-xs text-attenue">
            Jours de charges d'exploitation décaissées (activité − EBITDA)
            laissés dans la société :{" "}
            {formatMontant(joursEffectifs, 0).replace(" €", "")} jours
            {p.jours_tresorerie_minimale === null
              ? " (paramètre par défaut)"
              : " (saisi)"}
            . Cette trésorerie n'est pas déduite de la dette : elle réduit la
            valeur des titres.
          </p>
          <div className="flex flex-wrap items-end gap-2">
            <label className="text-xs text-attenue">
              Jours (vide = défaut, 0 = aucune)
              <Input
                aria-label="Jours de trésorerie minimale"
                className="chiffres mt-1 h-8 w-24"
                value={jours}
                onChange={(e) => setJours(e.target.value)}
              />
            </label>
            <label className="min-w-48 flex-1 text-xs text-attenue">
              Justification
              <Input
                aria-label="Justification de la trésorerie minimale"
                className="mt-1 h-8"
                value={justif}
                onChange={(e) => setJustif(e.target.value)}
              />
            </label>
            <Button
              taille="petit"
              variant="secondaire"
              disabled={pont.isPending}
              onClick={enregistrerJours}
            >
              Appliquer
            </Button>
          </div>
          {erreur && <p className="text-xs text-critique">{erreur}</p>}
        </div>

        {propositions.length > 0 && (
          <div className="space-y-2">
            <p className="font-medium">Dettes assimilées à examiner</p>
            {propositions.map((x) => (
              <Proposition
                key={x.id}
                p={x}
                enCours={pont.isPending}
                surDecision={(d) => decider(x.id, d)}
              />
            ))}
          </div>
        )}
        {pont.isError && (
          <p className="text-xs text-critique">{pont.error.message}</p>
        )}
      </CardContent>
    </Card>
  );
}

function Proposition({
  p,
  enCours,
  surDecision,
}: {
  p: PropositionPont;
  enCours: boolean;
  surDecision: (d: ParametresPont["decisions"][string] | null) => void;
}) {
  const [mode, setMode] = useState<"inclus" | "ecarte" | null>(null);
  const [montant, setMontant] = useState(
    montantEnSaisie(p.montant_retenu ?? p.montant_propose),
  );
  const [justification, setJustification] = useState(p.justification ?? "");
  const [erreur, setErreur] = useState<string | null>(null);
  const valider = () => {
    if (!justification.trim()) {
      setErreur("Justification obligatoire.");
      return;
    }
    if (mode === "inclus") {
      const v = lireSaisieMontant(montant);
      if (!v) {
        setErreur("Montant requis (format belge : 12.500).");
        return;
      }
      surDecision({
        statut: "inclus",
        montant: v,
        justification: justification.trim(),
      });
    } else {
      surDecision({ statut: "ecarte", justification: justification.trim() });
    }
    setErreur(null);
    setMode(null);
  };
  return (
    <div
      className="space-y-1 rounded-md border border-bordure p-3"
      aria-label={p.libelle}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge ton={STATUT[p.statut].ton}>{STATUT[p.statut].libelle}</Badge>
        <span className="font-medium">
          {p.libelle}
          {p.code_bnb && (
            <span className="text-xs text-attenue"> ({p.code_bnb})</span>
          )}
        </span>
        <span className="chiffres ml-auto">
          {p.statut === "inclus"
            ? formatMontant(p.montant_retenu, 0)
            : p.montant_propose
              ? `proposé ${formatMontant(p.montant_propose, 0)}`
              : "montant à saisir"}
        </span>
      </div>
      <p className="text-xs text-attenue">{p.motif}</p>
      {p.justification && (
        <p className="text-xs">Décision : {p.justification}</p>
      )}
      {mode === null ? (
        <div className="flex flex-wrap gap-2 pt-1">
          <Button
            taille="petit"
            variant="secondaire"
            disabled={enCours}
            onClick={() => setMode("inclus")}
          >
            Inclure dans la dette
          </Button>
          <Button
            taille="petit"
            variant="secondaire"
            disabled={enCours}
            onClick={() => setMode("ecarte")}
          >
            Écarter
          </Button>
          {p.statut !== "a_verifier" && (
            <Button
              taille="petit"
              variant="secondaire"
              disabled={enCours}
              onClick={() => surDecision(null)}
            >
              Remettre à vérifier
            </Button>
          )}
        </div>
      ) : (
        <div className="flex flex-wrap items-end gap-2 pt-1">
          {mode === "inclus" && (
            <label className="text-xs text-attenue">
              Montant retenu (€)
              <Input
                aria-label={`Montant retenu — ${p.libelle}`}
                className="chiffres mt-1 h-8 w-32"
                value={montant}
                onChange={(e) => setMontant(e.target.value)}
              />
            </label>
          )}
          <label className="min-w-48 flex-1 text-xs text-attenue">
            Justification
            <Input
              aria-label={`Justification — ${p.libelle}`}
              className="mt-1 h-8"
              value={justification}
              onChange={(e) => setJustification(e.target.value)}
            />
          </label>
          <Button taille="petit" disabled={enCours} onClick={valider}>
            {mode === "inclus" ? "Inclure" : "Écarter"}
          </Button>
          <Button
            taille="petit"
            variant="secondaire"
            onClick={() => setMode(null)}
          >
            Annuler
          </Button>
          {erreur && <p className="w-full text-xs text-critique">{erreur}</p>}
        </div>
      )}
    </div>
  );
}

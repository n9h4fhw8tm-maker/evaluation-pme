import { useParams } from "react-router-dom";
import { LiensMissionExpertise } from "@/components/MissionExpertise";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { formatMontant } from "@/lib/format";
import { montantEnSaisie, tauxEnSaisie } from "@/lib/taux";
import { ChampNombre, Option } from "./commun";
import {
  montant,
  type ProprietesEditeur,
  SaisieInvalide,
  taux,
} from "./saisie";

type Latence = "pleine" | "actualisee" | "nulle";
type Nature = "provision" | "dette_non_comptabilisee" | "hors_bilan" | "autre";

interface PosteApi {
  code: string;
  libelle: string;
  valeur_corrigee: string | null;
  valeur_basse: string | null;
  valeur_haute: string | null;
  justification: string | null;
  latence: Latence;
  horizon_annees: number | null;
  decote_liquidation: string | null;
  preuve?: Preuve | null;
}
type Preuve =
  | "expertise_independante"
  | "estimation_societe"
  | "estimation_analyste";
const PREUVES: Record<Preuve, string> = {
  expertise_independante: "Expertise indépendante",
  estimation_societe: "Estimation de la société",
  estimation_analyste: "Estimation de l'analyste",
};
interface AjustementApi {
  nature: Nature;
  libelle: string;
  montant: string;
  justification: string;
}
interface ParametresM2 {
  variante: "continuite" | "liquidation";
  postes: PosteApi[];
  ajustements_passif: AjustementApi[];
  taux_actualisation_latence: string | null;
  actif_impot_moins_values: boolean;
  frais_liquidation: string;
  couts_sociaux: string;
  fiscalite_boni: boolean;
}

const LATENCES: Record<Latence, string> = {
  pleine: "Pleine",
  actualisee: "Actualisée",
  nulle: "Nulle",
};
const NATURES: Record<Nature, string> = {
  provision: "Provision insuffisante",
  dette_non_comptabilisee: "Dette non comptabilisée",
  hors_bilan: "Engagement hors bilan",
  autre: "Autre",
};

export function EditeurM2({
  parametres,
  defaut,
  resultat,
  enCours,
  onEnregistrer,
}: ProprietesEditeur) {
  const brut = (parametres.postes
    ? parametres
    : defaut) as unknown as ParametresM2;
  const did = Number(useParams().id);
  const liquidation =
    resultat.instance.endsWith("liquidation") ||
    brut.variante === "liquidation";
  const comptables = new Map(
    (resultat.tableaux.find((t) => t.id === "pont_anc_ancc")?.lignes ?? []).map(
      (l) => [l.libelle.split(" ")[0], l.valeurs[0]],
    ),
  );
  const [postes, setPostes] = useState(
    brut.postes.map((p) => ({
      ...p,
      corrigee: montantEnSaisie(p.valeur_corrigee),
      basse: montantEnSaisie(p.valeur_basse),
      haute: montantEnSaisie(p.valeur_haute),
      justif: p.justification ?? "",
      horizon: p.horizon_annees ? String(p.horizon_annees) : "",
      decote: tauxEnSaisie(p.decote_liquidation),
    })),
  );
  const [ajustements, setAjustements] = useState(
    brut.ajustements_passif.map((a) => ({
      ...a,
      saisie: montantEnSaisie(a.montant),
    })),
  );
  const [tauxLatence, setTauxLatence] = useState(
    tauxEnSaisie(brut.taux_actualisation_latence),
  );
  const [actifImpot, setActifImpot] = useState(brut.actif_impot_moins_values);
  const [frais, setFrais] = useState(montantEnSaisie(brut.frais_liquidation));
  const [sociaux, setSociaux] = useState(montantEnSaisie(brut.couts_sociaux));
  const [boni, setBoni] = useState(brut.fiscalite_boni);
  const [erreur, setErreur] = useState<string | null>(null);

  const majPoste = (i: number, modif: Partial<(typeof postes)[number]>) =>
    setPostes(postes.map((p, j) => (j === i ? { ...p, ...modif } : p)));
  const majAjustement = (
    i: number,
    modif: Partial<(typeof ajustements)[number]>,
  ) =>
    setAjustements(
      ajustements.map((a, j) => (j === i ? { ...a, ...modif } : a)),
    );

  const envoyer = () => {
    try {
      const corps: ParametresM2 = {
        variante: liquidation ? "liquidation" : "continuite",
        postes: postes.map((p) => ({
          code: p.code,
          libelle: p.libelle,
          valeur_corrigee: montant(p.corrigee, `${p.code} valeur corrigée`),
          valeur_basse: montant(p.basse, `${p.code} valeur basse`),
          valeur_haute: montant(p.haute, `${p.code} valeur haute`),
          justification: p.justif.trim() || null,
          latence: p.latence,
          horizon_annees: p.horizon ? Number.parseInt(p.horizon, 10) : null,
          preuve: p.preuve ?? null,
          decote_liquidation: liquidation
            ? taux(p.decote, `${p.code} décote`)
            : null,
        })),
        ajustements_passif: ajustements.map((a) => ({
          nature: a.nature,
          libelle: a.libelle,
          montant: montant(a.saisie, `Passif « ${a.libelle} »`) ?? "0",
          justification: a.justification,
        })),
        taux_actualisation_latence: taux(
          tauxLatence,
          "Taux d'actualisation de la latence",
        ),
        actif_impot_moins_values: actifImpot,
        frais_liquidation: montant(frais, "Frais de liquidation") ?? "0",
        couts_sociaux: montant(sociaux, "Coûts sociaux") ?? "0",
        fiscalite_boni: boni,
      };
      setErreur(null);
      onEnregistrer(corps as unknown as Record<string, unknown>);
    } catch (e) {
      if (e instanceof SaisieInvalide) setErreur(e.message);
      else throw e;
    }
  };

  return (
    <div className="space-y-4 text-sm">
      {Number.isFinite(did) && did > 0 && (
        <div className="space-y-1">
          <p className="text-xs text-attenue">
            Valeurs corrigées : une expertise indépendante datée à la date
            d'évaluation est la preuve la plus solide. Cahiers de mission
            préremplis :
          </p>
          <LiensMissionExpertise did={did} />
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[56rem] text-xs">
          <thead className="text-attenue">
            <tr className="border-b border-bordure">
              <th className="py-1.5 pr-2 text-left font-medium">Poste</th>
              <th className="px-1 text-right font-medium">Comptable</th>
              <th className="w-28 px-1 font-medium">Corrigée</th>
              <th className="w-24 px-1 font-medium">Basse</th>
              <th className="w-24 px-1 font-medium">Haute</th>
              <th className="w-32 px-1 font-medium">Latence</th>
              {liquidation && <th className="w-20 px-1 font-medium">Décote</th>}
              <th className="w-36 px-1 font-medium">Preuve</th>
              <th className="px-1 text-left font-medium">Justification</th>
            </tr>
          </thead>
          <tbody>
            {postes.map((p, i) => (
              <tr
                key={p.code}
                className="border-b border-bordure last:border-0"
              >
                <td className="py-1 pr-2">
                  <span className="chiffres text-attenue">{p.code}</span>{" "}
                  {p.libelle}
                </td>
                <td className="chiffres px-1 text-right">
                  {formatMontant(comptables.get(p.code) ?? null, 0)}
                </td>
                <td className="px-1">
                  <ChampNombre
                    libelle={`${p.code} valeur corrigée`}
                    valeur={p.corrigee}
                    onChange={(v) => majPoste(i, { corrigee: v })}
                  />
                </td>
                <td className="px-1">
                  <ChampNombre
                    libelle={`${p.code} valeur basse`}
                    valeur={p.basse}
                    onChange={(v) => majPoste(i, { basse: v })}
                  />
                </td>
                <td className="px-1">
                  <ChampNombre
                    libelle={`${p.code} valeur haute`}
                    valeur={p.haute}
                    onChange={(v) => majPoste(i, { haute: v })}
                  />
                </td>
                <td className="px-1">
                  <div className="flex gap-1">
                    <Select
                      aria-label={`${p.code} latence`}
                      className="h-8 text-xs"
                      value={p.latence}
                      disabled={liquidation}
                      onChange={(e) =>
                        majPoste(i, { latence: e.target.value as Latence })
                      }
                    >
                      {Object.entries(LATENCES).map(([v, l]) => (
                        <option key={v} value={v}>
                          {l}
                        </option>
                      ))}
                    </Select>
                    {p.latence === "actualisee" && !liquidation && (
                      <ChampNombre
                        className="relative block w-16"
                        libelle={`${p.code} horizon`}
                        valeur={p.horizon}
                        onChange={(v) => majPoste(i, { horizon: v })}
                        suffixe="a"
                      />
                    )}
                  </div>
                </td>
                {liquidation && (
                  <td className="px-1">
                    <ChampNombre
                      libelle={`${p.code} décote`}
                      valeur={p.decote}
                      onChange={(v) => majPoste(i, { decote: v })}
                      suffixe="%"
                    />
                  </td>
                )}
                <td className="px-1">
                  <Select
                    aria-label={`${p.code} preuve`}
                    className="h-8 text-xs"
                    value={p.preuve ?? ""}
                    onChange={(e) =>
                      majPoste(i, {
                        preuve: (e.target.value || null) as Preuve | null,
                      })
                    }
                  >
                    <option value="">—</option>
                    {Object.entries(PREUVES).map(([v, l]) => (
                      <option key={v} value={v}>
                        {l}
                      </option>
                    ))}
                  </Select>
                </td>
                <td className="px-1">
                  <Input
                    aria-label={`${p.code} justification`}
                    className="h-8 text-xs"
                    value={p.justif}
                    onChange={(e) => majPoste(i, { justif: e.target.value })}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-1 text-xs text-attenue">
          Valeur corrigée vide = valeur comptable conservée. Basse / haute :
          fourchette d'expertise (à défaut, la valeur corrigée). Justification
          obligatoire pour toute correction ou latence nulle. Preuve : origine
          de la valeur corrigée (une réévaluation sans expertise indépendante
          est signalée dans le rapport).
        </p>
      </div>

      <div>
        <h4 className="mb-1 text-xs font-semibold text-attenue uppercase">
          Ajustements du passif
        </h4>
        {ajustements.map((a, i) => (
          <div
            key={i}
            className="mb-1 grid grid-cols-[11rem_1fr_8rem_1fr_auto] gap-2"
          >
            <Select
              aria-label="Nature"
              className="h-8 text-xs"
              value={a.nature}
              onChange={(e) =>
                majAjustement(i, { nature: e.target.value as Nature })
              }
            >
              {Object.entries(NATURES).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
            <Input
              aria-label="Libellé"
              className="h-8 text-xs"
              value={a.libelle}
              onChange={(e) => majAjustement(i, { libelle: e.target.value })}
            />
            <ChampNombre
              libelle="Montant"
              valeur={a.saisie}
              onChange={(v) => majAjustement(i, { saisie: v })}
            />
            <Input
              aria-label="Justification"
              className="h-8 text-xs"
              placeholder="Justification"
              value={a.justification}
              onChange={(e) =>
                majAjustement(i, { justification: e.target.value })
              }
            />
            <Button
              variant="fantome"
              taille="petit"
              aria-label="Retirer"
              onClick={() =>
                setAjustements(ajustements.filter((_, j) => j !== i))
              }
            >
              <Trash2 className="size-3.5" />
            </Button>
          </div>
        ))}
        <Button
          variant="fantome"
          taille="petit"
          onClick={() =>
            setAjustements([
              ...ajustements,
              {
                nature: "provision",
                libelle: "",
                montant: "0",
                justification: "",
                saisie: "",
              },
            ])
          }
        >
          <Plus className="size-3.5" /> Ajouter un passif
        </Button>
      </div>

      <div className="flex flex-wrap items-end gap-4">
        {!liquidation && (
          <label className="w-44 text-xs text-attenue">
            Taux d'actualisation de la latence
            <ChampNombre
              libelle="Taux d'actualisation de la latence"
              valeur={tauxLatence}
              onChange={setTauxLatence}
              suffixe="%"
            />
          </label>
        )}
        <Option
          checked={actifImpot}
          onChange={(e) => setActifImpot(e.target.checked)}
        >
          Actif d'impôt sur les moins-values (bénéfices futurs suffisants)
        </Option>
      </div>
      {liquidation && (
        <div className="flex flex-wrap items-end gap-4">
          <label className="w-40 text-xs text-attenue">
            Frais de liquidation
            <ChampNombre
              libelle="Frais de liquidation"
              valeur={frais}
              onChange={setFrais}
              suffixe="€"
            />
          </label>
          <label className="w-40 text-xs text-attenue">
            Coûts sociaux de rupture
            <ChampNombre
              libelle="Coûts sociaux de rupture"
              valeur={sociaux}
              onChange={setSociaux}
              suffixe="€"
            />
          </label>
          <Option checked={boni} onChange={(e) => setBoni(e.target.checked)}>
            Précompte mobilier sur le boni de liquidation
          </Option>
        </div>
      )}
      {erreur && <p className="text-critique">{erreur}</p>}
      <Button taille="petit" disabled={enCours} onClick={envoyer}>
        Enregistrer et recalculer
      </Button>
    </div>
  );
}

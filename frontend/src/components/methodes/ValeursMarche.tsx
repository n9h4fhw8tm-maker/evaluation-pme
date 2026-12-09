import { Building2 } from "lucide-react";
import { useState } from "react";
import { useAnalyse } from "@/api/analyse";
import { useEnregistrerValeursMarche, useValeursMarche } from "@/api/methodes";
import { useDemandesComptables } from "@/api/questionnaire";
import type {
  PreuveValeur,
  SaisieValeurMarche,
  ValeursMarche as Valeurs,
} from "@/api/types";
import { LiensMissionExpertise } from "@/components/MissionExpertise";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { formatMontant, formatTaux, lireSaisieMontant } from "@/lib/format";
import { montantEnSaisie } from "@/lib/taux";

const PREUVES: Record<PreuveValeur, string> = {
  expertise_independante: "Expertise indépendante",
  estimation_societe: "Estimation de la société",
  estimation_analyste: "Estimation de l'analyste",
};
const DEMANDES = [
  {
    id: "comptes_expertise_immobiliere",
    libelle: "Rapport d'expertise de l'immobilier",
  },
  {
    id: "comptes_expertise_mobilier",
    libelle: "Expertise ou inventaire valorisé du matériel et du mobilier",
  },
];

interface Ligne {
  code: string;
  valeur: string;
  source: string;
  preuve: PreuveValeur | "";
}

/**
 * Méthode patrimoniale (actif net corrigé, M2) : l'immobilier (22) et le matériel et le mobilier
 * (23 à 27) sont repris à leur valeur de marché saisie ici (rapport d'expertise, estimation
 * sourcée) ; à défaut, à leur valeur comptable, et l'information peut être demandée au client.
 */
export function ValeursMarche({ did }: { did: number }) {
  const { data: vm } = useValeursMarche(did);
  // réponse incomplète (ancienne API) : rien à afficher
  if (!vm || !Array.isArray(vm.lignes) || vm.lignes.length === 0) return null;
  // formulaire réaligné sur la réponse de l'API après chaque enregistrement
  return <Formulaire key={JSON.stringify(vm.lignes)} did={did} vm={vm} />;
}

function Formulaire({ did, vm }: { did: number; vm: Valeurs }) {
  const { data: analyse } = useAnalyse(did);
  const enregistrer = useEnregistrerValeursMarche(did);
  const demandes = useDemandesComptables(did);
  const [lignes, setLignes] = useState<Ligne[]>(() =>
    vm.lignes.map((l) => ({
      code: l.code,
      valeur: montantEnSaisie(l.valeur_marche),
      source: l.source ?? "",
      preuve: l.preuve ?? "",
    })),
  );
  const [erreur, setErreur] = useState<string | null>(null);

  const manquantes = analyse?.donnees_manquantes ?? [];
  const incluses = manquantes.filter((e) => e.incluse).map((e) => e.id);
  const proposees = DEMANDES.filter((d) =>
    manquantes.some((e) => e.id === d.id),
  );
  const basculer = (id: string, inclure: boolean) =>
    demandes.mutate(
      inclure ? [...incluses, id] : incluses.filter((x) => x !== id),
    );
  const modifier = (i: number, champ: Partial<Ligne>) =>
    setLignes((ls) => ls.map((l, j) => (j === i ? { ...l, ...champ } : l)));

  const valider = () => {
    const saisies: SaisieValeurMarche[] = [];
    for (const l of lignes) {
      const v = lireSaisieMontant(l.valeur);
      if (v === undefined) {
        setErreur(`Poste ${l.code} : montant illisible.`);
        return;
      }
      saisies.push({
        code: l.code,
        valeur_marche: v,
        source: l.source.trim() || null,
        preuve: l.preuve || null,
      });
    }
    setErreur(null);
    enregistrer.mutate(saisies);
  };
  const taux = vm.lignes[0]?.taux_amortissement;

  return (
    <Card id="valeurs-marche" className="border-primaire/40">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle className="flex items-center gap-2">
          <Building2 className="size-4" aria-hidden /> Valeur de marché de
          l'immobilier et du mobilier
        </CardTitle>
        <div className="flex flex-wrap gap-2">
          {vm.methode_patrimoniale_retenue ? (
            <Badge ton="succes">Méthode patrimoniale retenue</Badge>
          ) : (
            <Badge ton="neutre">Méthode patrimoniale non pondérée</Badge>
          )}
          {vm.manquantes > 0 && (
            <Badge ton="attention">{vm.manquantes} valeur(s) à saisir</Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p className="text-xs text-attenue">
          Dans l'actif net corrigé, chaque poste est repris à sa valeur
          comptable tant qu'aucune valeur de marché n'est saisie. Saisissez la
          valeur du rapport d'expertise (ou une estimation sourcée), ou demandez
          le rapport au client. La fiscalité latente sur la plus-value est
          calculée automatiquement.
          {taux &&
            ` Les immobilisations corporelles sont amorties à ${formatTaux(taux, 0)} : la valeur comptable est probablement loin de la valeur de marché.`}
        </p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[48rem] text-xs">
            <thead className="text-attenue">
              <tr className="border-b border-bordure">
                <th className="py-1.5 pr-2 text-left font-medium">Poste</th>
                <th className="px-1 text-right font-medium">
                  Valeur comptable
                </th>
                <th className="w-36 px-1 font-medium">Valeur de marché</th>
                <th className="px-1 font-medium">Source (rapport, date)</th>
                <th className="w-44 px-1 font-medium">Preuve</th>
              </tr>
            </thead>
            <tbody>
              {vm.lignes.map((l, i) => (
                <tr
                  key={l.code}
                  className="border-b border-bordure last:border-0"
                >
                  <td className="py-1.5 pr-2">
                    {l.code} {l.libelle}
                    {l.valeur_marche === null && (
                      <span className="block text-attenue">
                        Valeur comptable utilisée
                      </span>
                    )}
                  </td>
                  <td className="px-1 text-right tabular-nums">
                    {formatMontant(l.valeur_comptable, 0)}
                  </td>
                  <td className="px-1">
                    <Input
                      aria-label={`Valeur de marché ${l.code}`}
                      inputMode="decimal"
                      value={lignes[i]?.valeur ?? ""}
                      onChange={(e) => modifier(i, { valeur: e.target.value })}
                    />
                  </td>
                  <td className="px-1">
                    <Input
                      aria-label={`Source ${l.code}`}
                      value={lignes[i]?.source ?? ""}
                      placeholder="Rapport d'expertise du JJ/MM/AAAA"
                      onChange={(e) => modifier(i, { source: e.target.value })}
                    />
                  </td>
                  <td className="px-1">
                    <Select
                      aria-label={`Preuve ${l.code}`}
                      value={lignes[i]?.preuve ?? ""}
                      onChange={(e) =>
                        modifier(i, {
                          preuve: e.target.value as PreuveValeur | "",
                        })
                      }
                    >
                      <option value="">—</option>
                      {Object.entries(PREUVES).map(([v, lib]) => (
                        <option key={v} value={v}>
                          {lib}
                        </option>
                      ))}
                    </Select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button
            taille="petit"
            disabled={enregistrer.isPending}
            onClick={valider}
          >
            Enregistrer les valeurs de marché
          </Button>
          {vm.plus_value !== "0" && (
            <span className="text-xs text-attenue">
              Plus-value retenue avant fiscalité latente :{" "}
              {formatMontant(vm.plus_value, 0)}
            </span>
          )}
          {(erreur ?? enregistrer.error?.message) && (
            <span className="text-xs text-critique">
              {erreur ?? enregistrer.error?.message}
            </span>
          )}
        </div>
        {proposees.length > 0 && (
          <div className="space-y-1 border-t border-bordure pt-2">
            <p className="text-xs font-medium">
              Pas encore de rapport ? Demandez-le au client :
            </p>
            {proposees.map((d) => {
              const e = manquantes.find((x) => x.id === d.id);
              return (
                <label key={d.id} className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={e?.incluse ?? false}
                    disabled={demandes.isPending}
                    onChange={(ev) => basculer(d.id, ev.target.checked)}
                  />
                  {d.libelle} (questionnaire et brouillon d'e-mail)
                  {e?.incluse && (
                    <Badge ton={e.repondue ? "succes" : "neutre"}>
                      {e.repondue ? "Réponse reçue" : "Demandé"}
                    </Badge>
                  )}
                </label>
              );
            })}
            <p className="pt-1 text-xs text-attenue">
              À joindre à la demande si utile, cahiers de mission préremplis
              pour l'expert :
            </p>
            <LiensMissionExpertise did={did} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

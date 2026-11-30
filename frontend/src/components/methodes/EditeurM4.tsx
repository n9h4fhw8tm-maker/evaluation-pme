import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { montantEnSaisie, tauxEnSaisie } from "@/lib/taux";
import { cn } from "@/lib/utils";
import { ChampNombre, Option } from "./commun";
import {
  montant,
  type ProprietesEditeur,
  SaisieInvalide,
  taux,
} from "./saisie";

type Scenario = "prudent" | "base" | "optimiste";
type Cle =
  | "croissance"
  | "marge_ebitda"
  | "amortissements"
  | "investissements"
  | "bfr_jours";
type Annee = Record<Cle, string>;
interface ParametresM4 {
  plan: Record<Scenario, Annee[]>;
  cout_dette_avant_impot: string | null;
  beta_desendette: string | null;
  dette_sur_fonds_propres_cible: string | null;
  justification_structure: string | null;
  croissance_terminale: string | null;
  convention_mi_annee: boolean;
  notes_prefill: string[];
}

const SCENARIOS: Record<Scenario, string> = {
  prudent: "Prudent",
  base: "Base",
  optimiste: "Optimiste",
};
const LIGNES: { cle: Cle; libelle: string; pourcentage: boolean }[] = [
  { cle: "croissance", libelle: "Croissance de l'activité", pourcentage: true },
  { cle: "marge_ebitda", libelle: "Marge d'EBITDA", pourcentage: true },
  {
    cle: "amortissements",
    libelle: "Amortissements (% activité)",
    pourcentage: true,
  },
  {
    cle: "investissements",
    libelle: "Investissements (% activité)",
    pourcentage: true,
  },
  { cle: "bfr_jours", libelle: "BFR (jours d'activité)", pourcentage: false },
];

export function EditeurM4({
  parametres,
  defaut,
  enCours,
  onEnregistrer,
}: ProprietesEditeur) {
  const p = (parametres.plan ? parametres : defaut) as unknown as ParametresM4;
  const versSaisie = (a: Annee): Annee =>
    Object.fromEntries(
      LIGNES.map(({ cle, pourcentage }) => [
        cle,
        pourcentage ? tauxEnSaisie(a[cle]) : montantEnSaisie(a[cle]),
      ]),
    ) as Annee;
  const [plan, setPlan] = useState<Record<Scenario, Annee[]>>({
    prudent: p.plan.prudent.map(versSaisie),
    base: p.plan.base.map(versSaisie),
    optimiste: p.plan.optimiste.map(versSaisie),
  });
  const [scenario, setScenario] = useState<Scenario>("base");
  const [kd, setKd] = useState(tauxEnSaisie(p.cout_dette_avant_impot));
  const [beta, setBeta] = useState(montantEnSaisie(p.beta_desendette));
  const [de, setDe] = useState(tauxEnSaisie(p.dette_sur_fonds_propres_cible));
  const [justif, setJustif] = useState(p.justification_structure ?? "");
  const [g, setG] = useState(tauxEnSaisie(p.croissance_terminale));
  const [miAnnee, setMiAnnee] = useState(p.convention_mi_annee);
  const [erreur, setErreur] = useState<string | null>(null);

  const maj = (annee: number, cle: Cle, v: string) =>
    setPlan({
      ...plan,
      [scenario]: plan[scenario].map((a, i) =>
        i === annee ? { ...a, [cle]: v } : a,
      ),
    });
  const recopier = () =>
    setPlan({
      ...plan,
      [scenario]: plan[scenario].map(() => ({ ...plan[scenario][0] }) as Annee),
    });

  const envoyer = () => {
    try {
      const versApi = (a: Annee, s: Scenario, i: number) =>
        Object.fromEntries(
          LIGNES.map(({ cle, libelle, pourcentage }) => {
            const etiquette = `${SCENARIOS[s]}, année ${i + 1} — ${libelle}`;
            return [
              cle,
              (pourcentage
                ? taux(a[cle], etiquette)
                : montant(a[cle], etiquette)) ?? "0",
            ];
          }),
        );
      onEnregistrer({
        plan: Object.fromEntries(
          (Object.keys(SCENARIOS) as Scenario[]).map((s) => [
            s,
            plan[s].map((a, i) => versApi(a, s, i)),
          ]),
        ),
        cout_dette_avant_impot: taux(kd, "Coût de la dette"),
        beta_desendette: montant(beta, "Bêta désendetté"),
        dette_sur_fonds_propres_cible: taux(de, "D/E cible"),
        justification_structure: justif.trim() || null,
        croissance_terminale: taux(g, "Croissance terminale"),
        convention_mi_annee: miAnnee,
        notes_prefill: p.notes_prefill,
      });
      setErreur(null);
    } catch (e) {
      if (e instanceof SaisieInvalide) setErreur(e.message);
      else throw e;
    }
  };

  return (
    <div className="space-y-4 text-sm">
      {p.notes_prefill.length > 0 && (
        <ul className="list-disc pl-5 text-xs text-attention">
          {p.notes_prefill.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
      <div role="tablist" aria-label="Scénario" className="flex gap-1">
        {(Object.keys(SCENARIOS) as Scenario[]).map((s) => (
          <button
            key={s}
            type="button"
            role="tab"
            aria-selected={scenario === s}
            className={cn(
              "rounded-md px-3 py-1 text-xs",
              scenario === s
                ? "bg-primaire text-white"
                : "text-attenue hover:bg-primaire-clair",
            )}
            onClick={() => setScenario(s)}
          >
            {SCENARIOS[s]}
          </button>
        ))}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[40rem] text-xs">
          <thead className="text-attenue">
            <tr className="border-b border-bordure">
              <th className="py-1.5 text-left font-medium">
                Hypothèse — scénario {SCENARIOS[scenario].toLowerCase()}
              </th>
              {plan[scenario].map((_, i) => (
                <th key={i} className="w-24 px-1 text-right font-medium">
                  Année {i + 1}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {LIGNES.map(({ cle, libelle, pourcentage }) => (
              <tr key={cle} className="border-b border-bordure last:border-0">
                <td className="py-1 pr-2">{libelle}</td>
                {plan[scenario].map((a, i) => (
                  <td key={i} className="px-1">
                    <ChampNombre
                      libelle={`${libelle}, année ${i + 1}`}
                      valeur={a[cle]}
                      onChange={(v) => maj(i, cle, v)}
                      suffixe={pourcentage ? "%" : "j"}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <Button variant="fantome" taille="petit" onClick={recopier}>
          Recopier l'année 1 sur les 5 années
        </Button>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <label className="w-36 text-xs text-attenue">
          Coût de la dette Kd
          <ChampNombre
            libelle="Coût de la dette Kd"
            valeur={kd}
            onChange={setKd}
            suffixe="%"
          />
        </label>
        <label className="w-36 text-xs text-attenue">
          Croissance terminale g
          <ChampNombre
            libelle="Croissance terminale g"
            valeur={g}
            onChange={setG}
            suffixe="%"
          />
        </label>
        <label className="w-36 text-xs text-attenue">
          β désendetté (surcharge)
          <ChampNombre
            libelle="Bêta désendetté (surcharge)"
            valeur={beta}
            onChange={setBeta}
          />
        </label>
        <label className="w-36 text-xs text-attenue">
          D/E cible (surcharge)
          <ChampNombre
            libelle="D/E cible (surcharge)"
            valeur={de}
            onChange={setDe}
            suffixe="%"
          />
        </label>
        <label className="min-w-64 flex-1 text-xs text-attenue">
          Justification des surcharges
          <Input
            className="h-8 text-xs"
            value={justif}
            onChange={(e) => setJustif(e.target.value)}
          />
        </label>
      </div>
      <p className="text-xs text-attenue">
        g vide = hypothèse du dossier ; β et D/E vides = valeurs du secteur de
        référence.
      </p>
      <Option checked={miAnnee} onChange={(e) => setMiAnnee(e.target.checked)}>
        Convention de mi-année (flux reçus en milieu d'exercice)
      </Option>
      {erreur && <p className="text-critique">{erreur}</p>}
      <Button taille="petit" disabled={enCours} onClick={envoyer}>
        Enregistrer et recalculer
      </Button>
    </div>
  );
}

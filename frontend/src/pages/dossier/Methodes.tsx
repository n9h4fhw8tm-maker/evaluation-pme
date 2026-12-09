import { AlertTriangle, ChevronDown, ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { useAnalyse, useMutationsAnalyse } from "@/api/analyse";
import { useDossier } from "@/api/dossiers";
import {
  useEvaluation,
  useMettreAJourContexte,
  useMutationsMethodes,
  useSecteurs,
} from "@/api/methodes";
import type {
  Evaluation,
  HypotheseEffective,
  MethodeConfig,
  MethodResult,
  Tableau,
} from "@/api/types";
import { DetailCalcul, Infobulle } from "@/components/Infobulle";
import { EditeurM2 } from "@/components/methodes/EditeurM2";
import { MiseAJourMarche } from "@/components/methodes/MiseAJourMarche";
import { ValeursMarche } from "@/components/methodes/ValeursMarche";
import { EditeurM3 } from "@/components/methodes/EditeurM3";
import { EditeurM4 } from "@/components/methodes/EditeurM4";
import {
  EditeurM7,
  EditeurM8,
  EditeurM9,
  EditeurM10,
  EditeurM11,
} from "@/components/methodes/EditeursMixtes";
import { EditeurM5, EditeurM6 } from "@/components/methodes/EditeursMarche";
import type { ProprietesEditeur } from "@/components/methodes/saisie";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { formatDate, formatMontant, formatTaux } from "@/lib/format";
import { tonNiveau } from "@/lib/sources";
import { lireSaisieTaux, tauxEnSaisie } from "@/lib/taux";
import { formatRatio, formatUnite } from "@/lib/unites";
import { cn } from "@/lib/utils";
import { LIBELLES_FAMILLES } from "@/lib/methodes";

const EDITEURS: Record<string, (p: ProprietesEditeur) => React.ReactNode> = {
  M2: EditeurM2,
  M3: EditeurM3,
  M4: EditeurM4,
  M5: EditeurM5,
  M6: EditeurM6,
  M7: EditeurM7,
  M8: EditeurM8,
  M9: EditeurM9,
  M10: EditeurM10,
  M11: EditeurM11,
};

export function Methodes() {
  const did = Number(useParams().id);
  const { hash } = useLocation();
  const { data: ev, isLoading } = useEvaluation(did);
  useEffect(() => {
    // lien « Compléter » d'une carte grisée : methodes#M5 → défilement vers le champ
    if (ev && hash)
      document
        .getElementById(decodeURIComponent(hash.slice(1)))
        ?.scrollIntoView?.({ block: "start" });
  }, [ev, hash]);
  if (isLoading || !ev)
    return <p className="text-attenue">Calcul des méthodes…</p>;
  const rang = (r: MethodResult) => Number(r.methode_id.slice(1));
  const actives = ev.resultats
    .filter((r) => !r.intermediaire)
    .sort((a, b) => rang(a) - rang(b) || a.instance.localeCompare(b.instance));
  const intermediaires = ev.resultats.filter((r) => r.intermediaire);
  return (
    <div className="space-y-4">
      <ValeursMarche did={did} />
      <ParametresMarche did={did} />
      <MiseAJourMarche did={did} />
      {actives.length === 0 ? (
        <Card>
          <CardContent className="py-8 text-center text-attenue">
            Aucune méthode active.{" "}
            <Link
              className="text-primaire underline"
              to={`/dossiers/${did}/choix-methodes`}
            >
              Choisir les méthodes
            </Link>
          </CardContent>
        </Card>
      ) : (
        actives.map((r) => (
          <CarteResultat key={r.instance} did={did} ev={ev} r={r} />
        ))
      )}
      {intermediaires.map((r) => (
        <CarteResultat key={r.instance} did={did} ev={ev} r={r} />
      ))}
      <AParametrer did={did} ev={ev} />
    </div>
  );
}

/** Méthodes inactives dont des paramètres sont à saisir avant activation (ex. comparables). */
function AParametrer({ did, ev }: { did: number; ev: Evaluation }) {
  const calculees = new Set(ev.resultats.map((r) => r.instance));
  const configs = ev.configs.filter(
    (c) => !calculees.has(c.instance) && EDITEURS[c.methode_id],
  );
  const { enregistrer } = useMutationsMethodes(did);
  if (configs.length === 0) return null;
  return (
    <section aria-label="Méthodes inactives" className="space-y-2">
      <h2 className="pt-2 text-sm font-semibold text-primaire uppercase">
        Méthodes inactives — paramètres
      </h2>
      <p className="text-xs text-attenue">
        Préparez ici les données d'une méthode avant de l'activer à l'étape «
        Choix des méthodes » (comparables, transactions, taux…).
      </p>
      {configs.map((c) => {
        const Editeur = EDITEURS[c.methode_id];
        const entree = ev.catalogue.find((m) => m.methode_id === c.methode_id);
        if (!Editeur || !entree) return null;
        return (
          <details
            key={c.instance}
            id={c.instance}
            className="rounded-md border border-bordure bg-surface"
            open={false}
          >
            <summary className="cursor-pointer px-4 py-2 text-sm font-medium text-primaire">
              {c.methode_id} — {entree.nom}
              {entree.prerequis && !entree.prerequis.disponible && (
                <span className="ml-2 text-xs font-normal text-attention">
                  ({entree.prerequis.donnees_manquantes.join(" ; ")})
                </span>
              )}
            </summary>
            <div className="border-t border-bordure p-4">
              <Editeur
                key={JSON.stringify(c.parametres)}
                parametres={c.parametres}
                defaut={entree.parametres_defaut}
                resultat={{
                  instance: c.instance,
                  methode_id: c.methode_id,
                  nom: entree.nom,
                  famille: entree.famille,
                  basse: null,
                  centrale: null,
                  haute: null,
                  etapes: [],
                  tableaux: [],
                  ratios_cles: [],
                  alertes: [],
                  intermediaire: false,
                  active: false,
                  poids: c.poids,
                  poids_normalise: null,
                }}
                enCours={enregistrer.isPending}
                onEnregistrer={(parametres) =>
                  enregistrer.mutate({
                    configs: ev.configs.map((x) =>
                      x.instance === c.instance ? { ...x, parametres } : x,
                    ),
                    prereglage: ev.prereglage,
                  })
                }
              />
              {enregistrer.isError && (
                <p className="mt-2 text-sm text-critique">
                  {enregistrer.error.message}
                </p>
              )}
            </div>
          </details>
        );
      })}
    </section>
  );
}

const PARAMETRES_MARCHE: [string, string][] = [
  ["rf_olo_10_ans", "Taux sans risque (OLO 10 ans)"],
  ["prime_risque_marche", "Prime de risque du marché (ERP)"],
  ["prime_taille", "Prime de taille"],
  ["prime_specifique", "Prime spécifique"],
  ["croissance_terminale", "Croissance terminale (g)"],
];

function ParametresMarche({ did }: { did: number }) {
  const { data: analyse } = useAnalyse(did);
  const { data: dossier } = useDossier(did);
  const { data: secteurs } = useSecteurs();
  const contexte = useMettreAJourContexte(did);
  const choisi = secteurs?.secteurs.find(
    (s) => s.secteur === dossier?.contexte.secteur_reference,
  );
  return (
    <Card id="parametres-marche">
      <CardHeader>
        <CardTitle>Paramètres de marché</CardTitle>
      </CardHeader>
      <CardContent className="grid grid-cols-1 gap-6 lg:grid-cols-[3fr_2fr]">
        <table className="w-full text-sm">
          <tbody>
            {analyse &&
              PARAMETRES_MARCHE.map(([cle, libelle]) => (
                <LigneHypothese
                  // remontée à l'arrivée (ou au changement) de la valeur effective
                  key={`${cle}|${analyse?.hypotheses[cle]?.valeur ?? ""}|${analyse?.hypotheses[cle]?.source ?? ""}`}
                  did={did}
                  libelle={libelle}
                  h={analyse?.hypotheses[cle]}
                  cle={cle}
                />
              ))}
          </tbody>
        </table>
        <div className="space-y-2 text-sm">
          <label htmlFor="secteur" className="text-xs font-medium text-attenue">
            Secteur de référence (bêta, structure financière cible, multiples)
          </label>
          <Select
            id="secteur"
            value={dossier?.contexte.secteur_reference ?? ""}
            onChange={(e) =>
              dossier &&
              contexte.mutate({
                ...dossier.contexte,
                secteur_reference: e.target.value || null,
              })
            }
          >
            <option value="">— à choisir —</option>
            {secteurs?.secteurs
              .filter(
                (s) =>
                  s.beta_desendette !== null &&
                  !s.secteur.startsWith("Total") &&
                  s.secteur !== "Grand Total",
              )
              .map((s) => (
                <option key={s.secteur} value={s.secteur}>
                  {s.secteur}
                </option>
              ))}
          </Select>
          {choisi && (
            <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
              <dt className="text-attenue">β désendetté (hors trésorerie)</dt>
              <dd className="chiffres">
                {formatRatio(choisi.beta_desendette_hors_tresorerie, "score")}
              </dd>
              <dt className="text-attenue">D/E cible</dt>
              <dd className="chiffres">
                {formatTaux(choisi.dette_sur_fonds_propres, 1)}
              </dd>
              <dt className="text-attenue">EV/EBITDA du secteur</dt>
              <dd className="chiffres">
                {formatRatio(choisi.ev_ebitda, "multiple")}
              </dd>
              <dt className="text-attenue">Sociétés</dt>
              <dd className="chiffres">{choisi.nombre_societes}</dd>
            </dl>
          )}
          <p className="text-xs text-attenue">
            Source : Damodaran (NYU Stern), données Europe du{" "}
            {formatDate(secteurs?.date_mise_a_jour)}.
          </p>
          {contexte.isError && (
            <p className="text-xs text-critique">{contexte.error.message}</p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function LigneHypothese({
  did,
  cle,
  libelle,
  h,
}: {
  did: number;
  cle: string;
  libelle: string;
  h: HypotheseEffective | undefined;
}) {
  const { hypothese } = useMutationsAnalyse(did);
  const [saisie, setSaisie] = useState(tauxEnSaisie(h?.valeur));
  const [source, setSource] = useState(h?.surchargee ? h.source : "");
  const manquante = h?.valeur == null;
  const valeur = lireSaisieTaux(saisie);
  const valide = typeof valeur === "string" && source.trim() !== "";
  return (
    <tr
      className={cn(
        "border-b border-bordure last:border-0",
        manquante && "bg-critique/5",
      )}
    >
      <td className="py-2 pr-3">
        <span className="font-medium">{libelle}</span>
        <span className="block text-xs text-attenue">
          {h?.surchargee ? "Saisi : " : "Défaut : "}
          {h?.source}
        </span>
      </td>
      <td className="w-24 py-2 pr-2">
        <Input
          aria-label={`${libelle} (%)`}
          className="chiffres text-right"
          value={saisie}
          placeholder={manquante ? "à saisir" : ""}
          onChange={(e) => setSaisie(e.target.value)}
        />
      </td>
      <td className="w-56 py-2 pr-2">
        <Input
          aria-label={`Source — ${libelle}`}
          value={source}
          placeholder="Source (obligatoire)"
          onChange={(e) => setSource(e.target.value)}
        />
      </td>
      <td className="w-40 py-2 text-right whitespace-nowrap">
        <Button
          taille="petit"
          disabled={!valide || hypothese.isPending}
          onClick={() =>
            typeof valeur === "string" &&
            hypothese.mutate({ cle, valeur, source: source.trim() })
          }
        >
          Enregistrer
        </Button>
        {h?.surchargee && (
          <Button
            taille="petit"
            variant="fantome"
            onClick={() => hypothese.mutate({ cle, retablir: true })}
          >
            Défaut
          </Button>
        )}
      </td>
    </tr>
  );
}

function CarteResultat({
  did,
  ev,
  r,
}: {
  did: number;
  ev: Evaluation;
  r: MethodResult;
}) {
  const [ouvert, setOuvert] = useState(false);
  const { enregistrer } = useMutationsMethodes(did);
  const config = ev.configs.find((c) => c.instance === r.instance);
  const sauver = (parametres: Record<string, unknown>) =>
    enregistrer.mutate({
      configs: ev.configs.map(
        (c): MethodeConfig =>
          c.instance === r.instance ? { ...c, parametres } : c,
      ),
      prereglage: ev.prereglage,
    });
  const Editeur = EDITEURS[r.methode_id];
  return (
    <Card id={r.instance}>
      <CardHeader className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <CardTitle className="normal-case tracking-normal">
            {r.methode_id} — {r.nom}
          </CardTitle>
          <p className="mt-0.5 text-xs text-attenue">
            {LIBELLES_FAMILLES[r.famille]} · instance {r.instance}
            {r.intermediaire && " · calcul intermédiaire (hors synthèse)"}
            {r.poids_normalise &&
              ` · poids ${formatTaux(r.poids_normalise, 0)}`}
          </p>
        </div>
        <div className="flex items-baseline gap-4 text-sm">
          {(["basse", "centrale", "haute"] as const).map((k) => (
            <div key={k} className="text-right">
              <div className="text-xs text-attenue">{k}</div>
              <div
                className={cn(
                  "chiffres",
                  k === "centrale" && "text-lg font-semibold text-primaire",
                )}
              >
                {formatMontant(r[k], 0)}
              </div>
            </div>
          ))}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {r.alertes.length > 0 && (
          <ul className="space-y-1 text-sm">
            {r.alertes.map((a, i) => (
              <li key={i} className="flex gap-2">
                <Badge ton={tonNiveau[a.niveau]}>{a.niveau}</Badge>
                {a.message}
              </li>
            ))}
          </ul>
        )}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section aria-label="Étapes de calcul">
            <h3 className="mb-1 text-xs font-semibold text-attenue uppercase">
              Étapes de calcul
            </h3>
            <table className="w-full text-sm">
              <tbody>
                {r.etapes.map((e) => (
                  <tr
                    key={e.id}
                    className="border-b border-bordure last:border-0"
                  >
                    <td className="py-1.5 pr-3">{e.libelle}</td>
                    <td className="chiffres py-1.5 text-right">
                      <Infobulle
                        className="justify-end"
                        contenu={<DetailCalcul calcul={e} />}
                      >
                        {formatUnite(e.valeur, e.unite)}
                      </Infobulle>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section aria-label="Ratios clés de la méthode">
            <h3 className="mb-1 text-xs font-semibold text-attenue uppercase">
              Ratios clés de la méthode
            </h3>
            <table className="w-full text-sm">
              <tbody>
                {r.ratios_cles.map((k) => (
                  <tr
                    key={k.id}
                    className="border-b border-bordure last:border-0"
                  >
                    <td className="py-1.5 pr-3">
                      {k.interpretation ? (
                        <Infobulle contenu={k.interpretation}>
                          <span className="border-b border-dotted border-attenue">
                            {k.libelle}
                          </span>
                        </Infobulle>
                      ) : (
                        k.libelle
                      )}
                    </td>
                    <td className="chiffres py-1.5 text-right">
                      {formatUnite(k.valeur, k.unite)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
        {r.tableaux.map((t) => (
          <TableauResultat key={t.id} t={t} />
        ))}
        {config && Editeur && (
          <div className="rounded-md border border-bordure">
            <button
              type="button"
              className="flex w-full items-center gap-2 px-4 py-2 text-left text-sm font-medium text-primaire"
              aria-expanded={ouvert}
              onClick={() => setOuvert(!ouvert)}
            >
              {ouvert ? (
                <ChevronDown className="size-4" />
              ) : (
                <ChevronRight className="size-4" />
              )}
              Paramètres de la méthode
            </button>
            {ouvert && (
              <div className="border-t border-bordure p-4">
                <Editeur
                  key={JSON.stringify(config.parametres)}
                  parametres={config.parametres}
                  defaut={
                    ev.catalogue.find((m) => m.methode_id === r.methode_id)
                      ?.parametres_defaut ?? {}
                  }
                  resultat={r}
                  enCours={enregistrer.isPending}
                  onEnregistrer={sauver}
                />
                {enregistrer.isError && (
                  <p className="mt-2 flex items-center gap-1.5 text-sm text-critique">
                    <AlertTriangle className="size-4" aria-hidden />{" "}
                    {enregistrer.error.message}
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function TableauResultat({ t }: { t: Tableau }) {
  return (
    <section aria-label={t.titre} className="overflow-x-auto">
      <h3 className="mb-1 text-xs font-semibold text-attenue uppercase">
        {t.titre}
      </h3>
      <table className="w-full text-sm">
        <thead className="border-b border-bordure text-xs text-attenue">
          <tr>
            <th className="py-1.5 pr-3 text-left font-medium" />
            {t.colonnes.map((c) => (
              <th
                key={c}
                className="chiffres px-2 py-1.5 text-right font-medium"
              >
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {t.lignes.map((l, i) => (
            <tr
              key={i}
              className={cn(
                "border-b border-bordure last:border-0",
                l.total && "font-semibold text-primaire",
              )}
            >
              <td className="py-1.5 pr-3">
                {l.libelle}
                {l.detail && (
                  <span className="block text-xs font-normal text-attenue">
                    {l.detail}
                  </span>
                )}
              </td>
              {l.valeurs.map((v, j) => (
                <td key={j} className="chiffres px-2 py-1.5 text-right">
                  {v === null ? "" : formatUnite(v, t.unites?.[j] ?? t.unite)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {t.note && <p className="mt-1 text-xs text-attenue">{t.note}</p>}
    </section>
  );
}

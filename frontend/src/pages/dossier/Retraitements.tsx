import { AlertTriangle, CheckCircle2, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useAnalyse, useMutationsAnalyse, useRetraitements } from "@/api/analyse";
import type {
  Calcul,
  CategorieRetraitement,
  ElementBilan,
  NiveauRetraitement,
  PointBfr,
  PontExercice,
  Retraitement,
  SyntheseNormative,
} from "@/api/types";
import { DetailCalcul, Infobulle } from "@/components/Infobulle";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatDate, formatMontant, formatNombre, formatTaux, lireSaisieMontant } from "@/lib/format";
import { cn } from "@/lib/utils";

const CATEGORIES: Record<CategorieRetraitement, string> = {
  remuneration_dirigeant: "Rémunération du dirigeant",
  avantages_nature: "Avantages de toute nature, frais privés",
  loyers_parties_liees: "Loyers à des parties liées",
  non_recurrent: "Élément non récurrent",
  hors_exploitation: "Actif hors exploitation",
  bfr_normatif: "BFR normatif",
  dette_assimilee: "Dette assimilée",
  impot_normatif: "Impôt",
  autre: "Autre",
};
const NIVEAUX: Record<NiveauRetraitement, string> = {
  exploitation: "Exploitation (EBITDA)",
  amortissements: "Amortissements (EBIT)",
  financier: "Financier (résultat net)",
  bilan: "Bilan (dette nette, hors exploitation, BFR)",
};
const BILAN: CategorieRetraitement[] = ["hors_exploitation", "bfr_normatif", "dette_assimilee"];

export function Retraitements() {
  const did = Number(useParams().id);
  const { data: analyse, isLoading } = useAnalyse(did);
  const { data: retraitements } = useRetraitements(did);
  const [prerempli, setPrerempli] = useState<Partial<Retraitement> | null>(null);
  if (isLoading) return <p className="text-attenue">Calcul…</p>;
  const n = analyse?.normatif;
  if (!analyse || !n || n.ponts.length === 0)
    return (
      <Card>
        <CardContent className="py-10 text-center text-attenue">Importez d'abord des comptes annuels.</CardContent>
      </Card>
    );
  const dates = analyse.exercices.map((e) => e.date_cloture);
  return (
    <div className="space-y-4">
      <Pont ponts={n.ponts} />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Bilan
          synthese={n}
          surPiste={(el) =>
            setPrerempli({ categorie: "hors_exploitation", libelle: el.libelle, montant: el.montant ?? "", code_bnb: el.code_bnb })
          }
          surSaisieBfr={() => {
            setPrerempli({ categorie: "bfr_normatif", libelle: "BFR normatif retenu", montant: "" });
            document.getElementById("rt-montant")?.scrollIntoView?.({ block: "center" });
          }}
        />
        <div className="space-y-4">
          <ControleBfr synthese={n} />
          <RegimeImpot did={did} pme={n.taux_impot.regime_pme} />
        </div>
      </div>
      <FormulaireRetraitement key={JSON.stringify(prerempli)} did={did} dates={dates} prerempli={prerempli} />
      <ListeRetraitements did={did} retraitements={retraitements ?? []} />
    </div>
  );
}

function Cellule({ calcul, gras }: { calcul: Calcul; gras?: boolean }) {
  return (
    <td className={cn("chiffres px-3 py-1.5 text-right", gras && "font-semibold text-primaire")}>
      <Infobulle contenu={<DetailCalcul calcul={calcul} />}>{formatMontant(calcul.valeur, 0)}</Infobulle>
    </td>
  );
}

function Pont({ ponts }: { ponts: PontExercice[] }) {
  // Lignes d'ajustement : une par libellé (automatique ou retraitement), montant par exercice
  const cles = new Map<string, { libelle: string; automatique: boolean; niveau: NiveauRetraitement }>();
  for (const p of ponts)
    for (const l of p.lignes) cles.set(`${l.niveau}|${l.libelle}`, { libelle: l.libelle, automatique: l.automatique, niveau: l.niveau });
  const ajustements = (niveaux: NiveauRetraitement[]) =>
    [...cles.entries()].filter(([, v]) => niveaux.includes(v.niveau));
  const ligneAjustement = ([cle, v]: [string, { libelle: string; automatique: boolean }]) => (
    <tr key={cle} className="border-b border-bordure text-attenue">
      <td className="py-1.5 pr-3 pl-8">
        {v.libelle} {v.automatique ? <Badge>auto</Badge> : <Badge ton="attention">retraitement</Badge>}
      </td>
      {ponts.map((p) => {
        const l = p.lignes.find((x) => `${x.niveau}|${x.libelle}` === cle);
        return (
          <td key={p.date_cloture} className="chiffres px-3 py-1.5 text-right" title={l?.justification ?? undefined}>
            {l ? formatMontant(l.montant, 0) : ""}
          </td>
        );
      })}
    </tr>
  );
  const total = (libelle: string, f: (p: PontExercice) => Calcul, gras = false) => (
    <tr className={cn("border-b border-bordure", gras && "bg-primaire-clair/40")}>
      <td className={cn("px-5 py-1.5", gras && "font-semibold text-primaire")}>{libelle}</td>
      {ponts.map((p) => (
        <Cellule key={p.date_cloture} calcul={f(p)} gras={gras} />
      ))}
    </tr>
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle>Pont comptable → normatif</CardTitle>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="border-b border-bordure text-xs text-attenue">
            <tr>
              <th className="px-5 py-2 text-left font-medium">Rubrique</th>
              {ponts.map((p) => (
                <th key={p.date_cloture} className="chiffres px-3 py-2 text-right font-medium">
                  {formatDate(p.date_cloture)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {total("EBITDA comptable", (p) => p.ebitda_comptable)}
            {ajustements(["exploitation"]).map(ligneAjustement)}
            {total("EBITDA normatif", (p) => p.ebitda_normatif, true)}
            {total("Amortissements, réductions de valeur, provisions", (p) => p.amortissements_et_provisions)}
            {ajustements(["amortissements"]).map(ligneAjustement)}
            {total("EBIT normatif", (p) => p.ebit_normatif, true)}
            {total("Résultat financier normatif (75 − 65)", (p) => p.resultat_financier_normatif)}
            {ajustements(["financier"]).map(ligneAjustement)}
            {total("Résultat avant impôt normatif", (p) => p.resultat_avant_impot_normatif)}
            {total("Impôt normatif", (p) => p.impot_normatif)}
            {total("Résultat net normatif", (p) => p.resultat_net_normatif, true)}
            {total("Investissements (annexe)", (p) => p.capex)}
            {total("Variation du BFR", (p) => p.variation_bfr)}
            {total("FCF normatif", (p) => p.fcf_normatif, true)}
          </tbody>
        </table>
        <p className="px-5 py-2 text-xs text-attenue">
          Les lignes « auto » excluent les éléments non récurrents publiés (76A/66A ; 76B/66B pour le financier). Survolez un
          montant pour sa formule et ses entrées.
        </p>
      </CardContent>
    </Card>
  );
}

function Bilan({
  synthese: s,
  surPiste,
  surSaisieBfr,
}: {
  synthese: SyntheseNormative;
  surPiste: (el: ElementBilan) => void;
  surSaisieBfr: () => void;
}) {
  const ligne = (libelle: string, c: Calcul | null, gras = false) => (
    <div className={cn("flex justify-between py-1", gras && "font-semibold text-primaire")}>
      <span>{libelle}</span>
      <span className="chiffres">
        {c ? <Infobulle contenu={<DetailCalcul calcul={c} />}>{formatMontant(c.valeur, 0)}</Infobulle> : "—"}
      </span>
    </div>
  );
  const elements = (els: ElementBilan[]) =>
    els.map((d, i) => (
      <div key={i} className="flex justify-between py-0.5 pl-4 text-attenue">
        <span>
          {d.libelle} {d.code_bnb && <span className="text-xs">({d.code_bnb})</span>}
        </span>
        <span className="chiffres">{formatMontant(d.montant, 0)}</span>
      </div>
    ));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Bilan normatif au {formatDate(s.date_reference)}</CardTitle>
      </CardHeader>
      <CardContent className="text-sm">
        {ligne("Dette financière nette", s.dette_financiere_nette)}
        <p className="pt-1 text-xs text-attenue">Dettes assimilées</p>
        {elements(s.dettes_assimilees)}
        {ligne("Dette nette ajustée", s.dette_nette_ajustee, true)}
        <p className="pt-2 text-xs text-attenue">Actifs hors exploitation retenus</p>
        {elements(s.actifs_hors_exploitation)}
        {ligne("Total hors exploitation", s.total_hors_exploitation, true)}
        {s.pistes_hors_exploitation.length > 0 && (
          <div className="mt-1 rounded-md bg-fond p-2 text-xs">
            <p className="text-attenue">Pistes à examiner (non retenues automatiquement) :</p>
            {s.pistes_hors_exploitation.map((p) => (
              <button
                key={p.code_bnb}
                type="button"
                className="mt-1 flex w-full justify-between text-left hover:text-primaire"
                onClick={() => surPiste(p)}
              >
                <span>
                  + {p.libelle} ({p.code_bnb})
                </span>
                <span className="chiffres">{formatMontant(p.montant, 0)}</span>
              </button>
            ))}
          </div>
        )}
        <div className="mt-2 border-t border-bordure pt-2">
          {ligne("BFR d'exploitation", s.bfr)}
          {s.bfr_saisie_requise ? (
            <div className="my-1 rounded-md border border-critique/40 bg-critique/5 p-2">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 font-medium text-critique">
                  <AlertTriangle className="size-4" aria-hidden /> BFR normatif : saisie requise
                </span>
                <Button taille="petit" variant="secondaire" onClick={surSaisieBfr}>
                  Saisir
                </Button>
              </div>
              <p className="mt-1 text-xs text-attenue">
                Le BFR du dernier exercice s'écarte trop de son historique, qui n'est donc pas représentatif.
                Proposition mécanique, à titre indicatif : {formatMontant(s.bfr_proposition, 0)}.
              </p>
            </div>
          ) : (
            ligne("BFR normatif", s.bfr_normatif)
          )}
          {ligne("Écart de BFR", s.ecart_bfr, true)}
        </div>
      </CardContent>
    </Card>
  );
}

function ControleBfr({ synthese: s }: { synthese: SyntheseNormative }) {
  if (s.bfr_historique.length === 0) return null;
  const ref = s.bfr_reference_jours;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Contrôle du BFR</CardTitle>
      </CardHeader>
      <CardContent className="p-0 text-sm">
        <table className="w-full">
          <thead className="border-b border-bordure text-xs text-attenue">
            <tr>
              <th className="px-5 py-2 text-left font-medium">Exercice</th>
              <th className="px-3 py-2 text-right font-medium">BFR</th>
              <th className="px-3 py-2 text-right font-medium">Jours d'activité</th>
              <th className="px-3 py-2 text-right font-medium">Écart</th>
              <th className="w-10 px-3 py-2" aria-label="Statut" />
            </tr>
          </thead>
          <tbody>
            {s.bfr_historique.map((p: PointBfr) => (
              <tr key={p.date_cloture} className={cn("border-b border-bordure", p.anomalie && "bg-attention/10")}>
                <td className="chiffres px-5 py-1.5">{formatDate(p.date_cloture)}</td>
                <td className="chiffres px-3 py-1.5 text-right">{formatMontant(p.bfr, 0)}</td>
                <td className="chiffres px-3 py-1.5 text-right">{p.jours === null ? "—" : `${formatNombre(p.jours, 0)} j`}</td>
                <td className="chiffres px-3 py-1.5 text-right">{p.ecart_relatif === null ? "—" : formatTaux(p.ecart_relatif, 0)}</td>
                <td className="px-3 py-1.5">
                  {p.ecart_relatif === null ? null : p.anomalie ? (
                    <AlertTriangle className="size-4 text-attention" aria-label="anomalie" />
                  ) : (
                    <CheckCircle2 className="size-4 text-succes" aria-label="conforme à l'historique" />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="px-5 py-2 text-xs text-attenue">
          Référence :{" "}
          {ref ? (
            <Infobulle contenu={<DetailCalcul calcul={ref} />}>
              <span className="chiffres border-b border-dotted border-attenue">
                {ref.valeur === null ? "—" : `${formatNombre(ref.valeur, 0)} j`}
              </span>
            </Infobulle>
          ) : (
            "—"
          )}{" "}
          (médiane historique). Un exercice est signalé au-delà de {formatTaux(s.seuil_anomalie_bfr, 0)} d'écart ; si c'est le
          dernier, le BFR normatif doit être saisi.
        </p>
      </CardContent>
    </Card>
  );
}

function RegimeImpot({ did, pme }: { did: number; pme: boolean }) {
  const { hypothese } = useMutationsAnalyse(did);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Impôt normatif</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        <p>Taux normal de l'ISOC (25 %) par défaut.</p>
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            checked={pme}
            onChange={(e) =>
              hypothese.mutate(
                e.target.checked
                  ? { cle: "isoc_regime_pme", valeur: "1", source: "Conditions du taux réduit vérifiées par l'analyste" }
                  : { cle: "isoc_regime_pme", retablir: true },
              )
            }
          />
          <span>
            Appliquer le taux réduit PME (20 % sur la première tranche de 100.000 €).
            <span className="block text-xs text-attenue">
              À cocher seulement si les conditions de l'art. 215 CIR 92 sont remplies : petite société (art. 1:24 CSA),
              rémunération d'au moins un dirigeant ≥ 45.000 € (ou égale au résultat imposable), pas de cas d'exclusion.
            </span>
          </span>
        </label>
      </CardContent>
    </Card>
  );
}

function FormulaireRetraitement({
  did,
  dates,
  prerempli,
}: {
  did: number;
  dates: string[];
  prerempli: Partial<Retraitement> | null;
}) {
  const { creer } = useMutationsAnalyse(did);
  const [exercice, setExercice] = useState(dates.at(-1) ?? "");
  const [categorie, setCategorie] = useState<CategorieRetraitement>(prerempli?.categorie ?? "remuneration_dirigeant");
  const [niveau, setNiveau] = useState<NiveauRetraitement | "">("");
  const [libelle, setLibelle] = useState(prerempli?.libelle ?? "");
  const [montant, setMontant] = useState(prerempli?.montant ?? "");
  const [fiscal, setFiscal] = useState(true);
  const [justification, setJustification] = useState("");
  const valeur = lireSaisieMontant(montant);
  const valide = libelle.trim() && justification.trim() && typeof valeur === "string" && exercice;
  const bilan = BILAN.includes(categorie);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Ajouter un retraitement</CardTitle>
      </CardHeader>
      <CardContent>
        <form
          className="grid grid-cols-1 gap-3 md:grid-cols-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!valide || typeof valeur !== "string") return;
            creer.mutate(
              {
                id: null,
                exercice,
                categorie,
                niveau: niveau || null,
                libelle: libelle.trim(),
                code_bnb: prerempli?.code_bnb ?? null,
                montant: valeur,
                impact_fiscal: fiscal,
                justification: justification.trim(),
              },
              {
                onSuccess: () => {
                  setLibelle("");
                  setMontant("");
                  setJustification("");
                },
              },
            );
          }}
        >
          <div>
            <Label htmlFor="rt-exercice">Exercice</Label>
            <Select id="rt-exercice" value={exercice} onChange={(e) => setExercice(e.target.value)}>
              {dates.map((d) => (
                <option key={d} value={d}>
                  {formatDate(d)}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="rt-categorie">Catégorie</Label>
            <Select id="rt-categorie" value={categorie} onChange={(e) => setCategorie(e.target.value as CategorieRetraitement)}>
              {Object.entries(CATEGORIES).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="rt-niveau">Niveau</Label>
            <Select id="rt-niveau" value={niveau} onChange={(e) => setNiveau(e.target.value as NiveauRetraitement | "")}>
              <option value="">Par défaut de la catégorie</option>
              {Object.entries(NIVEAUX).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="rt-montant">{bilan ? "Montant (valeur de l'élément)" : "Effet sur le résultat (+ / −)"}</Label>
            <Input
              id="rt-montant"
              className="chiffres text-right"
              value={montant}
              aria-invalid={montant !== "" && valeur === undefined}
              onChange={(e) => setMontant(e.target.value)}
              placeholder="60.000"
            />
          </div>
          <div className="md:col-span-2">
            <Label htmlFor="rt-libelle">Libellé</Label>
            <Input id="rt-libelle" value={libelle} onChange={(e) => setLibelle(e.target.value)} />
          </div>
          <div className="md:col-span-2">
            <Label htmlFor="rt-justification">Justification (obligatoire)</Label>
            <Input id="rt-justification" value={justification} onChange={(e) => setJustification(e.target.value)} />
          </div>
          <label className="flex items-center gap-2 text-sm md:col-span-3">
            <input type="checkbox" checked={fiscal} onChange={(e) => setFiscal(e.target.checked)} />
            Impact fiscal (l'ajustement modifie la base de l'impôt normatif)
          </label>
          <div className="flex justify-end">
            <Button type="submit" disabled={!valide || creer.isPending}>
              <Plus className="size-4" /> Ajouter
            </Button>
          </div>
          {creer.isError && <p className="text-sm text-critique md:col-span-4">{creer.error.message}</p>}
        </form>
      </CardContent>
    </Card>
  );
}

function ListeRetraitements({ did, retraitements }: { did: number; retraitements: Retraitement[] }) {
  const { supprimer } = useMutationsAnalyse(did);
  if (retraitements.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Retraitements saisis</CardTitle>
      </CardHeader>
      <CardContent className="p-0">
        <table className="w-full text-sm">
          <tbody>
            {retraitements.map((r) => (
              <tr key={r.id} className="border-b border-bordure last:border-0">
                <td className="chiffres px-5 py-2 text-attenue">{formatDate(r.exercice)}</td>
                <td className="px-3 py-2">
                  <span className="font-medium">{r.libelle}</span>
                  <span className="block text-xs text-attenue">
                    {CATEGORIES[r.categorie]} · {r.justification}
                    {!r.impact_fiscal && " · sans impact fiscal"}
                  </span>
                </td>
                <td className="chiffres px-3 py-2 text-right">{formatMontant(r.montant, 0)}</td>
                <td className="w-12 px-3 py-2">
                  <Button
                    variant="fantome"
                    taille="petit"
                    aria-label={`Supprimer ${r.libelle}`}
                    onClick={() => r.id && supprimer.mutate(r.id)}
                  >
                    <Trash2 className="size-3.5" />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

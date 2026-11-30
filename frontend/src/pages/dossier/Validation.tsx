import { CheckCircle2, Lock, LockOpen, Pencil, XCircle } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useExercices, useImports, useValidation } from "@/api/imports";
import type { ExerciceVue, LigneVue } from "@/api/types";
import { VisionneusePdf } from "@/components/VisionneusePdf";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatDate, formatMontant, formatTaux, lireSaisieMontant } from "@/lib/format";
import { groupeSection, libelleSchema, libelleSource } from "@/lib/sources";
import { cn } from "@/lib/utils";

export function Validation() {
  const did = Number(useParams().id);
  const { data: exercices, isLoading } = useExercices(did);
  const { data: fichiers } = useImports(did);
  const [choix, setChoix] = useState<string | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const [pageAffichee, setPageAffichee] = useState<number | null>(null);
  const [douteusesSeules, setDouteusesSeules] = useState(false);
  const [recherche, setRecherche] = useState("");

  const tries = useMemo(
    () => [...(exercices ?? [])].sort((a, b) => b.date_cloture.localeCompare(a.date_cloture)),
    [exercices],
  );
  const ex = tries.find((e) => e.date_cloture === choix) ?? tries[0];
  if (isLoading) return <p className="text-attenue">Chargement…</p>;
  if (!ex)
    return (
      <Card>
        <CardContent className="py-10 text-center text-attenue">
          Aucun exercice. Commencez par l'étape{" "}
          <Link className="text-primaire underline" to="../import" relative="path">
            Import
          </Link>
          .
        </CardContent>
      </Card>
    );

  const ligne = ex.lignes.find((l) => l.code === code) ?? null;
  // Fichier PDF à afficher : celui de la ligne sélectionnée, sinon celui de l'exercice
  const pdfs = (fichiers ?? []).filter((f) => f.format === "pdf");
  const pdfLigne = ligne?.source.page ? pdfs.find((f) => f.nom === ligne.source.fichier) : undefined;
  const pdf = pdfLigne ?? pdfs.find((f) => f.id === ex.fichier_id);
  const page = pageAffichee ?? ligne?.source.page ?? 1;

  const filtre = recherche.trim().toLowerCase();
  const visibles = ex.lignes.filter(
    (l) =>
      (!douteusesSeules || l.douteuse) &&
      (!filtre || l.code.includes(filtre) || (l.libelle ?? "").toLowerCase().includes(filtre)),
  );
  const groupes = new Map<string, LigneVue[]>();
  for (const l of visibles) {
    const g = groupeSection(l.section);
    groupes.set(g, [...(groupes.get(g) ?? []), l]);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {tries.map((e) => (
          <Button
            key={e.date_cloture}
            variant={e.date_cloture === ex.date_cloture ? "primaire" : "secondaire"}
            taille="petit"
            onClick={() => {
              setChoix(e.date_cloture);
              setCode(null);
              setPageAffichee(null);
            }}
          >
            {e.verrouille && <Lock className="size-3" />}
            {formatDate(e.date_cloture)}
            {e.comparatif && " *"}
          </Button>
        ))}
      </div>
      <EnteteExercice did={did} ex={ex} />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card className="min-w-0">
          <CardHeader className="flex items-center gap-3">
            <Input
              placeholder="Filtrer par code ou libellé…"
              value={recherche}
              onChange={(e) => setRecherche(e.target.value)}
              aria-label="Filtrer les lignes"
              className="h-8 max-w-xs"
            />
            <label className="flex items-center gap-1.5 text-xs text-attenue">
              <input type="checkbox" checked={douteusesSeules} onChange={(e) => setDouteusesSeules(e.target.checked)} />
              Valeurs à vérifier seulement
            </label>
          </CardHeader>
          <CardContent className="max-h-[70vh] overflow-y-auto p-0">
            <table className="w-full text-sm">
              <tbody>
                {[...groupes.entries()].map(([groupe, lignes]) => (
                  <Groupe
                    key={groupe}
                    titre={groupe}
                    lignes={lignes}
                    selection={code}
                    verrouille={ex.verrouille}
                    did={did}
                    date={ex.date_cloture}
                    surSelection={(c) => {
                      setCode(c);
                      setPageAffichee(null);
                    }}
                  />
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
        <Card className="min-w-0 xl:sticky xl:top-4 xl:self-start">
          {pdf ? (
            <VisionneusePdf
              fichierId={pdf.id}
              page={page}
              zone={ligne && ligne.source.page === page && pdfLigne ? ligne.source.bbox : null}
              surChangementPage={setPageAffichee}
            />
          ) : (
            <CardContent className="text-sm text-attenue">
              Source sans pages à afficher (XBRL, CSV ou Excel) : la provenance de chaque valeur est indiquée en
              survol de son badge de source.
            </CardContent>
          )}
          {ligne && <DetailSource ligne={ligne} />}
        </Card>
      </div>
    </div>
  );
}

function EnteteExercice({ did, ex }: { did: number; ex: ExerciceVue }) {
  const { verrouiller, corriger } = useValidation(did);
  const ko = ex.controles.filter((c) => !c.conforme);
  return (
    <Card>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-medium text-primaire">
            Exercice du {formatDate(ex.date_debut)} au {formatDate(ex.date_cloture)}
          </span>
          {ex.schema_comptes && <Badge>schéma {libelleSchema[ex.schema_comptes]}</Badge>}
          {ex.duree_mois !== 12 && <Badge ton="attention">{ex.duree_mois} mois : annualisé dans l'analyse</Badge>}
          {ex.comparatif && <Badge ton="attention">issu d'un comparatif</Badge>}
          <span className="text-attenue">
            Source principale : {ex.fichier_nom ?? "—"} {ex.reference_depot ? `(dépôt ${ex.reference_depot})` : ""}
          </span>
          <Button
            className="ml-auto"
            variant={ex.verrouille ? "secondaire" : "primaire"}
            taille="petit"
            onClick={() => verrouiller.mutate({ date: ex.date_cloture, etat: !ex.verrouille })}
          >
            {ex.verrouille ? <LockOpen className="size-3.5" /> : <Lock className="size-3.5" />}
            {ex.verrouille ? "Déverrouiller" : "Valider et verrouiller l'exercice"}
          </Button>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
          {ex.controles.map((c) => (
            <span key={c.id} className={cn("flex items-center gap-1", c.conforme ? "text-succes" : "text-critique")}>
              {c.conforme ? <CheckCircle2 className="size-3.5" /> : <XCircle className="size-3.5" />}
              {c.description}
              {!c.conforme && ` (écart ${formatMontant(c.ecart)})`}
            </span>
          ))}
        </div>
        {ko.length > 0 && (
          <p className="text-xs text-critique">
            {ko.length} contrôle(s) en échec : les valeurs concernées sont marquées à vérifier.
          </p>
        )}
        {ex.codes_manquants.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-attenue">Rubriques clés absentes :</span>
            {ex.codes_manquants.map((c) => (
              <SaisieManquant
                key={c}
                code={c}
                desactive={ex.verrouille}
                surSaisie={(valeur) => corriger.mutate({ date: ex.date_cloture, code: c, valeur })}
              />
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function SaisieManquant({
  code,
  desactive,
  surSaisie,
}: {
  code: string;
  desactive: boolean;
  surSaisie: (valeur: string) => void;
}) {
  const [texte, setTexte] = useState("");
  const valeur = lireSaisieMontant(texte);
  return (
    <form
      className="flex items-center gap-1"
      onSubmit={(e) => {
        e.preventDefault();
        if (typeof valeur === "string") surSaisie(valeur);
      }}
    >
      <Badge ton="attention">{code}</Badge>
      <Input
        className="h-7 w-28 text-right text-xs"
        placeholder="saisir"
        aria-label={`Saisir le code ${code}`}
        value={texte}
        disabled={desactive}
        onChange={(e) => setTexte(e.target.value)}
      />
    </form>
  );
}

function Groupe(props: {
  titre: string;
  lignes: LigneVue[];
  selection: string | null;
  verrouille: boolean;
  did: number;
  date: string;
  surSelection: (code: string) => void;
}) {
  return (
    <>
      <tr className="bg-fond">
        <th colSpan={5} className="px-4 py-1.5 text-left text-xs font-semibold tracking-wide text-primaire uppercase">
          {props.titre}
        </th>
      </tr>
      {props.lignes.map((l) => (
        <LigneValidation key={l.code} {...props} ligne={l} />
      ))}
    </>
  );
}

function LigneValidation({
  ligne: l,
  selection,
  verrouille,
  did,
  date,
  surSelection,
}: {
  ligne: LigneVue;
  selection: string | null;
  verrouille: boolean;
  did: number;
  date: string;
  surSelection: (code: string) => void;
}) {
  const { corriger } = useValidation(did);
  const [edition, setEdition] = useState(false);
  const [texte, setTexte] = useState("");
  const saisie = lireSaisieMontant(texte);
  const valider = () => {
    if (saisie === undefined) return;
    corriger.mutate({ date, code: l.code, valeur: saisie }, { onSuccess: () => setEdition(false) });
  };
  return (
    <tr
      onClick={() => surSelection(l.code)}
      className={cn(
        "cursor-pointer border-b border-bordure",
        l.code === selection ? "bg-primaire-clair" : l.douteuse ? "bg-attention/10" : "hover:bg-fond",
      )}
    >
      <td className="chiffres w-20 px-4 py-1.5 text-xs text-attenue">{l.code}</td>
      <td className="px-2 py-1.5">{l.libelle ?? "—"}</td>
      <td className="chiffres w-40 px-2 py-1.5 text-right">
        {edition ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              valider();
            }}
          >
            <Input
              autoFocus
              className={cn("h-7 text-right", saisie === undefined && "border-critique")}
              value={texte}
              aria-label={`Nouvelle valeur du code ${l.code}`}
              onChange={(e) => setTexte(e.target.value)}
              onKeyDown={(e) => e.key === "Escape" && setEdition(false)}
              onClick={(e) => e.stopPropagation()}
            />
          </form>
        ) : (
          <span title={l.valeur_origine ? `Valeur d'origine : ${formatMontant(l.valeur_origine)}` : undefined}>
            {formatMontant(l.valeur)}
          </span>
        )}
      </td>
      <td className="w-36 px-2 py-1.5 text-right">
        <span className="inline-flex items-center gap-1">
          {l.statut !== "extrait" && <Badge ton="attention">{l.statut === "corrige" ? "corrigé" : "saisi"}</Badge>}
          <Badge ton={l.douteuse ? "attention" : "neutre"} title={`${l.source.detail ?? ""} — confiance ${formatTaux(l.confiance, 0)}`}>
            {libelleSource(l.source)}
          </Badge>
        </span>
      </td>
      <td className="w-10 pr-3">
        {!verrouille && !edition && (
          <Button
            variant="fantome"
            taille="petit"
            aria-label={`Corriger le code ${l.code}`}
            onClick={(e) => {
              e.stopPropagation();
              setTexte(l.valeur ?? "");
              setEdition(true);
            }}
          >
            <Pencil className="size-3.5" />
          </Button>
        )}
      </td>
    </tr>
  );
}

function DetailSource({ ligne: l }: { ligne: LigneVue }) {
  return (
    <div className="space-y-1 border-t border-bordure px-4 py-3 text-xs">
      <p className="font-medium text-primaire">
        {l.code} — {l.libelle ?? "code hors référentiel"}
      </p>
      <p>
        Valeur : <span className="chiffres">{formatMontant(l.valeur)}</span>
        {l.valeur_origine && <> (extraite : {formatMontant(l.valeur_origine)})</>}
      </p>
      <p className="text-attenue">
        Source : {libelleSource(l.source)} · {l.source.fichier ?? "saisie manuelle"} · confiance {formatTaux(l.confiance, 0)}
        {l.source.precision === "1" && " · montant publié arrondi à l'euro"}
      </p>
      {l.source.texte_brut && <p className="text-attenue">Texte lu : « {l.source.texte_brut} »</p>}
      {l.source.detail && <p className="text-attenue">{l.source.detail}</p>}
    </div>
  );
}

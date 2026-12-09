import { FileUp, Loader2, Trash2 } from "lucide-react";
import { type DragEvent, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAnalyse } from "@/api/analyse";
import {
  useExercices,
  useImporter,
  useImports,
  useSupprimerImport,
} from "@/api/imports";
import type {
  RapportImport,
  ResultatImports,
  SuppressionImport,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { TableauDeBord } from "@/components/TableauDeBord";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatBce, formatDate, formatMontant, VIDE } from "@/lib/format";
import { DonneesManquantes } from "@/components/DonneesManquantes";
import { ProfilPatrimonial } from "@/components/ProfilPatrimonial";
import {
  CHIFFRES_CLES,
  libelleAction,
  libelleFormat,
  libelleSchema,
  libelleSource,
  tonNiveau,
} from "@/lib/sources";
import { cn } from "@/lib/utils";

const FORMATS_ACCEPTES = ".pdf,.xbrl,.xml,.csv,.txt,.xlsx";

export function Import() {
  const did = Number(useParams().id);
  const importer = useImporter(did);
  const imports = useImports(did);
  const analyse = useAnalyse(did);
  const [resultat, setResultat] = useState<ResultatImports | null>(null);
  const supprimer = useSupprimerImport(did);
  const [suppression, setSuppression] = useState<SuppressionImport | null>(
    null,
  );
  const retirer = (id: number, nom: string) => {
    if (
      window.confirm(
        `Supprimer « ${nom} » de l'analyse ? Le fichier et ses données sont retirés ; les exercices sont ` +
          "reconstitués à partir des autres fichiers (vos corrections manuelles sont conservées).",
      )
    )
      supprimer.mutate(id, {
        onSuccess: (r) => {
          setSuppression(r);
          setResultat(null);
        },
      });
  };
  const [survol, setSurvol] = useState(false);
  const champ = useRef<HTMLInputElement>(null);

  const envoyer = (fichiers: FileList | null) => {
    if (!fichiers?.length) return;
    importer.mutate(Array.from(fichiers), { onSuccess: setResultat });
  };
  const deposer = (e: DragEvent) => {
    e.preventDefault();
    setSurvol(false);
    envoyer(e.dataTransfer.files);
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardContent>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setSurvol(true);
            }}
            onDragLeave={() => setSurvol(false)}
            onDrop={deposer}
            className={cn(
              "flex flex-col items-center justify-center gap-2 rounded-md border-2 border-dashed px-6 py-10 text-center",
              survol ? "border-primaire bg-primaire-clair" : "border-bordure",
            )}
          >
            {importer.isPending ? (
              <Loader2 className="size-8 animate-spin text-primaire" />
            ) : (
              <FileUp className="size-8 text-attenue" />
            )}
            <p className="font-medium text-primaire">
              {importer.isPending
                ? "Extraction en cours…"
                : "Déposez les comptes annuels ici"}
            </p>
            <p className="text-xs text-attenue">
              XBRL ou CSV de consult.cbso.nbb.be (le plus fiable), PDF BNB,
              export Excel multi-exercices. Un dépôt donne l'exercice et son
              comparatif : 3 dépôts couvrent 5 à 6 exercices. Exercice non
              encore déposé ou rubriques manquantes : balance comptable PCMN
              (Excel ou CSV, période dans l'en-tête ou le nom du fichier), ou
              compte de résultats et bilan détaillés en PDF d'un logiciel
              comptable (comptes à 6 chiffres) ; ils complètent l'exercice sans
              remplacer les montants d'un dépôt BNB.
            </p>
            <input
              ref={champ}
              type="file"
              multiple
              accept={FORMATS_ACCEPTES}
              className="hidden"
              aria-label="Choisir des fichiers"
              onChange={(e) => envoyer(e.target.files)}
            />
            <Button
              variant="secondaire"
              taille="petit"
              onClick={() => champ.current?.click()}
            >
              Choisir des fichiers
            </Button>
          </div>
          {importer.isError && (
            <p className="mt-3 text-sm text-critique">
              {importer.error.message}
            </p>
          )}
        </CardContent>
      </Card>

      {resultat && <ResultatDernierImport resultat={resultat} />}
      <ProfilPatrimonial did={did} profil={analyse.data?.patrimoine} />
      {analyse.data?.donnees_manquantes && (
        <DonneesManquantes
          did={did}
          elements={analyse.data.donnees_manquantes}
        />
      )}
      {analyse.data && analyse.data.exercices.length > 0 && (
        <TableauDeBord analyse={analyse.data} />
      )}
      <ChiffresCles did={did} />

      {imports.data && imports.data.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Fichiers importés</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            {suppression && (
              <div
                role="status"
                className="border-b border-bordure px-5 py-3 text-sm"
              >
                « {suppression.fichier} » supprimé de l'analyse.
                {suppression.exercices_recalcules.length > 0 &&
                  ` Exercice(s) reconstitué(s) : ${suppression.exercices_recalcules.map(formatDate).join(", ")}.`}
                {suppression.exercices_supprimes.length > 0 &&
                  ` Exercice(s) sans autre source, supprimé(s) : ${suppression.exercices_supprimes.map(formatDate).join(", ")}.`}
                {suppression.alertes.map((a, i) => (
                  <p key={i} className="text-critique">
                    {a.message}
                  </p>
                ))}
              </div>
            )}
            {supprimer.isError && (
              <p className="border-b border-bordure px-5 py-3 text-sm text-critique">
                {supprimer.error.message}
              </p>
            )}
            <table className="w-full text-sm">
              <tbody>
                {imports.data.map((f) => (
                  <tr
                    key={f.id}
                    className="border-b border-bordure last:border-0"
                  >
                    <td className="px-5 py-2">{f.nom}</td>
                    <td className="px-3 py-2">
                      <Badge>{libelleFormat(f.format)}</Badge>
                    </td>
                    <td className="px-3 py-2 text-attenue">
                      {f.rapport?.metadonnees.reference ?? VIDE}
                    </td>
                    <td className="chiffres px-3 py-2 text-attenue">
                      {formatDate(f.importe_le)}
                    </td>
                    <td className="px-5 py-2 text-right whitespace-nowrap">
                      <a
                        className="text-primaire underline"
                        href={`/api/imports/${f.id}/fichier`}
                      >
                        Télécharger
                      </a>
                      <Button
                        variant="secondaire"
                        taille="petit"
                        className="ml-3"
                        aria-label={`Supprimer ${f.nom} de l'analyse`}
                        disabled={supprimer.isPending}
                        onClick={() => retirer(f.id, f.nom)}
                      >
                        <Trash2 className="size-3.5" aria-hidden /> Supprimer
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function ResultatDernierImport({ resultat }: { resultat: ResultatImports }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Résultat de l'import</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {resultat.erreurs.map((e) => (
          <div
            key={e.nom}
            className="rounded-md border border-critique/40 bg-critique/5 p-3 text-sm"
          >
            <span className="font-medium">{e.nom}</span> — {e.erreur}
          </div>
        ))}
        {resultat.rapports.map((r) => (
          <RapportFichier key={r.fichier_id} rapport={r} />
        ))}
        {resultat.rapports.length > 0 && (
          <Link
            to="../validation"
            relative="path"
            className="text-sm font-medium text-primaire underline"
          >
            Passer à la validation des valeurs →
          </Link>
        )}
      </CardContent>
    </Card>
  );
}

function RapportFichier({ rapport: r }: { rapport: RapportImport }) {
  const md = r.metadonnees;
  return (
    <div className="rounded-md border border-bordure p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{r.nom}</span>
        <Badge>{libelleFormat(r.format)}</Badge>
        {r.deja_importe && <Badge ton="attention">déjà importé</Badge>}
        {md.schema_comptes && (
          <Badge>schéma {libelleSchema[md.schema_comptes]}</Badge>
        )}
        <span className="text-attenue">
          {md.denomination ?? VIDE} · BCE {formatBce(md.bce)}{" "}
          {md.reference ? `· dépôt ${md.reference}` : ""}
        </span>
      </div>
      <ul className="mt-2 space-y-0.5">
        {r.exercices.map((e) => (
          <li key={`${e.date_cloture}-${e.comparatif}`} className="chiffres">
            Exercice clôturé le {formatDate(e.date_cloture)}
            {e.comparatif ? " (colonne « exercice précédent »)" : ""} :{" "}
            {libelleAction[e.action]} — {e.lignes} valeur(s)
            {e.duree_mois && e.duree_mois !== 12
              ? ` · ${e.duree_mois} mois`
              : ""}
          </li>
        ))}
      </ul>
      {r.alertes.length > 0 && (
        <ul className="mt-2 space-y-1">
          {r.alertes.map((a, i) => (
            <li key={i} className="flex gap-2">
              <Badge ton={tonNiveau[a.niveau]}>{a.niveau}</Badge>
              <span>{a.message}</span>
            </li>
          ))}
        </ul>
      )}
      {Object.entries(r.ecarts_comparatifs).map(([date, ecarts]) => (
        <table key={date} className="mt-2 w-full text-xs">
          <caption className="py-1 text-left text-attenue">
            Écarts avec le comparatif — {formatDate(date)}
          </caption>
          <thead className="text-attenue">
            <tr>
              <th className="text-left">Code</th>
              <th className="text-right">Dépôt de l'exercice</th>
              <th className="text-right">Comparatif suivant</th>
              <th className="text-right">Écart</th>
            </tr>
          </thead>
          <tbody className="chiffres">
            {ecarts.map((x) => (
              <tr key={x.code}>
                <td>{x.code}</td>
                <td className="text-right">
                  {formatMontant(x.valeur_depot_precedent)}
                </td>
                <td className="text-right">
                  {formatMontant(x.valeur_comparatif)}
                </td>
                <td className="text-right">{formatMontant(x.ecart)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </div>
  );
}

function ChiffresCles({ did }: { did: number }) {
  const { data } = useExercices(did);
  if (!data?.length) return null;
  const exercices = [...data].sort((a, b) =>
    b.date_cloture.localeCompare(a.date_cloture),
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle>Chiffres clés publiés</CardTitle>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="border-b border-bordure text-xs text-attenue">
            <tr>
              <th className="px-5 py-2 text-left font-medium">Rubrique</th>
              {exercices.map((e) => (
                <th
                  key={e.date_cloture}
                  className="chiffres px-3 py-2 text-right font-medium"
                >
                  {formatDate(e.date_cloture)}
                  {e.comparatif && <span title="issu d'un comparatif"> *</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {CHIFFRES_CLES.map((c) => (
              <tr
                key={c.code}
                className="border-b border-bordure last:border-0"
              >
                <td className="px-5 py-2">
                  {c.libelle}{" "}
                  <span className="text-xs text-attenue">({c.code})</span>
                </td>
                {exercices.map((e) => {
                  const l = e.lignes.find((x) => x.code === c.code);
                  return (
                    <td
                      key={e.date_cloture}
                      className="chiffres px-3 py-2 text-right"
                      title={l ? libelleSource(l.source) : "non publié"}
                    >
                      {formatMontant(l?.valeur, 0)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        <p className="px-5 py-2 text-xs text-attenue">
          « — » : rubrique non publiée (jamais remplacée par 0). * exercice
          reconstitué depuis la colonne « exercice précédent » d'un dépôt
          ultérieur.
        </p>
      </CardContent>
    </Card>
  );
}

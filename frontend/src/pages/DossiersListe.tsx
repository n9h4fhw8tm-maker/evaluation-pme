import {
  Archive,
  ArchiveRestore,
  ArrowLeft,
  Copy,
  Plus,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { useDeferredValue, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  useArchiverDossier,
  useDossiers,
  useDupliquerDossier,
  useImporterSauvegarde,
  useNombreArchives,
  useSupprimerDossier,
} from "@/api/dossiers";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { t } from "@/i18n/fr";
import { formatBce, formatDate } from "@/lib/format";

export function DossiersListe() {
  const [recherche, setRecherche] = useState("");
  const rechercheDifferee = useDeferredValue(recherche);
  const [parametres, setParametres] = useSearchParams();
  const archives = parametres.get("archives") === "1";
  const { data, isLoading, isError } = useDossiers(rechercheDifferee, archives);
  const { data: nbArchives } = useNombreArchives();
  const dupliquer = useDupliquerDossier();
  const archiver = useArchiverDossier();
  const supprimer = useSupprimerDossier();
  const basculerArchives = (afficher: boolean) =>
    setParametres(afficher ? { archives: "1" } : {});
  const naviguer = useNavigate();
  const importer = useImporterSauvegarde();
  const champ = useRef<HTMLInputElement>(null);
  const c = t.dossiers.colonnes;

  return (
    <div className="mx-auto max-w-7xl px-6 py-6">
      <div className="mb-4 flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold text-primaire">
          {archives ? t.dossiers.titreArchives : t.dossiers.titre}
        </h1>
        <div className="flex flex-wrap items-center gap-2">
          {archives ? (
            <Button
              variant="secondaire"
              onClick={() => basculerArchives(false)}
            >
              <ArrowLeft className="size-4" /> {t.dossiers.retourEnCours}
            </Button>
          ) : (
            <Button variant="secondaire" onClick={() => basculerArchives(true)}>
              <Archive className="size-4" /> {t.dossiers.archives}
              {nbArchives ? ` (${nbArchives.nombre})` : ""}
            </Button>
          )}
          <input
            ref={champ}
            type="file"
            accept=".json,application/json"
            className="hidden"
            aria-label="Choisir une sauvegarde JSON"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f)
                importer.mutate(f, {
                  onSuccess: (d) => naviguer(`/dossiers/${d.id}/synthese`),
                });
              e.target.value = "";
            }}
          />
          <Button
            variant="secondaire"
            onClick={() => champ.current?.click()}
            disabled={importer.isPending}
          >
            <Upload className="size-4" /> Importer une sauvegarde
          </Button>
          <Button asChild>
            <Link to="/dossiers/nouveau">
              <Plus className="size-4" /> {t.dossiers.nouveau}
            </Link>
          </Button>
        </div>
      </div>
      {(archiver.isError || supprimer.isError) && (
        <p className="mb-3 text-sm text-critique">
          {(archiver.error ?? supprimer.error)?.message}
        </p>
      )}
      {importer.isError && (
        <p className="mb-3 text-sm text-critique">{importer.error.message}</p>
      )}

      <div className="relative mb-4 max-w-md">
        <Search className="absolute top-2.5 left-3 size-4 text-attenue" />
        <Input
          className="pl-9"
          placeholder={t.dossiers.recherche}
          value={recherche}
          onChange={(e) => setRecherche(e.target.value)}
          aria-label={t.dossiers.recherche}
        />
      </div>

      <Card>
        {isError && <p className="p-5 text-critique">{t.erreurs.chargement}</p>}
        {isLoading && <p className="p-5 text-attenue">Chargement…</p>}
        {data && data.length === 0 && (
          <p className="p-5 text-attenue">
            {recherche
              ? t.dossiers.aucunResultat
              : archives
                ? t.dossiers.aucuneArchive
                : t.dossiers.aucun}
          </p>
        )}
        {data && data.length > 0 && (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-bordure text-xs text-attenue uppercase">
              <tr>
                <th className="px-5 py-2 font-medium">{c.denomination}</th>
                <th className="px-3 py-2 font-medium">{c.bce}</th>
                <th className="px-3 py-2 font-medium">{c.forme}</th>
                <th className="px-3 py-2 font-medium">{c.objet}</th>
                <th className="px-3 py-2 font-medium">{c.dateEvaluation}</th>
                <th className="px-3 py-2 text-right font-medium">
                  {c.exercices}
                </th>
                <th className="px-3 py-2 font-medium">
                  {archives ? t.dossiers.archivee : c.modifie}
                </th>
                <th className="px-5 py-2" />
              </tr>
            </thead>
            <tbody>
              {data.map((d) => (
                <tr
                  key={d.id}
                  className="cursor-pointer border-b border-bordure last:border-0 hover:bg-primaire-clair/50"
                  onClick={() => naviguer(`/dossiers/${d.id}/identite`)}
                >
                  <td className="px-5 py-2.5 font-medium">{d.denomination}</td>
                  <td className="chiffres px-3 py-2.5">{formatBce(d.bce)}</td>
                  <td className="px-3 py-2.5">{d.forme_juridique ?? "—"}</td>
                  <td className="px-3 py-2.5">
                    {d.objet ? t.objets[d.objet] : "—"}
                  </td>
                  <td className="chiffres px-3 py-2.5">
                    {formatDate(d.date_evaluation)}
                  </td>
                  <td className="chiffres px-3 py-2.5 text-right">
                    {d.nombre_exercices}
                  </td>
                  <td className="chiffres px-3 py-2.5">
                    {formatDate(archives ? d.archive_le : d.modifie_le)}
                  </td>
                  <td className="px-5 py-2.5">
                    <div className="flex justify-end gap-1">
                      {!archives && (
                        <Button
                          variant="fantome"
                          taille="petit"
                          title={t.dossiers.dupliquer}
                          onClick={(e) => {
                            e.stopPropagation();
                            dupliquer.mutate(d.id);
                          }}
                        >
                          <Copy className="size-3.5" /> {t.dossiers.dupliquer}
                        </Button>
                      )}
                      <Button
                        variant="fantome"
                        taille="petit"
                        aria-label={`${archives ? t.dossiers.restaurer : t.dossiers.archiver} ${d.denomination}`}
                        disabled={archiver.isPending}
                        onClick={(e) => {
                          e.stopPropagation();
                          archiver.mutate({ id: d.id, archiver: !archives });
                        }}
                      >
                        {archives ? (
                          <ArchiveRestore className="size-3.5" />
                        ) : (
                          <Archive className="size-3.5" />
                        )}{" "}
                        {archives ? t.dossiers.restaurer : t.dossiers.archiver}
                      </Button>
                      <Button
                        variant="fantome"
                        taille="petit"
                        className="hover:text-critique"
                        aria-label={`${t.dossiers.supprimer} ${d.denomination}`}
                        disabled={supprimer.isPending}
                        onClick={(e) => {
                          e.stopPropagation();
                          if (
                            window.confirm(
                              t.dossiers.confirmerSuppression(d.denomination),
                            )
                          )
                            supprimer.mutate(d.id);
                        }}
                      >
                        <Trash2 className="size-3.5" /> {t.dossiers.supprimer}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

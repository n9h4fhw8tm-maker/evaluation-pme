import { useState } from "react";
import { useEnregistrerImmeuble, useImmeuble } from "@/api/synthese";
import type {
  EnsembleCede,
  ImmeubleDirigeant as Immeuble,
  ValeurImmeuble,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatMontant, lireSaisieMontant } from "@/lib/format";
import { tonNiveau } from "@/lib/sources";
import { lireSaisieTaux, montantEnSaisie, tauxEnSaisie } from "@/lib/taux";

const VIDE: Immeuble = {
  present: false,
  proprietaire: "dirigeant",
  description: null,
  cede_avec_la_societe: true,
  surface_m2: null,
  loyer_marche_annuel: null,
  source_loyer: null,
  valeur_expertise: null,
  source_expertise: null,
  date_expertise: null,
  taux_rendement: null,
  source_taux: null,
};

type Saisie = {
  surface: string;
  loyer: string;
  expertise: string;
  taux: string;
};

function enSaisie(i: Immeuble): Saisie {
  return {
    surface: montantEnSaisie(i.surface_m2),
    loyer: montantEnSaisie(i.loyer_marche_annuel),
    expertise: montantEnSaisie(i.valeur_expertise),
    taux: tauxEnSaisie(i.taux_rendement),
  };
}

/**
 * Immeuble utilisé par la société mais appartenant au dirigeant : hors de la société, il est
 * valorisé à part (expertise et/ou capitalisation du loyer de marché) et, s'il est cédé avec
 * elle, ajouté à la valeur des titres (« ensemble cédé »). La valeur des titres repose sur un
 * EBITDA qui supporte un loyer de marché (famille C).
 */
export function ImmeubleDirigeant({
  did,
  valeur,
  ensemble,
}: {
  did: number;
  valeur: ValeurImmeuble | null | undefined;
  ensemble: EnsembleCede | null | undefined;
}) {
  const { data } = useImmeuble(did);
  if (!data) return null;
  return (
    <Formulaire did={did} initial={data} valeur={valeur} ensemble={ensemble} />
  );
}

function Formulaire({
  did,
  initial,
  valeur,
  ensemble,
}: {
  did: number;
  initial: Immeuble;
  valeur: ValeurImmeuble | null | undefined;
  ensemble: EnsembleCede | null | undefined;
}) {
  const enregistrer = useEnregistrerImmeuble(did);
  const [im, setIm] = useState<Immeuble>({ ...VIDE, ...initial });
  const [saisie, setSaisie] = useState<Saisie>(enSaisie(initial));
  const [erreur, setErreur] = useState<string | null>(null);
  const maj = (m: Partial<Immeuble>) => setIm({ ...im, ...m });
  const texte = (v: string) => (v.trim() === "" ? null : v);

  const valider = (corps: Immeuble) => {
    enregistrer.mutate(corps, {
      onSuccess: (r) => {
        setIm({ ...VIDE, ...r });
        setSaisie(enSaisie(r));
      },
    });
  };
  const envoyer = () => {
    const surface = lireSaisieMontant(saisie.surface);
    const loyer = lireSaisieMontant(saisie.loyer);
    const expertise = lireSaisieMontant(saisie.expertise);
    const taux = lireSaisieTaux(saisie.taux);
    if ([surface, loyer, expertise, taux].some((v) => v === undefined)) {
      setErreur(
        "Montant ou taux illisible (format belge : 550.000 ; taux : 5,5).",
      );
      return;
    }
    if (taux === "0") {
      setErreur("Le taux de rendement locatif doit être supérieur à 0.");
      return;
    }
    setErreur(null);
    valider({
      ...im,
      surface_m2: surface ?? null,
      loyer_marche_annuel: loyer ?? null,
      valeur_expertise: expertise ?? null,
      taux_rendement: taux ?? null,
    });
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Immeuble du dirigeant (hors société)</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={im.present}
            disabled={enregistrer.isPending}
            onChange={(e) => valider({ ...im, present: e.target.checked })}
          />
          Un immeuble utilisé par la société appartient au dirigeant (ou à une
          société liée)
        </label>
        <p className="text-xs text-attenue">
          L'immeuble n'est pas un actif de la société : la valeur des titres est
          calculée sur un EBITDA qui supporte un loyer de marché (questionnaire
          client « locaux loués à un dirigeant », loyer payé — 0 s'il est mis à
          disposition gratuitement — puis retraitement de la famille C).
          L'immeuble est valorisé à part ; s'il est cédé avec la société, la
          valeur de l'ensemble cédé additionne les deux.
        </p>
        {im.present && (
          <>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="text-xs text-attenue">
                Propriétaire
                <select
                  className="mt-1 block h-9 w-full rounded-md border border-bordure px-2 text-sm"
                  value={im.proprietaire}
                  onChange={(e) =>
                    maj({
                      proprietaire: e.target.value as Immeuble["proprietaire"],
                    })
                  }
                >
                  <option value="dirigeant">
                    Le dirigeant, à titre personnel
                  </option>
                  <option value="societe_liee">
                    Une société liée (patrimoniale)
                  </option>
                </select>
              </label>
              <label className="flex items-center gap-2 self-end text-xs">
                <input
                  type="checkbox"
                  checked={im.cede_avec_la_societe}
                  onChange={(e) =>
                    maj({ cede_avec_la_societe: e.target.checked })
                  }
                />
                Cédé avec la société (ajouté à la valeur de l'ensemble cédé)
              </label>
              <label className="text-xs text-attenue md:col-span-2">
                Description (type, localisation)
                <Input
                  className="mt-1"
                  value={im.description ?? ""}
                  onChange={(e) => maj({ description: texte(e.target.value) })}
                />
              </label>
              <label className="text-xs text-attenue">
                Valeur d'expertise (€, hors frais d'acquisition)
                <Input
                  aria-label="Valeur d'expertise"
                  className="chiffres mt-1"
                  value={saisie.expertise}
                  onChange={(e) =>
                    setSaisie({ ...saisie, expertise: e.target.value })
                  }
                />
              </label>
              <label className="text-xs text-attenue">
                Source et date de l'expertise
                <Input
                  className="mt-1"
                  value={im.source_expertise ?? ""}
                  onChange={(e) =>
                    maj({ source_expertise: texte(e.target.value) })
                  }
                />
              </label>
              <label className="text-xs text-attenue">
                Loyer annuel de marché (€) — sinon loyer au m² × surface
                <Input
                  aria-label="Loyer annuel de marché"
                  className="chiffres mt-1"
                  value={saisie.loyer}
                  onChange={(e) =>
                    setSaisie({ ...saisie, loyer: e.target.value })
                  }
                />
              </label>
              <label className="text-xs text-attenue">
                Source du loyer de marché
                <Input
                  className="mt-1"
                  value={im.source_loyer ?? ""}
                  onChange={(e) => maj({ source_loyer: texte(e.target.value) })}
                />
              </label>
              <label className="text-xs text-attenue">
                Surface exploitée (m²)
                <Input
                  aria-label="Surface de l'immeuble"
                  className="chiffres mt-1"
                  value={saisie.surface}
                  onChange={(e) =>
                    setSaisie({ ...saisie, surface: e.target.value })
                  }
                />
              </label>
              <label className="text-xs text-attenue">
                Taux de rendement locatif brut (%)
                <Input
                  aria-label="Taux de rendement locatif"
                  className="chiffres mt-1"
                  value={saisie.taux}
                  onChange={(e) =>
                    setSaisie({ ...saisie, taux: e.target.value })
                  }
                />
              </label>
              <label className="text-xs text-attenue md:col-span-2">
                Source du taux de rendement
                <Input
                  className="mt-1"
                  value={im.source_taux ?? ""}
                  onChange={(e) => maj({ source_taux: texte(e.target.value) })}
                />
              </label>
            </div>
            <div className="flex items-center gap-3">
              <Button
                taille="petit"
                disabled={enregistrer.isPending}
                onClick={envoyer}
              >
                Enregistrer l'immeuble
              </Button>
              {erreur && <span className="text-critique">{erreur}</span>}
              {enregistrer.isError && (
                <span className="text-critique">
                  {enregistrer.error.message}
                </span>
              )}
            </div>
            {valeur && <Resultat valeur={valeur} ensemble={ensemble} />}
          </>
        )}
      </CardContent>
    </Card>
  );
}

const LIBELLE_METHODE: Record<
  NonNullable<ValeurImmeuble["methode"]>,
  string
> = {
  expertise: "valeur d'expertise",
  capitalisation: "capitalisation du loyer de marché",
  expertise_et_capitalisation:
    "expertise (centrale) et capitalisation du loyer (fourchette)",
};

function Resultat({
  valeur,
  ensemble,
}: {
  valeur: ValeurImmeuble;
  ensemble: EnsembleCede | null | undefined;
}) {
  return (
    <div
      className="space-y-2 rounded-md bg-fond p-3"
      aria-label="Valeur de l'immeuble"
    >
      {valeur.methode && (
        <p>
          Valeur de l'immeuble :{" "}
          <span className="chiffres font-semibold text-primaire">
            {formatMontant(valeur.valeur.centrale, 0)}
          </span>{" "}
          <span className="chiffres text-xs text-attenue">
            ({formatMontant(valeur.valeur.basse, 0)} –{" "}
            {formatMontant(valeur.valeur.haute, 0)}) —{" "}
            {LIBELLE_METHODE[valeur.methode]}
          </span>
        </p>
      )}
      <ul className="list-disc pl-5 text-xs text-attenue">
        {valeur.etapes.map((e, i) => (
          <li key={i}>
            {e.formule} : {formatMontant(e.valeur, 0)}
            {e.notes.length > 0 && ` (${e.notes.join(" ; ")})`}
          </li>
        ))}
      </ul>
      {ensemble && (
        <p>
          Valeur de l'ensemble cédé (titres évalués + immeuble) :{" "}
          <span className="chiffres font-semibold text-primaire">
            {formatMontant(ensemble.total.centrale, 0)}
          </span>{" "}
          <span className="chiffres text-xs text-attenue">
            = {formatMontant(ensemble.titres.centrale, 0)} +{" "}
            {formatMontant(ensemble.immeuble.centrale, 0)} (fourchette{" "}
            {formatMontant(ensemble.total.basse, 0)} –{" "}
            {formatMontant(ensemble.total.haute, 0)})
          </span>
        </p>
      )}
      {valeur.alertes.map((a, i) => (
        <p key={i} className="flex gap-2 text-xs">
          <Badge ton={tonNiveau[a.niveau]}>{a.niveau}</Badge>
          {a.message}
        </p>
      ))}
    </div>
  );
}

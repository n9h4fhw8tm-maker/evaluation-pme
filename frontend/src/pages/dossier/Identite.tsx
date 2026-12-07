import { useState } from "react";
import { useParams } from "react-router-dom";
import { useDossier } from "@/api/dossiers";
import { useMettreAJourContexte, useSecteurs } from "@/api/methodes";
import type { Contexte, Objet, Profil } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { t } from "@/i18n/fr";
import { formatBce, VIDE } from "@/lib/format";
import { lireSaisieTaux, tauxEnSaisie } from "@/lib/taux";

export function Identite() {
  const { data } = useDossier(Number(useParams().id));
  if (!data) return null;
  const { societe: s, contexte: c } = data;

  return (
    <div className="grid grid-cols-2 gap-4">
      <Card>
        <CardHeader>
          <CardTitle>Société</CardTitle>
        </CardHeader>
        <CardContent>
          <Liste
            elements={[
              [t.formulaire.denomination, s.denomination],
              [t.formulaire.bce, formatBce(s.bce)],
              [t.formulaire.forme, s.forme_juridique ?? VIDE],
              [t.formulaire.region, s.region ? t.regions[s.region] : VIDE],
            ]}
          />
        </CardContent>
      </Card>
      <FormulaireContexte did={data.id} contexte={c} />
    </div>
  );
}

function FormulaireContexte({
  did,
  contexte,
}: {
  did: number;
  contexte: Contexte;
}) {
  const maj = useMettreAJourContexte(did);
  const { data: secteurs } = useSecteurs();
  const [c, setC] = useState(contexte);
  const [quote, setQuote] = useState(tauxEnSaisie(contexte.quote_part_evaluee));
  const [actions, setActions] = useState(
    contexte.nombre_actions ? String(contexte.nombre_actions) : "",
  );
  const [erreur, setErreur] = useState<string | null>(null);
  const modifie =
    JSON.stringify(c) !== JSON.stringify(contexte) ||
    quote !== tauxEnSaisie(contexte.quote_part_evaluee) ||
    actions !==
      (contexte.nombre_actions ? String(contexte.nombre_actions) : "");
  const enregistrer = () => {
    const q = lireSaisieTaux(quote);
    if (q == null || !/^(0\.\d*[1-9]\d*|1(\.0*)?)$/.test(q)) {
      setErreur("Quote-part évaluée : pourcentage entre 0 (exclu) et 100.");
      return;
    }
    const n = actions.trim().replace(/[.\s]/g, "");
    if (n !== "" && !/^[1-9]\d*$/.test(n)) {
      setErreur("Nombre d'actions : entier positif.");
      return;
    }
    setErreur(null);
    maj.mutate(
      {
        ...c,
        quote_part_evaluee: q,
        nombre_actions: n === "" ? null : Number(n),
      },
      {
        // formulaire aligné sur la valeur enregistrée (normalisée par le backend)
        onSuccess: (d) => {
          setC(d.contexte);
          setQuote(tauxEnSaisie(d.contexte.quote_part_evaluee));
          setActions(
            d.contexte.nombre_actions ? String(d.contexte.nombre_actions) : "",
          );
        },
      },
    );
  };
  return (
    <Card>
      <CardHeader>
        <CardTitle>Contexte de l'évaluation</CardTitle>
      </CardHeader>
      <CardContent className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <Label htmlFor="ctx-date">{t.formulaire.dateEvaluation}</Label>
          <Input
            id="ctx-date"
            type="date"
            value={c.date_evaluation ?? ""}
            onChange={(e) =>
              setC({ ...c, date_evaluation: e.target.value || null })
            }
          />
        </div>
        <div>
          <Label htmlFor="ctx-objet">{t.formulaire.objet}</Label>
          <Select
            id="ctx-objet"
            value={c.objet ?? ""}
            onChange={(e) =>
              setC({ ...c, objet: (e.target.value || null) as Objet | null })
            }
          >
            <option value="">{VIDE}</option>
            {Object.entries(t.objets).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="ctx-profil">{t.formulaire.profil}</Label>
          <Select
            id="ctx-profil"
            value={c.profil ?? ""}
            onChange={(e) =>
              setC({ ...c, profil: (e.target.value || null) as Profil | null })
            }
          >
            <option value="">{VIDE}</option>
            {Object.entries(t.profils).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="ctx-secteur">
            Secteur de référence (Damodaran Europe)
          </Label>
          <Select
            id="ctx-secteur"
            value={c.secteur_reference ?? ""}
            onChange={(e) =>
              setC({ ...c, secteur_reference: e.target.value || null })
            }
          >
            <option value="">{VIDE}</option>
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
        </div>
        <div>
          <Label htmlFor="ctx-quote">{t.formulaire.quotePart}</Label>
          <Input
            id="ctx-quote"
            inputMode="decimal"
            className="chiffres"
            value={quote}
            onChange={(e) => setQuote(e.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="ctx-actions">{t.formulaire.nombreActions}</Label>
          <Input
            id="ctx-actions"
            inputMode="numeric"
            className="chiffres"
            value={actions}
            onChange={(e) => setActions(e.target.value)}
          />
        </div>
        <div className="col-span-2">
          <Label htmlFor="ctx-nom-code">
            Nom de code du projet (facultatif, ex. « Projet Atlas »)
          </Label>
          <Input
            id="ctx-nom-code"
            maxLength={60}
            value={c.nom_code ?? ""}
            onChange={(e) => setC({ ...c, nom_code: e.target.value || null })}
          />
        </div>
        <div>
          <Label htmlFor="ctx-base-valeur">Base de valeur</Label>
          <Select
            id="ctx-base-valeur"
            value={c.base_valeur ?? "marche"}
            onChange={(e) =>
              setC({
                ...c,
                base_valeur: e.target.value as "marche" | "acquereur_determine",
              })
            }
          >
            <option value="marche">
              Valeur de marché (acquéreur financier, hors synergies)
            </option>
            <option value="acquereur_determine">Acquéreur déterminé</option>
          </Select>
        </div>
        <div>
          <Label htmlFor="ctx-ifrs16">Convention des multiples de référence</Label>
          <Select
            id="ctx-ifrs16"
            value={c.convention_multiples ?? "pre_ifrs16"}
            onChange={(e) =>
              setC({
                ...c,
                convention_multiples: e.target.value as "pre_ifrs16" | "post_ifrs16",
              })
            }
          >
            <option value="pre_ifrs16">Pre-IFRS 16 (loyers dans l'EBITDA)</option>
            <option value="post_ifrs16">Post-IFRS 16 (loyers hors EBITDA)</option>
          </Select>
        </div>
        <div className="col-span-2">
          <Label htmlFor="ctx-immobilier">Traitement de l'immobilier</Label>
          <Select
            id="ctx-immobilier"
            value={c.traitement_immobilier ?? "exploitation"}
            onChange={(e) =>
              setC({
                ...c,
                traitement_immobilier: e.target.value as
                  | "exploitation"
                  | "hors_exploitation",
              })
            }
          >
            <option value="exploitation">Dans l'exploitation (aucun loyer notionnel)</option>
            <option value="hors_exploitation">
              Hors exploitation, valorisé à part (loyer de marché déduit de l'EBITDA)
            </option>
          </Select>
        </div>
        <p className="col-span-2 text-xs text-attenue">
          Base de valeur, convention IFRS 16 et traitement de l'immobilier orientent les
          options proposées à l'écran Retraitements. Le nom de code remplace la dénomination sur la couverture et en pied
          de page de la présentation client. Le profil détermine le préréglage
          de méthodes proposé ; le nombre d'actions donne la valeur par action à
          la synthèse.
        </p>
        <div className="col-span-2 flex items-center gap-3">
          <Button
            taille="petit"
            disabled={!modifie || maj.isPending}
            onClick={enregistrer}
          >
            Enregistrer le contexte
          </Button>
          {erreur && <span className="text-critique">{erreur}</span>}
          {maj.isError && (
            <span className="text-critique">{maj.error.message}</span>
          )}
          {maj.isSuccess && !modifie && (
            <span className="text-succes">Enregistré.</span>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function Liste({ elements }: { elements: [string, string][] }) {
  return (
    <dl className="grid grid-cols-[12rem_1fr] gap-y-2 text-sm">
      {elements.map(([cle, valeur]) => (
        <div key={cle} className="contents">
          <dt className="text-attenue">{cle}</dt>
          <dd className="chiffres">{valeur}</dd>
        </div>
      ))}
    </dl>
  );
}

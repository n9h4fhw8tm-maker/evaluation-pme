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
import { formatBce, formatTaux, VIDE } from "@/lib/format";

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
  const modifie = JSON.stringify(c) !== JSON.stringify(contexte);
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
        <p className="col-span-2 text-xs text-attenue">
          Quote-part évaluée : {formatTaux(c.quote_part_evaluee)}. Le profil
          détermine le préréglage de méthodes proposé.
        </p>
        <div className="col-span-2 flex items-center gap-3">
          <Button
            taille="petit"
            disabled={!modifie || maj.isPending}
            onClick={() => maj.mutate(c)}
          >
            Enregistrer le contexte
          </Button>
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

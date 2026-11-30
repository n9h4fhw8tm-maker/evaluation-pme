import { useParams } from "react-router-dom";
import { useDossier } from "@/api/dossiers";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { t } from "@/i18n/fr";
import { formatBce, formatDate, formatTaux, VIDE } from "@/lib/format";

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
      <Card>
        <CardHeader>
          <CardTitle>Contexte</CardTitle>
        </CardHeader>
        <CardContent>
          <Liste
            elements={[
              [t.formulaire.dateEvaluation, formatDate(c.date_evaluation)],
              [t.formulaire.objet, c.objet ? t.objets[c.objet] : VIDE],
              [t.formulaire.profil, c.profil ? t.profils[c.profil] : VIDE],
              ["Quote-part évaluée", formatTaux(c.quote_part_evaluee)],
            ]}
          />
        </CardContent>
      </Card>
    </div>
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

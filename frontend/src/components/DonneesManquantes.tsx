import { ClipboardList } from "lucide-react";
import { Link } from "react-router-dom";
import { useDemandesComptables } from "@/api/questionnaire";
import type { DonneeManquante } from "@/api/types";
import { LiensMissionExpertise } from "@/components/MissionExpertise";
import { ChiffresComptes } from "@/components/retraitements/ChiffresComptes";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const PRIORITE: Record<DonneeManquante["priorite"], { libelle: string; ton: "critique" | "attention" | "neutre" }> = {
  eleve: { libelle: "Importante", ton: "critique" },
  moyen: { libelle: "Utile", ton: "attention" },
  faible: { libelle: "Secondaire", ton: "neutre" },
};

/**
 * Informations comptables absentes des documents importés (phase 14) : ce qui manque, son effet
 * sur les calculs, le document à obtenir ; chaque élément peut rejoindre les questions au client
 * (questionnaire et brouillon d'e-mail).
 */
export function DonneesManquantes({ did, elements }: { did: number; elements: DonneeManquante[] }) {
  const demandes = useDemandesComptables(did);
  if (elements.length === 0) return null;
  const incluses = elements.filter((e) => e.incluse).map((e) => e.id);
  const basculer = (id: string, inclure: boolean) =>
    demandes.mutate(inclure ? [...incluses, id] : incluses.filter((x) => x !== id));
  const toutes = elements.every((e) => e.incluse);
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle>Informations manquantes</CardTitle>
        <div className="flex flex-wrap items-center gap-2">
          <Badge ton="attention">{elements.length} information(s) manquante(s)</Badge>
          <Button
            variant="secondaire"
            taille="petit"
            disabled={demandes.isPending || toutes}
            onClick={() => demandes.mutate(elements.map((e) => e.id))}
          >
            Tout inclure dans les questions au client
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p className="text-xs text-attenue">
          Ce qui manque dans les documents importés pour mener l'analyse. Si vous disposez du document,
          importez-le ci-dessus : il complète l'exercice concerné. Sinon, ajoutez la demande aux questions
          au client ; elle figurera dans le questionnaire et le brouillon d'e-mail. Rien n'est estimé à la
          place d'une donnée manquante.
        </p>
        <ul className="space-y-3">
          {elements.map((e) => (
            <li key={e.id} className="space-y-1 rounded-md border border-bordure p-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge ton={PRIORITE[e.priorite].ton}>{PRIORITE[e.priorite].libelle}</Badge>
                <span className="font-medium">{e.libelle}</span>
              </div>
              <p className="text-xs text-attenue">Effet sur les calculs : {e.impact}</p>
              <p className="text-xs text-attenue">Document à obtenir : {e.document}</p>
              <ChiffresComptes localisations={e.localisations} titre="Ce que montrent les comptes importés" />
              {e.id === "comptes_expertise_immobiliere" && <LiensMissionExpertise did={did} />}
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <label className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={e.incluse}
                    disabled={demandes.isPending}
                    onChange={(ev) => basculer(e.id, ev.target.checked)}
                  />
                  Inclure dans les questions au client
                </label>
                {e.incluse && (
                  <Badge ton={e.repondue ? "succes" : "neutre"}>
                    {e.repondue ? "Réponse reçue" : "Demandée au client"}
                  </Badge>
                )}
              </div>
            </li>
          ))}
        </ul>
        {incluses.length > 0 && (
          <Link
            to={`/dossiers/${did}/questionnaire`}
            className="inline-flex items-center gap-1 text-xs text-primaire underline"
          >
            <ClipboardList className="size-3" aria-hidden /> Voir le questionnaire client et le brouillon
            d'e-mail
          </Link>
        )}
        {demandes.isError && <p className="text-xs text-critique">{demandes.error.message}</p>}
      </CardContent>
    </Card>
  );
}

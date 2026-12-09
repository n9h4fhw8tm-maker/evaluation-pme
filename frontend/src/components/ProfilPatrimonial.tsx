import { Building2 } from "lucide-react";
import { useMutationsMethodes } from "@/api/methodes";
import type { ProfilPatrimonial as Profil } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LiensMissionExpertise } from "@/components/MissionExpertise";

/**
 * Société à patrimoine important détectée à l'import (phase 16) : signaux chiffrés, préréglage
 * « Évaluation patrimoniale » à appliquer en un clic, expertise immobilière recommandée.
 */
export function ProfilPatrimonial({
  did,
  profil,
}: {
  did: number;
  profil: Profil | undefined;
}) {
  const { prereglage } = useMutationsMethodes(did);
  if (!profil?.detecte) return null;
  return (
    <Card className="border-primaire/40">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Building2 className="size-4" aria-hidden /> Patrimoine important
          détecté
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        <ul className="list-disc space-y-1 pl-5 text-xs text-attenue">
          {profil.signaux.map((s) => (
            <li key={s.code}>{s.constat}</li>
          ))}
        </ul>
        {profil.recommandation && <p>{profil.recommandation}</p>}
        <div className="flex flex-wrap items-center gap-3">
          <Button
            taille="petit"
            disabled={prereglage.isPending}
            onClick={() => prereglage.mutate("patrimonial")}
          >
            Appliquer le préréglage « Évaluation patrimoniale »
          </Button>
          {prereglage.isSuccess && (
            <span role="status" className="text-xs text-succes">
              Préréglage appliqué : actif net corrigé (forfait art. 102 en
              comparaison).
            </span>
          )}
          {prereglage.isError && (
            <span className="text-xs text-critique">
              {prereglage.error.message}
            </span>
          )}
        </div>
        {profil.expertise_recommandee && (
          <div className="space-y-1 pt-1">
            <p className="text-xs text-attenue">
              Cahiers de mission préremplis (date de valeur, valeurs comptables,
              contenu attendu du rapport et grille de contrôle) à transmettre à
              l'expert :
            </p>
            <LiensMissionExpertise did={did} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

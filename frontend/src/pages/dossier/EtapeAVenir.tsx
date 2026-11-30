import { Card, CardContent } from "@/components/ui/card";
import { t } from "@/i18n/fr";

export function EtapeAVenir({ libelle, phase }: { libelle: string; phase: number }) {
  return (
    <Card>
      <CardContent className="py-10 text-center">
        <p className="text-base font-medium text-primaire">{libelle}</p>
        <p className="mt-1 text-sm text-attenue">{t.aVenir(phase)}</p>
      </CardContent>
    </Card>
  );
}

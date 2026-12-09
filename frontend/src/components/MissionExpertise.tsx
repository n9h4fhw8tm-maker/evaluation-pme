import { FileDown } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * Cahiers de mission d'expertise préremplis (phase 17), Word modifiable : immobilier (rubrique 22)
 * et matériel / mobilier (rubriques 23 à 27). À compléter puis à transmettre à l'expert.
 */
export function LiensMissionExpertise({ did }: { did: number }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button asChild variant="secondaire" taille="petit">
        <a
          href={`/api/dossiers/${did}/mission-expertise-immobilier.docx`}
          download
        >
          <FileDown className="size-3.5" aria-hidden /> Cahier de mission —
          immobilier (Word)
        </a>
      </Button>
      <Button asChild variant="secondaire" taille="petit">
        <a
          href={`/api/dossiers/${did}/mission-expertise-mobilier.docx`}
          download
        >
          <FileDown className="size-3.5" aria-hidden /> Cahier de mission —
          matériel et mobilier (Word)
        </a>
      </Button>
    </div>
  );
}

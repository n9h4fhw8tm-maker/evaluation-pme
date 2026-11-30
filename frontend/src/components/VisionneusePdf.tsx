import { ChevronLeft, ChevronRight } from "lucide-react";
import { usePages } from "@/api/imports";
import { Button } from "@/components/ui/button";

interface Props {
  fichierId: number;
  page: number;
  /** Zone à surligner, en points PDF (x0, haut, x1, bas), origine en haut à gauche. */
  zone: [string, string, string, string] | null;
  surChangementPage: (page: number) => void;
}

/** Rapport en pourcentage calculé pour l'affichage uniquement (aucun calcul financier). */
function pourcent(valeur: string, total: string): string {
  return `${(Number(valeur) / Number(total)) * 100}%`;
}

export function VisionneusePdf({ fichierId, page, zone, surChangementPage }: Props) {
  const { data: pages } = usePages(fichierId);
  const info = pages?.find((p) => p.numero === page);
  const total = pages?.length ?? 0;
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-bordure px-3 py-1.5 text-xs text-attenue">
        <Button variant="fantome" taille="petit" disabled={page <= 1} onClick={() => surChangementPage(page - 1)}>
          <ChevronLeft className="size-4" />
        </Button>
        <span className="chiffres">
          Page {page} / {total || "…"}
        </span>
        <Button
          variant="fantome"
          taille="petit"
          disabled={page >= total}
          onClick={() => surChangementPage(page + 1)}
        >
          <ChevronRight className="size-4" />
        </Button>
      </div>
      <div className="relative overflow-auto">
        <img
          src={`/api/imports/${fichierId}/pages/${page}.png`}
          alt={`Page ${page} du dépôt`}
          className="block w-full"
        />
        {zone && info && (
          <div
            data-testid="zone-source"
            className="pointer-events-none absolute rounded-sm border-2 border-accent bg-accent/20"
            style={{
              left: pourcent(zone[0], info.largeur),
              top: pourcent(zone[1], info.hauteur),
              width: pourcent(String(Number(zone[2]) - Number(zone[0])), info.largeur),
              height: pourcent(String(Number(zone[3]) - Number(zone[1])), info.hauteur),
            }}
          />
        )}
      </div>
    </div>
  );
}

import { type ReactNode, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Calcul } from "@/api/types";
import { formatNombre } from "@/lib/format";
import { cn } from "@/lib/utils";

const LARGEUR = 320;
const MARGE = 8;

/**
 * Infobulle accessible (survol et focus clavier). Rendue dans un portail en position fixe pour ne
 * pas être rognée par les tableaux à défilement horizontal ; se retourne près des bords de l'écran.
 */
export function Infobulle({
  contenu,
  children,
  className,
}: {
  contenu: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const [ouverte, setOuverte] = useState(false);
  const [position, setPosition] = useState<{ left: number; top: number } | null>(null);
  const declencheur = useRef<HTMLSpanElement>(null);
  const bulle = useRef<HTMLSpanElement>(null);
  const id = useId();

  useLayoutEffect(() => {
    if (!ouverte || !declencheur.current) {
      setPosition(null);
      return;
    }
    const r = declencheur.current.getBoundingClientRect();
    const hauteur = bulle.current?.offsetHeight ?? 0;
    const left = Math.max(MARGE, Math.min(r.left, window.innerWidth - LARGEUR - MARGE));
    const enDessous = r.bottom + 4 + hauteur <= window.innerHeight - MARGE || r.top - 4 - hauteur < MARGE;
    setPosition({ left, top: enDessous ? r.bottom + 4 : r.top - 4 - hauteur });
  }, [ouverte]);

  return (
    <span
      className={cn("inline-block", className)}
      onMouseEnter={() => setOuverte(true)}
      onMouseLeave={() => setOuverte(false)}
      onFocus={() => setOuverte(true)}
      onBlur={() => setOuverte(false)}
    >
      <span
        ref={declencheur}
        tabIndex={0}
        aria-describedby={ouverte ? id : undefined}
        className="cursor-help outline-none focus-visible:ring-2 focus-visible:ring-primaire/40"
      >
        {children}
      </span>
      {ouverte &&
        createPortal(
          <span
            ref={bulle}
            role="tooltip"
            id={id}
            style={{ left: position?.left ?? 0, top: position?.top ?? 0, width: LARGEUR }}
            className={cn(
              "pointer-events-none fixed z-50 block rounded-md border border-bordure bg-surface p-3 text-left text-xs leading-relaxed font-normal text-texte normal-case shadow-lg",
              !position && "invisible",
            )}
          >
            {contenu}
          </span>,
          document.body,
        )}
    </span>
  );
}

/** Précision d'affichage d'une entrée : 4 décimales pour les ratios (partie entière < 100). */
function decimalesEntree(v: string): number {
  return (v.replace("-", "").split(".")[0] ?? "").length <= 2 ? 4 : 2;
}

/** Détail d'un calcul tracé : formule, entrées (codes BNB) et notes. */
export function DetailCalcul({ calcul }: { calcul: Calcul }) {
  const entrees = Object.entries(calcul.entrees);
  return (
    <span className="block space-y-1">
      <span className="block font-mono text-[11px] text-primaire">{calcul.formule}</span>
      {entrees.length > 0 && (
        <span className="chiffres block text-attenue">
          {entrees.map(([cle, v]) => `${cle} = ${v === null ? "inconnu" : formatNombre(v, decimalesEntree(v))}`).join(" · ")}
        </span>
      )}
      {calcul.notes.map((n) => (
        <span key={n} className="block text-attenue">
          • {n}
        </span>
      ))}
    </span>
  );
}

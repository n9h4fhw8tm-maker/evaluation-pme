import { NavLink } from "react-router-dom";
import { ETAPES } from "@/lib/etapes";
import { cn } from "@/lib/utils";

export function Etapes({ dossierId }: { dossierId: number }) {
  return (
    <nav aria-label="Étapes du dossier" className="border-b border-bordure bg-surface">
      <ol className="mx-auto flex max-w-7xl overflow-x-auto px-6">
        {ETAPES.map((etape, i) => (
          <li key={etape.chemin}>
            <NavLink
              to={`/dossiers/${dossierId}/${etape.chemin}`}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2 border-b-2 px-3 py-3 text-sm whitespace-nowrap",
                  isActive
                    ? "border-primaire font-semibold text-primaire"
                    : "border-transparent text-attenue hover:text-texte",
                )
              }
            >
              <span className="chiffres flex size-5 items-center justify-center rounded-full bg-primaire-clair text-xs text-primaire">
                {i + 1}
              </span>
              {etape.libelle}
            </NavLink>
          </li>
        ))}
      </ol>
    </nav>
  );
}

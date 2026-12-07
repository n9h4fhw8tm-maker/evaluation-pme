import { MapPin } from "lucide-react";
import type { Localisation } from "@/api/types";
import { formatMontant } from "@/lib/format";

/** Chiffres des comptes déposés et leur provenance (rubrique, libellé officiel, section). */
export function ChiffresComptes({
  localisations,
  constat,
  titre = "Ce que montrent les comptes annuels",
}: {
  localisations?: Localisation[];
  constat?: string | null;
  titre?: string;
}) {
  if (!localisations?.length && !constat) return null;
  return (
    <div className="rounded-md bg-fond p-2 text-xs" aria-label={titre}>
      <p className="flex items-center gap-1 font-medium">
        <MapPin className="size-3" aria-hidden /> {titre}
      </p>
      {constat && <p className="mt-0.5 text-attenue">{constat}</p>}
      {localisations && localisations.length > 0 && (
        <ul className="mt-0.5 list-disc pl-5 text-attenue">
          {localisations.map((l, i) => (
            <li key={i}>
              {l.exercice.slice(0, 4)} — {l.emplacement}, rubrique {l.code} « {l.libelle} » :{" "}
              {formatMontant(l.montant, 0)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

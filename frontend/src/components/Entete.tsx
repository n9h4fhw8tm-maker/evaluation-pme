import { Link } from "react-router-dom";
import { useSante } from "@/api/dossiers";
import { t } from "@/i18n/fr";
import { formatDate } from "@/lib/format";
import { Badge } from "./ui/badge";

export function Entete() {
  const sante = useSante();
  return (
    <header className="border-b-[3px] border-marque bg-surface">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-2">
        <Link to="/" className="flex items-center gap-4">
          <img src="/logo-optivy.png" alt="Optivy — Patrimoine & Finance" className="h-14 w-auto" />
          <span className="flex flex-col border-l border-bordure pl-4">
            <span className="text-base font-semibold tracking-wide text-primaire">{t.app.titre}</span>
            <span className="text-xs text-attenue">{t.app.sousTitre}</span>
          </span>
        </Link>
        <div className="flex items-center gap-2 text-xs">
          <Link to="/reglages" className="mr-2 text-primaire underline">
            Réglages
          </Link>
          {sante.isError && <Badge ton="critique">API indisponible</Badge>}
          {sante.data && (
            <>
              <span className="text-attenue">Paramètres du {formatDate(sante.data.version_parametres)}</span>
              <Badge ton={sante.data.llm_disponible ? "succes" : "neutre"}>
                {sante.data.llm_disponible ? "IA de secours active" : "IA de secours désactivée"}
              </Badge>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

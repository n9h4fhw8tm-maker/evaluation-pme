import { Link } from "react-router-dom";
import { useSante } from "@/api/dossiers";
import { t } from "@/i18n/fr";
import { formatDate } from "@/lib/format";
import { Badge } from "./ui/badge";

export function Entete() {
  const sante = useSante();
  return (
    <header className="bg-primaire text-white">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3">
        <Link to="/" className="flex items-baseline gap-3">
          <span className="text-base font-semibold tracking-wide">{t.app.titre}</span>
          <span className="text-xs text-white/70">{t.app.sousTitre}</span>
        </Link>
        <div className="flex items-center gap-2 text-xs">
          {sante.isError && <Badge ton="critique">API indisponible</Badge>}
          {sante.data && (
            <>
              <span className="text-white/70">Paramètres du {formatDate(sante.data.version_parametres)}</span>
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

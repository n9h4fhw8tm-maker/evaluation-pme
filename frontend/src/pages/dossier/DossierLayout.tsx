import { Outlet, useParams } from "react-router-dom";
import { useDossier } from "@/api/dossiers";
import { Etapes } from "@/components/Etapes";
import { t } from "@/i18n/fr";
import { formatBce } from "@/lib/format";

export function DossierLayout() {
  const id = Number(useParams().id);
  const { data, isError } = useDossier(id);

  return (
    <div>
      <div className="border-b border-bordure bg-surface">
        <div className="mx-auto flex max-w-7xl items-baseline gap-4 px-6 pt-4 pb-1">
          <h1 className="text-lg font-semibold text-primaire">{data?.societe.denomination ?? "…"}</h1>
          {data?.societe.bce && <span className="chiffres text-sm text-attenue">BCE {formatBce(data.societe.bce)}</span>}
        </div>
      </div>
      <Etapes dossierId={id} />
      <div className="mx-auto max-w-7xl px-6 py-6">
        {isError ? <p className="text-critique">{t.erreurs.chargement}</p> : <Outlet />}
      </div>
    </div>
  );
}

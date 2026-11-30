"""Exports du dossier (SPEC §11) : rapport PDF, classeur Excel, sauvegarde JSON ; import JSON."""

from __future__ import annotations

import json
import re
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile, status
from pydantic import ValidationError

from app.api.deps import ParametresDep, SessionDep
from app.methodes.secteurs import referentiel_secteurs
from app.models.dossier import Dossier
from app.rapport.excel import exporter_excel
from app.rapport.pdf import DocumentSource, generer_pdf
from app.services import depot_dossiers, import_depots, json_io, versions
from app.services.depot_dossiers import DossierIntrouvableError
from app.settings import Settings
from app.synthese.dossier import evaluer_dossier

router = APIRouter(tags=["exports"])
TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json",
}


def _lire(session: SessionDep, dossier_id: int) -> Dossier:
    try:
        return depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


def _nom_fichier(dossier: Dossier, extension: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", dossier.societe.denomination).strip("_") or "dossier"
    return f"evaluation_{base}.{extension}"


def _reponse(contenu: bytes, dossier: Dossier, extension: str) -> Response:
    return Response(
        content=contenu,
        media_type=TYPES[extension],
        headers={
            "Content-Disposition": f'attachment; filename="{_nom_fichier(dossier, extension)}"'
        },
    )


@router.get("/dossiers/{dossier_id}/export.pdf")
def export_pdf(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> Response:
    dossier = _lire(session, dossier_id)
    fichiers = [
        DocumentSource(nom=f.nom, format=f.format, importe_le=f.importe_le.date())
        for f in import_depots.lister_imports(session, dossier_id)
    ]
    complete = evaluer_dossier(dossier, parametres)
    pdf = generer_pdf(
        dossier,
        complete,
        fichiers=fichiers,
        version_parametres=parametres.version,
        date_secteurs=referentiel_secteurs().date_mise_a_jour,
    )
    # trace de ce qui a été émis : instantané du dossier au moment du rapport
    versions.creer(session, dossier_id, "Rapport PDF émis", versions.resume(complete))
    return _reponse(pdf, dossier, "pdf")


@router.get("/dossiers/{dossier_id}/export.xlsx")
def export_excel(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> Response:
    dossier = _lire(session, dossier_id)
    return _reponse(exporter_excel(dossier, evaluer_dossier(dossier, parametres)), dossier, "xlsx")


@router.get("/dossiers/{dossier_id}/export.json")
def export_json(session: SessionDep, dossier_id: int, fichiers: bool = True) -> Response:
    dossier = _lire(session, dossier_id)
    sauvegarde = json_io.exporter(session, dossier_id, inclure_fichiers=fichiers)
    return _reponse(sauvegarde.model_dump_json(indent=1).encode(), dossier, "json")


@router.post("/dossiers/import-json", response_model=Dossier, status_code=status.HTTP_201_CREATED)
async def import_json(
    request: Request,
    session: SessionDep,
    fichier: Annotated[UploadFile, File(description="Sauvegarde JSON d'un dossier")],
) -> Dossier:
    settings: Settings = request.app.state.settings
    try:
        brut = json.loads(await fichier.read())
        return json_io.importer(session, brut, settings.dossier_uploads)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "JSON illisible.") from None
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Sauvegarde invalide : {exc.error_count()} erreur(s).",
        ) from None
    except json_io.ImportJsonInvalideError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None

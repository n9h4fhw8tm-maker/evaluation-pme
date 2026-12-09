"""Exports du dossier (SPEC §11) : rapport PDF, classeur Excel, sauvegarde JSON ; import JSON."""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile, status
from pydantic import ValidationError

from app.api.deps import ParametresDep, SessionDep
from app.methodes.secteurs import referentiel_secteurs
from app.models.dossier import Dossier
from app.presentation.contenu import construire
from app.presentation.modele import Presentation
from app.presentation.pdf_rendu import generer_pdf_presentation
from app.presentation.pptx_rendu import generer_pptx
from app.rapport.excel import exporter_excel
from app.rapport.mission_expertise import TypeMission, construire_mission, generer_docx
from app.rapport.pdf import DocumentSource, generer_pdf
from app.services import depot_dossiers, import_depots, json_io, reglages, versions
from app.services.depot_dossiers import DossierIntrouvableError
from app.settings import Settings
from app.synthese.dossier import EvaluationComplete, evaluer_dossier
from app.synthese.sensibilite import sensibilite

router = APIRouter(tags=["exports"])
TYPES = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _lire(session: SessionDep, dossier_id: int) -> Dossier:
    try:
        return depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


def _nom_fichier(dossier: Dossier, extension: str, prefixe: str = "evaluation") -> str:
    nom = dossier.contexte.nom_code if prefixe == "presentation" else None
    nom = nom or dossier.societe.denomination
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", nom).strip("_") or "dossier"
    return f"{prefixe}_{base}.{extension}"


def _reponse(
    contenu: bytes, dossier: Dossier, extension: str, prefixe: str = "evaluation"
) -> Response:
    nom = _nom_fichier(dossier, extension, prefixe)
    return Response(
        content=contenu,
        media_type=TYPES[extension],
        headers={"Content-Disposition": f'attachment; filename="{nom}"'},
    )


def _documents(session: SessionDep, dossier_id: int) -> list[DocumentSource]:
    return [
        DocumentSource(nom=f.nom, format=f.format, importe_le=f.importe_le.date())
        for f in import_depots.lister_imports(session, dossier_id)
    ]


def _presentation(
    session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> tuple[Dossier, Presentation, EvaluationComplete]:
    dossier = _lire(session, dossier_id)
    complete = evaluer_dossier(dossier, parametres)
    p = construire(
        dossier,
        complete,
        emetteur=reglages.lire_emetteur(session),
        fichiers=_documents(session, dossier_id),
        date_secteurs=referentiel_secteurs().date_mise_a_jour,
        aujourdhui=date.today(),
    )
    return dossier, p, complete


@router.get("/dossiers/{dossier_id}/presentation.pptx")
def presentation_pptx(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> Response:
    dossier, p, _ = _presentation(session, parametres, dossier_id)
    return _reponse(generer_pptx(p), dossier, "pptx", "presentation")


@router.get("/dossiers/{dossier_id}/presentation.pdf")
def presentation_pdf(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> Response:
    dossier, p, complete = _presentation(session, parametres, dossier_id)
    contenu = generer_pdf_presentation(p)
    versions.creer(session, dossier_id, "Présentation client émise", versions.resume(complete))
    return _reponse(contenu, dossier, "pdf", "presentation")


@router.get("/dossiers/{dossier_id}/mission-expertise-{type_}.docx")
def mission_expertise(session: SessionDep, dossier_id: int, type_: TypeMission) -> Response:
    """Cahier de mission d'expertise prérempli (immobilier ou matériel), Word modifiable."""
    dossier = _lire(session, dossier_id)
    e = reglages.lire_emetteur(session)
    emetteur = ", ".join(x for x in (e.nom, e.societe) if x) or None
    contenu = generer_docx(construire_mission(dossier, type_), emetteur=emetteur)
    return _reponse(contenu, dossier, "docx", f"mission_expertise_{type_}")


@router.get("/dossiers/{dossier_id}/export.pdf")
def export_pdf(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> Response:
    dossier = _lire(session, dossier_id)
    fichiers = _documents(session, dossier_id)
    complete = evaluer_dossier(dossier, parametres)
    pdf = generer_pdf(
        dossier,
        complete,
        fichiers=fichiers,
        version_parametres=parametres.version,
        date_secteurs=referentiel_secteurs().date_mise_a_jour,
        sensibilite=sensibilite(dossier, parametres),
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

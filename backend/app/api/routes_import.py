"""Routes d'import des dépôts, de rendu des pages PDF et de validation des exercices."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import pymupdf
from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import SessionDep
from app.core.types import Modele, MontantOpt
from app.extraction.llm_fallback import ClientMessages
from app.extraction.resultat import ExtractionError
from app.models.db import FichierImportDB
from app.services import import_depots
from app.services.import_depots import ImportRefuseError, RapportImport
from app.services.vue_exercices import ExerciceVue, exercices_du_dossier
from app.settings import Settings

router = APIRouter(tags=["import"])
TAILLE_MAX = 50 * 1024 * 1024  # 50 Mo par fichier


class ErreurImport(Modele):
    nom: str
    erreur: str


class ResultatImports(Modele):
    rapports: list[RapportImport]
    erreurs: list[ErreurImport]


class FichierSortie(Modele):
    id: int
    nom: str
    format: str
    taille: int
    importe_le: datetime
    pages: int | None = None
    rapport: RapportImport | None = None


class Correction(Modele):
    valeur: MontantOpt
    commentaire: str | None = None


class PageInfo(Modele):
    numero: int
    largeur: Decimal
    hauteur: Decimal


def _client_llm(settings: Settings) -> ClientMessages | None:
    if not settings.llm_disponible:
        return None
    import anthropic  # noqa: PLC0415 — chargé seulement si une clé est configurée

    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


@router.post("/dossiers/{dossier_id}/imports", response_model=ResultatImports)
async def importer(
    request: Request,
    session: SessionDep,
    dossier_id: int,
    fichiers: Annotated[list[UploadFile], File(description="Dépôts XBRL, CSV, PDF ou Excel")],
) -> ResultatImports:
    settings: Settings = request.app.state.settings
    client = _client_llm(settings)
    rapports, erreurs = [], []
    for f in fichiers:
        nom = Path(f.filename or "fichier").name
        contenu = await f.read(TAILLE_MAX + 1)
        if len(contenu) > TAILLE_MAX:
            erreurs.append(ErreurImport(nom=nom, erreur="Fichier trop volumineux (50 Mo max)."))
            continue
        try:
            rapports.append(
                import_depots.importer(
                    session,
                    dossier_id,
                    nom=nom,
                    contenu=contenu,
                    dossier_uploads=settings.dossier_uploads,
                    client_llm=client,
                    modele_llm=settings.modele_llm,
                )
            )
        except LookupError:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable.") from None
        except (ExtractionError, ImportRefuseError) as exc:
            session.rollback()
            erreurs.append(ErreurImport(nom=nom, erreur=str(exc)))
    return ResultatImports(rapports=rapports, erreurs=erreurs)


@router.get("/dossiers/{dossier_id}/imports", response_model=list[FichierSortie])
def lister(session: SessionDep, dossier_id: int) -> list[FichierSortie]:
    sorties = []
    for f in import_depots.lister_imports(session, dossier_id):
        pages = None
        if f.format == "pdf" and Path(f.chemin).exists():
            with pymupdf.open(f.chemin) as doc:
                pages = doc.page_count
        sorties.append(
            FichierSortie(
                id=f.id or 0,
                nom=f.nom,
                format=f.format,
                taille=f.taille,
                importe_le=f.importe_le,
                pages=pages,
                rapport=RapportImport.model_validate(f.rapport) if f.rapport else None,
            )
        )
    return sorties


def _fichier(session: SessionDep, fichier_id: int) -> FichierImportDB:
    f = session.get(FichierImportDB, fichier_id)
    if f is None or not Path(f.chemin).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier introuvable.")
    return f


@router.get("/imports/{fichier_id}/fichier")
def telecharger(session: SessionDep, fichier_id: int) -> FileResponse:
    f = _fichier(session, fichier_id)
    return FileResponse(f.chemin, filename=f.nom)


@router.get("/imports/{fichier_id}/pages", response_model=list[PageInfo])
def pages(session: SessionDep, fichier_id: int) -> list[PageInfo]:
    f = _fichier(session, fichier_id)
    if f.format != "pdf":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ce fichier n'est pas un PDF.")
    with pymupdf.open(f.chemin) as doc:
        return [
            PageInfo(
                numero=i + 1,
                largeur=Decimal(repr(p.rect.width)),
                hauteur=Decimal(repr(p.rect.height)),
            )
            for i, p in enumerate(doc.pages())
        ]


@router.get("/imports/{fichier_id}/pages/{numero}.png")
def rendu_page(session: SessionDep, fichier_id: int, numero: int, zoom: int = 2) -> Response:
    """Rendu PNG d'une page (coordonnées des zones en points PDF, origine en haut à gauche)."""
    f = _fichier(session, fichier_id)
    if f.format != "pdf":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ce fichier n'est pas un PDF.")
    with pymupdf.open(f.chemin) as doc:
        if not 1 <= numero <= doc.page_count:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Page inexistante.")
        image = doc[numero - 1].get_pixmap(matrix=pymupdf.Matrix(min(zoom, 4), min(zoom, 4)))
        return Response(
            image.tobytes("png"), media_type="image/png", headers={"Cache-Control": "max-age=3600"}
        )


@router.get("/dossiers/{dossier_id}/exercices", response_model=list[ExerciceVue])
def exercices(session: SessionDep, dossier_id: int) -> list[ExerciceVue]:
    try:
        return exercices_du_dossier(session, dossier_id)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable.") from None


@router.patch(
    "/dossiers/{dossier_id}/exercices/{date_cloture}/lignes/{code:path}",
    response_model=list[ExerciceVue],
)
def corriger(
    session: SessionDep, dossier_id: int, date_cloture: date, code: str, corps: Correction
) -> list[ExerciceVue]:
    try:
        import_depots.corriger_ligne(
            session,
            dossier_id,
            date_cloture=date_cloture,
            code=code,
            valeur=corps.valeur,
            commentaire=corps.commentaire,
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except ImportRefuseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return exercices_du_dossier(session, dossier_id)


@router.post(
    "/dossiers/{dossier_id}/exercices/{date_cloture}/verrouiller", response_model=list[ExerciceVue]
)
def verrouiller(
    session: SessionDep, dossier_id: int, date_cloture: date, etat: bool = True
) -> list[ExerciceVue]:
    try:
        import_depots.verrouiller(session, dossier_id, date_cloture, etat)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return exercices_du_dossier(session, dossier_id)


@router.delete(
    "/dossiers/{dossier_id}/exercices/{date_cloture}", status_code=status.HTTP_204_NO_CONTENT
)
def supprimer(session: SessionDep, dossier_id: int, date_cloture: date) -> None:
    try:
        import_depots.supprimer_exercice(session, dossier_id, date_cloture)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except ImportRefuseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.delete(
    "/dossiers/{dossier_id}/imports/{fichier_id}", response_model=import_depots.SuppressionImport
)
def supprimer_fichier(
    request: Request, session: SessionDep, dossier_id: int, fichier_id: int
) -> import_depots.SuppressionImport:
    """Retire un fichier importé de l'analyse ; les exercices sont reconstitués à partir des
    fichiers restants (corrections et saisies manuelles conservées)."""
    settings: Settings = request.app.state.settings
    try:
        return import_depots.supprimer_import(
            session,
            dossier_id,
            fichier_id,
            client_llm=_client_llm(settings),
            modele_llm=settings.modele_llm,
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except ImportRefuseError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None

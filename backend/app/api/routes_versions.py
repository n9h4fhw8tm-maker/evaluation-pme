"""Historique des versions d'un dossier (SPEC §12) : instantanés, liste, restauration."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import ParametresDep, SessionDep
from app.core.types import Modele
from app.models.dossier import Dossier
from app.services import depot_dossiers, versions
from app.services.depot_dossiers import DossierIntrouvableError
from app.services.versions import Version, VersionIntrouvableError
from app.synthese.dossier import evaluer_dossier

router = APIRouter(tags=["versions"])


class NouvelleVersion(Modele):
    libelle: str


def _resume(
    session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> versions.ResumeResultats:
    try:
        dossier = depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return versions.resume(evaluer_dossier(dossier, parametres))


@router.get("/dossiers/{dossier_id}/versions", response_model=list[Version])
def lister(session: SessionDep, dossier_id: int) -> list[Version]:
    try:
        return versions.lister(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


@router.post(
    "/dossiers/{dossier_id}/versions", response_model=Version, status_code=status.HTTP_201_CREATED
)
def creer(
    session: SessionDep, parametres: ParametresDep, dossier_id: int, corps: NouvelleVersion
) -> Version:
    resume = _resume(session, parametres, dossier_id)
    return versions.creer(session, dossier_id, corps.libelle, resume)


@router.post("/dossiers/{dossier_id}/versions/{version_id}/restaurer", response_model=Dossier)
def restaurer(
    session: SessionDep, parametres: ParametresDep, dossier_id: int, version_id: int
) -> Dossier:
    resume = _resume(session, parametres, dossier_id)
    try:
        return versions.restaurer(session, dossier_id, version_id, resume)
    except VersionIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None

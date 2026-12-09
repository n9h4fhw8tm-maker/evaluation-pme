"""Routes des dossiers : liste avec recherche, création, lecture, mise à jour, duplication."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import field_validator

from app.api.deps import SessionDep
from app.core.types import Modele
from app.methodes.secteurs import secteur
from app.models.dossier import Contexte, Dossier, Societe
from app.services import depot_dossiers
from app.services.depot_dossiers import DossierIntrouvableError

router = APIRouter(prefix="/dossiers", tags=["dossiers"])


def _secteur_connu(c: Contexte | None) -> Contexte | None:
    if c is not None and c.secteur_reference and secteur(c.secteur_reference) is None:
        raise ValueError(f"Secteur de référence inconnu : {c.secteur_reference}")
    return c


class DossierCreation(Modele):
    societe: Societe
    contexte: Contexte = Contexte()

    _secteur = field_validator("contexte")(_secteur_connu)


class DossierMiseAJour(Modele):
    societe: Societe | None = None
    contexte: Contexte | None = None

    _secteur = field_validator("contexte")(_secteur_connu)


class DossierResume(Modele):
    id: int
    denomination: str
    bce: str | None
    forme_juridique: str | None
    date_evaluation: date | None
    objet: str | None
    profil: str | None
    nombre_exercices: int
    modifie_le: datetime
    archive_le: datetime | None = None


def _introuvable(dossier_id: int) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"Dossier {dossier_id} introuvable.")


@router.get("", response_model=list[DossierResume])
def lister(
    session: SessionDep,
    q: str | None = Query(default=None, max_length=200),
    archives: bool = False,
) -> list[DossierResume]:
    """Dossiers en cours ; `archives=true` : dossiers archivés."""
    return [
        DossierResume(
            id=d.id or 0,
            denomination=d.denomination,
            bce=d.bce,
            forme_juridique=d.forme_juridique,
            date_evaluation=d.date_evaluation,
            objet=d.objet,
            profil=d.profil,
            nombre_exercices=n,
            modifie_le=d.modifie_le,
            archive_le=d.archive_le,
        )
        for d, n in depot_dossiers.lister(session, q, archives=archives)
    ]


@router.get("/archives/nombre")
def nombre_archives(session: SessionDep) -> dict[str, int]:
    return {"nombre": depot_dossiers.nombre_archives(session)}


@router.post("", response_model=Dossier, status_code=status.HTTP_201_CREATED)
def creer(session: SessionDep, corps: DossierCreation) -> Dossier:
    return depot_dossiers.creer(session, corps.societe, corps.contexte)


@router.get("/{dossier_id}", response_model=Dossier)
def lire(session: SessionDep, dossier_id: int) -> Dossier:
    try:
        return depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError:
        raise _introuvable(dossier_id) from None


@router.patch("/{dossier_id}", response_model=Dossier)
def mettre_a_jour(session: SessionDep, dossier_id: int, corps: DossierMiseAJour) -> Dossier:
    try:
        return depot_dossiers.mettre_a_jour(session, dossier_id, corps.societe, corps.contexte)
    except DossierIntrouvableError:
        raise _introuvable(dossier_id) from None


@router.post("/{dossier_id}/dupliquer", response_model=Dossier, status_code=status.HTTP_201_CREATED)
def dupliquer(session: SessionDep, dossier_id: int) -> Dossier:
    try:
        return depot_dossiers.dupliquer(session, dossier_id)
    except DossierIntrouvableError:
        raise _introuvable(dossier_id) from None


@router.post("/{dossier_id}/archiver", status_code=status.HTTP_204_NO_CONTENT)
def archiver(session: SessionDep, dossier_id: int) -> None:
    try:
        depot_dossiers.archiver(session, dossier_id, archive=True)
    except DossierIntrouvableError:
        raise _introuvable(dossier_id) from None


@router.post("/{dossier_id}/desarchiver", status_code=status.HTTP_204_NO_CONTENT)
def desarchiver(session: SessionDep, dossier_id: int) -> None:
    try:
        depot_dossiers.archiver(session, dossier_id, archive=False)
    except DossierIntrouvableError:
        raise _introuvable(dossier_id) from None


@router.delete("/{dossier_id}", status_code=status.HTTP_204_NO_CONTENT)
def supprimer(session: SessionDep, dossier_id: int) -> None:
    try:
        depot_dossiers.supprimer(session, dossier_id)
    except DossierIntrouvableError:
        raise _introuvable(dossier_id) from None

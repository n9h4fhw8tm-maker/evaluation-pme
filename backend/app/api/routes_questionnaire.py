"""Questionnaire client (phase 13) : lecture, enregistrement, brouillon d'e-mail."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import Field

from app.api.deps import ParametresDep, SessionDep
from app.core.types import Modele
from app.models.questionnaire import Questionnaire
from app.ratios.analyse import analyser
from app.retraitements.donnees_manquantes import PREFIXE
from app.services import depot_dossiers, reglages
from app.services.courriel import BrouillonCourriel, brouillon
from app.services.depot_dossiers import DossierIntrouvableError

router = APIRouter(tags=["questionnaire"])


def _introuvable(exc: LookupError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, str(exc) or "Introuvable.")


@router.get("/dossiers/{dossier_id}/questionnaire", response_model=Questionnaire)
def lire(session: SessionDep, dossier_id: int) -> Questionnaire:
    try:
        return depot_dossiers.lire(session, dossier_id).questionnaire
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


@router.put("/dossiers/{dossier_id}/questionnaire", response_model=Questionnaire)
def enregistrer(session: SessionDep, dossier_id: int, corps: Questionnaire) -> Questionnaire:
    """Enregistre les réponses (toutes facultatives) ; l'analyse en tient compte aussitôt."""
    try:
        return depot_dossiers.enregistrer_questionnaire(session, dossier_id, corps)
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


class DemandesComptables(Modele):
    """Informations comptables manquantes à inclure dans les questions au client."""

    ids: list[str] = Field(default_factory=list, max_length=100)


@router.put(
    "/dossiers/{dossier_id}/questionnaire/demandes-comptables", response_model=Questionnaire
)
def demandes_comptables(
    session: SessionDep, dossier_id: int, corps: DemandesComptables
) -> Questionnaire:
    """Choix, depuis l'écran Import, des informations manquantes à demander au client."""
    try:
        q = depot_dossiers.lire(session, dossier_id).questionnaire
        ids = list(dict.fromkeys(i for i in corps.ids if i.startswith(PREFIXE)))
        return depot_dossiers.enregistrer_questionnaire(
            session, dossier_id, q.model_copy(update={"demandes_comptables": ids})
        )
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


@router.get("/dossiers/{dossier_id}/questionnaire/courriel", response_model=BrouillonCourriel)
def courriel(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> BrouillonCourriel:
    """Brouillon d'e-mail au client pour les questions sans réponse et les pièces attendues."""
    try:
        dossier = depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None
    qoe = analyser(dossier, parametres).qoe
    return brouillon(dossier, qoe.questions if qoe else [], reglages.lire_emetteur(session))

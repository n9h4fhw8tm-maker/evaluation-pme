"""Questionnaire client (phase 13) : lecture, enregistrement, brouillon d'e-mail."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import ParametresDep, SessionDep
from app.models.questionnaire import Questionnaire
from app.ratios.analyse import analyser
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


@router.get("/dossiers/{dossier_id}/questionnaire/courriel", response_model=BrouillonCourriel)
def courriel(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> BrouillonCourriel:
    """Brouillon d'e-mail au client pour les questions sans réponse et les pièces attendues."""
    try:
        dossier = depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None
    qoe = analyser(dossier, parametres).qoe
    return brouillon(dossier, qoe.questions if qoe else [], reglages.lire_emetteur(session))

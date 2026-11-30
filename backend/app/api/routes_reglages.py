"""Réglages globaux : coordonnées de l'émetteur de la présentation client."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.presentation.modele import Emetteur
from app.services import reglages

router = APIRouter(tags=["reglages"])


@router.get("/reglages/emetteur", response_model=Emetteur)
def lire(session: SessionDep) -> Emetteur:
    return reglages.lire_emetteur(session)


@router.put("/reglages/emetteur", response_model=Emetteur)
def enregistrer(session: SessionDep, emetteur: Emetteur) -> Emetteur:
    return reglages.enregistrer_emetteur(session, emetteur)

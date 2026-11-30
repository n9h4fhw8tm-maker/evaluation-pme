"""Dépendances FastAPI partagées (session de base de données, paramètres)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlmodel import Session

from app.core.parametres import JeuParametres


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.moteur) as session:
        yield session


def get_parametres(request: Request) -> JeuParametres:
    parametres: JeuParametres = request.app.state.parametres
    return parametres


SessionDep = Annotated[Session, Depends(get_session)]
ParametresDep = Annotated[JeuParametres, Depends(get_parametres)]

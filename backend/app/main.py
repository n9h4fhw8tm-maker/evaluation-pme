"""Point d'entrée FastAPI. Lancement : `uvicorn app.main:app --reload` (voir Makefile)."""

from __future__ import annotations

import decimal
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    routes_analyse,
    routes_dossiers,
    routes_exports,
    routes_import,
    routes_marche,
    routes_methodes,
    routes_questionnaire,
    routes_referentiels,
    routes_reglages,
    routes_synthese,
    routes_versions,
)
from app.core.decimal_utils import CONTEXTE
from app.core.parametres import charger_parametres
from app.methodes import registry
from app.models.db import creer_moteur, initialiser_base
from app.settings import Settings, get_settings


def creer_app(settings: Settings | None = None) -> FastAPI:
    config = settings or get_settings()

    @asynccontextmanager
    async def cycle_de_vie(app: FastAPI) -> AsyncIterator[None]:
        decimal.setcontext(CONTEXTE)
        if config.database_url.startswith("sqlite:///"):
            Path(config.database_url.removeprefix("sqlite:///")).parent.mkdir(
                parents=True, exist_ok=True
            )
        moteur = creer_moteur(config.database_url)
        initialiser_base(moteur)
        app.state.moteur = moteur
        app.state.settings = config
        app.state.parametres = charger_parametres(config.fichier_parametres)
        registry.decouvrir()
        yield
        moteur.dispose()

    app = FastAPI(
        title="Évaluation de sociétés privées belges",
        version="0.1.0",
        lifespan=cycle_de_vie,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origines,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(routes_referentiels.router, prefix="/api")
    app.include_router(routes_dossiers.router, prefix="/api")
    app.include_router(routes_import.router, prefix="/api")
    app.include_router(routes_analyse.router, prefix="/api")
    app.include_router(routes_methodes.router, prefix="/api")
    app.include_router(routes_synthese.router, prefix="/api")
    app.include_router(routes_exports.router, prefix="/api")
    app.include_router(routes_versions.router, prefix="/api")
    app.include_router(routes_reglages.router, prefix="/api")
    app.include_router(routes_questionnaire.router, prefix="/api")
    app.include_router(routes_marche.router, prefix="/api")
    return app


app = creer_app()

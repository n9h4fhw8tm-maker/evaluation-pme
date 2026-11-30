"""Configuration de l'application (variables d'environnement, fichier .env)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

RACINE_BACKEND = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=RACINE_BACKEND.parent / ".env", extra="ignore")

    database_url: str = f"sqlite:///{RACINE_BACKEND / 'data' / 'evaluation.db'}"
    dossier_uploads: Path = RACINE_BACKEND / "data" / "uploads"
    fichier_parametres: Path = RACINE_BACKEND / "config" / "parametres_belgique.yaml"
    anthropic_api_key: str | None = None  # absente → extraction de secours LLM désactivée
    modele_llm: str = "claude-sonnet-5-5"
    cors_origines: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def llm_disponible(self) -> bool:
        return bool(self.anthropic_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()

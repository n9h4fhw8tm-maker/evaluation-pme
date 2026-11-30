from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import creer_app
from app.settings import Settings

RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER_FIXTURES = RACINE_PROJET / "fixtures" / "raw"


def bce_valide(base8: str) -> str:
    """Construit un numéro BCE valide (clé modulo 97) à partir de 8 chiffres — données fictives."""
    return f"{base8}{97 - int(base8) % 97:02d}"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        anthropic_api_key=None,
        dossier_uploads=tmp_path / "uploads",
    )
    with TestClient(creer_app(settings)) as c:
        yield c

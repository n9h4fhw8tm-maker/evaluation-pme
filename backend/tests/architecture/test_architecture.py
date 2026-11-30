"""Garde-fous d'architecture (CLAUDE.md) : pas de float, cœur de calcul pur."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[2] / "app"
COEUR = ["core", "controles", "retraitements", "ratios", "methodes", "synthese"]
IMPORTS_INTERDITS_COEUR = (
    "fastapi",
    "sqlmodel",
    "sqlalchemy",
    "app.api",
    "app.models.db",
    "app.services",
)


def _fichiers(dossiers: list[str]) -> list[Path]:
    return sorted(p for d in dossiers for p in (APP / d).rglob("*.py"))


def _usages_float(arbre: ast.AST) -> list[int]:
    lignes = []
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, float):
            lignes.append(noeud.lineno)
        if (
            isinstance(noeud, ast.Call)
            and isinstance(noeud.func, ast.Name)
            and noeud.func.id == "float"
        ):
            lignes.append(noeud.lineno)
    return lignes


@pytest.mark.parametrize(
    "fichier",
    _fichiers([*COEUR, "models", "extraction", "api", "services"]),
    ids=lambda p: str(p.relative_to(APP)),
)
def test_aucun_float(fichier: Path) -> None:
    lignes = _usages_float(ast.parse(fichier.read_text(encoding="utf-8")))
    assert not lignes, f"float utilisé dans {fichier.name}, lignes {lignes}"


@pytest.mark.parametrize("fichier", _fichiers(COEUR), ids=lambda p: str(p.relative_to(APP)))
def test_coeur_independant_de_l_api_et_de_la_base(fichier: Path) -> None:
    arbre = ast.parse(fichier.read_text(encoding="utf-8"))
    for noeud in ast.walk(arbre):
        modules: list[str] = []
        if isinstance(noeud, ast.Import):
            modules = [a.name for a in noeud.names]
        elif isinstance(noeud, ast.ImportFrom) and noeud.module:
            modules = [noeud.module]
        for m in modules:
            assert not m.startswith(IMPORTS_INTERDITS_COEUR), f"{fichier.name} importe {m}"


def test_detecteur_de_float_fonctionne() -> None:
    assert _usages_float(ast.parse("x = 0.5\ny = float('1')")) == [1, 2]
    assert _usages_float(ast.parse("from decimal import Decimal\nx = Decimal('0.5')")) == []

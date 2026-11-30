"""Génère frontend/src/test-fixtures/analyse.json : réponse `Analyse` réelle du backend sur le
dossier fictif des tests unitaires (tests/unit/test_analyse.py), pour les tests de l'interface.

Usage : backend/.venv/bin/python tools/generer_analyse_frontend.py
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))

from app.core.parametres import charger_parametres  # noqa: E402
from app.models.dossier import Dossier, Societe  # noqa: E402
from app.ratios.analyse import analyser  # noqa: E402
from tests.unit.test_analyse import (  # noqa: E402
    COMPTES_2024,
    COMPTES_2025,
    N1,
    RETRAITEMENTS,
    N,
    exercice,
)


def main() -> None:
    dossier = Dossier(
        id=1,
        societe=Societe(denomination="Société fictive SRL", forme_juridique="SRL"),
        exercices=[exercice(COMPTES_2024, N1), exercice(COMPTES_2025, N)],
        retraitements=RETRAITEMENTS,
    )
    parametres = charger_parametres(RACINE / "backend" / "config" / "parametres_belgique.yaml")
    sortie = RACINE / "frontend" / "src" / "test-fixtures" / "analyse.json"
    json = analyser(dossier, parametres).model_dump_json(indent=1)
    sortie.write_text(json + "\n", encoding="utf-8")
    print(f"{sortie.relative_to(RACINE)} écrit")


if __name__ == "__main__":
    main()

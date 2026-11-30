"""Génère les fixtures de l'interface (frontend/src/test-fixtures/) : réponses réelles du backend
sur le dossier fictif des tests unitaires (tests/unit/test_analyse.py).
- analyse.json : `Analyse` (phase 3) ;
- evaluation.json : `Evaluation` (phase 4), même dossier en PME opérationnelle, secteur
  « Machinery », OLO 10 ans fictive de 3,1 % ;
- synthese.json : réponse de `GET /dossiers/{id}/synthese` (phase 6) pour ce même dossier.

Usage : backend/.venv/bin/python tools/generer_analyse_frontend.py
"""

from __future__ import annotations

import json as json_module
import sys
from decimal import Decimal
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))

from app.core.parametres import charger_parametres
from app.methodes import registry
from app.methodes.moteur import evaluation_dossier
from app.synthese.dossier import evaluer_dossier
from app.models.dossier import Contexte, Dossier, Hypothese, ProfilSociete, Societe
from app.ratios.analyse import analyser
from tests.unit.test_analyse import (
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
    parametres = charger_parametres(
        RACINE / "backend" / "config" / "parametres_belgique.yaml"
    )
    sortie = RACINE / "frontend" / "src" / "test-fixtures" / "analyse.json"
    json = analyser(dossier, parametres).model_dump_json(indent=1)
    sortie.write_text(json + "\n", encoding="utf-8")
    print(f"{sortie.relative_to(RACINE)} écrit")

    registry.decouvrir()
    evalue = dossier.model_copy(
        update={
            "contexte": Contexte(
                profil=ProfilSociete.PME_OPERATIONNELLE, secteur_reference="Machinery"
            ),
            "hypotheses": {
                "rf_olo_10_ans": Hypothese(
                    cle="rf_olo_10_ans",
                    valeur=Decimal("0.031"),
                    source="fictive",
                    surchargee=True,
                )
            },
        }
    )
    sortie = sortie.with_name("evaluation.json")
    evaluation = evaluation_dossier(evalue, analyser(evalue, parametres))
    sortie.write_text(evaluation.model_dump_json(indent=1) + "\n", encoding="utf-8")
    print(f"{sortie.relative_to(RACINE)} écrit")

    complete = evaluer_dossier(evalue, parametres)
    synthese = {
        "synthese": complete.synthese.model_dump(mode="json"),
        "justification_ponderation": None,
        "commentaire": None,
        "trame_commentaire": complete.trame_commentaire,
        "llm_disponible": False,
    }
    sortie = sortie.with_name("synthese.json")
    sortie.write_text(json_module.dumps(synthese, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"{sortie.relative_to(RACINE)} écrit")


if __name__ == "__main__":
    main()

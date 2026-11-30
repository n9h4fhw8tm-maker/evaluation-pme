"""Génère les JSON attendus des tests de référence à partir des CSV publiés par la BNB.

Pour chaque dépôt fixtures/cbso/<bce>/<reference>.csv : fixtures/attendus/<bce>/<reference>.json
contenant l'identification et toutes les valeurs par code, telles que publiées (source officielle).
Les tests vérifient ensuite que le XBRL et le PDF du même dépôt produisent ces valeurs.

Usage : backend/.venv/bin/python -I tools/generer_attendus.py
"""

import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "backend"))

from app.extraction.csv_bnb import extraire_csv  # noqa: E402


def main() -> None:
    n = 0
    for csv in sorted((RACINE / "fixtures" / "cbso").glob("*/*.csv")):
        r = extraire_csv(csv.read_bytes(), csv.name)
        ex = r.exercice_principal()
        assert ex is not None
        attendu = {
            "source": f"CSV officiel BNB {csv.name}",
            "metadonnees": r.metadonnees.model_dump(mode="json", exclude_none=True),
            "exercice": {
                "date_debut": ex.date_debut.isoformat() if ex.date_debut else None,
                "date_cloture": ex.date_cloture.isoformat(),
                "duree_mois": ex.duree_mois,
                "lignes": {
                    c: format(v.valeur, "f")
                    for c, v in sorted(ex.lignes.items())
                    if v.valeur is not None
                },
            },
        }
        cible = RACINE / "fixtures" / "attendus" / csv.parent.name / f"{csv.stem}.json"
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(
            json.dumps(attendu, indent=2, ensure_ascii=False) + "\n", "utf-8"
        )
        n += 1
    print(f"{n} fichiers attendus écrits dans fixtures/attendus/")


if __name__ == "__main__":
    main()

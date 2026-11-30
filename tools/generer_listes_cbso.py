"""Extrait des listes de codes CBSO (formes juridiques) vers backend/app/extraction/data/.

Source : reference/bnb/cbso_webservices_codes_lists_1.00.07_20230310.xlsx (onglet legal_forms_labels).
Usage : python -I tools/generer_listes_cbso.py
"""

import csv
from pathlib import Path

import openpyxl

RACINE = Path(__file__).resolve().parent.parent
SOURCE = RACINE / "reference/bnb/cbso_webservices_codes_lists_1.00.07_20230310.xlsx"
SORTIE = RACINE / "backend/app/extraction/data/formes_juridiques.csv"


def main() -> None:
    wb = openpyxl.load_workbook(SOURCE, read_only=True)
    lignes = list(wb["legal_forms_labels"].iter_rows(values_only=True))
    entete = list(lignes[0])
    with SORTIE.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["code", "libelle_fr", "libelle_nl"])
        for ligne in lignes[1:]:
            d = dict(zip(entete, ligne, strict=False))
            w.writerow(
                [str(d["code"]).removeprefix("lgf:m"), d["label_fr"], d["label_nl"]]
            )
    print(
        f"{len(lignes) - 1} formes juridiques écrites dans {SORTIE.relative_to(RACINE)}"
    )


if __name__ == "__main__":
    main()

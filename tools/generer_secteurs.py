"""Génère backend/app/methodes/data/secteurs_europe.csv depuis les fichiers publics de Damodaran.

Sources (A. Damodaran, NYU Stern, données « Europe », copies dans reference/damodaran/) :
- betaEurope.xls — bêta, D/E, taux d'impôt effectif, bêta désendetté (corrigé ou non de la
  trésorerie), par secteur ;
- vebitdaEurope.xls — multiples EV/EBITDA et EV/EBIT (sociétés à EBITDA positif), par secteur.
https://pages.stern.nyu.edu/~adamodar/pc/datasets/{betaEurope,vebitdaEurope}.xls

Chaque cellule Excel (nombre binaire) est écrite par sa représentation la plus courte (`repr`),
sans calcul ni arrondi. Les secteurs sont appariés par leur nom exact.

Usage : backend/.venv/bin/python -I tools/generer_secteurs.py reference/damodaran
"""

from __future__ import annotations

import csv
import sys
from datetime import date, timedelta
from pathlib import Path

import xlrd

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE / "backend" / "app" / "methodes" / "data" / "secteurs_europe.csv"
ORIGINE_EXCEL = date(1899, 12, 30)
BETAS = {
    "Number of firms": "nombre_societes",
    "Beta ": "beta",
    "D/E Ratio": "dette_sur_fonds_propres",
    "Effective Tax rate": "taux_impot_effectif",
    "Unlevered beta": "beta_desendette",
    "Unlevered beta corrected for cash": "beta_desendette_hors_tresorerie",
}
MULTIPLES = {3: "ev_ebitda", 4: "ev_ebit"}  # colonnes « Only positive EBITDA firms »


def texte(valeur: object) -> str:
    if isinstance(valeur, float):
        return str(int(valeur)) if valeur.is_integer() else repr(valeur)
    return str(valeur).strip()


def lire(fichier: Path) -> tuple[date, xlrd.sheet.Sheet, int]:
    feuille = xlrd.open_workbook(str(fichier)).sheet_by_name("Industry Averages")
    maj = ORIGINE_EXCEL + timedelta(days=int(feuille.cell_value(0, 1)))
    entete = next(
        r for r in range(feuille.nrows) if feuille.cell_value(r, 0) == "Industry Name"
    )
    return maj, feuille, entete


def main(dossier: Path) -> None:
    maj_b, fb, eb = lire(dossier / "betaEurope.xls")
    maj_m, fm, em = lire(dossier / "vebitdaEurope.xls")
    noms = [str(fb.cell_value(eb, c)) for c in range(fb.ncols)]
    multiples = {
        texte(fm.cell_value(r, 0)): {
            v: texte(fm.cell_value(r, c)) for c, v in MULTIPLES.items()
        }
        for r in range(em + 1, fm.nrows)
        if texte(fm.cell_value(r, 0))
    }
    lignes = []
    for r in range(eb + 1, fb.nrows):
        secteur = texte(fb.cell_value(r, 0))
        if not secteur:
            continue
        ligne = {"secteur": secteur}
        ligne |= {v: texte(fb.cell_value(r, noms.index(k))) for k, v in BETAS.items()}
        ligne |= multiples.get(secteur, dict.fromkeys(MULTIPLES.values(), ""))
        lignes.append(ligne)
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    with SORTIE.open("w", encoding="utf-8", newline="") as f:
        f.write(f"# Damodaran (NYU Stern), Europe — bêtas du {maj_b.isoformat()}, ")
        f.write(f"multiples du {maj_m.isoformat()}\n")
        f.write(
            "# https://pages.stern.nyu.edu/~adamodar/pc/datasets/betaEurope.xls ; vebitdaEurope.xls\n"
        )
        champs = ["secteur", *BETAS.values(), *MULTIPLES.values()]
        w = csv.DictWriter(f, fieldnames=champs, lineterminator="\n")
        w.writeheader()
        w.writerows(lignes)
    print(f"{SORTIE.relative_to(RACINE)} : {len(lignes)} secteurs")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

"""Génère le référentiel des codes BNB utilisé par l'application.

Entrées :
- reference/bnb/codes_modeles.csv  (extrait des modèles officiels par extraire_codes_modeles.py)
- reference/bnb/codes_vus_en_fixture.txt (codes rencontrés avec une valeur dans une fixture réelle)
Sortie :
- backend/app/extraction/data/codes_bnb.csv

Usage : python -I tools/generer_codes_bnb.py
"""

import csv
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ENTREE = RACINE / "reference/bnb/codes_modeles.csv"
FIXTURES = RACINE / "reference/bnb/codes_vus_en_fixture.txt"
SORTIE = RACINE / "backend/app/extraction/data/codes_bnb.csv"

SCHEMA = {"complet": "complet", "abrege": "abrege", "micro": "micro"}
# Sections « bilan social » : tableaux à plusieurs colonnes mal lus par l'extracteur → à vérifier
SECTIONS_BILAN_SOCIAL = {"complet": "10", "abrege": "12", "micro": "11"}
# Libellés contextuels (sous-rubriques) complétés à partir du titre de leur rubrique dans le modèle
LIBELLES_COMPLETS = {
    "691": "Affectation à l'apport",
    "6920": "Affectation à la réserve légale",
    "6921": "Affectation aux autres réserves",
    "791": "Prélèvement sur l'apport",
    "792": "Prélèvement sur les réserves",
    "8079": "Amortissements et réductions de valeur actés (immobilisations incorporelles)",
    "8279": "Amortissements et réductions de valeur actés (immobilisations corporelles)",
    "20/58": "TOTAL DE L'ACTIF",
    "10/49": "TOTAL DU PASSIF",
}
TOTAUX = {
    "20/58": "3.1",
    "10/49": "3.2",
}  # lignes de total sans pointillés après le code


def main() -> None:
    vus = {
        ligne.strip()
        for ligne in FIXTURES.read_text(encoding="utf-8").splitlines()
        if ligne.strip() and not ligne.startswith("#")
    }
    codes: dict[str, dict[str, object]] = {}
    for r in csv.DictReader(ENTREE.open(encoding="utf-8")):
        schema, capital = r["modele"].split("-", 1)
        social = r["section"] == SECTIONS_BILAN_SOCIAL[schema]
        # un même numéro peut désigner une rubrique du bilan et une ligne du bilan social
        cle = f"{r['code']}#social" if social else r["code"]
        e = codes.setdefault(
            cle,
            {
                "code": r["code"],
                "libelle": r["libelle"],
                "section": r["section"],
                "complet": False,
                "abrege": False,
                "micro": False,
                "avec_capital": False,
                "sans_capital": False,
                "bilan_social": social,
            },
        )
        e[schema] = True
        e["avec_capital" if capital == "capital" else "sans_capital"] = True
    for code, section in TOTAUX.items():
        codes[code] = {
            "code": code,
            "libelle": "",
            "section": section,
            "complet": True,
            "abrege": True,
            "micro": True,
            "avec_capital": True,
            "sans_capital": True,
            "bilan_social": False,
        }
    lignes = []
    for e in codes.values():
        code = str(e["code"])
        if code in LIBELLES_COMPLETS and not e["bilan_social"]:
            e["libelle"] = LIBELLES_COMPLETS[code]
        if e["bilan_social"]:
            statut, preuve = (
                "TODO-VERIFIER",
                "modele (tableau du bilan social; lecture à confirmer)",
            )
        elif code in vus:
            statut, preuve = "VERIFIE", "modele+fixture"
        else:
            statut, preuve = "VERIFIE", "modele"
        lignes.append({**e, "statut": statut, "preuve": preuve})
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    with SORTIE.open("w", newline="", encoding="utf-8") as f:
        champs = [
            "code",
            "libelle",
            "section",
            "complet",
            "abrege",
            "micro",
            "avec_capital",
            "sans_capital",
            "bilan_social",
            "statut",
            "preuve",
        ]
        w = csv.DictWriter(f, fieldnames=champs)
        w.writeheader()
        for ligne in lignes:
            w.writerow(
                {k: (int(v) if isinstance(v, bool) else v) for k, v in ligne.items()}
            )
    print(f"{len(lignes)} codes écrits dans {SORTIE.relative_to(RACINE)}")


if __name__ == "__main__":
    main()

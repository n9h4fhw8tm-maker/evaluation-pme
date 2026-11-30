"""Extrait la liste des codes de rubrique des modèles officiels BNB (PDF) vers un CSV.

Usage : python -I tools/extraire_codes_modeles.py reference/bnb reference/bnb/codes_modeles.csv
Source : modèles normalisés publiés par la Centrale des Bilans (release 2021, v8).
"""

import csv
import re
import sys
from pathlib import Path

import pdfplumber

MODELES = {
    "release_2021_fr_modele_c_societes_a_capital_v8.pdf": "complet-capital",
    "release_2021_fr_modele_c_societes_sans_capital_v8.pdf": "complet-sans-capital",
    "release_2021_fr_modele_a_societes_a_capital_v8.pdf": "abrege-capital",
    "release_2021_fr_modele_a_societes_sans_capital_v8.pdf": "abrege-sans-capital",
    "release_2021_fr_modele_m_societes_a_capital_v8.pdf": "micro-capital",
    "release_2021_fr_modele_m_societes_sans_capital_v8.pdf": "micro-sans-capital",
}
# code : chiffres, éventuel suffixe lettre (A/B) ou P, éventuel intervalle « /nnn »
CODE = r"\d{1,5}[A-Z]?(?:/\d{1,5}[A-Z]?)?"
LIGNE = re.compile(
    rf"^(?P<lib>.*?)[\s.…]*?(?:\s(?P<ann>\d+(?:\.\d+)+))?\s(?P<code>{CODE})(?:\s|$)(?P<reste>[.\s…]*|.*)$"
)
SECTION = re.compile(
    r"^N°\s+\S+\s+(?P<sec>[\d.]+\S*)|^(?P<sec2>[CAM]-(?:cap|app))\s+(?P<sec3>[\d.]+)"
)


def main(dossier: Path, sortie: Path) -> None:
    lignes = []
    for fichier, modele in MODELES.items():
        with pdfplumber.open(dossier / fichier) as pdf:
            for num, page in enumerate(pdf.pages, start=1):
                texte = page.extract_text() or ""
                section = ""
                precedentes: list[
                    str
                ] = []  # lignes de libellé sans code (libellé sur plusieurs lignes)
                for brut in texte.splitlines():
                    m = SECTION.match(brut.strip())
                    if m and not section:
                        section = m.group("sec") or m.group("sec3") or ""
                    jetons = brut.split()
                    # le code est le dernier jeton « code » suivi uniquement de pointillés de saisie
                    idx = None
                    for i in range(len(jetons) - 1, -1, -1):
                        if re.fullmatch(r"[.…]+", jetons[i]):
                            continue
                        idx = i
                        break
                    if idx is None or idx == len(jetons) - 1:
                        precedentes = [*precedentes, brut.strip()][-2:]
                        continue  # pas de pointillés de saisie après le code
                    code = jetons[idx]
                    if not re.fullmatch(CODE, code):
                        precedentes = [*precedentes, brut.strip()][-2:]
                        continue
                    lib_jetons = [
                        j for j in jetons[:idx] if not re.fullmatch(r"[.…]+", j)
                    ]
                    if lib_jetons and re.fullmatch(r"\d+(?:\.\d+)+", lib_jetons[-1]):
                        lib_jetons = lib_jetons[:-1]  # référence d'annexe (ex. 6.1.2)
                    lib = re.sub(r"\.{2,}.*$", "", " ".join(lib_jetons)).strip()
                    if lib and (lib[0].islower() or lib[0] == "(") and precedentes:
                        # suite d'un libellé commencé sur une ou deux lignes précédentes
                        debut = precedentes
                        if len(debut) == 2 and not (
                            debut[1][:1].islower() or debut[1][:1] == "("
                        ):
                            debut = debut[1:]
                        lib = " ".join([*debut, lib])
                    precedentes = []
                    lignes.append(
                        {
                            "modele": modele,
                            "page": num,
                            "section": section,
                            "code": code,
                            "libelle": lib,
                        }
                    )
    with sortie.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f, fieldnames=["modele", "page", "section", "code", "libelle"]
        )
        w.writeheader()
        w.writerows(lignes)
    print(f"{len(lignes)} lignes écrites dans {sortie}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

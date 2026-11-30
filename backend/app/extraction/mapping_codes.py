"""Référentiel des codes de rubrique BNB (modèles de comptes annuels 2020+).

Source unique : data/codes_bnb.csv, généré par tools/generer_codes_bnb.py à partir des modèles
officiels de la Centrale des Bilans (release 2021 v8) et des codes rencontrés dans les fixtures.
Aucun code n'est saisi à la main ici (règle « ne jamais inventer un code BNB »).

Statuts :
- VERIFIE : le code figure dans un modèle officiel (et, selon `preuve`, dans une fixture réelle) ;
- TODO-VERIFIER : lecture à confirmer (tableaux du bilan social).

Ce module expose aussi :
- les identités comptables vérifiées sur les fixtures (base des contrôles de cohérence) ;
- la correspondance « code de modèle CBSO → schéma ».
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from importlib import resources

from app.models.dossier import Schema


class StatutCode(StrEnum):
    VERIFIE = "VERIFIE"
    TODO_VERIFIER = "TODO-VERIFIER"


@dataclass(frozen=True, slots=True)
class CodeBNB:
    code: str
    libelle: str
    section: str
    schemas: frozenset[Schema]
    avec_capital: bool
    sans_capital: bool
    bilan_social: bool
    statut: StatutCode
    preuve: str

    @property
    def vu_en_fixture(self) -> bool:
        return "fixture" in self.preuve


@cache
def referentiel() -> dict[str, CodeBNB]:
    """Codes du bilan, du compte de résultats, des affectations et des annexes (hors bilan social).

    Clé = code tel qu'imprimé dans le modèle (ex. "20/58", "76A", "8199").
    """
    codes: dict[str, CodeBNB] = {}
    for c in _tous_les_codes():
        if not c.bilan_social:
            codes[c.code] = c
    return codes


@cache
def referentiel_bilan_social() -> dict[str, CodeBNB]:
    return {c.code: c for c in _tous_les_codes() if c.bilan_social}


@cache
def _tous_les_codes() -> tuple[CodeBNB, ...]:
    fichier = resources.files("app.extraction").joinpath("data/codes_bnb.csv")
    with fichier.open(encoding="utf-8") as f:
        lignes = list(csv.DictReader(f))
    return tuple(
        CodeBNB(
            code=ligne["code"],
            libelle=ligne["libelle"],
            section=ligne["section"],
            schemas=frozenset(s for s in Schema if ligne[s.value] == "1"),
            avec_capital=ligne["avec_capital"] == "1",
            sans_capital=ligne["sans_capital"] == "1",
            bilan_social=ligne["bilan_social"] == "1",
            statut=StatutCode(ligne["statut"]),
            preuve=ligne["preuve"],
        )
        for ligne in lignes
    )


def code_exercice_precedent(code: str) -> str | None:
    """Code de base si `code` désigne l'exercice précédent (suffixe P, ex. « 8199P » → « 8199 »).

    Convention constatée dans les CSV CBSO (14P, 8199P, 8329P). « 14P » est par ailleurs une
    rubrique à part entière du tableau des affectations.
    """
    if code.endswith("P") and code[:-1] in referentiel():
        return code[:-1]
    return None


def est_code_connu(code: str) -> bool:
    return code in referentiel() or code_exercice_precedent(code) is not None


# --- Modèles de dépôt CBSO → schéma --------------------------------------------------------------
# Source : reference/bnb/cbso_webservices_codes_lists_1.00.07_20230310.xlsx, onglet « models ».
# Les suffixes « -f », « -a », « -o » et « -p » (variantes de dépôt) sont ignorés.
SCHEMA_PAR_MODELE: dict[str, tuple[Schema, bool]] = {
    # identifiant : (schéma, société à capital)
    "m02": (Schema.COMPLET, True),
    "m82": (Schema.COMPLET, False),
    "m01": (Schema.ABREGE, True),
    "m81": (Schema.ABREGE, False),
    "m07": (Schema.MICRO, True),
    "m87": (Schema.MICRO, False),
}


def schema_depuis_code_modele(code_modele: str) -> tuple[Schema, bool] | None:
    """« m87-f » → (micro, sans capital). `None` si le modèle est hors périmètre V1."""
    racine = code_modele.strip().lower().split("-")[0]
    return SCHEMA_PAR_MODELE.get(racine)


# --- Identités comptables -------------------------------------------------------------------------
# Vérifiées sur les modèles officiels et sur les fixtures réelles (docs/CODES_BNB_A_VERIFIER.md §2).
# Chaque terme : (signe, code). Un code absent d'un dépôt vaut « non publié » ; le contrôle de
# cohérence (phase 3) décidera s'il peut être traité comme nul (rubrique vide) ou s'il manque.


@dataclass(frozen=True, slots=True)
class Identite:
    id: str
    total: str
    termes: tuple[tuple[int, str], ...]
    schemas: frozenset[Schema]
    description: str


_TOUS = frozenset(Schema)
_AM = frozenset({Schema.ABREGE, Schema.MICRO})

IDENTITES: tuple[Identite, ...] = (
    Identite(
        "total_actif", "20/58", ((1, "20"), (1, "21/28"), (1, "29/58")), _TOUS, "Total de l'actif"
    ),
    Identite(
        "actifs_immobilises",
        "21/28",
        ((1, "21"), (1, "22/27"), (1, "28")),
        _TOUS,
        "Actifs immobilisés",
    ),
    Identite(
        "immo_corporelles",
        "22/27",
        ((1, "22"), (1, "23"), (1, "24"), (1, "25"), (1, "26"), (1, "27")),
        _TOUS,
        "Immobilisations corporelles",
    ),
    Identite(
        "actifs_circulants",
        "29/58",
        ((1, "29"), (1, "3"), (1, "40/41"), (1, "50/53"), (1, "54/58"), (1, "490/1")),
        _TOUS,
        "Actifs circulants",
    ),
    Identite("creances_1an", "40/41", ((1, "40"), (1, "41")), _TOUS, "Créances à un an au plus"),
    Identite(
        "total_passif", "10/49", ((1, "10/15"), (1, "16"), (1, "17/49")), _TOUS, "Total du passif"
    ),
    Identite(
        "capitaux_propres",
        "10/15",
        # 19 « vient en déduction des autres composantes des capitaux propres » (note du modèle)
        ((1, "10/11"), (1, "12"), (1, "13"), (1, "14"), (1, "15"), (-1, "19")),
        _TOUS,
        "Capitaux propres",
    ),
    Identite(
        "dettes",
        "17/49",
        ((1, "17"), (1, "42/48"), (1, "492/3")),
        _TOUS,
        "Dettes (comptes de régularisation inclus)",
    ),
    Identite(
        "dettes_1an",
        "42/48",
        ((1, "42"), (1, "43"), (1, "44"), (1, "46"), (1, "45"), (1, "47/48")),
        _TOUS,
        "Dettes à un an au plus",
    ),
    Identite(
        "resultat_exploitation_am",
        "9901",
        (
            (1, "9900"),
            (-1, "62"),
            (-1, "630"),
            (-1, "631/4"),
            (-1, "635/8"),
            (-1, "640/8"),
            (1, "649"),
            (-1, "66A"),
        ),
        _AM,
        "Bénéfice d'exploitation (schémas abrégé et micro, à partir de la marge brute)",
    ),
    Identite(
        "resultat_avant_impots",
        "9903",
        ((1, "9901"), (1, "75/76B"), (-1, "65/66B")),
        _TOUS,
        "Bénéfice de l'exercice avant impôts",
    ),
    Identite(
        "resultat_exercice",
        "9904",
        ((1, "9903"), (1, "780"), (-1, "680"), (-1, "67/77")),
        _TOUS,
        "Bénéfice de l'exercice",
    ),
    Identite(
        "resultat_a_affecter",
        "9905",
        ((1, "9904"), (1, "789"), (-1, "689")),
        _TOUS,
        "Bénéfice de l'exercice à affecter",
    ),
    Identite(
        "benefice_a_affecter",
        "9906",
        ((1, "9905"), (1, "14P")),
        _TOUS,
        "Bénéfice à affecter (avec report de l'exercice précédent)",
    ),
    Identite(
        "valeur_acquisition_corporelles",
        "8199",
        ((1, "8199P"), (1, "8169"), (-1, "8179"), (1, "8189")),
        _AM,
        "Annexe : valeur d'acquisition des immobilisations corporelles",
    ),
    Identite(
        "immo_corporelles_annexe",
        "22/27",
        ((1, "8199"), (1, "8259"), (-1, "8329")),
        _AM,
        "Annexe : valeur nette = acquisition + plus-values − amortissements",
    ),
)

"""Petit langage d'expressions des formules tracées (décision Q9 : formules Excel réelles).

Une formule lisible de `Calcul` (ex. « 9901 + 630 + 631/4 + 635/8 », « 10/15 ÷ 10/49 ») est
découpée en jetons séparés par des espaces : opérateurs (+ − × ÷ et leurs équivalents ASCII),
parenthèses, nombres, et noms d'entrées du calcul (codes BNB compris : « 631/4 » est un nom,
« / » seul est une division). Une formule contenant un mot inconnu (texte descriptif) n'est pas
traduisible : `analyser()` renvoie None.

- `evaluer()` calcule l'expression en Decimal (vérification avant traduction) ;
- `vers_excel()` produit la formule Excel avec les références de cellules des entrées.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, DivisionByZero, InvalidOperation

OPERATEURS = {"+": "+", "-": "-", "−": "-", "×": "*", "*": "*", "÷": "/", "/": "/"}
PRIORITE = {"+": 1, "-": 1, "*": 2, "/": 2}
NOMBRE = re.compile(r"^\d+(\.\d+)?$")


@dataclass(frozen=True)
class Jeton:
    genre: str  # « op », « (», « ) », « nombre », « nom »
    texte: str


def analyser(formule: str, noms: set[str]) -> list[Jeton] | None:
    """Jetons de la formule, ou None si elle contient un mot qui n'est ni nom ni opérateur."""
    jetons: list[Jeton] = []
    for brut in formule.split():
        mot = brut
        avant: list[Jeton] = []
        apres: list[Jeton] = []
        while mot.startswith("(") and mot not in noms:
            avant.append(Jeton("(", "("))
            mot = mot[1:]
        while mot.endswith(")") and mot not in noms:
            apres.append(Jeton(")", ")"))
            mot = mot[:-1]
        if not mot:
            jetons += avant + apres
            continue
        if mot in noms:
            jeton = Jeton("nom", mot)
        elif mot in OPERATEURS:
            jeton = Jeton("op", OPERATEURS[mot])
        elif NOMBRE.match(mot):
            jeton = Jeton("nombre", mot)
        else:
            return None
        jetons += [*avant, jeton, *apres]
    return jetons if _bien_forme(jetons) else None


def _bien_forme(jetons: list[Jeton]) -> bool:
    attendu_operande = True
    profondeur = 0
    for j in jetons:
        if j.genre in {"nom", "nombre"}:
            if not attendu_operande:
                return False
            attendu_operande = False
        elif j.genre == "op":
            if attendu_operande:
                return False
            attendu_operande = True
        elif j.genre == "(":
            if not attendu_operande:
                return False
            profondeur += 1
        else:
            profondeur -= 1
            if profondeur < 0 or attendu_operande:
                return False
    return bool(jetons) and profondeur == 0 and not attendu_operande


def _postfixe(jetons: list[Jeton]) -> list[Jeton]:
    sortie: list[Jeton] = []
    pile: list[Jeton] = []
    for j in jetons:
        if j.genre in {"nom", "nombre"}:
            sortie.append(j)
        elif j.genre == "op":
            while pile and pile[-1].genre == "op" and PRIORITE[pile[-1].texte] >= PRIORITE[j.texte]:
                sortie.append(pile.pop())
            pile.append(j)
        elif j.genre == "(":
            pile.append(j)
        else:
            while pile and pile[-1].genre != "(":
                sortie.append(pile.pop())
            pile.pop()
    while pile:
        sortie.append(pile.pop())
    return sortie


def evaluer(jetons: list[Jeton], valeurs: dict[str, Decimal | None]) -> Decimal | None:
    """Valeur de l'expression ; None si une entrée manque ou en cas de division par zéro."""
    pile: list[Decimal] = []
    try:
        for j in _postfixe(jetons):
            if j.genre == "nombre":
                pile.append(Decimal(j.texte))
            elif j.genre == "nom":
                v = valeurs.get(j.texte)
                if v is None:
                    return None
                pile.append(v)
            else:
                b, a = pile.pop(), pile.pop()
                pile.append(
                    {"+": a + b, "-": a - b, "*": a * b}[j.texte] if j.texte != "/" else a / b
                )
    except (DivisionByZero, InvalidOperation, ZeroDivisionError):
        return None
    return pile[0] if len(pile) == 1 else None


def vers_excel(jetons: list[Jeton], references: dict[str, str]) -> str:
    """Formule Excel (« =C5+D5 ») : chaque nom remplacé par la référence de sa cellule."""
    morceaux = []
    for j in jetons:
        morceaux.append(references[j.texte] if j.genre == "nom" else j.texte)
    return "=" + "".join(morceaux)


def proche(a: Decimal | None, b: Decimal | None) -> bool:
    """Égalité à la précision d'affichage (1e-9 relatif), pour vérifier une traduction."""
    if a is None or b is None:
        return a is b
    echelle = max(abs(a), abs(b), Decimal(1))
    return abs(a - b) <= echelle * Decimal("1e-9")

"""Registre des méthodes d'évaluation : découverte automatique et ordre de calcul.

- `@register` enregistre une classe de méthode (identifiant unique).
- `decouvrir()` importe tous les modules du paquet `app.methodes` : déposer un fichier suffit.
- `ordre_de_calcul()` trie topologiquement les méthodes demandées et leurs dépendances
  (ex. M7 dépend de M2 et M3) ; une dépendance non demandée est ajoutée et sera marquée
  « calcul intermédiaire ».
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Iterable
from graphlib import CycleError, TopologicalSorter

from app.methodes.base import ValuationMethod

_REGISTRE: dict[str, type[ValuationMethod]] = {}
_MODULES_TECHNIQUES = {
    "base",
    "registry",
    "presets",
    "marche_wallon",
    "moteur",
    "secteurs",
    "cout_capital",
    "communs",
    "multiples",
    "import_csv",
}


class RegistreError(Exception):
    """Erreur de configuration du registre (doublon, dépendance inconnue, cycle)."""


def register[T: ValuationMethod](cls: type[T]) -> type[T]:
    """Décorateur d'enregistrement d'une méthode."""
    identifiant = cls.id
    existant = _REGISTRE.get(identifiant)
    if existant is not None and existant is not cls:
        raise RegistreError(f"Identifiant de méthode en double : {identifiant}")
    _REGISTRE[identifiant] = cls
    return cls


def decouvrir(paquet: str = "app.methodes") -> None:
    """Importe tous les modules du paquet (hors modules techniques) pour déclencher `@register`."""
    module = importlib.import_module(paquet)
    for info in pkgutil.iter_modules(module.__path__):
        if info.name not in _MODULES_TECHNIQUES and not info.name.startswith("_"):
            importlib.import_module(f"{paquet}.{info.name}")


def methodes() -> dict[str, type[ValuationMethod]]:
    return dict(_REGISTRE)


def obtenir(identifiant: str) -> type[ValuationMethod]:
    try:
        return _REGISTRE[identifiant]
    except KeyError as exc:
        raise RegistreError(f"Méthode inconnue : {identifiant}") from exc


def ordre_de_calcul(
    demandees: Iterable[str], registre: dict[str, type[ValuationMethod]] | None = None
) -> list[str]:
    """Méthodes demandées + dépendances transitives, dans un ordre où chaque dépendance précède."""
    reg = _REGISTRE if registre is None else registre
    graphe: dict[str, set[str]] = {}
    a_traiter = list(demandees)
    while a_traiter:
        ident = a_traiter.pop()
        if ident in graphe:
            continue
        if ident not in reg:
            raise RegistreError(f"Méthode ou dépendance inconnue : {ident}")
        deps = set(reg[ident].dependances)
        graphe[ident] = deps
        a_traiter.extend(deps)
    try:
        return list(TopologicalSorter(graphe).static_order())
    except CycleError as exc:
        raise RegistreError(f"Dépendances circulaires entre méthodes : {exc.args[1]}") from exc

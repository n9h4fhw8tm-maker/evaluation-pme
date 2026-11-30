from __future__ import annotations

from typing import Any, ClassVar

import pytest
from pydantic import BaseModel

from app.methodes import registry
from app.methodes.base import (
    ContexteMethode,
    Famille,
    MethodResult,
    NiveauPertinence,
    Pertinence,
    PrerequisResult,
    ValuationMethod,
)


def fabriquer(ident: str, deps: tuple[str, ...] = ()) -> type[ValuationMethod]:
    class Factice:
        id: ClassVar[str] = ident
        nom: ClassVar[str] = f"Méthode {ident}"
        famille: ClassVar[Famille] = "patrimoniale"
        dependances: ClassVar[tuple[str, ...]] = deps
        description: ClassVar[str] = "test"
        Parametres: ClassVar[type[BaseModel]] = BaseModel

        def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
            return PrerequisResult(disponible=True)

        def pertinence(self, ctx: ContexteMethode) -> Pertinence:
            return Pertinence(niveau=NiveauPertinence.POSSIBLE, raison="test")

        def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
            return BaseModel()

        def calculer(
            self,
            ctx: ContexteMethode,
            params: BaseModel,
            dependances: dict[str, MethodResult],
            resultat: MethodResult,
        ) -> None:
            resultat.centrale = None

    return Factice


def test_classe_factice_respecte_le_protocole() -> None:
    assert isinstance(fabriquer("X")(), ValuationMethod)


def test_ordre_respecte_les_dependances() -> None:
    reg: dict[str, Any] = {
        "M2": fabriquer("M2"),
        "M3": fabriquer("M3"),
        "M7": fabriquer("M7", ("M2", "M3")),
        "M8": fabriquer("M8", ("M2",)),
    }
    ordre = registry.ordre_de_calcul(["M7", "M8"], reg)
    assert set(ordre) == {"M2", "M3", "M7", "M8"}  # dépendances ajoutées
    assert ordre.index("M2") < ordre.index("M7")
    assert ordre.index("M3") < ordre.index("M7")
    assert ordre.index("M2") < ordre.index("M8")


def test_dependance_inconnue_et_cycle() -> None:
    with pytest.raises(registry.RegistreError, match="inconnue"):
        registry.ordre_de_calcul(["M7"], {"M7": fabriquer("M7", ("M99",))})
    cyclique: dict[str, Any] = {"A": fabriquer("A", ("B",)), "B": fabriquer("B", ("A",))}
    with pytest.raises(registry.RegistreError, match="circulaires"):
        registry.ordre_de_calcul(["A"], cyclique)


def test_register_refuse_les_doublons() -> None:
    cls = fabriquer("TEST-DOUBLON")
    try:
        registry.register(cls)
        registry.register(cls)  # même classe : idempotent
        assert registry.obtenir("TEST-DOUBLON") is cls
        with pytest.raises(registry.RegistreError, match="double"):
            registry.register(fabriquer("TEST-DOUBLON"))
    finally:
        registry._REGISTRE.pop("TEST-DOUBLON", None)
    with pytest.raises(registry.RegistreError, match="inconnue"):
        registry.obtenir("TEST-DOUBLON")


def test_decouverte_automatique() -> None:
    registry.decouvrir()  # aucune méthode encore livrée en phase 1 : ne doit pas échouer
    assert isinstance(registry.methodes(), dict)

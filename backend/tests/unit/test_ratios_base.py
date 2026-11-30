from datetime import date
from decimal import Decimal

import pytest

from app.ratios import base
from app.ratios.base import FamilleRatio, ratio


def test_decorateur_enregistre_metadonnees() -> None:
    @ratio(
        id="TEST-liquidite",
        libelle="Liquidité générale (test)",
        famille=FamilleRatio.LIQUIDITE,
        formule="29/58 ÷ 42/48",
        codes=("29/58", "42/48"),
        interpretation="> 1 : actifs circulants couvrent les dettes à court terme",
        source="test",
        seuil="1",
    )
    def liquidite(dossier: object, exercice: date) -> Decimal | None:
        """Formule : 29/58 ÷ 42/48."""
        return None

    try:
        meta = base.ratios()["TEST-liquidite"]
        assert meta.codes == ("29/58", "42/48")
        assert meta.famille is FamilleRatio.LIQUIDITE
        assert meta.fonction is liquidite
        with pytest.raises(ValueError, match="double"):
            ratio(
                id="TEST-liquidite",
                libelle="x",
                famille=FamilleRatio.LIQUIDITE,
                formule="x",
                codes=(),
                interpretation="x",
                source="x",
            )(liquidite)
    finally:
        base._RATIOS.pop("TEST-liquidite", None)


def test_docstring_obligatoire() -> None:
    def sans_doc(dossier: object, exercice: date) -> Decimal | None:
        return None

    with pytest.raises(ValueError, match="docstring"):
        ratio(
            id="TEST-sans-doc",
            libelle="x",
            famille=FamilleRatio.ACTIVITE,
            formule="x",
            codes=(),
            interpretation="x",
            source="x",
        )(sans_doc)
    assert "TEST-sans-doc" not in base.ratios()

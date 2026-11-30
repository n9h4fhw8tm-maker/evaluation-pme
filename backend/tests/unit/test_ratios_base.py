from decimal import Decimal

import pytest

from app.core.comptes import Calcul
from app.ratios import base
from app.ratios.base import ContexteRatio, FamilleRatio, couleur, ratio


def _liquidite(x: ContexteRatio) -> Calcul:
    """Formule : 29/58 ÷ 42/48."""
    return Calcul(valeur=None, formule="29/58 ÷ 42/48")


def test_decorateur_enregistre_metadonnees() -> None:
    ratio(
        id="TEST-liquidite",
        libelle="Liquidité générale (test)",
        famille=FamilleRatio.LIQUIDITE,
        formule="29/58 ÷ 42/48",
        codes=("29/58", "42/48"),
        interpretation="> 1 : actifs circulants couvrent les dettes à court terme",
        source="test",
        unite="multiple",
        sens="haut",
        bon="1.5",
        alerte="1",
    )(_liquidite)
    try:
        meta = base.ratios()["TEST-liquidite"]
        assert meta.codes == ("29/58", "42/48")
        assert meta.famille is FamilleRatio.LIQUIDITE
        assert meta.fonction is _liquidite
        assert couleur(meta, Decimal(2)) == "vert"
        assert couleur(meta, Decimal("1.2")) == "orange"
        assert couleur(meta, Decimal("0.5")) == "rouge"
        assert couleur(meta, None) is None
        with pytest.raises(ValueError, match="double"):
            ratio(
                id="TEST-liquidite",
                libelle="x",
                famille=FamilleRatio.LIQUIDITE,
                formule="x",
                codes=(),
                interpretation="x",
                source="x",
            )(_liquidite)
    finally:
        base._RATIOS.pop("TEST-liquidite", None)


def test_couleur_sens_bas_et_sans_seuil() -> None:
    meta = base.MetaRatio(
        "t",
        "t",
        FamilleRatio.SOLVABILITE,
        "f",
        (),
        "i",
        None,
        "s",
        "multiple",
        "bas",
        Decimal(2),
        Decimal(4),
        _liquidite,
    )
    assert couleur(meta, Decimal(1)) == "vert"
    assert couleur(meta, Decimal(3)) == "orange"
    assert couleur(meta, Decimal(5)) == "rouge"
    sans = base.MetaRatio(
        "t",
        "t",
        FamilleRatio.SOLVABILITE,
        "f",
        (),
        "i",
        None,
        "s",
        "multiple",
        None,
        None,
        None,
        _liquidite,
    )
    assert couleur(sans, Decimal(1)) is None


def test_docstring_obligatoire() -> None:
    def sans_doc(x: ContexteRatio) -> Calcul:
        return Calcul(valeur=None, formule="x")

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

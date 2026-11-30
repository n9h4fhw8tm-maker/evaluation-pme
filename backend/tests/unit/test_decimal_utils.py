from decimal import Decimal

import pytest

from app.core.decimal_utils import (
    FloatInterditError,
    arrondir_affichage,
    diviser,
    moyenne_ponderee,
    to_decimal,
)


def test_to_decimal_accepte_chaine_entier_decimal() -> None:
    assert to_decimal("1234567.89") == Decimal("1234567.89")
    assert to_decimal(" 0.1 ") == Decimal("0.1")
    assert to_decimal(42) == Decimal(42)
    assert to_decimal(Decimal("3.14")) == Decimal("3.14")


def test_to_decimal_refuse_float_bool_none() -> None:
    with pytest.raises(FloatInterditError):
        to_decimal(0.1)
    with pytest.raises(TypeError):
        to_decimal(True)
    with pytest.raises(TypeError):
        to_decimal(None)


@pytest.mark.parametrize("texte", ["abc", "1,5", "", "NaN", "Infinity"])
def test_to_decimal_refuse_texte_invalide(texte: str) -> None:
    with pytest.raises(ValueError):
        to_decimal(texte)


def test_exactitude_decimale() -> None:
    # 0,1 + 0,2 vaut exactement 0,3 en Decimal (et pas 0.30000000000000004 en float)
    assert to_decimal("0.1") + to_decimal("0.2") == Decimal("0.3")


def test_diviser_protege() -> None:
    assert diviser(Decimal(1), Decimal(4)) == Decimal("0.25")
    assert diviser(Decimal(1), Decimal(0)) is None
    assert diviser(None, Decimal(2)) is None
    assert diviser(Decimal(2), None) is None


def test_moyenne_ponderee_ignore_valeurs_absentes() -> None:
    # (100×1 + 300×3) / (1+3) = 1000 / 4 = 250 ; la valeur absente et son poids sont ignorés
    v = moyenne_ponderee([Decimal(100), None, Decimal(300)], [Decimal(1), Decimal(2), Decimal(3)])
    assert v == Decimal(250)
    assert moyenne_ponderee([None], [Decimal(1)]) is None
    assert moyenne_ponderee([Decimal(5)], [Decimal(0)]) is None


def test_arrondi_affichage_demi_superieur() -> None:
    assert arrondir_affichage(Decimal("2.345")) == Decimal("2.35")
    assert arrondir_affichage(Decimal("-2.345")) == Decimal("-2.35")
    assert arrondir_affichage(Decimal("1234.5"), 0) == Decimal("1235")

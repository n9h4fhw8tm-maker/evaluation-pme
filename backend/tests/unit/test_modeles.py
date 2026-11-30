from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.types import Source, TypeSource, ValeurTracee
from app.models.dossier import Contexte, Dossier, Exercice, Societe
from tests.conftest import bce_valide


def test_montant_serialise_en_chaine() -> None:
    v = ValeurTracee(valeur="1234567.89", source=Source(type=TypeSource.SAISIE))
    assert v.valeur == Decimal("1234567.89")
    assert v.model_dump(mode="json")["valeur"] == "1234567.89"


def test_montant_float_refuse() -> None:
    with pytest.raises(ValidationError, match="float interdit"):
        ValeurTracee(valeur=0.1, source=Source(type=TypeSource.SAISIE))


def test_valeur_absente_reste_none() -> None:
    v = ValeurTracee(valeur=None, source=Source(type=TypeSource.PDF, code_bnb="70"))
    assert v.valeur is None
    assert v.model_dump(mode="json")["valeur"] is None


def test_bce_normalise_et_controle() -> None:
    numero = bce_valide("01234567")
    s = Societe(denomination="Société test", bce=f"BE {numero[:4]}.{numero[4:7]}.{numero[7:]}")
    assert s.bce == numero
    with pytest.raises(ValidationError, match="modulo 97"):
        Societe(denomination="X", bce=numero[:-1] + str((int(numero[-1]) + 1) % 10))
    with pytest.raises(ValidationError, match="10 chiffres"):
        Societe(denomination="X", bce="123")


def test_quote_part_bornee() -> None:
    assert Contexte(quote_part_evaluee="0.4").quote_part_evaluee == Decimal("0.4")
    with pytest.raises(ValidationError):
        Contexte(quote_part_evaluee="0")
    with pytest.raises(ValidationError):
        Contexte(quote_part_evaluee="1.5")


def test_exercice_annualisation_signalee() -> None:
    assert not Exercice(date_cloture=date(2024, 12, 31), duree_mois=12).annualise
    assert Exercice(date_cloture=date(2024, 12, 31), duree_mois=18).annualise
    with pytest.raises(ValidationError):
        Exercice(date_debut=date(2025, 1, 1), date_cloture=date(2024, 12, 31), duree_mois=12)


def test_dossier_valeur_absente_est_none_et_pas_zero() -> None:
    ex = Exercice(
        date_cloture=date(2024, 12, 31),
        duree_mois=12,
        lignes={"9904": ValeurTracee(valeur="100", source=Source(type=TypeSource.SAISIE))},
    )
    d = Dossier(societe=Societe(denomination="Test"), exercices=[ex])
    assert d.valeur("9904", date(2024, 12, 31)) == Decimal(100)
    assert d.valeur("70", date(2024, 12, 31)) is None
    assert d.valeur("9904", date(2023, 12, 31)) is None


def test_champs_inconnus_refuses() -> None:
    with pytest.raises(ValidationError):
        Societe.model_validate({"denomination": "X", "inconnu": 1})

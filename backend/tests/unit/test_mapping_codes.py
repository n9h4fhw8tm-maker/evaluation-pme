"""Référentiel des codes BNB, vérifié contre les modèles officiels.

Voir docs/CODES_BNB_A_VERIFIER.md.
"""

import pytest

from app.extraction.mapping_codes import (
    IDENTITES,
    StatutCode,
    code_exercice_precedent,
    est_code_connu,
    referentiel,
    referentiel_bilan_social,
    schema_depuis_code_modele,
)
from app.models.dossier import Schema

TOUS = set(Schema)

# Codes de la correspondance minimale de la SPEC §5 (corrigée : 21/28 au lieu de 20/28)
CODES_SPEC = [
    "20",
    "21",
    "22/27",
    "22",
    "23",
    "24",
    "25",
    "26",
    "27",
    "28",
    "21/28",
    "29",
    "3",
    "40/41",
    "50/53",
    "54/58",
    "490/1",
    "29/58",
    "20/58",
    "10/15",
    "13",
    "14",
    "15",
    "16",
    "17",
    "42",
    "43",
    "44",
    "45",
    "46",
    "47/48",
    "492/3",
    "42/48",
    "10/49",
    "70",
    "9900",
    "60",
    "61",
    "62",
    "630",
    "631/4",
    "635/8",
    "640/8",
    "76A",
    "66A",
    "9901",
    "75/76B",
    "65/66B",
    "9903",
    "67/77",
    "9904",
    "694",
]


@pytest.mark.parametrize("code", CODES_SPEC)
def test_codes_de_la_spec_existent(code: str) -> None:
    assert code in referentiel()
    assert referentiel()[code].statut is StatutCode.VERIFIE


def test_codes_inexistants_depuis_2020() -> None:
    # Constat phase 0 : ces codes ne figurent pas dans les modèles 2020+.
    for code in ("20/28", "9902", "693", "793"):
        assert code not in referentiel()


@pytest.mark.parametrize(
    ("code", "schemas"),
    [
        ("9900", {Schema.ABREGE, Schema.MICRO}),
        ("70/76A", {Schema.COMPLET}),
        ("60", {Schema.COMPLET}),
        ("60/61", {Schema.ABREGE, Schema.MICRO}),
        ("650", {Schema.COMPLET}),
        ("172/3", {Schema.ABREGE, Schema.MICRO}),
        ("173", {Schema.COMPLET}),
        ("9087", {Schema.COMPLET, Schema.ABREGE}),
        ("20/58", TOUS),
        ("70", TOUS),
    ],
)
def test_schemas_des_codes(code: str, schemas: set[Schema]) -> None:
    assert referentiel()[code].schemas == schemas


def test_apport_selon_forme() -> None:
    assert referentiel()["110"].sans_capital and not referentiel()["110"].avec_capital
    assert referentiel()["100"].avec_capital and not referentiel()["100"].sans_capital


def test_codes_vus_en_fixture_marques() -> None:
    for code in ("20/58", "9900", "172/3", "8199", "91611"):
        assert referentiel()[code].vu_en_fixture


def test_suffixe_exercice_precedent() -> None:
    assert code_exercice_precedent("8199P") == "8199"
    assert code_exercice_precedent("8199") is None
    assert code_exercice_precedent("XYZP") is None
    assert est_code_connu("8329P")
    assert not est_code_connu("20/28")


@pytest.mark.parametrize(
    ("modele", "attendu"),
    [
        ("m87-f", (Schema.MICRO, False)),
        ("m07-a", (Schema.MICRO, True)),
        ("m01-f", (Schema.ABREGE, True)),
        ("m81-f-p", (Schema.ABREGE, False)),
        ("m02-f", (Schema.COMPLET, True)),
        ("M82-F", (Schema.COMPLET, False)),
        ("m05-f", None),  # association : hors périmètre V1
    ],
)
def test_schema_depuis_code_modele(modele: str, attendu: tuple[Schema, bool] | None) -> None:
    assert schema_depuis_code_modele(modele) == attendu


def test_identites_n_utilisent_que_des_codes_connus() -> None:
    for identite in IDENTITES:
        assert est_code_connu(identite.total), identite.id
        for _, code in identite.termes:
            assert est_code_connu(code), (identite.id, code)
            schemas_code = referentiel()[code_exercice_precedent(code) or code].schemas
            assert identite.schemas <= schemas_code, (identite.id, code)


@pytest.mark.skip(reason="TODO-VERIFIER : codes du bilan social à confirmer via la taxonomie XBRL")
def test_codes_bilan_social() -> None:
    assert referentiel_bilan_social()
    assert all(c.statut is StatutCode.TODO_VERIFIER for c in referentiel_bilan_social().values())

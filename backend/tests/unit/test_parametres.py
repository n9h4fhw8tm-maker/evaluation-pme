from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.parametres import ParametreDefaut, charger_parametres
from app.settings import get_settings

FICHIER = get_settings().fichier_parametres

# Paramètres listés en SPEC §13 (+ décisions de la phase 0)
ATTENDUS = {
    "rf_olo_10_ans",
    "prime_risque_marche",
    "prime_taille",
    "prime_specifique",
    "decote_illiquidite",
    "isoc_taux_normal",
    "isoc_taux_reduit_pme",
    "tva_taux_normal",
    "croissance_terminale",
    "dscr_minimum",
    "duree_credit_acquisition",
    "decote_minoritaire",
    "prime_controle",
}


def test_fichier_yaml_valide_et_complet() -> None:
    jeu = charger_parametres(FICHIER)
    assert ATTENDUS <= set(jeu.parametres)
    for p in jeu.parametres.values():
        assert p.source.strip()
        assert p.description.strip()


def test_valeurs_spec_13() -> None:
    jeu = charger_parametres(FICHIER)
    assert jeu.valeur("isoc_taux_normal") == Decimal("0.25")
    assert jeu.valeur("tva_taux_normal") == Decimal("0.21")
    assert jeu.valeur("croissance_terminale") == Decimal("0.02")
    assert jeu.valeur("dscr_minimum") == Decimal("1.25")
    assert jeu.valeur("duree_credit_acquisition") == Decimal(7)


def test_taux_sans_risque_jamais_invente() -> None:
    # Le taux OLO dépend de la date d'évaluation : il doit être saisi, pas de valeur par défaut.
    assert charger_parametres(FICHIER).valeur("rf_olo_10_ans") is None


def test_parametres_de_marche_a_verifier() -> None:
    jeu = charger_parametres(FICHIER)
    for cle in ("prime_risque_marche", "prime_taille", "isoc_taux_normal", "tva_taux_normal"):
        assert jeu.parametres[cle].a_verifier


def test_nombre_yaml_refuse(tmp_path: Path) -> None:
    f = tmp_path / "p.yaml"
    f.write_text(
        'version: "x"\nparametres:\n  t:\n    valeur: 0.25\n    unite: taux\n'
        '    source: "s"\n    date: "2026-01-01"\n    a_verifier: true\n    description: "d"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="float interdit"):
        charger_parametres(f)


def test_coherence_plage_et_taux() -> None:
    base = {
        "cle": "t",
        "unite": "taux",
        "source": "s",
        "date": "2026-01-01",
        "a_verifier": True,
        "description": "d",
    }
    with pytest.raises(ValidationError, match="hors de la plage"):
        ParametreDefaut.model_validate(
            {**base, "valeur": "0.5", "plage_min": "0", "plage_max": "0.1"}
        )
    with pytest.raises(ValidationError, match="fraction"):
        ParametreDefaut.model_validate({**base, "valeur": "25"})
    with pytest.raises(ValidationError, match="datée"):
        ParametreDefaut.model_validate({**base, "valeur": "0.1", "date": None})


def test_fichier_invalide(tmp_path: Path) -> None:
    f = tmp_path / "p.yaml"
    f.write_text("autre: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="invalide"):
        charger_parametres(f)

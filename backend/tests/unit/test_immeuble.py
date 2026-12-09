"""Immeuble du dirigeant valorisé à part et ensemble cédé (données fictives)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.models.immeuble import ImmeubleDirigeant
from app.models.questionnaire import Questionnaire
from app.retraitements.detection import Seuils, detecter_pistes
from app.synthese.calcul import Fourchette
from app.synthese.immeuble import ensemble_cede, valoriser_immeuble
from tests.unit.test_detection_pistes import _comptes, _hyp, _poids

D = Decimal
LIE = Questionnaire(locaux="location_partie_liee", loyer_partie_liee={date(2024, 12, 31): D(0)})


def test_aucun_immeuble() -> None:
    assert valoriser_immeuble(ImmeubleDirigeant(), LIE, {}, []) is None


def test_capitalisation_du_loyer_de_marche() -> None:
    im = ImmeubleDirigeant(present=True, surface_m2=D(400), taux_rendement=D("0.06"))
    hyp = _hyp(benchmark_loyer_m2="90")
    r = valoriser_immeuble(im, LIE, hyp, [])
    assert r is not None and r.methode == "capitalisation"
    # loyer 90 €/m² × 400 m² = 36.000 € ; 36.000 ÷ 6 % = 600.000 €
    assert r.loyer_marche is not None and r.loyer_marche.valeur == D(36000)
    assert r.valeur == Fourchette(basse=D(600000), centrale=D(600000), haute=D(600000))
    assert not r.alertes


def test_expertise_et_capitalisation_fourchette() -> None:
    im = ImmeubleDirigeant(
        present=True,
        loyer_marche_annuel=D(30000),
        source_loyer="agent immobilier",
        taux_rendement=D("0.05"),
        valeur_expertise=D(550000),
        source_expertise="rapport d'expertise",
    )
    r = valoriser_immeuble(im, LIE, {}, [])
    assert r is not None and r.methode == "expertise_et_capitalisation"
    # capitalisation 30.000 ÷ 5 % = 600.000 ; expertise 550.000 (centrale)
    assert r.valeur == Fourchette(basse=D(550000), centrale=D(550000), haute=D(600000))
    titres = Fourchette(basse=D(900000), centrale=D(1000000), haute=D(1100000))
    e = ensemble_cede(titres, r)
    assert e is not None
    assert e.total == Fourchette(basse=D(1450000), centrale=D(1550000), haute=D(1700000))
    non_cede = r.model_copy(update={"cede": False})
    assert ensemble_cede(titres, non_cede) is None


def test_alertes_de_coherence() -> None:
    im = ImmeubleDirigeant(present=True)
    r = valoriser_immeuble(im, Questionnaire(), {}, [])
    assert r is not None
    assert {a.code for a in r.alertes} == {"immeuble_non_valorise", "immeuble_loyer_absent"}


def test_le_retraitement_du_loyer_utilise_le_loyer_de_l_immeuble() -> None:
    q = Questionnaire(
        locaux="location_partie_liee",
        loyer_partie_liee={date(a, 12, 31): D(10000) for a in (2022, 2023, 2024)},
    )
    im = ImmeubleDirigeant(present=True, loyer_marche_annuel=D(30000), source_loyer="bail")
    pistes = detecter_pistes(_comptes(), _poids(), Seuils(), questionnaire=q, immeuble=im)
    p = next(x for x in pistes if x.id == "loyers_parties_liees")
    o = p.options[0]
    # loyer payé 10.000 − loyer de marché 30.000 = −20.000 chaque exercice de référence
    assert o.montants["2024-12-31"] == D(-20000)
    assert "immeuble du dirigeant" in o.hypotheses[0]

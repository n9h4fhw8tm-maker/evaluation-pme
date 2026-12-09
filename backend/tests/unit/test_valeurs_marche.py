"""Valeur de marché de l'immobilier et du mobilier dans la méthode patrimoniale (M2) : lignes,
saisie (expertise ou estimation), alerte, demandes au client. Données fictives."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.methodes import registry
from app.methodes.m2_ancc import Preuve
from app.methodes.moteur import calculer_instance
from app.methodes.valeurs_marche import SaisieValeurMarche, appliquer, valeurs_marche
from app.models.dossier import Contexte, Dossier, MethodeConfig, Societe
from app.ratios.analyse import analyser
from tests.unit.test_analyse import exercice
from tests.unit.test_methodes import BILAN, PARAMETRES, ctx_de

D = Decimal
# immobilisations corporelles détaillées : immeuble 200, machines 60, véhicules 40 (= 22/27 300)
DETAIL = {**BILAN, "22": 200, "23": 60, "24": 40, "8199": 1000, "8329": 700}


@pytest.fixture(scope="module", autouse=True)
def _decouvrir() -> None:
    registry.decouvrir()


def _m2() -> list[MethodeConfig]:
    return [MethodeConfig(instance="M2-continuite", methode_id="M2", active=True, poids=D(1))]


def test_lignes_saisie_et_effet_sur_l_ancc() -> None:
    ctx = ctx_de([DETAIL])
    vm = valeurs_marche(ctx, _m2(), retenue=True)
    assert [(lg.code, lg.categorie, lg.valeur_comptable) for lg in vm.lignes] == [
        ("22", "immobilier", D(200)),
        ("23", "mobilier", D(60)),
        ("24", "mobilier", D(40)),
    ]
    assert vm.manquantes == 3 and vm.lignes[0].taux_amortissement == D("0.7")
    assert vm.lignes[0].demande == "comptes_expertise_immobiliere"
    assert vm.lignes[1].demande == "comptes_expertise_mobilier"
    avant = calculer_instance(ctx, _m2()[0], {})
    assert any(a.code == "valeurs_marche" and "22, 23, 24" in a.message for a in avant.alertes)

    configs = appliquer(
        ctx,
        _m2(),
        [
            SaisieValeurMarche(
                code="22",
                valeur_marche=D(500),
                source="Rapport du géomètre-expert du 31/12/2025",
                preuve=Preuve.EXPERTISE_INDEPENDANTE,
            ),
            SaisieValeurMarche(code="23", valeur_marche=D(100), preuve=Preuve.ESTIMATION_SOCIETE),
        ],
    )
    apres = calculer_instance(ctx, configs[0], {})
    # plus-values 300 + 40 = 340, fiscalité latente pleine au taux normal de l'ISOC (25 %)
    assert apres.centrale is not None and avant.centrale is not None
    assert apres.centrale - avant.centrale == D(340) * (1 - D("0.25"))
    alerte = next(a for a in apres.alertes if a.code == "valeurs_marche")
    assert "(24 : 40 €)" in alerte.message
    vm = valeurs_marche(ctx, configs, retenue=True)
    lignes = {lg.code: lg for lg in vm.lignes}
    assert lignes["22"].valeur_marche == D(500)
    assert lignes["22"].source == "Rapport du géomètre-expert du 31/12/2025"
    assert lignes["23"].source == "estimation de la société"
    assert vm.plus_value == D(340) and vm.manquantes == 1

    # effacer une valeur : retour à la valeur comptable
    configs = appliquer(ctx, configs, [SaisieValeurMarche(code="22", valeur_marche=None)])
    lignes = {lg.code: lg for lg in valeurs_marche(ctx, configs, retenue=True).lignes}
    assert lignes["22"].valeur_marche is None and lignes["22"].preuve is None


def test_bilan_non_detaille_et_bien_totalement_amorti() -> None:
    abrege = {k: v for k, v in DETAIL.items() if k not in {"22", "23", "24"}}
    ctx = ctx_de([abrege])
    vm = valeurs_marche(ctx, _m2(), retenue=True)
    assert [(lg.code, lg.categorie) for lg in vm.lignes] == [("22/27", "mixte")]
    # un matériel amorti (valeur comptable nulle) peut recevoir une valeur de marché
    ctx = ctx_de([DETAIL])
    configs = appliquer(
        ctx, _m2(), [SaisieValeurMarche(code="26", valeur_marche=D(15), source="cote")]
    )
    lignes = {lg.code: lg for lg in valeurs_marche(ctx, configs, retenue=True).lignes}
    assert lignes["26"].valeur_comptable == 0 and lignes["26"].valeur_marche == D(15)


def test_demandes_au_client_si_methode_patrimoniale_retenue() -> None:
    def ids(methodes: list[MethodeConfig], retenue: bool) -> set[str]:
        dossier = Dossier(
            id=1,
            societe=Societe(denomination="Fictive SRL"),
            contexte=Contexte(),
            exercices=[exercice(DETAIL, date(2025, 12, 31))],
            methodes=methodes,
        )
        a = analyser(dossier, PARAMETRES)
        assert a.patrimoine.methode_patrimoniale_retenue is retenue
        return {d.id for d in a.donnees_manquantes}

    retenue = ids(_m2(), True)
    assert {"comptes_expertise_immobiliere", "comptes_expertise_mobilier"} <= retenue
    ecartee = ids([MethodeConfig(instance="M3", methode_id="M3", active=True, poids=D(1))], False)
    assert "comptes_expertise_mobilier" not in ecartee

"""Ratios, contrôles et pont normatif sur un exemple calculé à la main (données fictives).

Jeu de test : société sans capital (SRL, modèle m81-f, schéma abrégé), deux exercices.

2025 — bilan : 20/58 = 1000 = 21/28 400 + 29/58 600 ; 29/58 = 3 100 + 40/41 300 (40 250, 41 50)
  + 54/58 200 ; 10/49 = 1000 = 10/15 400 (110 100, 13 50, 14 250) + 17/49 600 ;
  17/49 = 17 200 (170/4 = 172/3 200) + 42/48 400 ; 42/48 = 42 50 + 43 50 (430/8) + 44 150
  + 45 100 + 47/48 50.
  Résultats : 9900 500 (dont 76A 20) − 62 300 − 630 50 − 635/8 10 − 640/8 20 − 66A 5 = 9901 115 ;
  9903 = 115 + 75 5 − 65 15 = 105 ; 9904 = 105 − 67/77 25 = 80 ; 694 = 694/7 = 30.
  Annexe : 9087 = 4 ETP ; 8169 = 60 ; 8199 = 500 ; 8329 = 300 ; 9072 = 10.
2024 — 20/58 900 = 21/28 380 + 29/58 520 (3 90, 40 230, 41 50, 54/58 150) ; 10/15 350
  (110 100, 13 50, 14 200) ; 17 220 ; 42/48 330 (42 50, 43 40, 44 130, 45 80, 47/48 30) ;
  9900 450 − 62 290 − 630 45 − 640/8 15 = 9901 100 ; 9904 65 ; 694 = 694/7 = 15 ; 8169 40.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.controles.legaux import actif_net, controler_exercice
from app.core.comptes import ComptesExercice
from app.core.types import Source, TypeSource, ValeurTracee
from app.models.dossier import (
    CategorieRetraitement,
    Exercice,
    NiveauRetraitement,
    Retraitement,
    Schema,
)
from app.ratios.agregats import calculer_agregats
from app.ratios.base import ratios
from app.ratios.calcul import calculer_ratios
from app.retraitements.normalisation import TauxImpot, impot, synthese_normative

D = Decimal
N = date(2025, 12, 31)
N1 = date(2024, 12, 31)

COMPTES_2025 = {
    "20/58": 1000,
    "21/28": 400,
    "29/58": 600,
    "3": 100,
    "40/41": 300,
    "40": 250,
    "41": 50,
    "54/58": 200,
    "10/49": 1000,
    "10/15": 400,
    "10/11": 100,
    "110": 100,
    "13": 50,
    "14": 250,
    "17/49": 600,
    "17": 200,
    "170/4": 200,
    "172/3": 200,
    "42/48": 400,
    "42": 50,
    "43": 50,
    "430/8": 50,
    "44": 150,
    "45": 100,
    "47/48": 50,
    "9900": 500,
    "76A": 20,
    "62": 300,
    "630": 50,
    "635/8": 10,
    "640/8": 20,
    "66A": 5,
    "9901": 115,
    "75/76B": 5,
    "75": 5,
    "65/66B": 15,
    "65": 15,
    "9903": 105,
    "67/77": 25,
    "9904": 80,
    "694/7": 30,
    "694": 30,
    "9087": 4,
    "8169": 60,
    "8199": 500,
    "8329": 300,
    "9072": 10,
}
COMPTES_2024 = {
    "20/58": 900,
    "21/28": 380,
    "29/58": 520,
    "3": 90,
    "40/41": 280,
    "40": 230,
    "41": 50,
    "54/58": 150,
    "10/49": 900,
    "10/15": 350,
    "10/11": 100,
    "110": 100,
    "13": 50,
    "14": 200,
    "17/49": 550,
    "17": 220,
    "170/4": 220,
    "172/3": 220,
    "42/48": 330,
    "42": 50,
    "43": 40,
    "430/8": 40,
    "44": 130,
    "45": 80,
    "47/48": 30,
    "9900": 450,
    "62": 290,
    "630": 45,
    "640/8": 15,
    "9901": 100,
    "75/76B": 3,
    "75": 3,
    "65/66B": 16,
    "65": 16,
    "9903": 87,
    "67/77": 22,
    "9904": 65,
    "694/7": 15,
    "694": 15,
    "9087": 4,
    "8169": 40,
    "8199": 440,
    "8329": 250,
}


def exercice(
    comptes: dict[str, int], cloture: date, modele: str = "m81-f", duree: int = 12
) -> Exercice:
    src = Source(type=TypeSource.SAISIE)
    return Exercice(
        date_cloture=cloture,
        duree_mois=duree,
        schema_comptes=Schema.ABREGE,
        code_modele=modele,
        lignes={c: ValeurTracee(valeur=Decimal(v), source=src) for c, v in comptes.items()},
    )


@pytest.fixture
def comptes() -> list[ComptesExercice]:
    return [ComptesExercice(exercice(COMPTES_2024, N1)), ComptesExercice(exercice(COMPTES_2025, N))]


def _proche(obtenu: Decimal | None, attendu: Decimal) -> bool:
    return obtenu is not None and abs(obtenu - attendu) < D("0.000001")


# Valeurs attendues pour 2025, calculées à la main (détail en commentaire)
ATTENDUS: dict[str, Decimal | None] = {
    "marge_brute": None,  # CA (70) non publié en abrégé
    "marge_ebitda": D("0.35"),  # (115 + 50 + 0 + 10) / 500
    "marge_ebit": D("0.23"),  # 115 / 500
    "marge_nette": D("0.16"),  # 80 / 500
    "roe": D(80) / D(375),  # 80 / moyenne(400, 350)
    "roa": D(115) / D(950),  # 115 / moyenne(1000, 900)
    "roce": D("86.25") / D(505),  # 115 × 0,75 / moyenne(400 + 100, 350 + 160)
    "va_par_etp": D(120),  # (500 − 20) / 4
    "frais_personnel_va": D("0.625"),  # 300 / 480
    "tcam_activite": D(500) / D(450) - 1,  # marge brute 450 → 500 en un an
    "tcam_marge_brute": D(500) / D(450) - 1,
    "tcam_ebitda": D(175) / D(145) - 1,  # EBITDA 2024 = 100 + 45 + 0 + 0
    "cv_resultats": None,  # trois exercices nécessaires
    "liquidite_generale": D("1.5"),  # 600 / 400
    "liquidite_reduite": D("1.25"),  # (600 − 100) / 400
    "tresorerie_nette": D(150),  # 200 − 50
    "bfr_jours": D(73),  # (100 + 250 − 150 − 0 − 100) / 500 × 365
    "dso": None,  # CA non publié
    "dpo": None,  # 60/61 non publié
    "dio": None,  # abrégé
    "rotation_actif": D(500) / D(950),
    "solvabilite": D("0.4"),  # 400 / 1000
    "gearing": D("0.25"),  # (200 + 50 + 50 − 200) / 400
    "dette_nette_ebitda": D(100) / D(175),
    "couverture_interets": D(115) / D(15),  # 650 absent en abrégé : 65
    "capacite_remboursement": D(300) / D(140),  # CAF = 80 + 50 + 0 + 10
    "autofinancement": D(110) / D(60),  # (140 − 30) / 60
    "capex_activite": D("0.12"),  # 60 / 500
    "capex_amortissements": D("1.2"),  # 60 / 50
    "vetuste": D("0.6"),  # 300 / 500
    # X1 0,3 ; X2 10/400 ; X3 200/600 ; X4 100/400 ; X5 50/400
    "ooghe_verbaere": D("0.2324")
    + D("4.3178") * D("0.3")
    - D("11.6782") * D("0.025")
    + D("3.1676") * D(200) / D(600)
    - D("1.62") * D("0.25")
    - D("0.8353") * D("0.125"),
    # X1 (600 − 400)/1000 ; X2 300/1000 ; X3 115/1000 ; X4 400/600
    "altman_z2": D("6.56") * D("0.2")
    + D("3.26") * D("0.3")
    + D("6.72") * D("0.115")
    + D("1.05") * D(400) / D(600),
}


def test_chaque_ratio_a_un_test() -> None:
    assert set(ratios()) == set(ATTENDUS)


@pytest.mark.parametrize("ident", sorted(ATTENDUS))
def test_ratio_calcule_a_la_main(ident: str, comptes: list[ComptesExercice]) -> None:
    serie = next(s for s in calculer_ratios(comptes, D("0.21"), D("0.25")) if s.id == ident)
    valeur = serie.valeurs[-1].calcul.valeur
    attendu = ATTENDUS[ident]
    if attendu is None:
        assert valeur is None
        assert serie.valeurs[-1].calcul.notes  # la raison est donnée
    else:
        assert _proche(valeur, attendu), (ident, valeur, attendu)
    assert serie.formule and serie.source and serie.interpretation


def test_ov82_valeur_de_reference(comptes: list[ComptesExercice]) -> None:
    # 0,2324 + 1,29534 − 0,291955 + 1,0558667 − 0,405 − 0,1044125 = 1,7822392
    serie = next(
        s for s in calculer_ratios(comptes, D("0.21"), D("0.25")) if s.id == "ooghe_verbaere"
    )
    assert serie.valeurs[-1].calcul.valeur is not None
    assert abs(serie.valeurs[-1].calcul.valeur - D("1.7822392")) < D("0.0000001")
    assert serie.valeurs[-1].couleur == "vert"  # ≥ 0,3939
    assert serie.tendance is None or serie.tendance in ("hausse", "baisse", "stable")


def test_ratio_annualise() -> None:
    # exercice de 6 mois : 9904 de 40 annualisé à 80
    comptes = dict(COMPTES_2025, **{"9904": 40})
    ce = ComptesExercice(exercice(comptes, N, duree=6))
    notes: list[str] = []
    assert ce.valeur("9904", notes) == D(80)
    assert ce.valeur("20/58") == D(1000)  # bilan jamais annualisé
    assert "annualisé" in notes[0]


def test_regle_rubrique_non_publiee() -> None:
    ce = ComptesExercice(exercice(COMPTES_2025, N))
    notes: list[str] = []
    assert ce.valeur("16", notes) == 0 and "non publié" in notes[0]  # rubrique principale
    assert ce.valeur("70") is None  # mention facultative en abrégé
    assert ce.valeur("9076") == 0  # annexe d'un dépôt complet
    comparatif = exercice(COMPTES_2025, N)
    comparatif.comparatif = True
    assert ComptesExercice(comparatif).valeur("9076") is None  # pas d'annexe en comparatif


def test_agregats(comptes: list[ComptesExercice]) -> None:
    a = calculer_agregats(comptes[1])
    assert a["ebitda"].valeur == 175 and a["ebitda_recurrent"].valeur == 160  # 175 − 20 + 5
    assert a["dette_financiere_nette"].valeur == 100 and a["caf"].valeur == 140
    assert a["base_activite"].valeur == 500
    assert any("bascule" in n for n in a["base_activite"].notes)


# --- Contrôles -------------------------------------------------------------------------------
def test_controles_srl_sains(comptes: list[ComptesExercice]) -> None:
    c = controler_exercice(comptes[1], comptes[0])
    assert c.actif_net is not None and c.actif_net.valeur == 400  # 1000 − 0 − 600 − 0
    assert c.marge_distribuable is not None and c.marge_distribuable.valeur == 400
    assert c.variation_capitaux_propres is not None
    assert c.variation_capitaux_propres.valeur == 0  # ΔCP 50 = 80 − 30
    assert all(i.conforme for i in c.identites)
    assert {a.code for a in c.alertes} == {"ca_non_publie"}


def test_sonnette_alarme_srl_et_variation_inexpliquee(comptes: list[ComptesExercice]) -> None:
    negatif = dict(
        COMPTES_2025,
        **{"10/15": -50, "14": -200, "17/49": 1050, "17": 650, "170/4": 650, "172/3": 650},
    )
    ce = ComptesExercice(exercice(negatif, N))
    c = controler_exercice(ce, comptes[0])
    codes = {a.code for a in c.alertes}
    assert {"capitaux_propres_negatifs", "sonnette_alarme_srl", "variation_cp"} <= codes
    assert actif_net(ce).valeur == -50


def test_sonnette_alarme_sa_et_distribution() -> None:
    sa = dict(COMPTES_2025, **{"10/11": 100, "10": 100, "100": 100, "130/1": 10})
    sa.pop("110")
    # actif net 400 ≥ 50 % du capital (100) : pas d'alarme ; marge = 400 − (100 + 10)
    c = controler_exercice(ComptesExercice(exercice(sa, N, modele="m01-f")), None)
    assert c.marge_distribuable is not None and c.marge_distribuable.valeur == 290
    faible = dict(sa, **{"100": 1000, "10": 1000})
    c = controler_exercice(ComptesExercice(exercice(faible, N, modele="m01-f")), None)
    assert {"sonnette_alarme_sa", "distribution_sa"} <= {a.code for a in c.alertes}


# --- Pont normatif --------------------------------------------------------------------------
RETRAITEMENTS = [
    Retraitement(
        id="1",
        exercice=N,
        categorie=CategorieRetraitement.REMUNERATION_DIRIGEANT,
        libelle="Rémunération du gérant ramenée au marché",
        montant="60",
        justification="150 payés, marché 90",
    ),
    Retraitement(
        id="2",
        exercice=N,
        categorie=CategorieRetraitement.DETTE_ASSIMILEE,
        libelle="Litige en cours",
        montant="5",
        justification="avocat",
    ),
    Retraitement(
        id="3",
        exercice=N,
        categorie=CategorieRetraitement.HORS_EXPLOITATION,
        libelle="Terrain non exploité",
        montant="70",
        justification="expertise",
    ),
]
TAUX = TauxImpot(normal=D("0.25"), reduit=D("0.20"), tranche=D(100), regime_pme=False)
SEUIL = D("0.25")


def test_pont_normatif(comptes: list[ComptesExercice]) -> None:
    s = synthese_normative(comptes, RETRAITEMENTS, TAUX, seuil_bfr=SEUIL)
    p = s.ponts[-1]
    # EBITDA 175 − 76A 20 + 66A 5 + 60 = 220 ; EBIT 220 − (50 + 0 + 10) = 160
    assert p.ebitda_normatif.valeur == 220 and p.ebit_normatif.valeur == 160
    assert p.resultat_financier_normatif.valeur == -10  # 75 − 65
    assert p.impot_normatif.valeur == D("37.5")  # 25 % × 150
    assert p.resultat_net_normatif.valeur == D("112.5")
    # FCF = 220 − 25 % × 160 − 60 − (BFR 100 − BFR 110)
    assert p.variation_bfr.valeur == -10 and p.fcf_normatif.valeur == 130
    assert [lg.automatique for lg in p.lignes] == [True, True, False]
    assert s.ponts[0].fcf_normatif.valeur is None  # pas d'exercice précédent
    # dette nette ajustée = 100 + 9072 10 + 694 30 + litige 5
    assert s.dette_nette_ajustee is not None and s.dette_nette_ajustee.valeur == 145
    assert {d.code_bnb for d in s.dettes_assimilees if d.automatique} == {"9072", "694"}
    assert s.total_hors_exploitation is not None and s.total_hors_exploitation.valeur == 70
    assert {p.code_bnb for p in s.pistes_hors_exploitation} == {"41"}
    # BFR normatif = moyenne(110/450, 100/500) × 500 = 111,11 ; écart = 100 − 111,11
    assert s.bfr_normatif is not None and _proche(
        s.bfr_normatif.valeur, (D(110) / 450 + D("0.2")) / 2 * 500
    )
    assert s.ecart_bfr is not None and s.ecart_bfr.valeur is not None and s.ecart_bfr.valeur < 0


def test_impot_normatif_et_regime_pme(comptes: list[ComptesExercice]) -> None:
    pme = TAUX.model_copy(update={"regime_pme": True})
    assert impot(D(150), pme) == D("32.5")  # 20 % × 100 + 25 % × 50
    assert impot(D(-10), TAUX) == 0 and impot(None, TAUX) is None
    non_fiscal = Retraitement(
        id="4",
        exercice=N,
        categorie=CategorieRetraitement.AUTRE,
        niveau=NiveauRetraitement.FINANCIER,
        libelle="Amende",
        montant="10",
        impact_fiscal=False,
        justification="non déductible",
    )
    p = synthese_normative(comptes, [non_fiscal], TAUX, seuil_bfr=SEUIL).ponts[-1]
    # RAI = EBIT 100 (175 − 20 + 5 − 60) + (−10 + 10) = 100 ; base imposable 100 − 10 = 90
    assert p.resultat_avant_impot_normatif.valeur == 100
    assert p.impot_normatif.valeur == D("22.5")


def test_bfr_normatif_saisi(comptes: list[ComptesExercice]) -> None:
    saisi = Retraitement(
        id="5",
        exercice=N,
        categorie=CategorieRetraitement.BFR_NORMATIF,
        libelle="BFR normatif",
        montant="120",
        justification="saisonnalité",
    )
    s = synthese_normative(comptes, [saisi], TAUX, seuil_bfr=SEUIL)
    assert s.bfr_normatif is not None and s.bfr_normatif.valeur == 120
    assert s.ecart_bfr is not None and s.ecart_bfr.valeur == -20


def _serie_bfr(stocks: list[int]) -> list[ComptesExercice]:
    """Exercices fictifs : activité (9900) = 365, BFR = stocks (3) → BFR en jours = stocks."""
    return [
        ComptesExercice(exercice({"3": s, "9900": 365}, date(2022 + i, 12, 31)))
        for i, s in enumerate(stocks)
    ]


def test_bfr_anomalie_du_dernier_exercice_exige_une_saisie() -> None:
    # médiane(100, 110, 90, 300) = 105 ; écarts 4,8 %, 4,8 %, 14,3 %, 185,7 %
    s = synthese_normative(_serie_bfr([100, 110, 90, 300]), [], TAUX, seuil_bfr=SEUIL)
    assert s.bfr_reference_jours is not None and s.bfr_reference_jours.valeur == 105
    assert [p.anomalie for p in s.bfr_historique] == [False, False, False, True]
    assert s.bfr_historique[-1].ecart_relatif is not None
    assert abs(s.bfr_historique[-1].ecart_relatif - D(195) / D(105)) < D("1e-20")
    assert s.bfr_saisie_requise and s.bfr_normatif is not None and s.bfr_normatif.valeur is None
    assert s.bfr_proposition == 105 and s.ecart_bfr is None
    assert {a.code for a in s.alertes} == {"bfr_anomalie", "bfr_normatif_requis"}

    saisi = Retraitement(
        id="9",
        exercice=date(2025, 12, 31),
        categorie=CategorieRetraitement.BFR_NORMATIF,
        libelle="BFR normatif",
        montant="150",
        justification="nouveau contrat client à 150 jours",
    )
    s = synthese_normative(_serie_bfr([100, 110, 90, 300]), [saisi], TAUX, seuil_bfr=SEUIL)
    assert not s.bfr_saisie_requise and s.bfr_normatif is not None
    assert s.bfr_normatif.valeur == 150 and s.ecart_bfr is not None and s.ecart_bfr.valeur == 150
    assert s.bfr_historique[-1].anomalie  # l'anomalie reste signalée


def test_bfr_annee_anormale_passee_et_dernier_exercice_normal() -> None:
    # médiane(40, 110, 100, 120) = 105 ; 2022 : écart 61,9 % → signalé ; 2025 : 14,3 %
    s = synthese_normative(_serie_bfr([40, 110, 100, 120]), [], TAUX, seuil_bfr=SEUIL)
    assert [p.anomalie for p in s.bfr_historique] == [True, False, False, False]
    assert not s.bfr_saisie_requise
    assert s.bfr_normatif is not None and s.bfr_normatif.valeur == 105
    assert s.ecart_bfr is not None and s.ecart_bfr.valeur == 15
    assert [a.code for a in s.alertes] == ["bfr_anomalie"]


def test_bfr_historique_trop_court_pas_de_test() -> None:
    s = synthese_normative(_serie_bfr([100, 300]), [], TAUX, seuil_bfr=SEUIL)
    assert not any(p.anomalie for p in s.bfr_historique) and not s.bfr_saisie_requise
    assert s.bfr_normatif is not None and s.bfr_normatif.valeur == 200
    assert s.bfr_reference_jours is not None
    assert "anomalies non testées" in s.bfr_reference_jours.notes[-1]

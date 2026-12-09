"""Méthodes M1 à M4 et moteur (données fictives, valeurs calculées à la main en commentaire)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.parametres import charger_parametres
from app.methodes import registry
from app.methodes.base import ContexteMethode, MethodResult
from app.methodes.cout_capital import beta_reendette, cout_fonds_propres, wacc
from app.methodes.m2_ancc import AjustementPassif, Latence, ParametresM2, PosteActif, Variante
from app.methodes.m4_dcf import Hypotheses, _Donnees, projeter
from app.methodes.moteur import calculer_instance, contexte, evaluation_dossier, evaluer
from app.methodes.presets import Prereglage, configs_prereglage
from app.methodes.secteurs import Secteur, referentiel_secteurs
from app.models.dossier import (
    Contexte,
    Dossier,
    Hypothese,
    MethodeConfig,
    ParametresPont,
    ProfilSociete,
    Societe,
)
from app.ratios.analyse import analyser
from tests.unit.test_analyse import COMPTES_2024, COMPTES_2025, N1, N, exercice

D = Decimal


def proche(a: Decimal | None, b: Decimal) -> bool:
    return a is not None and abs(a - b) < D("1e-20")


PARAMETRES = charger_parametres(Path(__file__).parents[2] / "config" / "parametres_belgique.yaml")
RF = Hypothese(cle="rf_olo_10_ans", valeur=D("0.03"), source="test", surchargee=True)
SECTEUR = "Business & Consumer Services"

# Bilan fictif (abrégé, SRL) : 20/58 = 20 + 21/28 + 29/58 = 10 + 390 + 250 = 650
#   21/28 = 21 + 22/27 + 28 = 50 + 300 + 40 ; 29/58 = 3 + 40/41 + 54/58 = 60 + 100 + 90
#   10/15 = 300 (10/11 = 100, 13 = 20, 14 = 180) ; 17/49 = 17 + 42/48 = 200 + 150
BILAN = {
    "20/58": 650,
    "20": 10,
    "21/28": 390,
    "21": 50,
    "22/27": 300,
    "22": 300,
    "28": 40,
    "29/58": 250,
    "3": 60,
    "40/41": 100,
    "40": 100,
    "54/58": 90,
    "10/49": 650,
    "10/15": 300,
    "10/11": 100,
    "110": 100,
    "13": 20,
    "14": 180,
    "17/49": 350,
    "17": 200,
    "170/4": 200,
    "42/48": 150,
    "42": 20,
    "43": 30,
    "44": 70,
    "45": 30,
    "9900": 500,
    "62": 300,
    "630": 40,
    "9901": 160,
    "65/66B": 10,
    "65": 10,
    "9903": 150,
    "67/77": 40,
    "9904": 110,
}


def ctx_de(
    exercices: list[dict[str, int]],
    *,
    profil: ProfilSociete | None = None,
    rf: bool = True,
    secteur: str | None = SECTEUR,
    jours_tresorerie: int = 0,
) -> ContexteMethode:
    # trésorerie minimale d'exploitation (phase 15) neutralisée par défaut : les tests des
    # méthodes isolent leur mécanique ; elle est testée dans tests/unit/test_pont_titres.py
    dossier = Dossier(
        id=1,
        societe=Societe(denomination="Fictive SRL"),
        contexte=Contexte(profil=profil, secteur_reference=secteur),
        exercices=[
            exercice(c, date(2025 - len(exercices) + 1 + i, 12, 31))
            for i, c in enumerate(exercices)
        ],
        hypotheses={"rf_olo_10_ans": RF} if rf else {},
        pont_titres=ParametresPont(jours_tresorerie_minimale=Decimal(jours_tresorerie)),
    )
    return contexte(dossier, analyser(dossier, PARAMETRES))


def calculer(ctx: ContexteMethode, instance: str, methode: str, **params: object) -> MethodResult:
    config = MethodeConfig(instance=instance, methode_id=methode, active=True, parametres=params)
    return calculer_instance(ctx, config, {})


@pytest.fixture(scope="module", autouse=True)
def _decouvrir() -> None:
    registry.decouvrir()


# --- Moteur ----------------------------------------------------------------------------------


def test_registre_decouvre_m1_a_m4_avec_docstring() -> None:
    assert {"M1", "M2", "M3", "M4"} <= set(registry.methodes())
    for cls in registry.methodes().values():
        module = __import__(cls.__module__, fromlist=["_"])
        doc = module.__doc__ or ""
        assert "Formule" in doc and "Source" in doc and "Codes BNB" in doc, cls.id


def test_prereglage_pme_et_justification_des_exclusions() -> None:
    ctx = ctx_de([BILAN], profil=ProfilSociete.PME_OPERATIONNELLE)
    configs = configs_prereglage(Prereglage.PME_OPERATIONNELLE, ctx)
    actives = {c.instance: c.poids for c in configs if c.active}
    assert actives == {
        "M4": D("0.40"),
        "M5": D("0.15"),
        "M6": D("0.15"),
        "M3": D("0.15"),
        "M2-continuite": D("0.15"),
    }
    m1 = next(c for c in configs if c.instance == "M1")
    assert not m1.active and m1.justification_exclusion is not None
    assert m1.justification_exclusion.startswith(
        "Non retenue par le préréglage « PME opérationnelle »"
    )


def test_renormalisation_et_garde_fous() -> None:
    ctx = ctx_de([BILAN])
    configs = [
        MethodeConfig(instance="M1", methode_id="M1", active=True, poids=D("0.2")),
        MethodeConfig(instance="M2-continuite", methode_id="M2", active=True, poids=D("0.6")),
        MethodeConfig(instance="M99", methode_id="M99", active=True, poids=D("0.2")),
    ]
    resultats, alertes = evaluer(ctx, configs)
    poids = {r.instance: r.poids_normalise for r in resultats}
    assert poids == {"M1": D("0.25"), "M2-continuite": D("0.75")}  # 0,2 / 0,8 et 0,6 / 0,8
    codes = {a.code for a in alertes}
    assert {"famille_unique", "methode_indisponible"} <= codes
    m1 = next(r for r in resultats if r.instance == "M1")
    assert any(k.id == "pb_M2-continuite" for k in m1.ratios_cles)  # ANCC 240 / ANC 290

    _, alertes = evaluer(ctx, [MethodeConfig(instance="M1", methode_id="M1")])
    assert [a.code for a in alertes] == ["aucune_methode"]


def test_prerequis_manquant_sort_de_la_ponderation() -> None:
    ctx = ctx_de([BILAN], rf=False)
    configs = [
        MethodeConfig(instance="M1", methode_id="M1", active=True, poids=D(1)),
        MethodeConfig(instance="M3", methode_id="M3", active=True, poids=D(1)),
    ]
    resultats, _ = evaluer(ctx, configs)
    m3 = next(r for r in resultats if r.instance == "M3")
    assert m3.centrale is None and m3.poids_normalise is None
    assert [a.code for a in m3.alertes] == ["prerequis_manquants", "hors_ponderation"]
    assert next(r for r in resultats if r.instance == "M1").poids_normalise == 1


def test_parametres_invalides_signales() -> None:
    ctx = ctx_de([BILAN])
    r = calculer(
        ctx, "M2-continuite", "M2", postes=[{"code": "22", "libelle": "x", "latence": "nulle"}]
    )
    assert r.centrale is None and r.alertes[0].code == "parametres_invalides"
    assert "justification obligatoire" in r.alertes[0].message


def test_selection_proposee_tant_que_non_enregistree() -> None:
    dossier = Dossier(
        id=1,
        societe=Societe(denomination="X"),
        contexte=Contexte(profil=ProfilSociete.HOLDING),
        exercices=[exercice(BILAN, N)],
    )
    ev = evaluation_dossier(dossier, analyser(dossier, PARAMETRES))
    assert ev.prereglage is Prereglage.HOLDING_IMMOBILIERE and not ev.configs_enregistrees
    assert ev.alertes[0].code == "selection_proposee"
    assert [e.methode_id for e in ev.catalogue][:4] == ["M1", "M2", "M3", "M4"]
    assert next(e for e in ev.catalogue if e.methode_id == "M7").implementee is True


# --- M1 ----------------------------------------------------------------------------------------


def test_m1_actif_net_comptable() -> None:
    r = calculer(ctx_de([BILAN]), "M1", "M1")
    assert (r.basse, r.centrale, r.haute) == (D(290), D(290), D(290))  # 300 − 10
    ratios = {k.id: k.valeur for k in r.ratios_cles}
    assert proche(ratios["solvabilite"], D(300) / D(650))
    assert proche(ratios["couverture_immobilisations"], D(500) / D(390))  # (300 + 0 + 200) / 390


# --- M2 ----------------------------------------------------------------------------------------


def _m2(ctx: ContexteMethode, **modifs: object) -> ParametresM2:
    p = registry.obtenir("M2")().parametres_defaut(ctx, "M2-continuite")
    assert isinstance(p, ParametresM2)
    return p.model_copy(update=modifs)


def _poste(p: ParametresM2, code: str, **modifs: object) -> list[PosteActif]:
    return [x.model_copy(update=modifs) if x.code == code else x for x in p.postes]


def test_m2_defauts_elimine_20_et_21() -> None:
    ctx = ctx_de([BILAN])
    p = _m2(ctx)
    assert [x.code for x in p.postes] == ["20", "21", "22", "28", "3", "40", "54/58"]
    r = calculer(ctx, "M2-continuite", "M2", **p.model_dump(mode="json"))
    # actif corrigé 650 − 10 − 50 = 590 ; passif 350 ; moins-values sans actif d'impôt
    assert r.centrale == D(240)
    assert proche({k.id: k.valeur for k in r.ratios_cles}["ancc_anc"], D(240) / D(290))


def test_m2_reevaluation_latence_fourchette_et_passif() -> None:
    ctx = ctx_de([BILAN])
    p = _m2(ctx)
    p = p.model_copy(
        update={
            "postes": _poste(
                p,
                "22",
                valeur_corrigee=D(500),
                valeur_basse=D(450),
                valeur_haute=D(550),
                justification="expertise",
            ),
            "ajustements_passif": [
                AjustementPassif(
                    nature="provision", libelle="Litige", montant=D(20), justification="avocat"
                )
            ],
        }
    )
    r = calculer(ctx, "M2-continuite", "M2", **p.model_dump(mode="json"))
    # centrale : actif 790, passif 370, latence 200 × 25 % = 50 → 370
    # basse : actif 740, latence 37,5 → 332,5 ; haute : actif 840, latence 62,5 → 407,5
    assert (r.basse, r.centrale, r.haute) == (D("332.5"), D(370), D("407.5"))
    pont = r.tableaux[0]
    assert pont.lignes[2].valeurs == [D(300), D(500), D(200), D(50)]

    p2 = p.model_copy(
        update={
            "postes": _poste(p, "22", latence=Latence.ACTUALISEE, horizon_annees=2),
            "taux_actualisation_latence": D("0.1"),
        }
    )
    r2 = calculer(ctx, "M2-continuite", "M2", **p2.model_dump(mode="json"))
    assert r2.centrale == D(420) - D(50) / D("1.21")  # 790 − 370 − 50 ÷ 1,1²


def test_m2_variante_liquidative() -> None:
    ctx = ctx_de([BILAN])
    p = registry.obtenir("M2")().parametres_defaut(ctx, "M2-liquidation")
    assert isinstance(p, ParametresM2) and p.variante is Variante.LIQUIDATION
    p = p.model_copy(
        update={
            "postes": _poste(
                p,
                "22",
                valeur_corrigee=D(500),
                decote_liquidation=D("0.3"),
                justification="expertise",
            ),
            "frais_liquidation": D(10),
            "couts_sociaux": D(5),
        }
    )
    r = calculer(ctx, "M2-liquidation", "M2", **p.model_dump(mode="json"))
    # actif 650 − 10 (20) − 50 (21) + 50 (22 : 500 × 0,7 = 350) = 640 ; moins-value nette
    # − 10 → latence 0 ; ANCC 640 − 350 = 290 ; − 15 de frais → 275 ; boni 275 − apport 100
    # = 175 ; précompte 30 % = 52,5 → 222,5
    assert r.centrale == D("222.5")
    assert {e.id: e.valeur for e in r.etapes}["boni"] == D(175)


# --- M3 ----------------------------------------------------------------------------------------


def test_m3_valeur_de_rendement() -> None:
    ctx = ctx_de([COMPTES_2024, COMPTES_2025])
    r = calculer(ctx, "M3", "M3")
    etapes = {e.id: e.valeur for e in r.etapes}
    # résultats nets normatifs 2024 (65,25) et 2025 (67,50), poids des années de référence du
    # dossier (défaut 1/2/3 ramené à deux exercices : 2/3 → 40 % / 60 %)
    # → 65,25 × 0,4 + 67,50 × 0,6 = 26,1 + 40,5 = 66,6 ; k = 3 % + 5,75 % + 3 %
    assert etapes["taux"] == D("0.1175")
    b = etapes["benefice_normatif"]
    assert b == D("66.6")
    assert r.centrale == b / D("0.1175")
    assert (r.basse, r.haute) == (b / D("0.1275"), b / D("0.1075"))
    r = calculer(ctx, "M3", "M3", poids_exercices={N1.isoformat(): "1", N.isoformat(): "2"})
    assert {e.id: e.valeur for e in r.etapes}["benefice_normatif"] == D("66.75")  # 200,25 ÷ 3


def test_m3_sans_taux_sans_risque_indisponible() -> None:
    r = calculer(ctx_de([BILAN], rf=False), "M3", "M3")
    assert r.centrale is None and "OLO 10 ans" in r.alertes[0].message


# --- Coût du capital et M4 ---------------------------------------------------------------------


def test_beta_hamada_ke_et_wacc() -> None:
    ctx = ctx_de([BILAN])
    s = Secteur(
        secteur="test", beta_desendette_hors_tresorerie=D("0.8"), dette_sur_fonds_propres=D("0.25")
    )
    bl = beta_reendette(s, D("0.25"))
    assert bl.valeur == D("0.95")  # 0,8 × (1 + 0,75 × 0,25)
    ke = cout_fonds_propres(ctx, bl.valeur)
    assert ke.valeur == D("0.114625")  # 3 % + 0,95 × 5,75 % + 3 % + 0 %
    w = wacc(ke.valeur, D("0.04"), D("0.25"), D("0.25"))
    assert w.valeur == D("0.0977")  # 0,114625 × 0,8 + 0,04 × 0,75 × 0,2


def test_projection_dcf_calculee_a_la_main() -> None:
    donnees = _Donnees(
        activite=D(1000),
        bfr_normatif=D(100),
        pont_fonds_propres=D(-100),
        impot=D("0.25"),
        secteur=None,
    )
    h = Hypotheses(
        croissance=D(0),
        marge_ebitda=D("0.2"),
        amortissements=D("0.05"),
        investissements=D("0.05"),
        bfr_jours=D("36.5"),
    )
    p = projeter(donnees, [h] * 5, D("0.1"), D("0.02"), mi_annee=False)
    # FCFF = 150 × 0,75 + 50 − 50 − 0 = 112,5 par an ; VT = 112,5 × 1,02 ÷ 0,08 = 1.434,375
    assert p.lignes["fcff"] == [D("112.5")] * 5
    assert p.valeur_terminale == D("1434.375")
    annuite = sum((D(1) / D("1.1") ** k for k in range(1, 6)), D(0))
    attendu = D("112.5") * annuite + D("1434.375") / D("1.1") ** 5
    assert abs(p.valeur_entreprise - attendu) < D("1e-20")
    assert abs(p.fonds_propres - (attendu - 100)) < D("1e-20")
    mi = projeter(donnees, [h] * 5, D("0.1"), D("0.02"), mi_annee=True)
    assert mi.valeur_entreprise > p.valeur_entreprise


def test_m4_complet_scenarios_sensibilites_et_alertes() -> None:
    ctx = ctx_de([COMPTES_2024, COMPTES_2025], profil=ProfilSociete.PME_OPERATIONNELLE)
    r = calculer(ctx, "M4", "M4")
    assert r.basse is not None and r.centrale is not None and r.haute is not None
    assert r.basse < r.centrale < r.haute
    tableaux = {t.id: t for t in r.tableaux}
    sens = tableaux["sensibilite_wacc_g"]
    assert len(sens.lignes) == 5 and all(len(lg.valeurs) == 5 for lg in sens.lignes)
    assert sens.lignes[2].valeurs[2] == r.centrale  # cellule centrale = scénario base
    assert tableaux["sensibilite_croissance_marge"].lignes[2].valeurs[2] == r.centrale
    assert {k.id for k in r.ratios_cles} >= {"roce_wacc", "multiple_sortie", "ev_ebitda"}

    r = calculer(ctx, "M4", "M4", croissance_terminale="0.5")
    assert r.centrale is None and r.alertes[-1].code == "g_superieur_wacc"
    r = calculer(ctx, "M4", "M4", cout_dette_avant_impot=None)
    assert r.alertes[-1].code == "kd_manquant"


def test_m4_prerequis_secteur_et_taux() -> None:
    m4 = registry.obtenir("M4")()
    pr = m4.prerequis(ctx_de([BILAN], rf=False, secteur=None))
    assert not pr.disponible and len(pr.donnees_manquantes) == 2
    assert m4.pertinence(ctx_de([BILAN], profil=ProfilSociete.DIFFICULTE)).niveau == "deconseillee"


def test_referentiel_secteurs_date_et_valeurs() -> None:
    ref = referentiel_secteurs()
    assert ref.date_mise_a_jour == "2026-01-05" and len(ref.secteurs) == 96
    banque = next(s for s in ref.secteurs if s.secteur == "Bank (Money Center)")
    assert banque.ev_ebitda is None  # « NA » chez Damodaran


def test_parametres_m2_refusent_les_montants_flottants() -> None:
    with pytest.raises(ValidationError):
        PosteActif(code="22", libelle="x", valeur_corrigee=1.5, justification="y")


def test_m3_pertinence_selon_profil_et_resultats() -> None:
    m3 = registry.obtenir("M3")()
    croissance = ctx_de([COMPTES_2024, COMPTES_2025], profil=ProfilSociete.CROISSANCE)
    assert m3.pertinence(croissance).niveau == "deconseillee"
    pme = ctx_de([COMPTES_2024, COMPTES_2025], profil=ProfilSociete.PME_OPERATIONNELLE)
    assert m3.pertinence(pme).niveau in {"recommandee", "possible"}
    perte = {**BILAN, "9901": -100, "9903": -110, "9904": -110, "67/77": 0, "62": 560}
    assert m3.pertinence(ctx_de([perte])).niveau == "deconseillee"
    r = calculer(ctx_de([perte]), "M3", "M3")
    assert r.centrale is None and r.alertes[-1].code == "benefice_negatif"
    ratios = {k.id for k in calculer(pme, "M3", "M3").ratios_cles}
    assert ratios == {"roe_k", "cv_resultats", "taux_distribution", "pe_implicite"}

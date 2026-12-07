"""Méthodes M5 à M10 et import CSV (données fictives, calculs à la main en commentaire).

Bilan fictif BILAN (tests/unit/test_methodes.py), pont normatif : EBITDA 200, EBIT 160,
résultat net normatif 112,50, dette nette ajustée 160, hors exploitation 0, écart de BFR 0,
chiffre d'affaires non publié. Pont fonds propres = −160.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.methodes import registry
from app.methodes.base import MethodResult
from app.methodes.import_csv import importer_comparables, importer_transactions
from app.methodes.m8_rente_goodwill import annuite
from app.methodes.moteur import catalogue, evaluer
from app.methodes.multiples import quantile
from app.models.dossier import MethodeConfig, ObjetEvaluation, ProfilSociete
from tests.unit.test_analyse import COMPTES_2024, COMPTES_2025
from tests.unit.test_methodes import BILAN, calculer, ctx_de, proche

D = Decimal


@pytest.fixture(scope="module", autouse=True)
def _decouvrir() -> None:
    registry.decouvrir()


def _etapes(r: MethodResult) -> dict[str, Decimal | None]:
    return {e.id: e.valeur for e in r.etapes}


def test_quartiles_inclusifs() -> None:
    v = [D(8), D(10), D(12)]
    assert (quantile(v, D("0.25")), quantile(v, D("0.5")), quantile(v, D("0.75"))) == (
        D(9),
        D(10),
        D(11),
    )
    assert quantile([D(5)], D("0.25")) == D(5) and quantile([], D("0.5")) is None


# --- M5 ----------------------------------------------------------------------------------------

COMPARABLES = [
    # EV/EBITDA 10, EV/EBIT 12,5, P/E 16
    {"nom": "A", "source": "s", "valeur_entreprise": "1000", "ebitda": "100", "ebit": "80",
     "capitalisation": "800", "resultat_net": "50", "chiffre_affaires": "500",
     "croissance": "0.04"},
    # multiples saisis : 8, 10, 12
    {"nom": "B", "source": "s", "ev_ebitda": "8", "ev_ebit": "10", "pe": "12"},
    # 12, 12, 10
    {"nom": "C", "source": "s", "valeur_entreprise": "1200", "ebitda": "100", "ebit": "100",
     "capitalisation": "1000", "resultat_net": "100", "chiffre_affaires": "400"},
]  # fmt: skip


def test_m5_comparables_quartiles_et_decotes() -> None:
    r = calculer(ctx_de([BILAN]), "M5", "M5", comparables=COMPARABLES, decote_taille="0.1")
    # EV/EBITDA [8, 10, 12] : 9 / 10 / 11 → 9×200−160 = 1.640 ; 1.840 ; 2.040
    # EV/EBIT [10, 12, 12,5] : 11 / 12 / 12,25 → 1.600 ; 1.760 ; 1.800
    # P/E [10, 12, 16] : 11 / 12 / 14 → 1.237,5 ; 1.350 ; 1.575
    # moyennes : 1.492,5 ; 1.650 ; 1.805 × (1 − 10 %) × (1 − 25 %) = × 0,675
    assert _etapes(r)["avant_decotes"] == D(1650)
    assert (r.basse, r.centrale, r.haute) == (
        D("1492.5") * D("0.675"),
        D(1650) * D("0.675"),
        D(1805) * D("0.675"),
    )
    ratios = {k.id: k.valeur for k in r.ratios_cles}
    assert ratios["pairs_marge_ebitda"] == D("0.225")  # médiane de 20 % et 25 %
    assert ratios["cible_taille"] is None  # CA de la cible non publié


def test_m5_sans_comparable_grise_la_carte() -> None:
    ctx = ctx_de([BILAN])
    r = calculer(ctx, "M5", "M5")
    assert r.centrale is None and "aucun comparable saisi" in r.alertes[0].message
    m5 = next(e for e in catalogue(ctx, []) if e.methode_id == "M5")
    assert m5.prerequis is not None and not m5.prerequis.disponible
    assert m5.prerequis.lien_champ == "methodes#M5"


def test_m5_ev_ca_non_applicable_sans_chiffre_affaires() -> None:
    r = calculer(ctx_de([BILAN]), "M5", "M5", comparables=COMPARABLES, multiples_retenus=["ev_ca"])
    assert r.centrale is None
    assert {"multiple_ev_ca", "aucun_multiple_applicable"} <= {a.code for a in r.alertes}


# --- M6 ----------------------------------------------------------------------------------------


def test_m6_transactions_filtre_et_dispersion() -> None:
    transactions = [
        {"cible": c, "type_multiple": "ev_ebitda", "multiple": m, "source": "s", "date": d}
        for c, m, d in (
            ("X", "6", "2024-03-01"),
            ("Y", "8", "2023-06-30"),
            ("Z", "24", "2015-01-01"),
        )
    ]
    r = calculer(ctx_de([BILAN]), "M6", "M6", transactions=transactions, anciennete_max_annees=5)
    # Z écartée (avant le 31/12/2020) ; [6, 8] : 6,5 / 7 / 7,5 → 1.140 ; 1.240 ; 1.340
    assert (r.basse, r.centrale, r.haute) == (D(1140), D(1240), D(1340))
    assert "transactions_anciennes" in {a.code for a in r.alertes}
    r = calculer(ctx_de([BILAN]), "M6", "M6", transactions=transactions)
    assert r.centrale == D(1440)  # médiane de [6, 8, 24] = 8 → 8 × 200 − 160
    assert "dispersion_ev_ebitda" in {a.code for a in r.alertes}  # Q3 16 ÷ Q1 7 > 2


# --- M7, M8 ------------------------------------------------------------------------------------


def test_m7_praticiens_calcule_m2_et_m3_en_intermediaire() -> None:
    ctx = ctx_de([BILAN])
    resultats, alertes = evaluer(
        ctx, [MethodeConfig(instance="M7", methode_id="M7", active=True, poids=D(1))]
    )
    par = {r.instance: r for r in resultats}
    m2, m3, m7 = par["M2-continuite"], par["M3"], par["M7"]
    assert m2.intermediaire and m3.intermediaire and not m7.intermediaire
    # ANCC 240 (20 et 21 éliminés) ; VR = 112,5 ÷ 11,75 %
    assert m2.centrale == D(240) and m3.centrale == D("112.50") / D("0.1175")
    assert m7.centrale == D("0.5") * D(240) + D("0.5") * m3.centrale
    assert alertes == []


def test_m8_rente_de_goodwill() -> None:
    ctx = ctx_de([BILAN])
    m2 = calculer(ctx, "M2-continuite", "M2")
    config = MethodeConfig(instance="M8", methode_id="M8", active=True)
    from app.methodes.moteur import calculer_instance

    r = calculer_instance(ctx, config, {"M2": m2})
    # SP = 112,5 − 3 % × 240 = 105,3 ; GW = 105,3 × (1 − 1,1175⁻⁵) ÷ 0,1175 ; V = 240 + GW
    e = _etapes(r)
    assert e["superprofit"] == D("105.3")
    assert proche(r.centrale, D(240) + D("105.3") * annuite(D("0.1175"), 5))
    assert proche(annuite(D("0.1"), 2), D(1) / D("1.1") + D(1) / D("1.21"))


def test_double_ponderation_signalee() -> None:
    ctx = ctx_de([BILAN])
    configs = [
        MethodeConfig(instance="M7", methode_id="M7", active=True, poids=D("0.5")),
        MethodeConfig(instance="M2-continuite", methode_id="M2", active=True, poids=D("0.5")),
    ]
    _, alertes = evaluer(ctx, configs)
    assert "double_ponderation" in {a.code for a in alertes}


# --- M9, M10 -----------------------------------------------------------------------------------


def test_m9_capacite_de_reprise() -> None:
    ctx = ctx_de([COMPTES_2024, COMPTES_2025])
    r = calculer(ctx, "M9", "M9", taux_credit="0.05", part_apport="0.3")
    # FCF normatif retenu (moyenne pondérée 37,5 % / 62,5 %) : EBITDA 154,375 − ISOC sur EBIT
    # (100 × 25 % = 25) − investissements 52,5 − ΔBFR (−10, seul 2025 connu) = 86,875 ;
    # annuité 86,875 ÷ 1,25 = 69,5 ; dette = 69,5 × a(5 %, 7 ans)
    # dette d'acquisition = dette − dette nette ajustée 140 ; prix = ÷ (1 − 30 %)
    assert _etapes(r)["flux"] == D("86.875")
    dette = D("69.5") * annuite(D("0.05"), 7)
    assert _etapes(r)["annuite"] == D("69.5")
    assert r.centrale == (dette - D(140)) / D("0.7")
    assert r.basse is not None and r.basse < r.centrale  # taux + 1 point
    r = calculer(ctx, "M9", "M9", taux_credit="0.05", apport_montant="100")
    assert r.centrale == dette - D(140) + D(100)
    r = calculer(ctx, "M9", "M9", taux_credit="0.05", part_apport="0.3", base_flux="dernier")
    assert _etapes(r)["flux"] == D(85)  # FCF normatif du dernier exercice
    r = calculer(ctx, "M9", "M9")
    assert r.centrale is None and "taux du crédit" in r.alertes[0].message


def test_m9_pertinence_selon_objet() -> None:
    m9 = registry.obtenir("M9")()
    ctx = ctx_de([COMPTES_2024, COMPTES_2025])
    object.__setattr__(ctx.dossier.contexte, "objet", ObjetEvaluation.CESSION_100)
    assert m9.pertinence(ctx).niveau == "recommandee"


def test_m10_dividendes() -> None:
    ctx = ctx_de([COMPTES_2024, COMPTES_2025])
    r = calculer(ctx, "M10", "M10", net_de_precompte=False)
    # brut : D₀ = 30 (694 de 2025) ; V = 30 × 1,02 ÷ (11,75 % − 2 %)
    assert r.centrale == D(30) * D("1.02") / D("0.0975")
    assert r.basse == D(30) * D("1.015") / D("0.1025")
    assert r.renvoi is None
    # par défaut : net de précompte mobilier (30 %), signalé par un renvoi (décision utilisateur)
    r = calculer(ctx, "M10", "M10")
    assert r.centrale == D(30) * D("1.02") * D("0.7") / D("0.0975")
    assert r.renvoi is not None and "nets de précompte" in r.renvoi
    r = calculer(ctx, "M10", "M10", base_dividende="moyenne")
    assert r.centrale == D("22.5") * D("1.02") * D("0.7") / D("0.0975")  # (15 + 30) ÷ 2, net 30 %
    ratios = {k.id: k.valeur for k in r.ratios_cles}
    assert ratios["croissance_dividende"] == D(1)  # 15 → 30 en un an
    assert ratios["taux_distribution"] == D(30) / D(80)


def test_m10_sans_dividende_indisponible() -> None:
    m10 = registry.obtenir("M10")()
    pr = m10.prerequis(ctx_de([BILAN]))
    assert not pr.disponible and "dividendes" in pr.donnees_manquantes[0]
    assert m10.pertinence(ctx_de([BILAN], profil=ProfilSociete.HOLDING)).niveau == "deconseillee"


# --- Import CSV --------------------------------------------------------------------------------


def test_import_csv_comparables_format_belge() -> None:
    contenu = (
        "Société;Pays;Date;EV;EBITDA;EBIT;Capitalisation;Résultat net;Croissance;Source\n"
        "Alpha NV;BE;31/12/2025;1.234.567,50;100.000;80.000;1.000.000;50.000;4,5 %;Bloomberg\n"
        ";;;;;;;;;\n"
        "Beta;FR;2025-12-31;abc;1;1;1;1;;Capital IQ\n"
    ).encode("cp1252")
    r = importer_comparables(contenu)
    assert len(r.lignes) == 1 and len(r.erreurs) == 1
    alpha = r.lignes[0]
    assert alpha["valeur_entreprise"] == "1234567.50" and alpha["croissance"] == "0.045"
    assert alpha["date"] == "2025-12-31" and alpha["source"] == "Bloomberg"
    assert r.erreurs[0].startswith("Ligne 4 : nombre illisible")


def test_import_csv_transactions() -> None:
    contenu = (
        b"date,cible,acquereur,type,multiple,source\n"
        b"2024-05-01,Gamma,Delta,EV/EBITDA,7.5,Mergermarket\n"
        b"2024-05-01,Eta,,EV/XYZ,7,src\n"
    )
    r = importer_transactions(contenu)
    assert r.lignes == [
        {
            "date": "2024-05-01",
            "cible": "Gamma",
            "acquereur": "Delta",
            "secteur": None,
            "pays": None,
            "type_multiple": "ev_ebitda",
            "multiple": "7.5",
            "source": "Mergermarket",
        }
    ]
    assert len(r.erreurs) == 1 and "type_multiple" in r.erreurs[0]
    assert importer_transactions(b"x;y\n1;2\n").erreurs[0].startswith("Aucune colonne")


def test_toutes_les_methodes_sont_livrees() -> None:
    ctx = ctx_de([BILAN])
    assert [e.methode_id for e in catalogue(ctx, [])] == [f"M{i}" for i in range(1, 12)]
    assert all(e.implementee for e in catalogue(ctx, []))
    assert date(2025, 12, 31) == ctx.comptes[-1].date


def test_selection_ancienne_completee_par_les_nouvelles_methodes() -> None:
    from app.methodes.moteur import completer_configs

    ctx = ctx_de([BILAN])
    anciennes = [MethodeConfig(instance="M1", methode_id="M1", active=True, poids=D(1))]
    configs = completer_configs(anciennes, ctx)
    assert [c.methode_id for c in configs] == [f"M{i}" for i in range(1, 12)]
    assert configs[0] is anciennes[0] and not any(c.active for c in configs[1:])
    assert configs[1].instance == "M2-continuite"


def test_fourchette_ordonnee_quand_le_superprofit_est_negatif() -> None:
    from app.methodes.moteur import calculer_instance

    ctx = ctx_de([BILAN])
    m2 = calculer(ctx, "M2-continuite", "M2")
    config = MethodeConfig(
        instance="M8", methode_id="M8", active=True, parametres={"taux_remuneration": "0.9"}
    )
    r = calculer_instance(ctx, config, {"M2": m2})  # SP = 112,5 − 90 % × 240 < 0
    assert r.basse is not None and r.centrale is not None and r.haute is not None
    assert r.basse <= r.centrale <= r.haute
    assert "badwill" in {a.code for a in r.alertes}

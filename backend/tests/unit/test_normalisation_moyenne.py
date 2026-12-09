"""Normalisation pluriannuelle : poids des années de référence, moyenne, valeurs fixées, base."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.methodes import registry
from app.methodes.communs import agregat_normatif
from app.methodes.moteur import contexte
from app.models.dossier import ParametresNormalisation, Retraitement, ValeurRetenue
from app.ratios.analyse import analyser
from app.retraitements.moyenne import poids_effectifs, recommander_base
from tests.unit.test_analyse import COMPTES_2024, COMPTES_2025
from tests.unit.test_methodes import PARAMETRES, ctx_de

D = Decimal
DATES = ["2021-12-31", "2022-12-31", "2023-12-31", "2024-12-31"]


def test_poids_par_defaut_1_2_3() -> None:
    poids, defaut, alertes = poids_effectifs(DATES, ParametresNormalisation())
    assert defaut and not alertes
    # défaut 1 / 2 / 3 sur les trois derniers exercices (décision du 09/12/2026)
    assert list(poids.values()) == [D(0), D(1) / 6, D(2) / 6, D(3) / 6]
    assert sum(poids.values()) == 1
    poids, _, _ = poids_effectifs(DATES[:1], ParametresNormalisation())
    assert poids == {"2021-12-31": D(1)}


def test_poids_saisis_et_poids_nuls() -> None:
    p = ParametresNormalisation(poids={date(2023, 12, 31): D(1), date(2024, 12, 31): D(3)})
    poids, defaut, _ = poids_effectifs(DATES, p)
    assert not defaut
    assert poids == {"2021-12-31": D(0), "2022-12-31": D(0), "2023-12-31": D("0.25"),
                     "2024-12-31": D("0.75")}  # fmt: skip
    p = ParametresNormalisation(poids={date(2024, 12, 31): D(0)})
    poids, defaut, alertes = poids_effectifs(DATES, p)
    assert defaut and alertes[0].code == "poids_nuls"


def _ctx(normalisation: ParametresNormalisation, retraitements: list[Retraitement] | None = None):  # type: ignore[no-untyped-def]
    ctx = ctx_de([COMPTES_2024, COMPTES_2025])
    dossier = ctx.dossier.model_copy(
        update={"normalisation": normalisation, "retraitements": retraitements or []}
    )
    return contexte(dossier, analyser(dossier, PARAMETRES))


def test_moyenne_valeur_fixee_et_base_dernier_exercice() -> None:
    registry.decouvrir()
    ctx = _ctx(ParametresNormalisation())
    n = ctx.analyse.normalisation
    assert n is not None
    # EBITDA normatif 145 (2024) et 160 (2025), poids 2 / 3 → 40 % / 60 % → 58 + 96 = 154
    assert n.valeur("ebitda") == D(154)
    assert agregat_normatif(ctx, "ebitda") == (D(154), n.description())
    assert n.description() == "moyenne pondérée 2024 (40\u00a0%), 2025 (60\u00a0%)"
    # méthodes de multiples : dernier exercice normalisé par défaut
    assert agregat_normatif(ctx, "ebitda", multiples=True) == (D(160), "exercice 2025 normalisé")
    # amortissements fixés à 50 (statu quo) : EBIT = 154 − 50 ; dérivés cohérents
    ctx = _ctx(
        ParametresNormalisation(
            valeurs_retenues={
                "amortissements": ValeurRetenue(valeur=D(50), justification="moyenne")
            }
        )
    )
    n = ctx.analyse.normalisation
    assert n is not None
    # résultat financier −13 × 40 % + −10 × 60 % = −11,2
    assert n.valeur("ebit") == D(104)
    assert n.valeur("resultat_avant_impot") == D(104) + D("-11.2")
    assert n.valeur("impot") == (D(104) - D("11.2")) * D("0.25")
    # base « dernier exercice » : valeurs du dernier pont, sans moyenne
    ctx = _ctx(ParametresNormalisation(base_evaluation="dernier_exercice"))
    assert agregat_normatif(ctx, "ebitda") == (D(160), "exercice 2025 normalisé")
    # multiples sur la moyenne pondérée si l'analyste le choisit
    ctx = _ctx(ParametresNormalisation(base_multiples="moyenne_ponderee"))
    assert agregat_normatif(ctx, "ebitda", multiples=True)[0] == D(154)


def test_base_recommandee() -> None:
    poids = {"2023-12-31": D(1) / 6, "2024-12-31": D(2) / 6, "2025-12-31": D(3) / 6}
    stable = recommander_base(
        {"2023-12-31": D(100), "2024-12-31": D(105), "2025-12-31": D(98)}, poids, D("0.10")
    )
    # moyenne 101 ; écart maximal |105 − 101| ÷ 101 = 3,96 % ≤ 10 %
    assert stable is not None and stable.methode == "moyenne_simple" and not stable.appliquee
    assert "stable sur 2023, 2024, 2025" in stable.justification
    egaux = dict.fromkeys(poids, D(1) / 3)
    assert recommander_base(
        {"2023-12-31": D(100), "2024-12-31": D(105), "2025-12-31": D(98)}, egaux, D("0.10")
    ).appliquee  # type: ignore[union-attr]
    hausse = recommander_base(
        {"2023-12-31": D(100), "2024-12-31": D(130), "2025-12-31": D(170)}, poids, D("0.10")
    )
    assert hausse is not None and hausse.methode == "moyenne_ponderee" and hausse.appliquee
    assert hausse.justification.startswith("Tendance continue à la hausse")
    irregulier = recommander_base(
        {"2023-12-31": D(100), "2024-12-31": D(60), "2025-12-31": D(140)}, poids, D("0.10")
    )
    assert irregulier is not None and irregulier.justification.startswith("Résultats irréguliers")
    assert recommander_base({"2025-12-31": D(100)}, {"2025-12-31": D(1)}, D("0.10")) is None


def test_retraitement_par_ecart_a_la_valeur_de_marche() -> None:
    # rémunération du dirigeant comptabilisée 65, marché 120 : effet −55 sur l'EBITDA
    r = Retraitement.model_validate(
        {
            "exercice": "2025-12-31",
            "categorie": "remuneration_dirigeant",
            "libelle": "Rémunération du management au niveau de marché",
            "montant": "0",
            "justification": "niveau de marché",
            "nature": "charge",
            "valeur_comptable": "65",
            "valeur_normative": "120",
        }
    )
    assert r.montant == D(-55)
    produit = r.model_copy(update={"nature": "produit"})
    assert Retraitement.model_validate(produit.model_dump()).montant == D(55)
    ctx = _ctx(ParametresNormalisation(), [r])
    n = ctx.analyse.normalisation
    assert n is not None
    ligne = n.ligne("ebitda")
    assert ligne is not None and ligne.valeurs["2025-12-31"] == D(105)

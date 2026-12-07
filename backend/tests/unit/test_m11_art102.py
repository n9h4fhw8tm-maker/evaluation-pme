"""M11 — valeur fiscale forfaitaire (art. 102 CIR 92) : formule, règles légales, avertissements.

Bilan fictif BILAN (tests/unit/test_methodes.py), terrains et constructions ramenés à 100 :
fonds propres 10/15 = 300 ; EBITDA = 9901 + 630 + 631/4 + 635/8 = 160 + 40 + 0 + 0 = 200 ;
valeur forfaitaire = 300 + 4 × 200 = 1.100.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core.types import NiveauAlerte
from app.methodes import registry
from app.methodes.base import ContexteMethode, MethodResult, NiveauPertinence
from app.methodes.m11_forfait_art102 import ValeurForfaitaireArt102
from app.methodes.moteur import contexte, evaluer
from app.models.dossier import Contexte, Dossier, MethodeConfig, ProfilSociete, Societe
from app.ratios.analyse import analyser
from app.synthese.calcul import synthetiser
from tests.unit.test_analyse import exercice
from tests.unit.test_methodes import BILAN, PARAMETRES, calculer

D = Decimal
BASE = BILAN | {"22": 100, "22/27": 100, "21": 250}  # actifs patrimoniaux 140 / 650 = 21,5 %


@pytest.fixture(scope="module", autouse=True)
def _decouvrir() -> None:
    registry.decouvrir()


def _ctx(
    exercices: list[tuple[dict[str, int], date] | tuple[dict[str, int], date, int]],
    profil: ProfilSociete | None = None,
) -> ContexteMethode:
    dossier = Dossier(
        id=1,
        societe=Societe(denomination="Fictive SRL"),
        contexte=Contexte(profil=profil),
        exercices=[exercice(e[0], e[1], duree=e[2] if len(e) == 3 else 12) for e in exercices],  # noqa: PLR2004
    )
    return contexte(dossier, analyser(dossier, PARAMETRES))


def _m11(ctx: ContexteMethode, **params: object) -> MethodResult:
    return calculer(ctx, "M11", "M11", **params)


def _etapes(r: MethodResult) -> dict[str, Decimal | None]:
    return {e.id: e.valeur for e in r.etapes}


def _codes(r: MethodResult, niveau: NiveauAlerte | None = None) -> set[str]:
    return {a.code for a in r.alertes if niveau is None or a.niveau is niveau}


FIN_2025 = date(2025, 12, 31)


def test_formule_fonds_propres_plus_quatre_ebitda() -> None:
    r = _m11(_ctx([(BASE, date(2024, 12, 31)), (BASE, FIN_2025)]))
    assert r.famille == "fiscale"
    e = _etapes(r)
    assert (e["fonds_propres"], e["ebitda_publie"], e["forfait"]) == (D(300), D(200), D(1100))
    assert (r.basse, r.centrale, r.haute) == (D(1100), D(1100), D(1100))
    # aucune limite constatée : seuls les avertissements d'information
    assert _codes(r, NiveauAlerte.ATTENTION) == set()
    assert {"art102_valeur_fiscale", "art102_ebitda_comptable"} <= _codes(r)
    etape = next(x for x in r.etapes if x.id == "ebitda_publie")
    assert set(etape.entrees) == {"9901", "630", "631/4", "635/8"}


def test_exercice_clos_apres_2025_ignore() -> None:
    # exercice clôturé en 2026 présent : la loi vise le dernier exercice clôturé avant 2026
    recent = BASE | {"10/15": 900}
    r = _m11(_ctx([(BASE, FIN_2025), (recent, date(2026, 12, 31))]))
    assert _etapes(r)["fonds_propres"] == D(300)


def test_ebitda_negatif_valeur_egale_aux_fonds_propres() -> None:
    # EBITDA = −100 + 40 = −60 → valeur = fonds propres = 300
    ctx = _ctx([(BASE | {"9901": -100}, FIN_2025)])
    r = _m11(ctx)
    assert r.centrale == D(300)
    assert "art102_ebitda_negatif" in _codes(r, NiveauAlerte.ATTENTION)
    pert = ValeurForfaitaireArt102().pertinence(ctx)
    assert pert.niveau is NiveauPertinence.DECONSEILLEE and "EBITDA négatif" in pert.raison
    assert "exercice décalé" not in pert.raison


def test_ebitda_faible_par_rapport_aux_exercices_precedents() -> None:
    # EBITDA 200, 200 puis 60 (9901 = 20) : chute de 70 % > seuil de 50 %
    r = _m11(_ctx([(BASE, date(2023, 12, 31)), (BASE, date(2024, 12, 31)),
                   (BASE | {"9901": 20}, FIN_2025)]))  # fmt: skip
    assert "art102_ebitda_faible" in _codes(r)
    assert r.centrale == D(300 + 4 * 60)


def test_croissance_et_deficit() -> None:
    # marge brute 300 → 500 : +66,7 % > 25 % ; résultat 9904 négatif
    r = _m11(_ctx([(BASE | {"9900": 300}, date(2024, 12, 31)), (BASE | {"9904": -5}, FIN_2025)]))
    assert {"art102_croissance", "art102_deficitaire"} <= _codes(r)
    assert "67\u00a0%" in next(a.message for a in r.alertes if a.code == "art102_croissance")


def test_holding_ou_societe_patrimoniale() -> None:
    # BILAN d'origine : (22 + 28) / 20/58 = 340 / 650 = 52,3 % > 50 %
    r = _m11(_ctx([(BILAN, FIN_2025)]))
    alerte = next(a for a in r.alertes if a.code == "art102_patrimoniale")
    assert "52\u00a0%" in alerte.message
    # holding : dividendes (75 = 500) supérieurs à l'EBITDA (200), profil déclaré
    r = _m11(_ctx([(BASE | {"75": 500}, FIN_2025)], profil=ProfilSociete.HOLDING))
    alerte = next(a for a in r.alertes if a.code == "art102_patrimoniale")
    assert "holding" in alerte.message and "75" in alerte.message


def test_exercice_decale_et_duree_irreguliere() -> None:
    # clôture au 30/06/2025 sur 18 mois : EBITDA non annualisé (200, pas 133,33)
    r = _m11(_ctx([(BASE, date(2025, 6, 30), 18)]))
    assert _etapes(r)["ebitda_publie"] == D(200)
    decale = next(a for a in r.alertes if a.code == "art102_exercice_decale")
    assert "du 1er juillet au 31 décembre 2025" in decale.message
    assert "art102_duree_irreguliere" in _codes(r)


def test_exercice_2025_absent() -> None:
    r = _m11(_ctx([(BASE, date(2024, 12, 31))]))
    assert "art102_exercice_2025_absent" in _codes(r)


def test_fonds_propres_negatifs_critique() -> None:
    r = _m11(_ctx([(BASE | {"10/15": -400}, FIN_2025)]))
    assert "art102_fonds_propres_negatifs" in _codes(r, NiveauAlerte.CRITIQUE)
    assert r.centrale == D(-400 + 800)


def test_valeur_la_plus_elevee_et_saisies() -> None:
    ctx = _ctx([(BASE, FIN_2025)])
    # (a) transaction 2025 supérieure à la formule : retenue
    r = _m11(ctx, valeur_transaction_2025="1500", valeur_formule_contractuelle="900")
    assert r.centrale == D(1500)
    assert "transaction de 2025" in next(e.libelle for e in r.etapes if e.id == "valeur_fiscale")
    # EBITDA fiscal et fonds propres saisis : 350 + 4 × 150 = 950 (sans avertissement « comptable »)
    r = _m11(ctx, ebitda_fiscal="150", fonds_propres="350")
    assert r.centrale == D(950)
    assert "art102_ebitda_comptable" not in _codes(r)
    assert _etapes(r)["ebitda_publie"] == D(200)


def test_prerequis_sans_exercice_avant_2026() -> None:
    ctx = _ctx([(BASE, date(2026, 6, 30))])
    pr = ValeurForfaitaireArt102().prerequis(ctx)
    assert not pr.disponible
    assert pr.donnees_manquantes == ["comptes d'un exercice clôturé avant le 01/01/2026"]


def test_moteur_et_synthese() -> None:
    ctx = _ctx([(BASE, FIN_2025)])
    configs = [
        MethodeConfig(instance="M1", methode_id="M1", active=True, poids=D("0.5")),
        MethodeConfig(instance="M11", methode_id="M11", active=True, poids=D("0.5")),
    ]
    resultats, alertes = evaluer(ctx, configs)
    codes = {a.code for a in alertes}
    # pondérée : signalée ; ne compte pas comme seconde famille d'approche
    assert "valeur_fiscale_ponderee" in codes
    assert "famille_unique" not in codes  # une seule méthode économique active
    s = synthetiser(
        resultats,
        Contexte(),
        decote_minoritaire=D("0.2"),
        prime_controle=D("0.1"),
        seuil_ecart=D("0.3"),
    )
    m11 = next(lg for lg in s.lignes if lg.instance == "M11")
    assert m11.facteur_contexte == D(1) and not m11.facteur_propose
    ecart = next(e for e in s.ecarts if "M11" in (e.instance_a, e.instance_b))
    assert "art. 102" in ecart.causes

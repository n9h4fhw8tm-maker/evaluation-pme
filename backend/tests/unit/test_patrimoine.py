"""Patrimoine important (phase 16) : détection, préréglage, expertise demandée ; annexe d'un
document comptable inconnue ; preuve des réévaluations (M2) ; coût du crédit téléchargé."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core.comptes import ComptesExercice
from app.core.types import Source, TypeSource, ValeurTracee
from app.extraction.pdf_comptable import extraire_pdf_comptable
from app.methodes import registry
from app.methodes.presets import Prereglage, prereglage_propose
from app.models.dossier import Exercice, Schema
from app.retraitements.patrimoine import profil_patrimonial
from tests.pdf_comptable_fictif import BILAN, ENTETE_BILAN, pdf
from tests.unit.test_analyse import COMPTES_2024, COMPTES_2025, exercice
from tests.unit.test_methodes import calculer, ctx_de

D = Decimal


@pytest.fixture(scope="module", autouse=True)
def _decouvrir() -> None:
    registry.decouvrir()


SEUILS = {"seuil_part": D("0.5"), "seuil_immeuble": D("0.3"), "seuil_amortissement": D("0.7")}


def _ce(lignes: dict[str, int]) -> ComptesExercice:
    return ComptesExercice(exercice(lignes, date(2025, 12, 31)))


def test_detection_immeuble_amorti() -> None:
    # immeuble 100 sur un total de 1.000 (10 %) mais immobilisations amorties à 90 %
    lignes = {"20/58": 1000, "22": 100, "8199": 1000, "8329": 900, "10/15": 600}
    p = profil_patrimonial(_ce(lignes), **SEUILS)
    assert p.detecte and p.expertise_recommandee
    assert [s.code for s in p.signaux] == ["immeuble_amorti"]
    assert "amorties à 90" in p.signaux[0].constat
    # sans immeuble ni actifs patrimoniaux : rien
    assert not profil_patrimonial(_ce({"20/58": 1000, "40": 600, "10/15": 600}), **SEUILS).detecte
    # part patrimoniale : 22 + 28 + 50/53 = 600 / 1.000
    p2 = profil_patrimonial(_ce({"20/58": 1000, "22": 400, "28": 200, "10/15": 600}), **SEUILS)
    assert {s.code for s in p2.signaux} == {"part_patrimoniale", "immeuble_significatif"}


def test_prereglage_propose() -> None:
    assert prereglage_propose(None, None, patrimonial=True) is Prereglage.PATRIMONIAL
    assert prereglage_propose(None, None) is Prereglage.PERSONNALISE
    ctx = ctx_de([COMPTES_2024, COMPTES_2025 | {"22": 500, "8199": 2000, "8329": 1800}])
    assert ctx.analyse.patrimoine.detecte
    assert "comptes_expertise_immobiliere" in {d.id for d in ctx.analyse.donnees_manquantes}


def test_bilan_pdf_valeur_brute_et_annexe_inconnue() -> None:
    ex = extraire_pdf_comptable(pdf(BILAN, ENTETE_BILAN), "bilan.pdf").exercice_principal()
    assert ex is not None
    # 221000 Constructions 300.000 ; 229000 Amortissements −100.000
    assert ex.lignes["8199"].valeur == D(300000) and ex.lignes["8329"].valeur == D(100000)
    src = Source(type=TypeSource.DOCUMENT_COMPTABLE)
    doc = Exercice(
        date_cloture=date(2025, 12, 31),
        duree_mois=12,
        schema_comptes=Schema.ABREGE,
        lignes={"20/58": ValeurTracee(valeur=D(10), source=src)},
    )
    ce = ComptesExercice(doc)
    assert ce.valeur("8169") is None  # annexe non fournie par un document comptable
    assert ce.valeur("22") == 0  # bilan fourni : rubrique absente = 0


def test_preuve_des_reevaluations() -> None:
    ctx = ctx_de([COMPTES_2024, COMPTES_2025])
    postes = [
        {
            "code": "22",
            "libelle": "Terrains et constructions",
            "valeur_corrigee": "500",
            "justification": "estimation du gérant",
            "preuve": "estimation_societe",
        }
    ]
    r = calculer(ctx, "M2-continuite", "M2", postes=postes)
    alerte = next(a for a in r.alertes if a.code == "preuve_reevaluations")
    assert "estimation de la société" in alerte.message
    expertise = [{**postes[0], "preuve": "expertise_independante", "justification": "expert"}]
    r2 = calculer(ctx, "M2-continuite", "M2", postes=expertise)
    assert "preuve_reevaluations" not in {a.code for a in r2.alertes}


def test_cout_du_credit_par_defaut() -> None:
    ctx = ctx_de([COMPTES_2024, COMPTES_2025])
    ctx.hypotheses["taux_credit_entreprises"] = ctx.hypotheses[
        "taux_credit_entreprises"
    ].model_copy(update={"valeur": D("0.04")})
    r = calculer(ctx, "M9", "M9", part_apport="0.3")
    etapes = {e.id: e.valeur for e in r.etapes}
    assert etapes["taux_credit"] == D("0.04") and r.centrale is not None

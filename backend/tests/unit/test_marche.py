"""Paramètres de marché en un clic (phase 16) : lecture des sources et propositions, hors ligne
(réponses BCE et Damodaran fictives, de même format que les vraies)."""

from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from app.core.parametres import charger_parametres
from app.retraitements.hypotheses import HypotheseEffective
from app.services.marche import (
    MarcheIndisponibleError,
    lire_damodaran,
    lire_serie_bce,
    propositions,
)

D = Decimal
JEU = charger_parametres(Path(__file__).parents[2] / "config" / "parametres_belgique.yaml")


def csv_bce(periode: str, valeur: str) -> bytes:
    return (
        "KEY,FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE\n"
        f"IRS.M.BE.L.L40.CI.0000.EUR.N.Z,M,BE,{periode},{valeur}\n"
    ).encode()


def xlsx_damodaran(maj: datetime, mature: float, total_be: float, crp_be: float) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "ERPs by country"
    ws.append(["Country and Equity Risk Premiums"])
    ws.append(["Date of update:", maj])
    ws.append(
        ["Enter the current risk premium for a mature equity market", None, None, None, mature]
    )
    ws.append(["Country", "Region", "Moody's rating", "Spread", "Total ERP", "CRP"])
    ws.append(["Belgium", "Western Europe", "Aa3", 0.005, total_be, crp_be])
    tampon = io.BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


def _hyp() -> dict[str, HypotheseEffective]:
    return {
        k: HypotheseEffective(
            cle=k, valeur=p.valeur, source=p.source, surchargee=False, a_verifier=p.a_verifier
        )
        for k, p in JEU.parametres.items()
    }


def _source(reponses: dict[str, bytes]):  # type: ignore[no-untyped-def]
    def telecharger(url: str) -> bytes:
        for motif, contenu in reponses.items():
            if motif in url:
                return contenu
        raise MarcheIndisponibleError("source injoignable")

    return telecharger


def test_lecture_des_sources() -> None:
    assert lire_serie_bce(csv_bce("2025-12", "3.32")) == (D("0.0332"), "2025-12")
    with pytest.raises(MarcheIndisponibleError):
        lire_serie_bce(b"KEY,TIME_PERIOD,OBS_VALUE\n")
    mature, crp, total, maj = lire_damodaran(
        xlsx_damodaran(datetime(2026, 1, 1), 0.0423, 0.0501, 0.0078)
    )
    assert (mature, crp, total, maj) == (D("0.0423"), D("0.0078"), D("0.0501"), date(2026, 1, 1))
    with pytest.raises(MarcheIndisponibleError):
        lire_damodaran(b"pas un classeur")


def test_propositions_a_la_date_d_evaluation() -> None:
    source = _source(
        {
            "IRS/": csv_bce("2025-12", "3.32"),
            "MIR/": csv_bce("2025-11", "3.53"),
            "ctryprem": xlsx_damodaran(datetime(2026, 1, 1), 0.0423, 0.0501, 0.0078),
        }
    )
    r = propositions(JEU, _hyp(), date(2025, 12, 31), source, date(2026, 12, 9))
    assert r.date_reference == date(2025, 12, 31) and r.date_evaluation
    p = {x.cle: x for x in r.propositions}
    olo = p["rf_olo_10_ans"]
    assert olo.valeur_proposee == D("0.0332") and olo.date_source == date(2025, 12, 31)
    assert olo.avertissement is None and "IRS.M.BE.L.L40" in (olo.source or "")
    credit = p["taux_credit_entreprises"]
    assert credit.valeur_proposee == D("0.0353")
    assert credit.avertissement is not None and "2025-11" in credit.avertissement
    erp = p["prime_risque_marche"]
    assert erp.valeur_proposee == D("0.0423") and erp.valeur_actuelle == D("0.0575")
    assert "prime pays non ajoutée" in (erp.source or "")
    # taux légaux sans source téléchargeable : à vérifier, lien officiel
    a_verifier = {x.cle: x for x in r.a_verifier}
    assert "isoc_taux_normal" in a_verifier
    assert a_verifier["isoc_taux_normal"].lien.startswith("https://finances.belgium.be")


def test_source_injoignable_et_estimation_eloignee() -> None:
    source = _source({"ctryprem": xlsx_damodaran(datetime(2026, 1, 1), 0.0423, 0.0501, 0.0078)})
    r = propositions(JEU, _hyp(), None, source, date(2026, 12, 9))
    p = {x.cle: x for x in r.propositions}
    assert p["rf_olo_10_ans"].valeur_proposee is None
    assert p["rf_olo_10_ans"].erreur is not None and "injoignable" in p["rf_olo_10_ans"].erreur
    assert p["prime_risque_marche"].avertissement is not None  # mise à jour de plus de 6 mois

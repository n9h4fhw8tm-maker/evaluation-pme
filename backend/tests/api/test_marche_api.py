"""Paramètres de marché par l'API (phase 16), source simulée (aucun accès réseau)."""

from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient

from app.services.marche import MarcheIndisponibleError
from tests.api.test_analyse_api import _dossier
from tests.unit.test_marche import csv_bce, xlsx_damodaran


def test_mise_a_jour_en_un_clic(client: TestClient) -> None:
    def telecharger(url: str) -> bytes:
        if "IRS/" in url:
            return csv_bce("2025-12", "3.32")
        if "ctryprem" in url:
            return xlsx_damodaran(datetime(2026, 1, 1), 0.0423, 0.0501, 0.0078)
        raise MarcheIndisponibleError("source injoignable")

    client.app.state.telecharger_marche = telecharger  # type: ignore[attr-defined]
    did = _dossier(client)
    client.patch(f"/api/dossiers/{did}", json={"contexte": {"date_evaluation": "2025-12-31"}})
    r = client.get(f"/api/dossiers/{did}/parametres-marche").json()
    p = {x["cle"]: x for x in r["propositions"]}
    assert p["rf_olo_10_ans"]["valeur_proposee"] == "0.0332"
    assert p["taux_credit_entreprises"]["erreur"] is not None

    # source indisponible : refus, rien n'est appliqué
    refus = client.post(
        f"/api/dossiers/{did}/parametres-marche/appliquer",
        json={"cles": ["rf_olo_10_ans", "taux_credit_entreprises"]},
    )
    assert refus.status_code == 409 and "taux_credit_entreprises" in refus.json()["detail"]

    h = client.post(
        f"/api/dossiers/{did}/parametres-marche/appliquer",
        json={"cles": ["rf_olo_10_ans", "prime_risque_marche"]},
    ).json()
    assert h["rf_olo_10_ans"]["valeur"] == "0.0332" and h["rf_olo_10_ans"]["surchargee"]
    assert h["rf_olo_10_ans"]["source"].startswith("BCE, série IRS.M.BE.L.L40")
    assert "téléchargé le" in h["rf_olo_10_ans"]["source"]
    assert h["prime_risque_marche"]["valeur"] == "0.0423"
    del client.app.state.telecharger_marche  # type: ignore[attr-defined]


def test_telecharger_mission_expertise(client: TestClient) -> None:
    did = _dossier(client)
    for type_ in ("immobilier", "mobilier"):
        r = client.get(f"/api/dossiers/{did}/mission-expertise-{type_}.docx")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
        assert f"mission_expertise_{type_}_" in r.headers["content-disposition"]
        assert r.content[:2] == b"PK"
    assert client.get(f"/api/dossiers/{did}/mission-expertise-autre.docx").status_code == 422


def test_valeurs_marche_saisie_par_l_api(client: TestClient) -> None:
    did = _dossier(client)
    vm = client.get(f"/api/dossiers/{did}/valeurs-marche").json()
    assert vm["instances"] and vm["lignes"] == []
    r = client.put(
        f"/api/dossiers/{did}/valeurs-marche",
        json={
            "saisies": [
                {
                    "code": "22",
                    "valeur_marche": "250000",
                    "source": "Expertise du 31/12/2025",
                    "preuve": "expertise_independante",
                }
            ]
        },
    )
    assert r.status_code == 200
    ligne = r.json()["lignes"][0]
    assert ligne["code"] == "22" and ligne["valeur_marche"] == "250000"
    assert ligne["source"] == "Expertise du 31/12/2025"
    # la sélection proposée est enregistrée avec la valeur saisie
    ev = client.get(f"/api/dossiers/{did}/evaluation").json()
    assert ev["configs_enregistrees"] is True
    nombre = client.put(
        f"/api/dossiers/{did}/valeurs-marche",
        json={"saisies": [{"code": "22", "valeur_marche": 1.5}]},
    )
    assert nombre.status_code == 422

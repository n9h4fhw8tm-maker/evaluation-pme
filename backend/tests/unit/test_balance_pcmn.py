"""Import d'une balance comptable PCMN (données fictives, montants calculés à la main)."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

import openpyxl
import pytest

from app.extraction import pipeline
from app.extraction.balance_pcmn import correspondance, correspondances, extraire_balance
from app.extraction.mapping_codes import est_code_connu
from app.extraction.resultat import ExtractionError, FormatDepot, ResultatExtraction

D = Decimal

# SRL, balance avant affectation. (compte, intitulé, débit, crédit)
BALANCE_SRL: list[tuple[str, str, int | float, int | float]] = [
    ("220000", "Terrains", 100000, 0),
    ("240000", "Mobilier", 20000, 0),
    ("240900", "Amortissements mobilier", 0, 8000),
    ("40", "Créances commerciales (sous-total)", 28000, 0),  # regroupement : écarté
    ("400000", "Client A", 30000, 0),
    ("400001", "Client B (acompte)", 0, 2000),  # créditeur → 440/4
    ("411000", "TVA à récupérer", 3000.0, 0),  # cellule flottante Excel
    ("550000", "Banque KBC", 25000, 0),
    ("550100", "Banque BNP", 0, 5000),  # créditrice → 430/8
    ("570000", "Caisse", 22500, 0),
    ("110000", "Apport disponible", 0, 18000),
    ("130000", "Réserve légale", 0, 1000),  # SRL : → 1319
    ("140000", "Bénéfice reporté", 0, 40000),
    ("173000", "Emprunt bancaire", 0, 50000),
    ("423000", "Emprunt - échéance à un an", 0, 10000),
    ("440000", "Fournisseur X", 0, 15000),
    ("440001", "Fournisseur Y", 1000, 0),  # débiteur → 40
    ("451000", "TVA à payer", 0, 4000),
    ("455000", "Rémunérations", 0, 3000),
    ("604000", "Achats de marchandises", 80000, 0),
    ("610000", "Loyer", 20000, 0),
    ("620000", "Rémunérations", 40000, 0),
    ("630200", "Amortissements", 8000, 0),
    ("650000", "Intérêts", 2000, 0),
    ("670000", "Impôts", 10000, 0),
    ("700000", "Ventes", 0, 200000),
    ("750000", "Produits financiers", 0, 500),
    ("763000", "Plus-value sur immobilisations", 0, 5000),
]

ATTENDU_SRL = {
    "22": 100000,
    "24": 12000,
    "22/27": 112000,
    "21/28": 112000,
    "40": 31000,
    "41": 3000,
    "40/41": 34000,
    "54/58": 47500,
    "29/58": 81500,
    "20/58": 193500,
    "110": 18000,
    "10/11": 18000,
    "1319": 1000,
    "13": 1000,
    "14": 85500,  # 40.000 reportés + 45.500 de résultat non affecté
    "10/15": 104500,
    "172/3": 50000,
    "17": 50000,
    "42": 10000,
    "430/8": 5000,
    "440/4": 17000,
    "44": 17000,
    "450/3": 4000,
    "454/9": 3000,
    "42/48": 39000,
    "17/49": 89000,
    "10/49": 193500,
    "70": 200000,
    "60/61": 100000,
    "76A": 5000,
    "9900": 105000,  # 70 + 76A − 60/61 (9900 inclut 76A)
    "62": 40000,
    "630": 8000,
    "9901": 57000,
    "75/76B": 500,
    "65/66B": 2000,
    "9903": 55500,
    "67/77": 10000,
    "9904": 45500,
    "9905": 45500,
}


def classeur(
    lignes: Sequence[tuple[str, str, int | float, int | float]], titre: list[str]
) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    for t in titre:
        ws.append([t])
    ws.append(["N° compte", "Intitulé", "Débit", "Crédit"])
    for compte, libelle, debit, credit in lignes:
        ws.append([int(compte) if compte.isdigit() else compte, libelle, debit or None, credit])
    ws.append([None, "Total classe 4", 1, 2])
    tampon = io.BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


@pytest.fixture
def srl() -> ResultatExtraction:
    contenu = classeur(
        BALANCE_SRL,
        ["Balance générale", "Période du 01/01/2025 au 31/12/2025", "Imprimé le 15/01/2026"],
    )
    return pipeline.extraire(contenu, "balance.xlsx")


def test_balance_srl_avant_affectation(srl: ResultatExtraction) -> None:
    assert srl.format is FormatDepot.BALANCE
    ex = srl.exercice_principal()
    assert ex is not None
    assert (ex.date_debut, ex.date_cloture, ex.duree_mois) == (
        date(2025, 1, 1),
        date(2025, 12, 31),
        12,
    )
    obtenu = {c: ex.lignes[c].valeur for c in ATTENDU_SRL}
    assert obtenu == {c: D(v) for c, v in ATTENDU_SRL.items()}
    assert srl.metadonnees.code_modele == "m81-f" and srl.metadonnees.avec_capital is False
    assert "71" not in ex.lignes and "130" not in ex.lignes and "14P" not in ex.lignes
    codes = {a.code for a in srl.alertes}
    assert "identite_non_verifiee" not in codes  # identités BNB vérifiées par le pipeline
    assert {"balance_sous_totaux", "balance_reclassements", "balance_avant_affectation"} <= codes
    assert "balance_desequilibree" not in codes


def test_balance_tracabilite(srl: ResultatExtraction) -> None:
    ex = srl.exercice_principal()
    assert ex is not None
    ligne = ex.lignes["40"]
    assert ligne.source.type == "balance" and ligne.source.fichier == "balance.xlsx"
    assert ligne.source.detail == "comptes 400000, 440001"
    assert ex.lignes["9901"].source.detail is not None
    assert ex.lignes["9901"].source.detail.startswith("calculé : 9900 − 62")
    assert "résultat de l'exercice non affecté (45500)" in (ex.lignes["14"].source.detail or "")
    reclass = next(a for a in srl.alertes if a.code == "balance_reclassements").message
    assert "550100 (banque créditrice" in reclass and "400001 (client créditeur" in reclass


def _csv_sa() -> bytes:
    # Convention crédit positif, format belge, date seulement dans le nom du fichier
    lignes = [
        ("100000", "Capital souscrit", "61.500,00"),
        ("130000", "Réserve légale", "6.150,00"),
        ("140000", "Bénéfice reporté", "20.000,00"),
        ("220000", "Terrain", "-80.000,00"),
        ("550000", "Banque", "-19.900,00"),
        ("440000", "Fournisseurs", "10.000,00"),
        ("471000", "Dividendes de l'exercice", "2.250,00"),
        ("610000", "Services et biens divers", "-30.000,00"),
        ("670000", "Impôts", "-5.000,00"),
        ("700000", "Ventes", "50.000,00"),
        ("790000", "Bénéfice reporté de l'exercice précédent", "8.000,00"),
        ("692000", "Dotation à la réserve légale", "-750,00"),
        ("694000", "Rémunération du capital", "-2.250,00"),
        ("693000", "Bénéfice à reporter", "-20.000,00"),
    ]
    tampon = io.StringIO()
    w = csv.writer(tampon, delimiter=";")
    w.writerow(["Compte", "Libellé", "Solde"])
    w.writerows(lignes)
    return tampon.getvalue().encode("cp1252")


def test_balance_sa_apres_affectation_csv() -> None:
    r = pipeline.extraire(_csv_sa(), "balance_20251231.csv")
    assert r.format is FormatDepot.BALANCE and r.metadonnees.code_modele == "m01-f"
    ex = r.exercice_principal()
    assert ex is not None and ex.date_cloture == date(2025, 12, 31)
    assert ex.date_debut == date(2025, 1, 1)
    attendu = {
        "100": 61500,
        "10": 61500,
        "10/11": 61500,
        "130": 6150,
        "13": 6150,
        "14": 20000,
        "10/15": 87650,
        "20/58": 99900,
        "47/48": 2250,
        "10/49": 99900,
        "9900": 20000,
        "9904": 15000,
        "9905": 15000,
        "14P": 8000,
        "9906": 23000,
        "6920": 750,
        "691/2": 750,
        "694": 2250,
        "694/7": 2250,
    }
    assert {c: ex.lignes[c].valeur for c in attendu} == {c: D(v) for c, v in attendu.items()}
    codes = {a.code for a in r.alertes}
    assert {"balance_signe_inverse", "balance_debut_suppose"} <= codes
    assert "balance_avant_affectation" not in codes and "identite_non_verifiee" not in codes


def test_balance_anomalies_signalees() -> None:
    lignes = [
        ("100000", "Capital", 0, 10000),
        ("550000", "Banque", 9000, 0),
        ("499000", "Compte d'attente", 500, 0),
        ("442000", "Dette fournisseur (sous-compte non détaillé)", 0, 1000),
        ("700000", "Ventes", 0, 1000),
        ("610000", "Services", 400, 0),
    ]
    r = extraire_balance(classeur(lignes, ["Balance au 31/12/2025"]), "b.xlsx")
    codes = {a.code for a in r.alertes}
    assert {
        "balance_comptes_non_rattaches",
        "balance_correspondance_a_verifier",
        "balance_desequilibree",
        "balance_debut_suppose",
    } <= codes
    ex = r.exercice_principal()
    assert ex is not None
    assert ex.lignes["440/4"].confiance == D("0.7") and ex.lignes["70"].confiance == 1


def test_balance_sans_date_ni_entete() -> None:
    with pytest.raises(ExtractionError, match="Date de clôture introuvable"):
        extraire_balance(classeur(BALANCE_SRL[:5], []), "balance.xlsx")
    with pytest.raises(ExtractionError, match="PCMN"):
        extraire_balance(b"a;b\n1;2\n", "x_2025-12-31.csv")


def test_correspondance_prefixe_le_plus_long() -> None:
    assert (c := correspondance("763000")) is not None and c.code == "76A"
    assert (c := correspondance("763100")) is not None and c.code == "76B"
    assert (c := correspondance("441000")) is not None and c.code == "441"
    assert (c := correspondance("445000")) is not None and c.code == "440/4" and c.a_verifier
    assert correspondance("499000") is None and correspondance("180000") is None


def test_rubriques_de_la_table_sont_des_codes_bnb() -> None:
    """Règle 4 : la table PCMN ne cible que des codes du référentiel BNB vérifié."""
    inconnus = {c.code for c in correspondances() if c.code and not est_code_connu(c.code)}
    assert inconnus == set()

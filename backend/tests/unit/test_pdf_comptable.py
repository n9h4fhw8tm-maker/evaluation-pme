"""Lecture d'un compte de résultats PDF de logiciel comptable (phase 14), sur données fictives."""

from __future__ import annotations

from decimal import Decimal

import pymupdf
import pytest

from app.core.types import TypeSource
from app.extraction.pdf_comptable import est_pdf_comptable, extraire_pdf_comptable
from app.extraction.pipeline import detecter_format, extraire
from app.extraction.resultat import ExtractionError, FormatDepot
from tests.pdf_comptable_fictif import AGREGE, BILAN, DETAILLE, ENTETE_BILAN, entete, pdf

D = Decimal


def _valeurs(contenu: bytes) -> dict[str, D | None]:
    ex = extraire_pdf_comptable(contenu, "cr.pdf").exercice_principal()
    assert ex is not None
    return {c: lg.valeur for c, lg in ex.lignes.items()}


def test_detection_du_format() -> None:
    assert detecter_format(pdf(DETAILLE), "cr.pdf") == FormatDepot.PDF_COMPTABLE
    assert est_pdf_comptable(pdf(AGREGE))
    doc = pymupdf.open()
    doc.new_page().insert_text((40, 50), "Un autre document", fontsize=9)
    assert not est_pdf_comptable(doc.tobytes())


def test_compte_de_resultats_detaille() -> None:
    r = extraire_pdf_comptable(pdf(DETAILLE), "cr.pdf")
    ex = r.exercice_principal()
    assert ex is not None
    assert str(ex.date_debut) == "2024-01-01" and str(ex.date_cloture) == "2024-12-31"
    assert ex.cloture_supposee
    assert r.metadonnees.bce == "0123456749"
    v = {c: lg.valeur for c, lg in ex.lignes.items()}
    # ancien schéma converti : 7630 (plus-value) → 76A ; 664 → 66A ; tous deux dans 9901
    assert v["76A"] == D(5000) and v["66A"] == D(1000)
    assert v["9901"] == D(103000)  # 99.000 du document + 76A − 66A
    assert v["630"] == D(30000)  # libellé sur deux lignes : montant rattaché au compte
    assert v["631/4"] == D(-2000)  # reprise : négative sous une rubrique de charges
    assert v["67/77"] == D(24000)  # régularisation d'impôt négative sous 67/77
    assert v["60/61"] == D(280000) and v["70"] == D(500000)
    assert v["9903"] == D(100000) and v["9904"] == D(76000)
    ebitda = v["9901"] + v["630"] + v["631/4"]
    assert ebitda == D(131000)
    codes = {a.code for a in r.alertes}
    assert {"pdf_comptable_controle_ok", "pdf_comptable_ancien_schema",
            "pdf_comptable_periode_supposee", "pdf_comptable_sans_bilan"} <= codes  # fmt: skip
    assert "pdf_comptable_controle" not in codes
    lg = ex.lignes["630"]
    assert lg.source.type == TypeSource.DOCUMENT_COMPTABLE
    assert lg.source.page == 1 and lg.source.bbox is not None


def test_compte_de_resultats_agrege_et_hypotheses() -> None:
    r = extraire_pdf_comptable(pdf(AGREGE), "cr.pdf")
    ex = r.exercice_principal()
    assert ex is not None
    assert ex.lignes["9901"].valeur == D(103000)
    # sous-rubriques mixtes de l'ancien schéma sans détail : exploitation supposée
    assert ex.lignes["76A"].confiance == D("0.7") and ex.lignes["66A"].confiance == D("0.7")
    assert "pdf_comptable_hypotheses" in {a.code for a in r.alertes}


def test_ecart_de_controle_signale() -> None:
    lignes = [(t, "70.000,00" if t.startswith("9904") else m) for t, m in DETAILLE]
    r = extraire_pdf_comptable(pdf(lignes), "cr.pdf")
    alerte = next(a for a in r.alertes if a.code == "pdf_comptable_controle")
    assert "9904" in alerte.message


def test_periode_explicite_et_document_non_reconnu() -> None:
    en_tete = entete()
    en_tete[3] = ("Période du 01/07/2023 au 30/06/2024", None)
    ex = extraire_pdf_comptable(pdf(DETAILLE, en_tete), "cr.pdf").exercice_principal()
    assert ex is not None and not ex.cloture_supposee
    assert str(ex.date_cloture) == "2024-06-30" and ex.duree_mois == 12
    with pytest.raises(ExtractionError, match="non reconnu"):
        extraire_pdf_comptable(pdf(DETAILLE[:3]), "cr.pdf")


def test_bilan_detaille_reclassements_et_controles() -> None:
    r = extraire_pdf_comptable(pdf(BILAN, ENTETE_BILAN), "bilan.pdf")
    ex = r.exercice_principal()
    assert ex is not None
    assert str(ex.date_cloture) == "2024-12-31" and str(ex.date_debut) == "2024-01-01"
    v = {c: lg.valeur for c, lg in ex.lignes.items()}
    assert v["22"] == D(200000)
    assert v["40"] == D(100000)  # 409 (réductions de valeur) reste dans la rubrique
    assert v["54/58"] == D(63500)  # paiement en circulation : solde net de la banque
    assert "430/8" not in v or v["430/8"] == 0
    assert v["41"] == D(6000)  # compte courant débiteur (48) → autres créances
    assert v["47/48"] == D(20000)
    assert v["14"] == D(160000)  # report sans numéro de compte : total du document
    assert v["10/15"] == D(270000)
    assert v["20/58"] == D(419500)  # 419.000 − 500 (compte d'attente) + 1.000 (reclassement)
    assert v["10/49"] == D(420000)
    codes = {a.code for a in r.alertes}
    assert {"pdf_comptable_controle_ok", "pdf_comptable_reclassements",
            "pdf_comptable_hors_rubrique", "pdf_comptable_debut_suppose"} <= codes  # fmt: skip
    assert "pdf_comptable_controle" not in codes
    # un bilan seul n'est pas signalé « sans compte de résultats » rubrique par rubrique
    complet = extraire(pdf(BILAN, ENTETE_BILAN), "bilan.pdf")
    assert "codes_essentiels_absents" not in {a.code for a in complet.alertes}


def test_bilan_ecart_signale() -> None:
    lignes = [(t, "500.000,00" if t == "TOTAL DE L'ACTIF" else m) for t, m in BILAN]
    r = extraire_pdf_comptable(pdf(lignes, ENTETE_BILAN), "bilan.pdf")
    assert "20/58" in next(a for a in r.alertes if a.code == "pdf_comptable_controle").message

"""Tests de référence de l'extraction sur les dépôts réels (fixtures/, hors Git).

Attendus : fixtures/attendus/<bce>/<reference>.json, générés depuis les CSV publiés par la BNB
(tools/generer_attendus.py). Pour chaque dépôt :
- XBRL : toutes les valeurs identiques au centime ;
- PDF : toutes les valeurs des états et annexes à une colonne identiques à l'euro près (le PDF
  publie des montants arrondis), aucune valeur non nulle en trop ;
- métadonnées (BCE, dénomination, modèle, dates) identiques.
Tests ignorés si les fixtures sont absentes.
"""

from __future__ import annotations

import json
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from app.extraction.excel_export import extraire_export_excel
from app.extraction.mapping_codes import referentiel, referentiel_bilan_social
from app.extraction.pdf_bnb import extraire_pdf
from app.extraction.pipeline import extraire
from app.extraction.rapprochement import rapprocher
from app.extraction.resultat import ExtractionError, ResultatExtraction
from app.extraction.xbrl import extraire_xbrl
from tests.conftest import RACINE_PROJET

pytestmark = pytest.mark.reference
CBSO = RACINE_PROJET / "fixtures" / "cbso"
ATTENDUS = RACINE_PROJET / "fixtures" / "attendus"
RAW = RACINE_PROJET / "fixtures" / "raw"


def _attendus() -> list[Path]:
    return sorted(ATTENDUS.glob("*/*.json")) if ATTENDUS.exists() else []


def _charger(a: Path) -> tuple[dict[str, object], dict[str, Decimal]]:
    contenu = json.loads(a.read_text("utf-8"))
    lignes = {c: Decimal(v) for c, v in contenu["exercice"]["lignes"].items()}
    return contenu, lignes


#: Sections du schéma complet présentées en tableaux à plusieurs colonnes (non lues en PDF)
SECTIONS_MULTICOLONNES = {"6.7.1", "6.13"}


def _tableau_multicolonne(code: str) -> bool:
    """Bilan social (codes par colonne, absents du référentiel des modèles) ou section listée."""
    base = code[:-1] if code.endswith("P") else code
    if base in referentiel_bilan_social() or base not in referentiel():
        return True
    return referentiel()[base].section in SECTIONS_MULTICOLONNES


def _depot(a: Path, ext: str) -> Path:
    return CBSO / a.parent.name / f"{a.stem}.{ext}"


@cache
def _pipeline(chemin: Path) -> ResultatExtraction:
    return extraire(chemin.read_bytes(), f"depot{chemin.suffix}")


@pytest.mark.parametrize("attendu", _attendus(), ids=lambda p: p.stem)
def test_xbrl_identique_au_csv_officiel(attendu: Path) -> None:
    contenu, lignes = _charger(attendu)
    r = extraire_xbrl(_depot(attendu, "xbrl").read_bytes(), "depot.xbrl")
    ex = r.exercice_principal()
    assert ex is not None
    assert ex.date_cloture.isoformat() == contenu["exercice"]["date_cloture"]  # type: ignore[index]
    obtenu = {c: v.valeur for c, v in ex.lignes.items()}
    for code, valeur in lignes.items():
        assert obtenu.get(code) == valeur, f"{code}: attendu {valeur}, obtenu {obtenu.get(code)}"
    md = contenu["metadonnees"]
    assert r.metadonnees.bce == md["bce"]  # type: ignore[index]
    assert r.metadonnees.code_modele == md["code_modele"]  # type: ignore[index]
    assert r.metadonnees.denomination == md["denomination"]  # type: ignore[index]


@pytest.mark.parametrize("attendu", _attendus(), ids=lambda p: p.stem)
def test_pdf_concorde_a_l_euro(attendu: Path) -> None:
    contenu, lignes = _charger(attendu)
    r = _pipeline(_depot(attendu, "pdf"))
    ex = r.exercice_principal()
    assert ex is not None
    lus = 0
    for code, valeur in lignes.items():
        if code not in ex.lignes:
            # seuls les tableaux à plusieurs colonnes ne sont pas lus en PDF
            assert _tableau_multicolonne(code), code
            continue
        v = ex.lignes[code]
        assert v.valeur is not None and abs(v.valeur - valeur) <= Decimal("0.5"), code
        assert v.source.page is not None and v.source.bbox is not None  # traçabilité
        lus += 1
    lisibles = [c for c in lignes if not _tableau_multicolonne(c)]
    assert [c for c in lisibles if c not in ex.lignes] == []  # toutes les valeurs lisibles lues
    assert lus >= len(lisibles)
    en_trop = [c for c, v in ex.lignes.items() if c not in lignes and v.valeur not in (None, 0)]
    assert en_trop == []
    assert r.metadonnees.bce == contenu["metadonnees"]["bce"]  # type: ignore[index]


@pytest.mark.parametrize("attendu", _attendus(), ids=lambda p: p.stem)
def test_pipeline_sans_alerte_de_coherence(attendu: Path) -> None:
    for ext in ("xbrl", "csv", "pdf"):
        r = _pipeline(_depot(attendu, ext))
        assert not [a for a in r.alertes if a.code == "identite_non_verifiee"], ext


def test_ancienne_taxonomie_pfs_refusee_clairement() -> None:
    anciens = [p for p in CBSO.glob("*/2021-*.xbrl")] if CBSO.exists() else []
    if not anciens:
        pytest.skip("fixtures absentes")
    with pytest.raises(ExtractionError, match="pfs"):
        extraire_xbrl(anciens[0].read_bytes(), anciens[0].name)


def test_rectificatif_brauns_2024_detecte_par_rapprochement() -> None:
    initial, rectif = CBSO / "0442663260/2025-00444661.xbrl", CBSO / "0442663260/2025-00531635.xbrl"
    if not initial.exists():
        pytest.skip("fixtures absentes")
    a = extraire_xbrl(initial.read_bytes(), "i").exercice_principal()
    b = extraire_xbrl(rectif.read_bytes(), "r").exercice_principal()
    assert a is not None and b is not None
    ecarts = {e.code: e.ecart for e in rapprocher(b, a)}
    # le rectificatif augmente les autres créances et le bénéfice reporté de 1.000.000 €
    assert ecarts["41"] == Decimal(1000000) and ecarts["14"] == Decimal(1000000)


def test_comparatif_2021_contre_depot_2020_o2be() -> None:
    d2020, d2021 = CBSO / "0688633583/2021-46400356.pdf", CBSO / "0688633583/2022-20319018.xbrl"
    if not d2020.exists():
        pytest.skip("fixtures absentes")
    ancien = extraire_pdf(d2020.read_bytes(), "a").exercice_principal()
    comparatif = next(e for e in extraire_xbrl(d2021.read_bytes(), "b").exercices if e.comparatif)
    assert ancien is not None
    ecarts = {e.code: e for e in rapprocher(comparatif, ancien)}
    assert ecarts["640/8"].arrondi  # 347,50 republié 347 : écart d'arrondi
    assert "111" in ecarts and "100" in ecarts  # conversion de l'apport (SPRL → SRL)


@pytest.mark.parametrize("nom", ["*BRAUNS*.xlsx", "b37fa7a9*.xlsx"])
def test_export_excel_concorde_avec_les_xbrl(nom: str) -> None:
    fichiers = sorted(RAW.glob(nom)) if RAW.exists() else []
    if not fichiers:
        pytest.skip("fixtures absentes")
    r = extraire_export_excel(fichiers[0].read_bytes(), fichiers[0].name)
    assert all(e.date_cloture.year >= 2020 for e in r.exercices)
    bce = r.metadonnees.bce
    compares = 0
    for xb in sorted((CBSO / str(bce)).glob("*.xbrl")):
        try:
            depot = extraire_xbrl(xb.read_bytes(), xb.name)
        except ExtractionError:
            continue
        if depot.metadonnees.code_modele and xb.stem == "2025-00444661":
            continue  # dépôt initial remplacé par le rectificatif (l'export suit le rectificatif)
        ex = depot.exercice_principal()
        assert ex is not None
        cible = next((e for e in r.exercices if e.date_cloture == ex.date_cloture), None)
        if cible is None:
            continue
        for code, v in cible.lignes.items():
            if code in ex.lignes:
                assert v.valeur == ex.lignes[code].valeur, (xb.stem, code)
                compares += 1
    assert compares > 100


def test_ocr_ne_produit_aucune_valeur_fausse() -> None:
    from app.extraction.ocr import ocr_disponible

    scanne = RACINE_PROJET / "fixtures/synthetiques/acteus_2023_scanne.pdf"
    attendu = ATTENDUS / "0727736758/2024-00194137.json"
    if not scanne.exists() or not attendu.exists():
        pytest.skip("fixture scannée absente")
    if not ocr_disponible():
        pytest.skip("OCR non installé")
    _, lignes = _charger(attendu)
    r = extraire(scanne.read_bytes(), "scan.pdf")
    ex = r.exercice_principal()
    assert ex is not None
    justes = 0
    for code, v in ex.lignes.items():
        if code in lignes and v.valeur is not None:
            assert abs(v.valeur - lignes[code]) <= Decimal("0.5"), code  # jamais de valeur fausse
            justes += 1
            assert v.confiance <= Decimal("0.75")
    assert justes >= 40
    assert any(a.code == "ocr" for a in r.alertes)

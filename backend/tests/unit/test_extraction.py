"""Tests unitaires de l'extraction sur des dépôts synthétiques (données fictives, sans fixtures)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from app.controles.identites import verifier_exercice, verifier_identite
from app.core.types import NiveauAlerte, Source, TypeSource, ValeurTracee
from app.extraction import ocr, pipeline
from app.extraction.csv_bnb import extraire_csv
from app.extraction.excel_export import _decimal_cellule, est_export_excel, extraire_export_excel
from app.extraction.llm_fallback import ReponseExtraction, ValeurProposee, completer_par_llm
from app.extraction.mapping_codes import IDENTITES
from app.extraction.nombres import lire_date, lire_montant_belge, lire_montant_point
from app.extraction.pdf_bnb import (
    Mot,
    PdfSansTexteError,
    _colonnes_inferees,
    _corriger_code_ocr,
    extraire_pdf,
)
from app.extraction.rapprochement import rapprocher
from app.extraction.resultat import (
    ExerciceExtrait,
    ExtractionError,
    FormatDepot,
    ResultatExtraction,
    duree_en_mois,
)
from app.extraction.xbrl import choisir_version, extraire_xbrl
from app.models.dossier import Schema
from tests import synthetiques as s

D = Decimal


# --- Nombres et dates -----------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("1.234.567", D(1234567)),
        ("1.234.567,89", D("1234567.89")),
        ("-944", D(-944)),
        ("(944)", D(-944)),
        ("19,8", D("19.8")),
        ("0", D(0)),
        (" 62.500 ", D(62500)),
        ("12.34", None),
        ("abc", None),
        ("(944", None),
        ("XXXXXXXX", None),
        ("6.1.2", None),
    ],
)
def test_lire_montant_belge(texte: str, attendu: Decimal | None) -> None:
    assert lire_montant_belge(texte) == attendu


def test_lire_montant_point_et_dates() -> None:
    assert lire_montant_point("1234567.89") == D("1234567.89")
    assert lire_montant_point("-12") == D(-12)
    assert lire_montant_point("NaN") is None
    assert lire_montant_point("x") is None
    assert lire_date("2025-12-31") == date(2025, 12, 31)
    assert lire_date("31-12-2025") == date(2025, 12, 31)
    assert lire_date("31/12/2025") == date(2025, 12, 31)
    assert lire_date("1970-01-01") is None  # valeur « inconnue » des exports
    assert lire_date("32-13-2025") is None
    assert lire_date(None) is None


@pytest.mark.parametrize(
    ("debut", "fin", "mois"),
    [
        (date(2025, 1, 1), date(2025, 12, 31), 12),
        (date(2024, 7, 1), date(2025, 12, 31), 18),
        (date(2025, 4, 1), date(2026, 3, 31), 12),
        (None, date(2025, 12, 31), None),
    ],
)
def test_duree_en_mois(debut: date | None, fin: date, mois: int | None) -> None:
    assert duree_en_mois(debut, fin) == mois


# --- CSV CBSO -------------------------------------------------------------------------------------
def test_csv_cbso() -> None:
    r = extraire_csv(
        s.csv_cbso(
            {"20/58": "1000.5", "10/49": "1000.5", "8199P": "50", "99999": "1", "9904": "abc"}
        ),
        "depot.csv",
    )
    md = r.metadonnees
    assert (md.bce, md.schema_comptes, md.avec_capital, md.rectificatif) == (
        s.BCE,
        Schema.ABREGE,
        True,
        True,
    )
    assert md.date_assemblee == date(2026, 5, 15)
    ex = r.exercice_principal()
    assert ex is not None and ex.duree_mois == 12
    assert ex.lignes["20/58"].valeur == D("1000.5")
    assert ex.lignes["20/58"].source.type is TypeSource.CSV
    assert ex.lignes["8199P"].valeur == D(50)  # convention : code P conservé tel quel
    assert ex.lignes["9904"].valeur is None and ex.lignes["9904"].confiance == 0
    assert r.codes_inconnus == ["99999"]
    assert any(a.code == "montant_illisible" for a in r.alertes)


def test_csv_hors_perimetre_et_devise() -> None:
    r = extraire_csv(s.csv_cbso({"20/58": "1"}, modele="m05-f", devise="USD"), "d.csv")
    assert {a.code for a in r.alertes} >= {"modele_hors_perimetre", "devise"}
    with pytest.raises(ExtractionError):
        extraire_csv(b'"a","b"\n', "x.csv")
    with pytest.raises(ExtractionError):
        extraire_csv(b"\xff\xfe\x00", "x.csv")


# --- XBRL -----------------------------------------------------------------------------------------
def test_xbrl_synthetique() -> None:
    contenu = s.xbrl_cbso(
        {
            ("20/58", "N"): "1000.10",
            ("20/58", "N-1"): "900",
            ("10/49", "N"): "1000.10",
            ("8199P", "N-1"): "70",
            ("14P", "N"): "5",
        }
    )
    r = extraire_xbrl(contenu, "depot.xbrl")
    md = r.metadonnees
    assert (md.denomination, md.bce, md.forme_juridique) == (
        "SOCIETE FICTIVE",
        s.BCE,
        "Société anonyme",
    )
    assert (md.code_modele, md.schema_comptes, md.version_taxonomie) == (
        "m01-f",
        Schema.ABREGE,
        "23.0",
    )
    assert md.date_assemblee == date(2026, 5, 15)
    ex = r.exercice_principal()
    assert ex is not None and ex.date_debut == date(2025, 1, 1)
    assert ex.lignes["20/58"].valeur == D("1000.10")
    assert ex.lignes["8199P"].valeur == D(70)  # montant N-1 publié dans le dépôt N
    assert ex.lignes["14P"].valeur == D(5)
    comparatif = next(e for e in r.exercices if e.comparatif)
    assert comparatif.date_cloture == date(2024, 12, 31)
    assert comparatif.lignes["20/58"].valeur == D(900)


def test_xbrl_version_approchee_et_erreurs() -> None:
    assert choisir_version("23.0") == "23.0"
    assert choisir_version("22.18") == "23.0"
    assert choisir_version("99.0") == "26.0"
    ref = "http://www.nbb.be/be/fr/cbso/fws/22.18/mod/m01/m01-f.xsd"
    r = extraire_xbrl(s.xbrl_cbso({("20/58", "N"): "1"}, schema_ref=ref), "d.xbrl")
    assert any(a.code == "taxonomie_approchee" for a in r.alertes)
    pfs = "http://www.nbb.be/be/fr/pfs/ci/micro/pfs-mic-2021-01-01.xsd"
    with pytest.raises(ExtractionError, match="pfs"):
        extraire_xbrl(s.xbrl_cbso({("20/58", "N"): "1"}, schema_ref=pfs), "d.xbrl")
    with pytest.raises(ExtractionError, match="schemaRef"):
        extraire_xbrl(s.xbrl_cbso({}, schema_ref="http://exemple/autre.xsd"), "d.xbrl")
    with pytest.raises(ExtractionError, match="illisible"):
        extraire_xbrl(b"<xbrl", "d.xbrl")
    with pytest.raises(ExtractionError, match="instance"):
        extraire_xbrl(b"<racine/>", "d.xbrl")


def test_xbrl_modele_hors_perimetre() -> None:
    r = extraire_xbrl(s.xbrl_cbso({("20/58", "N"): "1"}, modele="m05-f"), "d.xbrl")
    assert any(a.code == "modele_hors_perimetre" for a in r.alertes)


# --- Export Excel ---------------------------------------------------------------------------------
def test_export_excel() -> None:
    contenu = s.export_excel(
        {
            2025: {"20/58": 1000.5, "MARGE": 300, "9901": 100, "62": 200, "76": 5, "60": 7},
            2024: {"20/58": 900, "MARGE": 250},
            2019: {"20/58": 800},
        }
    )
    assert est_export_excel(contenu)
    assert not est_export_excel(b"PK-pas-un-classeur")
    r = extraire_export_excel(contenu, "export.xlsx")
    assert (r.metadonnees.bce, r.metadonnees.denomination) == (s.BCE, "SOCIETE FICTIVE SA")
    assert [e.date_cloture.year for e in r.exercices] == [2025, 2024]  # 2019 : ancien schéma
    ex = r.exercices[0]
    assert ex.lignes["20/58"].valeur == D("1000.5")
    assert ex.lignes["9900"].valeur == D(300)  # « Marge brute » sans code → 9900
    assert "rattachée à 9900" in (ex.lignes["9900"].source.detail or "")
    assert ex.lignes["76"].valeur == D(5)  # rubrique de l'annexe abrégée (6.4)
    assert "60" not in ex.lignes  # code du seul schéma complet : ignoré en abrégé
    assert {a.code for a in r.alertes} >= {"ancien_schema", "codes_hors_schema"}


def test_decimal_cellule() -> None:
    assert _decimal_cellule(1000.5) == D("1000.5")
    assert _decimal_cellule(15938012.96) == D("15938012.96")
    assert _decimal_cellule(7) == D(7)
    assert _decimal_cellule("12.5") == D("12.5")
    assert _decimal_cellule("x") is None
    assert _decimal_cellule(None) is None
    assert _decimal_cellule(True) is None


def test_export_excel_sans_annees() -> None:
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    tampon = io.BytesIO()
    wb.save(tampon)
    with pytest.raises(ExtractionError):
        extraire_export_excel(tampon.getvalue(), "vide.xlsx")
    with pytest.raises(ExtractionError):
        extraire_export_excel(b"PK pas un classeur", "faux.xlsx")


# --- PDF ------------------------------------------------------------------------------------------
def test_pdf_synthetique() -> None:
    contenu = s.pdf_bnb(
        [
            ("20/58", "1.234.567", "1.000.000"),
            ("21/28", "-944", None),
            ("8199P", "XXXXXXXX", "70"),
            ("10/49", "1.234.567", "1.000.000"),
        ]
    )
    r = extraire_pdf(contenu, "depot.pdf")
    md = r.metadonnees
    assert (md.bce, md.code_modele, md.denomination, md.date_assemblee) == (
        s.BCE,
        "m01-f",
        "SOCIETE FICTIVE",
        date(2026, 5, 15),
    )
    ex = r.exercice_principal()
    assert ex is not None and ex.date_cloture == date(2025, 12, 31)
    assert ex.lignes["20/58"].valeur == D(1234567)
    v = ex.lignes["20/58"]
    assert v.source.page == 2 and v.source.bbox is not None and v.source.precision == 1
    assert ex.lignes["21/28"].valeur == D(-944)
    assert ex.lignes["8199P"].valeur == D(70)  # colonne précédente, rattachée au dépôt N
    comparatif = next(e for e in r.exercices if e.comparatif)
    assert comparatif.lignes["20/58"].valeur == D(1000000)


def test_pdf_scanne_et_sans_entete() -> None:
    with pytest.raises(PdfSansTexteError):
        extraire_pdf(s.pdf_bnb([("20/58", "1", "1")], scanne=True), "scan.pdf")
    with pytest.raises(ExtractionError):
        extraire_pdf(b"%PDF-1.4 corrompu", "x.pdf")
    r = extraire_pdf(s.pdf_bnb([("20/58", "1", "1")], entete_tableau=False), "d.pdf")
    ex = r.exercice_principal()
    assert ex is not None and ex.lignes == {}  # sans en-tête de tableau : rien n'est deviné


def test_corrections_ocr() -> None:
    assert _corriger_code_ocr("2227", Schema.ABREGE) == ("22/27", True)
    assert _corriger_code_ocr("1723", Schema.ABREGE) == ("172/3", True)
    assert _corriger_code_ocr("[9906", Schema.ABREGE) == ("9906", True)
    assert _corriger_code_ocr("9906", Schema.ABREGE) == ("9906", False)
    assert _corriger_code_ocr("Ka", Schema.ABREGE) is None
    assert _corriger_code_ocr("ab", Schema.ABREGE) is None
    assert _corriger_code_ocr("99999", Schema.ABREGE) is None


def test_colonnes_inferees() -> None:
    def mot(t: str, x0: int, x1: int, y: int) -> Mot:
        return Mot(t, D(x0), D(x1), D(y), D(y + 8))

    mots = [mot(c, 342, 357, 100 + 14 * i) for i, c in enumerate(["20", "21/28", "22/27"])]
    mots += [mot("1.000", 440, 466, 100), mot("2.000", 540, 567, 100), mot("3", 460, 466, 114)]
    col = _colonnes_inferees(mots)
    assert col is not None and col.codes_x0 == 340 and col.debut_precedent is not None
    assert 466 < col.debut_precedent < 567
    assert _colonnes_inferees(mots[:2]) is None


# --- Contrôles et rapprochement ---------------------------------------------------------------
def test_identites() -> None:
    total_actif = next(i for i in IDENTITES if i.id == "total_actif")
    ok = verifier_identite(
        total_actif, {"20/58": D("100.5"), "21/28": D("60.5"), "29/58": D(40)}, False
    )
    assert ok is not None and ok.conforme
    ko = verifier_identite(
        total_actif, {"20/58": D(101), "21/28": D("60.5"), "29/58": D(40)}, False
    )
    assert ko is not None and not ko.conforme and ko.ecart == D("0.5")
    # montants à l'euro : tolérance d'arrondi
    arrondi = verifier_identite(
        total_actif, {"20/58": D(101), "21/28": D(60), "29/58": D(40)}, False
    )
    assert arrondi is not None and arrondi.conforme
    assert verifier_identite(total_actif, {"21/28": D(1)}, False) is None  # total absent
    aff = next(i for i in IDENTITES if i.id == "benefice_a_affecter")
    assert verifier_identite(aff, {"9906": D(1), "9905": D(1)}, False) is None  # 14P absent
    assert verifier_exercice({"20/58": D(1), "21/28": D(1)}, Schema.MICRO, True)


def _exercice(valeurs: dict[str, str], precision: int | None = None) -> ExerciceExtrait:
    src = Source(type=TypeSource.PDF if precision else TypeSource.XBRL, precision=precision)
    return ExerciceExtrait(
        date_cloture=date(2024, 12, 31),
        lignes={c: ValeurTracee(valeur=v, source=src) for c, v in valeurs.items()},
    )


def test_rapprochement() -> None:
    precedent = _exercice({"640/8": "347.5", "10": "6200", "14": "100", "8199": "50"})
    comparatif = _exercice({"640/8": "347", "111": "6200", "14": "100", "8199P": "4"}, precision=1)
    ecarts = {e.code: e for e in rapprocher(comparatif, precedent)}
    assert ecarts["640/8"].arrondi and ecarts["640/8"].ecart == D("-0.5")
    assert not ecarts["111"].arrondi and ecarts["10"].ecart == D(-6200)
    assert "14" not in ecarts
    assert "8199" not in ecarts and "8199P" not in ecarts  # annexes : pas de comparatif


# --- IA de secours --------------------------------------------------------------------------------
class ClientFactice:
    def __init__(self, reponse: Any) -> None:
        self.appels: list[dict[str, Any]] = []
        self.messages = SimpleNamespace(parse=self._parse)
        self._reponse = reponse

    def _parse(self, **kwargs: Any) -> Any:
        self.appels.append(kwargs)
        return self._reponse


def _resultat_vide() -> ResultatExtraction:
    r = ResultatExtraction(format=FormatDepot.PDF, fichier="d.pdf", sha256="x")
    r.exercices = [
        ExerciceExtrait(date_cloture=date(2025, 12, 31)),
        ExerciceExtrait(date_cloture=date(2024, 12, 31), comparatif=True),
    ]
    return r


def test_llm_valide_les_citations() -> None:
    pages = ["Titre", "TOTAL DE L'ACTIF 20/58 1.234.567 1.000.000\nBénéfice 9904 12.345"]
    proposition = ReponseExtraction(
        valeurs=[
            ValeurProposee(
                code="20/58",
                colonne="exercice",
                montant_texte="1.234.567",
                page=2,
                citation="TOTAL DE L'ACTIF 20/58 1.234.567 1.000.000",
            ),
            ValeurProposee(
                code="20/58",
                colonne="exercice_precedent",
                montant_texte="1.000.000",
                page=2,
                citation="TOTAL DE L'ACTIF 20/58 1.234.567 1.000.000",
            ),
            ValeurProposee(
                code="9904",
                colonne="exercice",
                montant_texte="99.999",
                page=2,
                citation="Bénéfice 9904 99.999",
            ),  # citation inventée → rejetée
            ValeurProposee(
                code="70", colonne="exercice", montant_texte="1", page=9, citation="x"
            ),  # code non demandé, page inexistante → rejetée
        ]
    )
    client = ClientFactice(SimpleNamespace(stop_reason="end_turn", parsed_output=proposition))
    r = _resultat_vide()
    assert completer_par_llm(r, pages, ["20/58", "9904"], client, "claude-opus-5-5") == 2
    ex = r.exercice_principal()
    assert ex is not None
    v = ex.lignes["20/58"]
    assert v.valeur == D(1234567) and v.source.type is TypeSource.LLM
    assert v.confiance == D("0.5") and v.source.page == 2
    assert "9904" not in ex.lignes
    assert r.exercices[1].lignes["20/58"].valeur == D(1000000)
    assert {a.code for a in r.alertes} == {"llm_valeurs_rejetees", "llm_valeurs_ajoutees"}
    assert client.appels[0]["output_format"] is ReponseExtraction
    assert client.appels[0]["model"] == "claude-opus-5-5"


def test_llm_refus_et_cas_vides() -> None:
    client = ClientFactice(SimpleNamespace(stop_reason="refusal", parsed_output=None))
    r = _resultat_vide()
    assert completer_par_llm(r, ["p"], ["20/58"], client, "m") == 0
    assert r.alertes[0].niveau is NiveauAlerte.ATTENTION
    assert completer_par_llm(r, ["p"], [], client, "m") == 0
    vide = ResultatExtraction(format=FormatDepot.PDF, fichier="d", sha256="x")
    assert completer_par_llm(vide, ["p"], ["20/58"], client, "m") == 0


# --- Pipeline -------------------------------------------------------------------------------------
def test_detection_des_formats() -> None:
    assert pipeline.detecter_format(b"%PDF-1.7", "a.pdf") is FormatDepot.PDF
    assert pipeline.detecter_format(s.csv_cbso({}), "a.csv") is FormatDepot.CSV_CBSO
    assert pipeline.detecter_format(s.xbrl_cbso({}), "a.xbrl") is FormatDepot.XBRL
    assert (
        pipeline.detecter_format(s.export_excel({2025: {"20/58": 1}}), "a.xlsx")
        is FormatDepot.EXCEL_MULTI
    )
    assert pipeline.detecter_format(b"bonjour", "a.txt") is FormatDepot.INCONNU


def test_pipeline_controles_et_alertes() -> None:
    contenu = s.csv_cbso({"20/58": "100", "21/28": "50", "29/58": "40", "10/49": "100"})
    r = pipeline.extraire(contenu, "d.csv")
    codes = {a.code for a in r.alertes}
    assert {"identite_non_verifiee", "codes_essentiels_absents"} <= codes
    ex = r.exercice_principal()
    assert ex is not None and ex.lignes["20/58"].confiance == D("0.5")  # valeur en cause


def test_pipeline_formats_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    import openpyxl

    tampon = io.BytesIO()
    openpyxl.Workbook().save(tampon)
    with pytest.raises(ExtractionError, match="PCMN"):
        pipeline.extraire(tampon.getvalue(), "balance.xlsx")
    with pytest.raises(ExtractionError, match="non reconnu"):
        pipeline.extraire(b"bonjour", "a.txt")
    monkeypatch.setattr(pipeline, "ocr_disponible", lambda: False)
    with pytest.raises(ExtractionError, match="OCR indisponible"):
        pipeline.extraire(s.pdf_bnb([("20/58", "1", "1")], scanne=True), "scan.pdf")


def test_pipeline_pdf_avec_ia_de_secours() -> None:
    contenu = s.pdf_bnb([("20/58", "1.000", "900"), ("10/49", "1.000", "900")])
    proposition = ReponseExtraction(valeurs=[])
    client = ClientFactice(SimpleNamespace(stop_reason="end_turn", parsed_output=proposition))
    r = pipeline.extraire(contenu, "d.pdf", client_llm=client, modele_llm="claude-opus-5-5")
    assert client.appels  # rubriques clés manquantes → appel de secours
    assert any(a.code == "codes_essentiels_absents" for a in r.alertes)


def test_pipeline_exercice_non_annuel() -> None:
    contenu = s.csv_cbso({"20/58": "1"}).replace(b"2025-01-01", b"2024-07-01")
    r = pipeline.extraire(contenu, "d.csv")
    assert any(a.code == "exercice_non_annuel" for a in r.alertes)


@pytest.mark.skipif(not ocr.ocr_disponible(), reason="OCR non installé")
def test_ocr_synthetique() -> None:
    contenu = s.pdf_bnb([("20/58", "1.234.567", "1.000.000")], scanne=True, dpi=200)
    r = pipeline.extraire(contenu, "scan.pdf")
    assert any(a.code == "ocr" for a in r.alertes)
    with pytest.raises(ExtractionError, match="OCR"):
        pipeline.extraire(s.pdf_bnb([], scanne=True, dpi=20), "illisible.pdf")

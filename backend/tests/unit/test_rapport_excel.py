"""Export Excel : structure, formules réelles, recalcul par LibreOffice (s'il est installé)."""

from __future__ import annotations

import io
import shutil
import subprocess
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from app.core.expr import analyser, evaluer, vers_excel
from app.methodes import registry
from app.models.dossier import Contexte, Dossier, ProfilSociete, Societe
from app.rapport.excel import Classeur
from app.synthese.dossier import evaluer_dossier
from tests.unit.test_analyse import COMPTES_2024, COMPTES_2025, N1, N, exercice
from tests.unit.test_methodes import PARAMETRES, RF

D = Decimal


def _dossier() -> Dossier:
    registry.decouvrir()
    return Dossier(
        id=1,
        societe=Societe(denomination="Fictive SRL"),
        contexte=Contexte(
            profil=ProfilSociete.PME_OPERATIONNELLE,
            secteur_reference="Machinery",
            nombre_actions=100,
        ),
        exercices=[exercice(COMPTES_2024, N1), exercice(COMPTES_2025, N)],
        hypotheses={"rf_olo_10_ans": RF},
    )


def test_expressions_traduites_et_evaluees() -> None:
    jetons = analyser("(29/58 − 3) ÷ 42/48", {"29/58", "3", "42/48"})
    assert jetons is not None
    assert evaluer(jetons, {"29/58": D(400), "3": D(100), "42/48": D(150)}) == D(2)
    assert vers_excel(jetons, {"29/58": "E5", "3": "G5", "42/48": "I5"}) == "=(E5-G5)/I5"
    assert analyser("moyenne(10/15)", {"10/15"}) is None  # formule descriptive
    assert analyser("9901 + + 630", {"9901", "630"}) is None  # mal formée
    j = analyser("a ÷ b", {"a", "b"})
    assert j is not None and evaluer(j, {"a": D(1), "b": D(0)}) is None


def test_classeur_structure_et_formules() -> None:
    dossier = _dossier()
    classeur = Classeur(dossier, evaluer_dossier(dossier, PARAMETRES))
    wb = openpyxl.load_workbook(io.BytesIO(classeur.produire()))
    assert wb.sheetnames[:2] == ["Dossier", "Synthèse"]
    assert {"Comptes", "Agrégats", "Ratios", "Pont normatif", "M4", "M3", "M2-continuite"} <= set(
        wb.sheetnames
    )
    assert classeur.formules > 60 and classeur.valeurs_outil > 0
    agregats = wb["Agrégats"]
    formules = [
        c.value for c in agregats["C"] if isinstance(c.value, str) and c.value.startswith("=")
    ]
    assert formules, "aucune formule dans la feuille Agrégats"
    entrees = [
        c.value
        for row in agregats.iter_rows(min_col=6)
        for c in row
        if isinstance(c.value, str) and c.value.startswith("='Comptes'!")
    ]
    assert entrees, "les entrées ne renvoient pas à la feuille Comptes"
    synthese = wb["Synthèse"]
    assert any(
        isinstance(c.value, str) and c.value.startswith("=SUMPRODUCT(")
        for row in synthese.iter_rows()
        for c in row
    )


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_formules_recalculees_par_libreoffice(tmp_path: Path) -> None:
    dossier = _dossier()
    complete = evaluer_dossier(dossier, PARAMETRES)
    source = tmp_path / "export.xlsx"
    source.write_bytes(Classeur(dossier, complete).produire())
    sortie = tmp_path / "recalcule"
    subprocess.run(  # noqa: S603 — commande fixe, fichier temporaire du test
        ["soffice", "--headless", "--convert-to", "xlsx", "--outdir", str(sortie), str(source)],  # noqa: S607
        check=True,
        capture_output=True,
        timeout=180,
    )
    formules = openpyxl.load_workbook(source)
    valeurs = openpyxl.load_workbook(sortie / "export.xlsx", data_only=True)
    verifiees = 0
    for nom in formules.sheetnames:
        for row in formules[nom].iter_rows():
            for c in row:
                if not (isinstance(c.value, str) and c.value.startswith("=")):
                    continue
                attendu = c.offset(0, 0)
                recalcule = valeurs[nom][attendu.coordinate].value
                assert recalcule is not None, f"{nom}!{c.coordinate} non recalculée : {c.value}"
                verifiees += 1
    assert verifiees > 60
    # la valeur centrale recalculée de la synthèse = celle de l'outil
    ws = valeurs["Synthèse"]
    ligne = next(r for r in ws.iter_rows() if r[0].value == "Valeur 100 %")
    centrale = D(str(ligne[3].value))
    attendue = complete.synthese.valeur_100.centrale
    assert attendue is not None and abs(centrale - attendue) < D("0.01")

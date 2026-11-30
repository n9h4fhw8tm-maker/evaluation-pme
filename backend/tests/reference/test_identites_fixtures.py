"""Tests de référence : les identités comptables de mapping_codes tiennent sur les dépôts réels.

Les fixtures sont confidentielles et hors Git (fixtures/raw/) : tests ignorés si absentes.
Lecture volontairement minimale ici ; les vrais extracteurs (traçabilité, détection) arrivent en
phase 2 et seront testés contre des JSON attendus.
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from app.extraction.mapping_codes import IDENTITES
from app.models.dossier import Schema
from tests.conftest import DOSSIER_FIXTURES

pytestmark = pytest.mark.reference

Exercice = dict[str, Decimal]
ANNEE_SCHEMA_CSA = 2020


def _lire_csv(chemin: Path) -> Exercice:
    with chemin.open(encoding="utf-8") as f:
        return {r[0]: Decimal(r[1]) for r in csv.reader(f) if len(r) == 2 and r[0][:1].isdigit()}


def _lire_export_excel(chemin: Path) -> dict[str, Exercice]:
    ws = openpyxl.load_workbook(chemin, read_only=True).worksheets[0]
    lignes = [list(r) for r in ws.iter_rows(values_only=True)]
    entete = next(r for r in lignes if len(r) > 2 and r[2] == "Code")
    annees = {i: str(v) for i, v in enumerate(entete) if i > 2 and v}
    exercices: dict[str, Exercice] = {a: {} for a in annees.values()}
    for r in lignes:
        if len(r) < 3:
            continue
        code = r[2]
        if code is None and isinstance(r[1], str) and r[1].strip() == "Marge brute":
            code = "9900"  # ligne sans code dans l'export (règle détaillée en phase 2)
        if not code or code == "Code":
            continue
        for i, annee in annees.items():
            if i < len(r) and r[i] is not None and str(code) not in exercices[annee]:
                exercices[annee][str(code)] = Decimal(str(r[i]))
    return exercices


def _verifier(valeurs: Exercice, schema: Schema, libelle: str) -> int:
    entiers = all(v == v.to_integral_value() for v in valeurs.values())
    tolerance = Decimal(1) if entiers else Decimal("0.01")  # dépôts arrondis à l'unité
    controles = 0
    for ident in IDENTITES:
        if schema not in ident.schemas or ident.total not in valeurs:
            continue
        if any(c.endswith("P") and c not in valeurs for _, c in ident.termes):
            continue  # donnée de l'exercice précédent absente de ce format
        if all(c not in valeurs for _, c in ident.termes):
            continue
        calcule = sum((s * valeurs.get(c, Decimal(0)) for s, c in ident.termes), Decimal(0))
        assert abs(calcule - valeurs[ident.total]) <= tolerance, (
            f"{libelle} {ident.id}: {ident.total}={valeurs[ident.total]} calculé={calcule}"
        )
        controles += 1
    return controles


def _fixtures(motif: str) -> list[Path]:
    return sorted(DOSSIER_FIXTURES.glob(motif)) if DOSSIER_FIXTURES.exists() else []


@pytest.mark.parametrize("chemin", _fixtures("*.csv"), ids=lambda p: p.name[:12])
def test_identites_csv_cbso(chemin: Path) -> None:
    assert _verifier(_lire_csv(chemin), Schema.MICRO, chemin.name) >= 10


@pytest.mark.parametrize("chemin", _fixtures("*annualaccounts*.xlsx"), ids=lambda p: p.name[:12])
def test_identites_export_excel(chemin: Path) -> None:
    # Exercices antérieurs à 2020 : ancien schéma (résultats exceptionnels 76/66 hors de 9903),
    # hors périmètre V1 (décision Q4) — exclus de ce contrôle.
    exercices = {a: v for a, v in _lire_export_excel(chemin).items() if int(a) >= ANNEE_SCHEMA_CSA}
    assert len(exercices) >= 5
    total = sum(_verifier(v, Schema.ABREGE, f"{chemin.name} {a}") for a, v in exercices.items())
    assert total >= 10 * len(exercices)


def test_presence_fixtures() -> None:
    if not _fixtures("*"):
        pytest.skip("Fixtures absentes (fixtures/raw/ non versionné).")

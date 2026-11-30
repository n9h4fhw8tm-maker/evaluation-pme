"""Lecture de l'export Excel multi-exercices (« …-annualaccounts.xlsx », fixtures O2Be et BRAUNS).

Structure constatée :
- lignes d'en-tête : dénomination, n° BCE (« BE0442663260 »), adresse ;
- une ligne d'années (« 2025 », « 2024 »…) ; puis les métadonnées par exercice (Date de début,
  Date de fin, Assemblée générale, Date de dépôt, Modèle, Version) **décalées d'une colonne** par
  rapport aux années (décalage détecté automatiquement via la date de fin) ;
- blocs Actif / Passif / Compte de résultats / Affectations : colonne B libellé, colonne C code,
  puis une colonne par exercice.

Règles (décisions phase 0-1) :
- extraction par code ; seule exception : la ligne « Marge brute » de l'export n'a pas de code et
  est rattachée à 9900 (contrôlée ensuite par l'identité 9901) ;
- un code absent du schéma de l'exercice (ex. 76 / 66, agrégats ajoutés par l'export) est ignoré ;
- exercices clôturés avant 2020 : ancien schéma, non extraits (Q4), signalés ;
- date 1970-01-01 = inconnue.
"""

from __future__ import annotations

import io
import re
from datetime import date
from decimal import Decimal

import openpyxl

from app.core.types import NiveauAlerte, TypeSource
from app.extraction.commun import ajouter_ligne, code_dans_schema, empreinte, source
from app.extraction.nombres import lire_date
from app.extraction.resultat import (
    ExerciceExtrait,
    ExtractionError,
    FormatDepot,
    MetadonneesDepot,
    ResultatExtraction,
    duree_en_mois,
)
from app.models.dossier import Schema

ANNEE_SCHEMA_CSA = 2020
LIBELLE_MARGE_BRUTE = "Marge brute"
SCHEMAS = {
    "abrégé": Schema.ABREGE,
    "abrege": Schema.ABREGE,
    "complet": Schema.COMPLET,
    "micro": Schema.MICRO,
}
MOTIF_ANNEE = re.compile(r"^(19|20)\d{2}$")
MOTIF_BCE = re.compile(r"^BE\s*0?(\d{9,10})$")


def est_export_excel(contenu: bytes) -> bool:
    if not contenu.startswith(b"PK"):
        return False
    try:
        ws = openpyxl.load_workbook(io.BytesIO(contenu), read_only=True).worksheets[0]
    except Exception:  # noqa: BLE001 — tout classeur illisible n'est simplement pas ce format
        return False
    for ligne in ws.iter_rows(max_row=30, values_only=True):
        if "Code" in ligne and any(isinstance(v, str) and MOTIF_ANNEE.match(v) for v in ligne):
            return True
    return False


def _decimal_cellule(valeur: object) -> Decimal | None:
    """Valeur numérique de cellule → Decimal.

    openpyxl restitue les nombres Excel en binaire ; la représentation la plus courte (`repr`)
    est exactement le nombre affiché par Excel : c'est elle qui est convertie, sans calcul.
    """
    if valeur is None or isinstance(valeur, bool):
        return None
    if isinstance(valeur, int | Decimal):
        return Decimal(valeur)
    if isinstance(valeur, str):
        try:
            return Decimal(valeur.strip())
        except ArithmeticError:
            return None
    return Decimal(repr(valeur))


def extraire_export_excel(contenu: bytes, nom_fichier: str) -> ResultatExtraction:
    try:
        ws = openpyxl.load_workbook(io.BytesIO(contenu), read_only=True, data_only=True).worksheets[
            0
        ]
    except Exception as exc:  # noqa: BLE001
        raise ExtractionError(f"Classeur Excel illisible : {exc}") from exc
    lignes = [list(r) for r in ws.iter_rows(values_only=True)]
    resultat = ResultatExtraction(
        format=FormatDepot.EXCEL_MULTI, fichier=nom_fichier, sha256=empreinte(contenu)
    )

    # Colonnes des exercices (ligne contenant les années)
    idx_annees = next(
        (
            i
            for i, r in enumerate(lignes)
            if sum(isinstance(v, str) and bool(MOTIF_ANNEE.match(v)) for v in r) >= 2
        ),
        None,
    )
    if idx_annees is None:
        raise ExtractionError("Ligne des exercices introuvable dans l'export Excel.")
    colonnes = {
        j: int(v)
        for j, v in enumerate(lignes[idx_annees])
        if isinstance(v, str) and MOTIF_ANNEE.match(v)
    }

    # Métadonnées par exercice (libellé en colonne B, valeurs décalées)
    meta: dict[str, list[object]] = {}
    for r in lignes[: idx_annees + 12]:
        for j in (0, 1):
            if (
                j < len(r)
                and isinstance(r[j], str)
                and r[j].strip()
                in (
                    "Date de début",
                    "Date de fin",
                    "Assemblée générale",
                    "Date de dépôt",
                    "Modèle",
                    "Version",
                )
            ):
                meta[r[j].strip()] = r
    decalage = 0
    fins = meta.get("Date de fin", [])
    for d in (0, 1, -1):
        j0 = min(colonnes)
        if 0 <= j0 + d < len(fins) and isinstance(fins[j0 + d], str):
            fin0 = lire_date(str(fins[j0 + d]))
            if fin0 and fin0.year == colonnes[j0]:
                decalage = d
                break

    def meta_val(cle: str, j: int) -> str | None:
        r = meta.get(cle)
        k = j + decalage
        return str(r[k]) if r is not None and k < len(r) and r[k] is not None else None

    # Identification (premières lignes)
    textes = [str(v).strip() for r in lignes[:idx_annees] for v in r if isinstance(v, str)]
    bce = next((m[1].zfill(10) for t in textes if (m := MOTIF_BCE.match(t))), None)
    denomination = next((t for t in textes if t and not MOTIF_BCE.match(t)), None)
    resultat.metadonnees = MetadonneesDepot(
        bce=bce, denomination=denomination, adresse=textes[2] if len(textes) > 2 else None
    )

    # Exercices
    exercices: dict[int, ExerciceExtrait] = {}
    anciens: list[int] = []
    schemas: dict[int, Schema | None] = {}
    for j, annee in sorted(colonnes.items(), key=lambda kv: -kv[1]):
        fin = lire_date(meta_val("Date de fin", j)) or date(annee, 12, 31)
        debut = lire_date(meta_val("Date de début", j))
        if fin.year < ANNEE_SCHEMA_CSA:
            anciens.append(annee)
            continue
        schemas[j] = SCHEMAS.get((meta_val("Modèle", j) or "").strip().lower())
        exercices[j] = ExerciceExtrait(
            date_debut=debut, date_cloture=fin, duree_mois=duree_en_mois(debut, fin)
        )
        if meta_val("Date de fin", j) is None:
            resultat.alerter(
                "date_cloture_supposee",
                NiveauAlerte.ATTENTION,
                f"Exercice {annee} : date de clôture absente, 31/12 supposé.",
            )
    if anciens:
        resultat.alerter(
            "ancien_schema",
            NiveauAlerte.INFO,
            f"Exercices {', '.join(map(str, sorted(anciens)))} : ancien schéma (avant 2020), "
            "hors périmètre — non importés.",
        )
    hors_schema: set[str] = set()
    for i, r in enumerate(lignes[idx_annees + 1 :], start=idx_annees + 2):
        if len(r) < 3:
            continue
        libelle = r[1].strip() if isinstance(r[1], str) else ""
        code = str(r[2]).strip() if r[2] is not None else ""
        if code == "Code":
            continue
        detail = f"feuille « {ws.title} », ligne {i}"
        confiance = Decimal(1)
        if not code and libelle == LIBELLE_MARGE_BRUTE:
            code = "9900"
            detail += " (ligne « Marge brute » sans code dans l'export, rattachée à 9900)"
        if not code:
            continue
        for j, ex in exercices.items():
            if j >= len(r) or r[j] is None:
                continue
            if not code_dans_schema(code, schemas[j]):
                hors_schema.add(code)
                continue
            valeur = _decimal_cellule(r[j])
            src = source(
                TypeSource.EXCEL,
                nom_fichier,
                texte_brut=str(r[j]),
                detail=f"{detail}, colonne {colonnes[j]}",
            )
            ajouter_ligne(resultat, ex, code, valeur, src, confiance)
    if hors_schema:
        resultat.alerter(
            "codes_hors_schema",
            NiveauAlerte.INFO,
            f"Lignes ignorées (codes absents du schéma de l'exercice, agrégats de "
            f"l'export) : {', '.join(sorted(hors_schema))}.",
        )
    resultat.exercices = sorted(exercices.values(), key=lambda e: e.date_cloture, reverse=True)
    if resultat.exercices:
        dernier = next(iter(schemas.values()), None)
        resultat.metadonnees.schema_comptes = dernier
    return resultat

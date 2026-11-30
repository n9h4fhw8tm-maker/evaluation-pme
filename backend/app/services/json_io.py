"""Sauvegarde et rechargement complet d'un dossier en JSON (SPEC §11).

Contenu : le `Dossier` (identité, contexte, exercices et lignes tracées avec leurs sources,
retraitements, hypothèses saisies, méthodes et paramètres, synthèse), les métadonnées d'exercice
propres à la base (fichier source, rang de fiabilité, référence de dépôt, comparatif) et les
fichiers importés (contenu en base64, facultatif) pour conserver la visionneuse et l'audit.
Montants en chaînes (jamais de nombre JSON). L'import crée toujours un nouveau dossier.
"""

from __future__ import annotations

import base64
import hashlib
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pydantic import Field
from sqlmodel import Session, select

from app.core.types import Modele
from app.models.db import DossierDB, ExerciceDB, FichierImportDB
from app.models.dossier import Dossier
from app.services import depot_dossiers

FORMAT = "evaluation-pme/dossier"
VERSION = 1
EXTENSIONS = {"xbrl": "xbrl", "csv": "csv", "excel": "xlsx", "pdf": "pdf", "balance": "xlsx"}


class FichierExporte(Modele):
    nom: str
    sha256: str
    format: str
    schema_detecte: str | None = None
    langue: str | None = None
    taille: int = 0
    importe_le: datetime | None = None
    rapport: dict[str, Any] = Field(default_factory=dict)
    contenu_base64: str | None = None


class ExerciceMeta(Modele):
    date_cloture: date
    rang_source: int = 0
    reference_depot: str | None = None
    comparatif: bool = False
    fichier_sha256: str | None = None


class DossierExporte(Modele):
    format: str = FORMAT
    version: int = VERSION
    exporte_le: datetime
    dossier: Dossier
    exercices_meta: list[ExerciceMeta] = Field(default_factory=list)
    fichiers: list[FichierExporte] = Field(default_factory=list)


class ImportJsonInvalideError(ValueError):
    pass


def exporter(session: Session, dossier_id: int, *, inclure_fichiers: bool = True) -> DossierExporte:
    dossier = depot_dossiers.lire(session, dossier_id)
    fichiers = {
        f.id: f
        for f in session.exec(
            select(FichierImportDB).where(FichierImportDB.dossier_id == dossier_id)
        )
    }
    exportes = []
    for f in fichiers.values():
        contenu = None
        if inclure_fichiers and Path(f.chemin).is_file():
            contenu = base64.b64encode(Path(f.chemin).read_bytes()).decode()
        exportes.append(
            FichierExporte(
                nom=f.nom,
                sha256=f.sha256,
                format=f.format,
                schema_detecte=f.schema_detecte,
                langue=f.langue,
                taille=f.taille,
                importe_le=f.importe_le,
                rapport=f.rapport,
                contenu_base64=contenu,
            )
        )
    meta = [
        ExerciceMeta(
            date_cloture=e.date_cloture,
            rang_source=e.rang_source,
            reference_depot=e.reference_depot,
            comparatif=e.comparatif,
            fichier_sha256=fichiers[e.fichier_id].sha256 if e.fichier_id in fichiers else None,
        )
        for e in session.exec(select(ExerciceDB).where(ExerciceDB.dossier_id == dossier_id))
    ]
    return DossierExporte(
        exporte_le=datetime.now(UTC),
        dossier=dossier.model_copy(update={"id": None}),
        exercices_meta=meta,
        fichiers=exportes,
    )


def importer(session: Session, brut: dict[str, Any], dossier_uploads: Path) -> Dossier:
    if brut.get("format") != FORMAT:
        raise ImportJsonInvalideError(
            "Fichier non reconnu : ce n'est pas une sauvegarde de dossier."
        )
    if brut.get("version") != VERSION:
        raise ImportJsonInvalideError(
            f"Version de sauvegarde non prise en charge : {brut.get('version')}."
        )
    donnees = DossierExporte.model_validate(brut)
    source = donnees.dossier
    nouveau = depot_dossiers.creer(session, source.societe, source.contexte)
    if nouveau.id is None:  # pragma: no cover — l'insertion attribue toujours un identifiant
        raise ImportJsonInvalideError("Création du dossier impossible.")
    did = nouveau.id
    ecrire_contenu(session, did, source)
    ids: dict[str, int | None] = {}
    for f in donnees.fichiers:
        chemin = ""
        if f.contenu_base64:
            contenu = base64.b64decode(f.contenu_base64)
            if hashlib.sha256(contenu).hexdigest() != f.sha256:
                raise ImportJsonInvalideError(f"Fichier « {f.nom} » altéré (empreinte différente).")
            cible = dossier_uploads / str(did)
            cible.mkdir(parents=True, exist_ok=True)
            fichier = cible / f"{f.sha256}.{EXTENSIONS.get(f.format, 'bin')}"
            fichier.write_bytes(contenu)
            chemin = str(fichier)
        ligne = FichierImportDB(
            dossier_id=did,
            nom=f.nom,
            sha256=f.sha256,
            format=f.format,
            chemin=chemin,
            schema_detecte=f.schema_detecte,
            langue=f.langue,
            taille=f.taille,
            importe_le=f.importe_le or datetime.now(UTC),
            rapport=f.rapport,
        )
        session.add(ligne)
        session.flush()
        ids[f.sha256] = ligne.id
    appliquer_metadonnees(session, did, donnees.exercices_meta, ids)
    session.commit()
    return depot_dossiers.lire(session, did)


def ecrire_contenu(session: Session, did: int, source: Dossier) -> None:
    """Écrit le contenu d'un dossier (vide) : comptes, retraitements, hypothèses, méthodes,
    choix de synthèse et préréglage."""
    depot_dossiers.enregistrer_contenu(session, did, source)
    depot_dossiers.enregistrer_synthese(
        session,
        did,
        commentaire=source.synthese.commentaire,
        justification_ponderation=source.synthese.justification_ponderation,
        contexte_retenu=source.synthese.contexte_retenu,
        facteurs_appliques=source.synthese.facteurs_appliques,
    )
    db = session.get(DossierDB, did)
    if db is not None:
        db.prereglage = source.contexte.prereglage


def appliquer_metadonnees(
    session: Session, did: int, metas: list[ExerciceMeta], ids: dict[str, int | None]
) -> None:
    """Rang de fiabilité, référence de dépôt, comparatif et fichier source de chaque exercice
    (fichier retrouvé par son empreinte sha256)."""
    meta = {m.date_cloture: m for m in metas}
    for e in session.exec(select(ExerciceDB).where(ExerciceDB.dossier_id == did)):
        m = meta.get(e.date_cloture)
        if m is None:
            continue
        e.rang_source, e.reference_depot, e.comparatif = (
            m.rang_source,
            m.reference_depot,
            m.comparatif,
        )
        e.fichier_id = ids.get(m.fichier_sha256) if m.fichier_sha256 else None
        session.add(e)

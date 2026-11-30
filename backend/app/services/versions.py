"""Historique des versions d'un dossier (SPEC §4 « versions[] », §12) : instantanés horodatés.

Un instantané contient le dossier complet (comptes tracés, retraitements, hypothèses, méthodes,
choix de synthèse) et les métadonnées d'exercice, au format de la sauvegarde JSON sans le contenu
des fichiers (les fichiers importés restent dans le dossier), plus un résumé des résultats à la
date de l'instantané (valeur de 100 %, contexte). La restauration remplace le contenu du dossier
par celui de l'instantané, après avoir enregistré l'état courant comme nouvelle version : elle ne
détruit donc jamais rien.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.types import Modele, MontantOpt
from app.models.db import DossierDB, FichierImportDB, VersionDB
from app.models.dossier import Dossier
from app.services import depot_dossiers, json_io
from app.services.depot_dossiers import DossierIntrouvableError
from app.synthese.dossier import EvaluationComplete


class ResumeResultats(Modele):
    basse: MontantOpt = None
    centrale: MontantOpt = None
    haute: MontantOpt = None
    contexte: str | None = None
    methodes: list[str] = []


def resume(c: EvaluationComplete) -> ResumeResultats:
    """Résumé des résultats d'une évaluation complète, conservé avec l'instantané."""
    s = c.synthese
    return ResumeResultats(
        basse=s.valeur_100.basse,
        centrale=s.valeur_100.centrale,
        haute=s.valeur_100.haute,
        contexte=s.contexte,
        methodes=[f"{lg.instance} ({lg.poids:.0%})" for lg in s.lignes],
    )


class Version(Modele):
    id: int
    horodatage: datetime
    libelle: str
    resume: ResumeResultats


class VersionIntrouvableError(LookupError):
    pass


def _version(v: VersionDB) -> Version:
    if v.id is None:  # pragma: no cover — toujours renseigné après insertion
        raise VersionIntrouvableError("Version sans identifiant.")
    return Version(
        id=v.id,
        horodatage=v.horodatage,
        libelle=v.libelle,
        resume=ResumeResultats.model_validate(v.instantane.get("resume", {})),
    )


def creer(session: Session, dossier_id: int, libelle: str, resume: ResumeResultats) -> Version:
    sauvegarde = json_io.exporter(session, dossier_id, inclure_fichiers=False)
    instantane: dict[str, Any] = {
        "sauvegarde": sauvegarde.model_dump(mode="json"),
        "resume": resume.model_dump(mode="json"),
    }
    v = VersionDB(
        dossier_id=dossier_id, libelle=libelle.strip() or "Version", instantane=instantane
    )
    session.add(v)
    session.commit()
    session.refresh(v)
    return _version(v)


def lister(session: Session, dossier_id: int) -> list[Version]:
    depot_dossiers.lire(session, dossier_id)  # 404 si le dossier n'existe pas
    requete = (
        select(VersionDB)
        .where(VersionDB.dossier_id == dossier_id)
        .order_by(col(VersionDB.horodatage).desc(), col(VersionDB.id).desc())
    )
    return [_version(v) for v in session.exec(requete)]


def _lire_db(session: Session, dossier_id: int, version_id: int) -> VersionDB:
    v = session.get(VersionDB, version_id)
    if v is None or v.dossier_id != dossier_id:
        raise VersionIntrouvableError(f"Version {version_id} introuvable pour ce dossier.")
    return v


def restaurer(
    session: Session, dossier_id: int, version_id: int, resume_actuel: ResumeResultats
) -> Dossier:
    """Remplace le contenu du dossier par l'instantané (identité et contexte compris).

    L'état courant est d'abord enregistré comme version « Avant restauration de … ».
    """
    v = _lire_db(session, dossier_id, version_id)
    donnees = json_io.DossierExporte.model_validate(v.instantane["sauvegarde"])
    creer(session, dossier_id, f"Avant restauration de « {v.libelle} »", resume_actuel)
    source = donnees.dossier
    db = session.get(DossierDB, dossier_id)
    if db is None:  # pragma: no cover — vérifié par creer()
        raise DossierIntrouvableError(f"Dossier {dossier_id} introuvable.")
    depot_dossiers.vider_contenu(session, dossier_id)
    depot_dossiers.mettre_a_jour(session, dossier_id, source.societe, source.contexte)
    json_io.ecrire_contenu(session, dossier_id, source)
    ids: dict[str, int | None] = {
        f.sha256: f.id
        for f in session.exec(
            select(FichierImportDB).where(FichierImportDB.dossier_id == dossier_id)
        )
    }
    json_io.appliquer_metadonnees(session, dossier_id, donnees.exercices_meta, ids)
    session.commit()
    return depot_dossiers.lire(session, dossier_id)

"""Enregistrement de la sélection de méthodes d'un dossier (SPEC §9.2, D5 : JSON validé)."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import ValidationError
from sqlmodel import Session, select

from app.methodes import registry
from app.methodes.moteur import contexte, instancier, message_validation
from app.methodes.presets import Prereglage, configs_prereglage
from app.models.db import DossierDB, MethodeConfigDB
from app.models.dossier import Dossier, MethodeConfig
from app.ratios.analyse import Analyse
from app.services.depot_dossiers import DossierIntrouvableError


class SelectionInvalideError(ValueError):
    """Sélection refusée : méthode inconnue, instance en double ou paramètres invalides."""


def valider(configs: list[MethodeConfig]) -> list[MethodeConfig]:
    connues = registry.methodes()
    vues: set[str] = set()
    valides = []
    for c in configs:
        if c.methode_id not in connues:
            raise SelectionInvalideError(f"Méthode inconnue ou non livrée : {c.methode_id}")
        if c.instance in vues:
            raise SelectionInvalideError(f"Instance en double : {c.instance}")
        vues.add(c.instance)
        valide = c
        if c.parametres:
            try:
                params = instancier(c.methode_id).Parametres.model_validate(c.parametres)
            except ValidationError as e:
                raise SelectionInvalideError(f"{c.instance} — {message_validation(e)}") from None
            valide = c.model_copy(update={"parametres": params.model_dump(mode="json")})
        valides.append(valide)
    return valides


def enregistrer(
    session: Session, dossier_id: int, configs: list[MethodeConfig], prereglage: Prereglage | None
) -> None:
    db = session.get(DossierDB, dossier_id)
    if db is None:
        raise DossierIntrouvableError(dossier_id)
    valides = valider(configs)
    for ancienne in session.exec(
        select(MethodeConfigDB).where(MethodeConfigDB.dossier_id == dossier_id)
    ):
        session.delete(ancienne)
    session.flush()
    for c in valides:
        session.add(
            MethodeConfigDB(
                dossier_id=dossier_id,
                instance=c.instance,
                methode_id=c.methode_id,
                active=c.active,
                poids=c.poids,
                parametres=c.parametres,
                justification_exclusion=c.justification_exclusion,
            )
        )
    db.prereglage = prereglage.value if prereglage else None
    db.modifie_le = datetime.now(UTC)
    session.commit()


def appliquer_prereglage(
    session: Session, dossier: Dossier, analyse: Analyse, prereglage: Prereglage
) -> None:
    if dossier.id is None:
        raise DossierIntrouvableError("dossier sans identifiant")
    configs = configs_prereglage(prereglage, contexte(dossier, analyse))
    enregistrer(session, dossier.id, configs, prereglage)

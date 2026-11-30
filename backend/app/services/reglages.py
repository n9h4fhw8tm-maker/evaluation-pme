"""Réglages globaux de l'outil (hors dossier) : émetteur de la présentation client."""

from __future__ import annotations

from sqlmodel import Session

from app.models.db import ReglageDB
from app.presentation.modele import Emetteur

CLE_EMETTEUR = "emetteur"


def lire_emetteur(session: Session) -> Emetteur:
    r = session.get(ReglageDB, CLE_EMETTEUR)
    return Emetteur.model_validate(r.valeur) if r else Emetteur()


def enregistrer_emetteur(session: Session, emetteur: Emetteur) -> Emetteur:
    """Champs vides → absents ; société vide → « Optivy »."""
    valeurs = {
        k: (v.strip() or None) if isinstance(v, str) else v
        for k, v in emetteur.model_dump().items()
    }
    valeurs["societe"] = valeurs.get("societe") or Emetteur().societe
    propre = Emetteur.model_validate(valeurs)
    r = session.get(ReglageDB, CLE_EMETTEUR) or ReglageDB(cle=CLE_EMETTEUR)
    r.valeur = propre.model_dump(mode="json")
    session.add(r)
    session.commit()
    return propre

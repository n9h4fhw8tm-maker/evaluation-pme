"""Persistance des retraitements et des hypothèses surchargées d'un dossier."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlmodel import Session, select

from app.core.parametres import JeuParametres
from app.models.db import DossierDB, HypotheseDB, RetraitementDB
from app.models.dossier import Retraitement


class ElementIntrouvableError(LookupError):
    pass


def _toucher(session: Session, dossier_id: int) -> None:
    dossier = session.get(DossierDB, dossier_id)
    if dossier is None:
        raise ElementIntrouvableError(f"Dossier {dossier_id} introuvable.")
    dossier.modifie_le = datetime.now(UTC)
    session.add(dossier)


def enregistrer(
    session: Session, dossier_id: int, r: Retraitement, retraitement_id: int | None = None
) -> int | None:
    _toucher(session, dossier_id)
    if retraitement_id is None:
        db = RetraitementDB(
            dossier_id=dossier_id,
            exercice=r.exercice,
            categorie="",
            libelle="",
            montant=r.montant,
            justification="",
        )
    else:
        trouve = session.get(RetraitementDB, retraitement_id)
        if trouve is None or trouve.dossier_id != dossier_id:
            raise ElementIntrouvableError(f"Retraitement {retraitement_id} introuvable.")
        db = trouve
    db.exercice, db.categorie = r.exercice, r.categorie.value
    db.niveau = r.niveau.value if r.niveau else None
    db.libelle, db.code_bnb, db.montant = r.libelle, r.code_bnb, r.montant
    db.impact_fiscal, db.justification = r.impact_fiscal, r.justification
    db.nature, db.modele = r.nature, r.modele
    db.piste, db.origine, db.piece_justificative = r.piste, r.origine, r.piece_justificative
    db.option = r.option
    db.valeur_comptable, db.valeur_normative = r.valeur_comptable, r.valeur_normative
    session.add(db)
    session.commit()
    return db.id


def supprimer(session: Session, dossier_id: int, retraitement_id: int) -> None:
    db = session.get(RetraitementDB, retraitement_id)
    if db is None or db.dossier_id != dossier_id:
        raise ElementIntrouvableError(f"Retraitement {retraitement_id} introuvable.")
    _toucher(session, dossier_id)
    session.delete(db)
    session.commit()


def surcharger_hypothese(
    session: Session,
    parametres: JeuParametres,
    dossier_id: int,
    cle: str,
    *,
    valeur: Decimal | None,
    source: str,
    date_source: date | None,
) -> None:
    """Surcharge une hypothèse du YAML pour ce dossier (validée selon l'unité du paramètre)."""
    if cle not in parametres.parametres:
        raise ElementIntrouvableError(f"Hypothèse inconnue : {cle}")
    defaut = parametres.parametres[cle]
    defaut.model_validate(
        {
            **defaut.model_dump(),
            "valeur": valeur,
            "plage_min": None,
            "plage_max": None,
            "date": date_source or date.today(),
        }
    )
    _toucher(session, dossier_id)
    db = session.exec(
        select(HypotheseDB).where(HypotheseDB.dossier_id == dossier_id, HypotheseDB.cle == cle)
    ).first()
    if db is None:
        db = HypotheseDB(dossier_id=dossier_id, cle=cle, source=source)
    db.valeur, db.source, db.date_source = valeur, source, date_source
    db.modifie_le = datetime.now(UTC)
    session.add(db)
    session.commit()


def retablir_hypothese(session: Session, dossier_id: int, cle: str) -> None:
    db = session.exec(
        select(HypotheseDB).where(HypotheseDB.dossier_id == dossier_id, HypotheseDB.cle == cle)
    ).first()
    if db is not None:
        _toucher(session, dossier_id)
        session.delete(db)
        session.commit()

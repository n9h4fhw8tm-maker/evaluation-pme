"""Décisions de l'analyste sur les anomalies du moteur de retraitement (phase 12).

- Accepter une option : une option chiffrée crée un retraitement par exercice (montant non nul),
  rattaché à l'anomalie (`piste`) et à l'option (`option`), avec une justification tracée
  (justification de l'analyste, sinon celle de la recommandation, la défendabilité et la
  source) ; l'option « ne pas retraiter » enregistre une décision « écartée » justifiée.
- Accepter toutes les recommandations : même traitement, d'un coup, pour chaque anomalie à
  traiter dont le statut proposé est « recommandé » (décision utilisateur du 07/12/2026 : pas
  d'acceptation obligatoire une à une).
- Rouvrir : retire la décision et les retraitements créés par l'acceptation d'une option (les
  retraitements saisis à la main sont conservés).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlmodel import Session, select

from app.core.parametres import JeuParametres
from app.core.types import Modele
from app.models.db import RetraitementDB
from app.models.dossier import (
    CategorieRetraitement,
    DecisionPiste,
    Retraitement,
)
from app.ratios.analyse import analyser
from app.retraitements.bibliotheque import bibliotheque
from app.retraitements.qoe_modele import OptionRetraitement, PisteNormalisation
from app.services import depot_dossiers
from app.services import retraitements as service_retraitements


class DecisionImpossibleError(ValueError):
    pass


class ResultatAcceptation(Modele):
    piste: str
    option: str
    retraitements: list[int]
    decision: DecisionPiste | None = None


class ResultatAcceptations(Modele):
    acceptees: list[str]  # codes d'affichage (« A-01 »)
    retraitements: int
    ignorees: list[str]


def _justification(p: PisteNormalisation, o: OptionRetraitement, saisie: str | None) -> str:
    """Justification tracée : saisie de l'analyste, sinon pourquoi le retraitement est suggéré,
    option retenue, défendabilité et fondements."""
    if saisie and saisie.strip():
        return saisie.strip()
    explicite = (
        o.id == p.option_recommandee
        and p.justification_recommandation is not None
        and not p.justification_recommandation.startswith(o.libelle)
    )
    motif = p.justification_recommandation if explicite else o.avantages
    return (
        f"{p.code} — option acceptée : {o.libelle} (défendabilité {o.defendabilite}). {motif} "
        f"Pourquoi : {p.pourquoi} Fondements : {' ; '.join(p.fondements) or p.source}."
    )[:2000]


def _retraitements(
    p: PisteNormalisation, o: OptionRetraitement, justification: str
) -> list[Retraitement]:
    modeles = {m.id: m for m in bibliotheque()}
    m = modeles.get(o.modele) if o.modele else None
    resultat: list[Retraitement] = []
    for d, montant in sorted(o.montants.items()):
        if montant is None or montant == 0:
            continue
        prop = o.proposition.get(d)
        ecart = (
            prop is not None
            and o.nature is not None
            and prop.valeur_comptable is not None
            and prop.valeur_normative is not None
        )
        resultat.append(
            Retraitement(
                exercice=datetime.fromisoformat(d).date(),
                categorie=m.categorie if m else CategorieRetraitement.AUTRE,
                niveau=o.niveau,
                libelle=f"{p.code} {p.titre}"[:200],
                code_bnb=p.codes_bnb[0] if p.codes_bnb else None,
                montant=montant,
                impact_fiscal=m.impact_fiscal if m else True,
                justification=justification,
                nature=o.nature if ecart else None,
                valeur_comptable=prop.valeur_comptable if ecart and prop else None,
                valeur_normative=prop.valeur_normative if ecart and prop else None,
                modele=o.modele,
                piste=p.id,
                origine="analyste",
                option=o.id,
            )
        )
    return resultat


def _appliquer(
    session: Session,
    dossier_id: int,
    p: PisteNormalisation,
    o: OptionRetraitement,
    justification: str | None,
) -> ResultatAcceptation:
    texte = _justification(p, o, justification)
    if o.ne_pas_retraiter:
        decision = DecisionPiste(
            statut="ecartee", justification=texte, le=datetime.now(UTC), option=o.id
        )
        depot_dossiers.enregistrer_decision_piste(session, dossier_id, p.id, decision)
        return ResultatAcceptation(piste=p.id, option=o.id, retraitements=[], decision=decision)
    if not o.chiffree:
        raise DecisionImpossibleError(
            f"{p.code} : l'option « {o.libelle} » n'est pas chiffrée ; saisissez les montants "
            "avec « Modifier »."
        )
    nouveaux = _retraitements(p, o, texte)
    if not nouveaux:
        raise DecisionImpossibleError(f"{p.code} : l'option « {o.libelle} » n'a aucun montant.")
    supprimer_options(session, dossier_id, p.id)
    depot_dossiers.enregistrer_decision_piste(session, dossier_id, p.id, None)
    ids: list[int] = []
    for r in nouveaux:
        ident = service_retraitements.enregistrer(session, dossier_id, r)
        if ident is not None:
            ids.append(ident)
    return ResultatAcceptation(piste=p.id, option=o.id, retraitements=ids)


def accepter_option(  # noqa: PLR0913, PLR0917 — (session, paramètres, dossier, piste, option, motif)
    session: Session,
    parametres: JeuParametres,
    dossier_id: int,
    piste_id: str,
    option_id: str,
    justification: str | None = None,
) -> ResultatAcceptation:
    dossier = depot_dossiers.lire(session, dossier_id)
    pistes = {p.id: p for p in analyser(dossier, parametres).pistes}
    p = pistes.get(piste_id)
    if p is None:
        raise DecisionImpossibleError(f"Anomalie {piste_id} introuvable (données modifiées ?).")
    o = p.option(option_id)
    if o is None:
        raise DecisionImpossibleError(f"Option {option_id} introuvable pour {p.code}.")
    return _appliquer(session, dossier_id, p, o, justification)


def accepter_recommandations(
    session: Session, parametres: JeuParametres, dossier_id: int
) -> ResultatAcceptations:
    dossier = depot_dossiers.lire(session, dossier_id)
    acceptees: list[str] = []
    ignorees: list[str] = []
    total = 0
    for p in analyser(dossier, parametres).pistes:
        if p.statut != "a_traiter" or p.statut_suggestion != "recommande":
            continue
        o = p.option(p.option_recommandee)
        if o is None or not (o.ne_pas_retraiter or o.chiffree):
            ignorees.append(p.code)
            continue
        try:
            r = _appliquer(session, dossier_id, p, o, None)
        except DecisionImpossibleError:
            ignorees.append(p.code)
            continue
        acceptees.append(p.code)
        total += len(r.retraitements)
    return ResultatAcceptations(acceptees=acceptees, retraitements=total, ignorees=ignorees)


def supprimer_options(session: Session, dossier_id: int, piste_id: str) -> int:
    """Supprime les retraitements créés par l'acceptation d'une option de cette anomalie."""
    lignes = session.exec(
        select(RetraitementDB).where(
            RetraitementDB.dossier_id == dossier_id,
            RetraitementDB.piste == piste_id,
            RetraitementDB.option.is_not(None),  # type: ignore[union-attr]
        )
    ).all()
    for db in lignes:
        session.delete(db)
    if lignes:
        session.commit()
    return len(lignes)


def rouvrir(session: Session, dossier_id: int, piste_id: str) -> None:
    depot_dossiers.enregistrer_decision_piste(session, dossier_id, piste_id, None)
    supprimer_options(session, dossier_id, piste_id)

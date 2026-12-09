"""Routes de l'analyse : contrôles, pont normatif, ratios ; retraitements et hypothèses."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import Field, ValidationError

from app.api.deps import ParametresDep, SessionDep
from app.core.types import Modele, MontantOpt
from app.models.dossier import (
    DecisionPiste,
    ParametresNormalisation,
    ParametresPont,
    Retraitement,
)
from app.ratios.analyse import Analyse, analyser
from app.ratios.base import ratios
from app.retraitements.bibliotheque import ModeleNormalisation, bibliotheque
from app.retraitements.hypotheses import HypotheseEffective, hypotheses_effectives
from app.services import depot_dossiers
from app.services import pistes as service_pistes
from app.services import retraitements as service
from app.services.depot_dossiers import DossierIntrouvableError
from app.services.pistes import (
    DecisionImpossibleError,
    ResultatAcceptation,
    ResultatAcceptations,
)
from app.services.retraitements import ElementIntrouvableError

router = APIRouter(tags=["analyse"])


class SaisieHypothese(Modele):
    valeur: MontantOpt
    source: str
    date_source: date | None = None


class MetaRatioSortie(Modele):
    id: str
    libelle: str
    famille: str
    formule: str
    codes: list[str]
    interpretation: str
    seuil: str | None
    source: str
    unite: str


def _introuvable(exc: LookupError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, str(exc) or "Introuvable.")


@router.get("/dossiers/{dossier_id}/analyse", response_model=Analyse)
def analyse(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> Analyse:
    try:
        return analyser(depot_dossiers.lire(session, dossier_id), parametres)
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


@router.get("/dossiers/{dossier_id}/retraitements", response_model=list[Retraitement])
def lister(session: SessionDep, dossier_id: int) -> list[Retraitement]:
    try:
        return depot_dossiers.lire(session, dossier_id).retraitements
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


@router.post(
    "/dossiers/{dossier_id}/retraitements",
    response_model=list[Retraitement],
    status_code=status.HTTP_201_CREATED,
)
def creer(session: SessionDep, dossier_id: int, corps: Retraitement) -> list[Retraitement]:
    try:
        service.enregistrer(session, dossier_id, corps)
    except ElementIntrouvableError as exc:
        raise _introuvable(exc) from None
    return depot_dossiers.lire(session, dossier_id).retraitements


@router.put(
    "/dossiers/{dossier_id}/retraitements/{retraitement_id}", response_model=list[Retraitement]
)
def modifier(
    session: SessionDep, dossier_id: int, retraitement_id: int, corps: Retraitement
) -> list[Retraitement]:
    try:
        service.enregistrer(session, dossier_id, corps, retraitement_id)
    except ElementIntrouvableError as exc:
        raise _introuvable(exc) from None
    return depot_dossiers.lire(session, dossier_id).retraitements


@router.delete(
    "/dossiers/{dossier_id}/retraitements/{retraitement_id}", status_code=status.HTTP_204_NO_CONTENT
)
def supprimer(session: SessionDep, dossier_id: int, retraitement_id: int) -> None:
    try:
        service.supprimer(session, dossier_id, retraitement_id)
    except ElementIntrouvableError as exc:
        raise _introuvable(exc) from None


@router.put("/dossiers/{dossier_id}/normalisation", response_model=ParametresNormalisation)
def enregistrer_normalisation(
    session: SessionDep, dossier_id: int, parametres: ParametresNormalisation
) -> ParametresNormalisation:
    """Années de référence (poids), base d'évaluation, valeurs normatives fixées."""
    try:
        depot_dossiers.enregistrer_normalisation(session, dossier_id, parametres)
        return depot_dossiers.lire(session, dossier_id).normalisation
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


@router.put("/dossiers/{dossier_id}/pont-titres", response_model=ParametresPont)
def enregistrer_pont(
    session: SessionDep, dossier_id: int, parametres: ParametresPont
) -> ParametresPont:
    """Trésorerie minimale d'exploitation et décisions sur les dettes assimilées proposées."""
    try:
        return depot_dossiers.enregistrer_pont(session, dossier_id, parametres)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


class SaisieDecisionPiste(Modele):
    statut: Literal["ecartee", "verifiee"]
    justification: str = Field(min_length=1, max_length=2000)


@router.put("/dossiers/{dossier_id}/pistes/{piste_id}", response_model=DecisionPiste)
def decider_piste(
    session: SessionDep, dossier_id: int, piste_id: str, corps: SaisieDecisionPiste
) -> DecisionPiste:
    """Écarte une alerte de normalisation ou la marque vérifiée (justification obligatoire)."""
    justification = corps.justification.strip()
    if not justification:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "La justification est obligatoire."
        )
    decision = DecisionPiste(statut=corps.statut, justification=justification, le=datetime.now(UTC))
    try:
        depot_dossiers.enregistrer_decision_piste(session, dossier_id, piste_id, decision)
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None
    return decision


@router.delete("/dossiers/{dossier_id}/pistes/{piste_id}", status_code=status.HTTP_204_NO_CONTENT)
def rouvrir_piste(session: SessionDep, dossier_id: int, piste_id: str) -> None:
    """Retire la décision et les retraitements créés par l'acceptation d'une option."""
    try:
        service_pistes.rouvrir(session, dossier_id, piste_id)
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


class SaisieAcceptation(Modele):
    option: str = Field(min_length=1)
    justification: str | None = Field(default=None, max_length=2000)


@router.post(
    "/dossiers/{dossier_id}/pistes/accepter-recommandations",
    response_model=ResultatAcceptations,
)
def accepter_recommandations(
    session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> ResultatAcceptations:
    """Accepte d'un coup toutes les options recommandées (statut « recommandé »)."""
    try:
        return service_pistes.accepter_recommandations(session, parametres, dossier_id)
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


@router.post(
    "/dossiers/{dossier_id}/pistes/{piste_id}/accepter", response_model=ResultatAcceptation
)
def accepter_option(
    session: SessionDep,
    parametres: ParametresDep,
    dossier_id: int,
    piste_id: str,
    corps: SaisieAcceptation,
) -> ResultatAcceptation:
    """Accepte une option : retraitements par exercice, ou décision « ne pas retraiter »."""
    try:
        return service_pistes.accepter_option(
            session, parametres, dossier_id, piste_id, corps.option, corps.justification
        )
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None
    except DecisionImpossibleError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/dossiers/{dossier_id}/hypotheses", response_model=dict[str, HypotheseEffective])
def hypotheses(
    session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> dict[str, HypotheseEffective]:
    try:
        return hypotheses_effectives(parametres, depot_dossiers.lire(session, dossier_id))
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


@router.put("/dossiers/{dossier_id}/hypotheses/{cle}", response_model=dict[str, HypotheseEffective])
def surcharger(
    session: SessionDep,
    parametres: ParametresDep,
    dossier_id: int,
    cle: str,
    corps: SaisieHypothese,
) -> dict[str, HypotheseEffective]:
    try:
        service.surcharger_hypothese(
            session,
            parametres,
            dossier_id,
            cle,
            valeur=corps.valeur,
            source=corps.source,
            date_source=corps.date_source,
        )
    except ElementIntrouvableError as exc:
        raise _introuvable(exc) from None
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, exc.errors()[0]["msg"]) from None
    return hypotheses_effectives(parametres, depot_dossiers.lire(session, dossier_id))


@router.delete(
    "/dossiers/{dossier_id}/hypotheses/{cle}", response_model=dict[str, HypotheseEffective]
)
def retablir(
    session: SessionDep, parametres: ParametresDep, dossier_id: int, cle: str
) -> dict[str, HypotheseEffective]:
    try:
        service.retablir_hypothese(session, dossier_id, cle)
        return hypotheses_effectives(parametres, depot_dossiers.lire(session, dossier_id))
    except DossierIntrouvableError as exc:
        raise _introuvable(exc) from None


@router.get("/referentiel/normalisations", response_model=list[ModeleNormalisation])
def referentiel_normalisations() -> list[ModeleNormalisation]:
    """Bibliothèque des normalisations usuelles (modèles préremplis de la page Retraitements)."""
    return bibliotheque()


@router.get("/referentiel/ratios", response_model=list[MetaRatioSortie])
def referentiel_ratios() -> list[MetaRatioSortie]:
    return [
        MetaRatioSortie(
            id=m.id,
            libelle=m.libelle,
            famille=m.famille.value,
            formule=m.formule,
            codes=list(m.codes),
            interpretation=m.interpretation,
            seuil=m.seuil,
            source=m.source,
            unite=m.unite,
        )
        for m in ratios().values()
    ]

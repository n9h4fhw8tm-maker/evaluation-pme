"""Routes de la synthèse (SPEC §10) : résultat, justification de pondération, commentaire."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status

from app.api.deps import ParametresDep, SessionDep
from app.core.types import Modele
from app.models.dossier import Dossier
from app.models.immeuble import ImmeubleDirigeant
from app.services import depot_dossiers
from app.services.depot_dossiers import DossierIntrouvableError
from app.settings import Settings
from app.synthese.calcul import ResultatSynthese
from app.synthese.commentaire import rediger_llm
from app.synthese.dossier import evaluer_dossier
from app.synthese.immeuble import EnsembleCede, ValeurImmeuble
from app.synthese.sensibilite import Sensibilite, sensibilite

router = APIRouter(tags=["synthese"])


class SyntheseSortie(Modele):
    synthese: ResultatSynthese
    immeuble: ValeurImmeuble | None = None
    ensemble: EnsembleCede | None = None
    justification_ponderation: str | None
    commentaire: str | None
    contexte_retenu: Literal["controle", "minoritaire"] | None
    facteurs_appliques: dict[str, bool]
    trame_commentaire: str
    llm_disponible: bool


class SyntheseSaisie(Modele):
    """Champs absents de la requête : valeur enregistrée conservée."""

    justification_ponderation: str | None = None
    commentaire: str | None = None
    contexte_retenu: Literal["controle", "minoritaire"] | None = None
    facteurs_appliques: dict[str, bool] | None = None


class PropositionCommentaire(Modele):
    texte: str
    origine: str  # « llm » ou « trame »


def _lire(session: SessionDep, dossier_id: int) -> Dossier:
    try:
        return depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


@router.get("/dossiers/{dossier_id}/synthese", response_model=SyntheseSortie)
def synthese(
    request: Request, session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> SyntheseSortie:
    dossier = _lire(session, dossier_id)
    complete = evaluer_dossier(dossier, parametres)
    settings: Settings = request.app.state.settings
    return SyntheseSortie(
        synthese=complete.synthese,
        immeuble=complete.immeuble,
        ensemble=complete.ensemble,
        justification_ponderation=dossier.synthese.justification_ponderation,
        commentaire=dossier.synthese.commentaire,
        contexte_retenu=dossier.synthese.contexte_retenu,
        facteurs_appliques=dossier.synthese.facteurs_appliques,
        trame_commentaire=complete.trame_commentaire,
        llm_disponible=settings.llm_disponible,
    )


@router.put("/dossiers/{dossier_id}/synthese", response_model=SyntheseSortie)
def enregistrer(
    request: Request,
    session: SessionDep,
    parametres: ParametresDep,
    dossier_id: int,
    saisie: SyntheseSaisie,
) -> SyntheseSortie:
    actuel = _lire(session, dossier_id).synthese
    envoyes = saisie.model_fields_set

    def texte(cle: str, valeur: str | None, defaut: str | None) -> str | None:
        return ((valeur or "").strip() or None) if cle in envoyes else defaut

    try:
        depot_dossiers.enregistrer_synthese(
            session,
            dossier_id,
            commentaire=texte("commentaire", saisie.commentaire, actuel.commentaire),
            justification_ponderation=texte(
                "justification_ponderation",
                saisie.justification_ponderation,
                actuel.justification_ponderation,
            ),
            contexte_retenu=saisie.contexte_retenu
            if "contexte_retenu" in envoyes
            else actuel.contexte_retenu,
            facteurs_appliques=saisie.facteurs_appliques
            if "facteurs_appliques" in envoyes
            else actuel.facteurs_appliques,
        )
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return synthese(request, session, parametres, dossier_id)


@router.post("/dossiers/{dossier_id}/synthese/commentaire", response_model=PropositionCommentaire)
def proposer_commentaire(
    request: Request, session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> PropositionCommentaire:
    """Proposition de commentaire (non enregistrée) : LLM si une clé est configurée, sinon la
    trame factuelle à compléter."""
    complete = evaluer_dossier(_lire(session, dossier_id), parametres)
    settings: Settings = request.app.state.settings
    if not settings.llm_disponible:
        return PropositionCommentaire(texte=complete.trame_commentaire, origine="trame")
    import anthropic  # noqa: PLC0415 — chargé seulement si une clé est configurée

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    try:
        texte = rediger_llm(client, settings.modele_llm, complete.trame_commentaire)
    except anthropic.APIError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, f"Rédaction par l'IA impossible : {exc}"
        ) from None
    return PropositionCommentaire(texte=texte, origine="llm")


@router.get("/dossiers/{dossier_id}/immeuble-dirigeant", response_model=ImmeubleDirigeant)
def lire_immeuble(session: SessionDep, dossier_id: int) -> ImmeubleDirigeant:
    return _lire(session, dossier_id).immeuble_dirigeant


@router.put("/dossiers/{dossier_id}/immeuble-dirigeant", response_model=ImmeubleDirigeant)
def enregistrer_immeuble(
    session: SessionDep, dossier_id: int, corps: ImmeubleDirigeant
) -> ImmeubleDirigeant:
    """Immeuble utilisé par la société, propriété du dirigeant : valorisé à part."""
    _lire(session, dossier_id)
    return depot_dossiers.enregistrer_immeuble(session, dossier_id, corps)


@router.get("/dossiers/{dossier_id}/sensibilite", response_model=Sensibilite)
def lire_sensibilite(
    session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> Sensibilite:
    """Valeur des titres recalculée en faisant varier un paramètre clé à la fois."""
    return sensibilite(_lire(session, dossier_id), parametres)

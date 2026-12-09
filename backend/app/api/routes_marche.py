"""Paramètres de marché mis à jour en un clic (phase 16) : propositions et application."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import Field

from app.api.deps import ParametresDep, SessionDep
from app.core.types import Modele
from app.retraitements.hypotheses import HypotheseEffective, hypotheses_effectives
from app.services import depot_dossiers
from app.services import retraitements as service
from app.services.depot_dossiers import DossierIntrouvableError
from app.services.marche import PropositionsMarche, Telecharger, propositions, telecharger_http

router = APIRouter(tags=["marche"])


class Application(Modele):
    cles: list[str] = Field(min_length=1, max_length=10)


def _telecharger(request: Request) -> Telecharger:
    # remplaçable dans les tests (aucun accès réseau)
    fonction: Telecharger = getattr(request.app.state, "telecharger_marche", telecharger_http)
    return fonction


def _propositions(
    request: Request, session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> PropositionsMarche:
    try:
        dossier = depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return propositions(
        parametres,
        hypotheses_effectives(parametres, dossier),
        dossier.contexte.date_evaluation,
        _telecharger(request),
        date.today(),
    )


@router.get("/dossiers/{dossier_id}/parametres-marche", response_model=PropositionsMarche)
def lire(
    request: Request, session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> PropositionsMarche:
    """Valeurs publiées par les sources (BCE, Damodaran) à la date d'évaluation, comparées aux
    valeurs du dossier ; taux légaux à vérifier avec leur lien officiel. Rien n'est appliqué."""
    return _propositions(request, session, parametres, dossier_id)


@router.post(
    "/dossiers/{dossier_id}/parametres-marche/appliquer",
    response_model=dict[str, HypotheseEffective],
)
def appliquer(
    request: Request,
    session: SessionDep,
    parametres: ParametresDep,
    dossier_id: int,
    corps: Application,
) -> dict[str, HypotheseEffective]:
    """Applique au dossier les valeurs choisies, téléchargées à nouveau à la source (jamais
    reprises du navigateur) ; chacune devient une hypothèse du dossier avec sa source."""
    p = _propositions(request, session, parametres, dossier_id)
    retenues = {x.cle: x for x in p.propositions if x.cle in corps.cles}
    indisponibles = [
        c for c in corps.cles if c not in retenues or retenues[c].valeur_proposee is None
    ]
    if indisponibles:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Valeur indisponible à la source pour : " + ", ".join(indisponibles) + ".",
        )
    for x in retenues.values():
        service.surcharger_hypothese(
            session,
            parametres,
            dossier_id,
            x.cle,
            valeur=x.valeur_proposee,
            source=f"{x.source} — téléchargé le {date.today():%d/%m/%Y}",
            date_source=x.date_source,
        )
    return hypotheses_effectives(parametres, depot_dossiers.lire(session, dossier_id))

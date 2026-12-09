"""Routes du moteur de méthodes : catalogue, sélection, préréglages, résultats (SPEC §9)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.api.deps import ParametresDep, SessionDep
from app.core.types import Modele
from app.methodes.import_csv import ResultatImportCsv, importer_comparables, importer_transactions
from app.methodes.marche_wallon import ReperesMarcheWallon, reperes_marche_wallon
from app.methodes.moteur import Evaluation, contexte, evaluation_dossier
from app.methodes.presets import LIBELLES, Prereglage
from app.methodes.secteurs import Referentiel, referentiel_secteurs
from app.methodes.valeurs_marche import SaisieValeurMarche, ValeursMarche, appliquer, valeurs_marche
from app.models.dossier import MethodeConfig
from app.ratios.analyse import analyser
from app.services import depot_dossiers
from app.services import methodes as service
from app.services.depot_dossiers import DossierIntrouvableError
from app.services.methodes import SelectionInvalideError

router = APIRouter(tags=["methodes"])


class Selection(Modele):
    configs: list[MethodeConfig]
    prereglage: Prereglage | None = None


class ChoixPrereglage(Modele):
    prereglage: Prereglage


class PrereglageSortie(Modele):
    id: Prereglage
    libelle: str


def _evaluation(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> Evaluation:
    try:
        dossier = depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return evaluation_dossier(dossier, analyser(dossier, parametres))


class SaisiesValeursMarche(Modele):
    saisies: list[SaisieValeurMarche]


def _valeurs_marche(
    session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> tuple[ValeursMarche, Evaluation]:
    try:
        dossier = depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    analyse = analyser(dossier, parametres)
    ev = evaluation_dossier(dossier, analyse)
    vm = valeurs_marche(
        contexte(dossier, analyse), ev.configs, analyse.patrimoine.methode_patrimoniale_retenue
    )
    return vm, ev


@router.get("/dossiers/{dossier_id}/valeurs-marche", response_model=ValeursMarche)
def lire_valeurs_marche(
    session: SessionDep, parametres: ParametresDep, dossier_id: int
) -> ValeursMarche:
    """Immobilier, matériel et mobilier : valeur comptable et valeur de marché retenue (M2)."""
    return _valeurs_marche(session, parametres, dossier_id)[0]


@router.put("/dossiers/{dossier_id}/valeurs-marche", response_model=ValeursMarche)
def enregistrer_valeurs_marche(
    session: SessionDep, parametres: ParametresDep, dossier_id: int, corps: SaisiesValeursMarche
) -> ValeursMarche:
    """Valeurs de marché saisies : valeur corrigée des postes de l'actif net corrigé (M2). Une
    sélection seulement proposée est enregistrée telle quelle avec ces valeurs."""
    try:
        d = depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    analyse = analyser(d, parametres)
    ev = evaluation_dossier(d, analyse)
    configs = appliquer(contexte(d, analyse), ev.configs, corps.saisies)
    try:
        service.enregistrer(session, dossier_id, configs, ev.prereglage)
    except SelectionInvalideError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return _valeurs_marche(session, parametres, dossier_id)[0]


@router.get("/dossiers/{dossier_id}/evaluation", response_model=Evaluation)
def evaluation(session: SessionDep, parametres: ParametresDep, dossier_id: int) -> Evaluation:
    return _evaluation(session, parametres, dossier_id)


@router.put("/dossiers/{dossier_id}/methodes", response_model=Evaluation)
def enregistrer(
    session: SessionDep, parametres: ParametresDep, dossier_id: int, selection: Selection
) -> Evaluation:
    """Enregistre la sélection (instances, activation, poids, paramètres, justifications)."""
    try:
        service.enregistrer(session, dossier_id, selection.configs, selection.prereglage)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except SelectionInvalideError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return _evaluation(session, parametres, dossier_id)


@router.post("/dossiers/{dossier_id}/methodes/prereglage", response_model=Evaluation)
def prereglage(
    session: SessionDep, parametres: ParametresDep, dossier_id: int, choix: ChoixPrereglage
) -> Evaluation:
    """Remplace la sélection par celle du préréglage (paramètres par défaut)."""
    try:
        dossier = depot_dossiers.lire(session, dossier_id)
    except DossierIntrouvableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    service.appliquer_prereglage(session, dossier, analyser(dossier, parametres), choix.prereglage)
    return _evaluation(session, parametres, dossier_id)


@router.get("/referentiel/prereglages", response_model=list[PrereglageSortie])
def prereglages() -> list[PrereglageSortie]:
    return [PrereglageSortie(id=p, libelle=LIBELLES[p]) for p in Prereglage]


@router.get("/referentiel/secteurs", response_model=Referentiel)
def secteurs() -> Referentiel:
    return referentiel_secteurs()


@router.get("/referentiel/marche-wallon", response_model=ReperesMarcheWallon)
def marche_wallon() -> ReperesMarcheWallon:
    """Repères de transmission de PME wallonnes (Wallonie Entreprendre, 2024)."""
    return reperes_marche_wallon()


@router.post("/methodes/{methode_id}/import-csv", response_model=ResultatImportCsv)
async def importer_csv(
    methode_id: str,
    fichier: Annotated[UploadFile, File(description="CSV de comparables ou de transactions")],
) -> ResultatImportCsv:
    """Lit un CSV de comparables (M5) ou de transactions (M6) ; rien n'est enregistré."""
    lecteurs = {"M5": importer_comparables, "M6": importer_transactions}
    if methode_id not in lecteurs:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Import CSV disponible pour M5 et M6.")
    return lecteurs[methode_id](await fichier.read())

"""Routes en lecture seule : paramètres par défaut, référentiel des codes BNB, méthodes, état."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.deps import ParametresDep
from app.core.parametres import JeuParametres
from app.core.types import Modele
from app.extraction.mapping_codes import referentiel
from app.methodes import registry

router = APIRouter(tags=["referentiels"])


class Sante(Modele):
    statut: str
    version_parametres: str
    llm_disponible: bool
    nombre_codes_bnb: int
    nombre_methodes: int


class CodeBNBSortie(Modele):
    code: str
    libelle: str
    section: str
    schemas: list[str]
    statut: str
    preuve: str


class MethodeSortie(Modele):
    id: str
    nom: str
    famille: str
    description: str
    dependances: list[str]


@router.get("/health", response_model=Sante)
def sante(request: Request, parametres: ParametresDep) -> Sante:
    return Sante(
        statut="ok",
        version_parametres=parametres.version,
        llm_disponible=request.app.state.settings.llm_disponible,
        nombre_codes_bnb=len(referentiel()),
        nombre_methodes=len(registry.methodes()),
    )


@router.get("/parametres", response_model=JeuParametres)
def parametres_defaut(parametres: ParametresDep) -> JeuParametres:
    return parametres


@router.get("/referentiel/codes", response_model=list[CodeBNBSortie])
def codes_bnb() -> list[CodeBNBSortie]:
    return [
        CodeBNBSortie(
            code=c.code,
            libelle=c.libelle,
            section=c.section,
            schemas=sorted(s.value for s in c.schemas),
            statut=c.statut.value,
            preuve=c.preuve,
        )
        for c in referentiel().values()
    ]


@router.get("/methodes", response_model=list[MethodeSortie])
def methodes() -> list[MethodeSortie]:
    return [
        MethodeSortie(
            id=m.id,
            nom=m.nom,
            famille=m.famille,
            description=m.description,
            dependances=list(m.dependances),
        )
        for m in sorted(registry.methodes().values(), key=lambda m: int(m.id[1:]))
    ]

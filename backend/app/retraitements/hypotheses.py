"""Hypothèses effectives d'un dossier : défauts du YAML, remplacés par les surcharges du dossier."""

from __future__ import annotations

from decimal import Decimal

from app.core.parametres import JeuParametres
from app.core.types import Modele, MontantOpt
from app.models.dossier import Dossier


class HypotheseEffective(Modele):
    cle: str
    valeur: MontantOpt
    source: str
    surchargee: bool
    a_verifier: bool


def hypotheses_effectives(jeu: JeuParametres, dossier: Dossier) -> dict[str, HypotheseEffective]:
    resultat = {
        cle: HypotheseEffective(
            cle=cle, valeur=p.valeur, source=p.source, surchargee=False, a_verifier=p.a_verifier
        )
        for cle, p in jeu.parametres.items()
    }
    for cle, h in dossier.hypotheses.items():
        resultat[cle] = HypotheseEffective(
            cle=cle, valeur=h.valeur, source=h.source, surchargee=True, a_verifier=False
        )
    return resultat


def valeur(
    hyp: dict[str, HypotheseEffective], cle: str, defaut: Decimal | None = None
) -> Decimal | None:
    h = hyp.get(cle)
    return h.valeur if h is not None and h.valeur is not None else defaut

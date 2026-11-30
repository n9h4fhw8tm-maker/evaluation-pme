"""Préréglages de sélection des méthodes (SPEC §9.2, poids validés en phase 0 — Q7).

Les identifiants d'instance permettent d'activer deux fois la même méthode (M2 continuité et
liquidation). Les poids sont des fractions ; la synthèse les renormalise sur les méthodes actives.
Le contenu sera branché sur le moteur en phase 4.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum

from app.models.dossier import ObjetEvaluation, ProfilSociete


class Prereglage(StrEnum):
    HOLDING_IMMOBILIERE = "holding_immobiliere"
    PME_OPERATIONNELLE = "pme_operationnelle"
    CROISSANCE = "croissance"
    DIFFICULTE = "difficulte"
    MINORITAIRE = "minoritaire"
    PERSONNALISE = "personnalise"


D = Decimal

#: préréglage → {instance: (methode_id, poids)}
PREREGLAGES: dict[Prereglage, dict[str, tuple[str, Decimal]]] = {
    Prereglage.HOLDING_IMMOBILIERE: {
        "M2-continuite": ("M2", D("0.70")),
        "M3": ("M3", D("0.30")),
        "M1": ("M1", D("0")),  # référence affichée, hors pondération
    },
    Prereglage.PME_OPERATIONNELLE: {
        "M4": ("M4", D("0.40")),
        "M5": ("M5", D("0.15")),
        "M6": ("M6", D("0.15")),
        "M3": ("M3", D("0.15")),
        "M2-continuite": ("M2", D("0.15")),
    },
    Prereglage.CROISSANCE: {
        "M4": ("M4", D("0.60")),
        "M5": ("M5", D("0.25")),
        "M6": ("M6", D("0.15")),
    },
    Prereglage.DIFFICULTE: {
        "M2-liquidation": ("M2", D("0.70")),
        "M2-continuite": ("M2", D("0.30")),
    },
    Prereglage.MINORITAIRE: {
        "M10": ("M10", D("0.40")),
        "M3": ("M3", D("0.30")),
        "M4": ("M4", D("0.30")),
    },
    Prereglage.PERSONNALISE: {},
}


def prereglage_propose(profil: ProfilSociete | None, objet: ObjetEvaluation | None) -> Prereglage:
    """Préréglage proposé automatiquement à partir du profil et de l'objet du dossier."""
    if objet is ObjetEvaluation.MINORITAIRE:
        return Prereglage.MINORITAIRE
    correspondance = {
        ProfilSociete.HOLDING: Prereglage.HOLDING_IMMOBILIERE,
        ProfilSociete.IMMOBILIERE: Prereglage.HOLDING_IMMOBILIERE,
        ProfilSociete.PME_OPERATIONNELLE: Prereglage.PME_OPERATIONNELLE,
        ProfilSociete.CROISSANCE: Prereglage.CROISSANCE,
        ProfilSociete.DIFFICULTE: Prereglage.DIFFICULTE,
    }
    return (
        correspondance.get(profil, Prereglage.PERSONNALISE) if profil else Prereglage.PERSONNALISE
    )

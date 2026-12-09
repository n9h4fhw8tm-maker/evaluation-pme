"""Préréglages de sélection des méthodes (SPEC §9.2, poids validés en phase 0 — Q7).

Les identifiants d'instance permettent d'activer deux fois la même méthode (M2 continuité et
liquidation). Les poids sont des fractions ; le moteur les renormalise sur les méthodes actives
chiffrées. Une méthode du préréglage non encore livrée serait ignorée (toutes le sont en phase 5).
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from app.models.dossier import MethodeConfig, ObjetEvaluation, ProfilSociete

if TYPE_CHECKING:
    from app.methodes.base import ContexteMethode


class Prereglage(StrEnum):
    PATRIMONIAL = "patrimonial"
    HOLDING_IMMOBILIERE = "holding_immobiliere"
    PME_OPERATIONNELLE = "pme_operationnelle"
    CROISSANCE = "croissance"
    DIFFICULTE = "difficulte"
    MINORITAIRE = "minoritaire"
    PERSONNALISE = "personnalise"


D = Decimal

LIBELLES = {
    Prereglage.PATRIMONIAL: "Évaluation patrimoniale (patrimoine important)",
    Prereglage.HOLDING_IMMOBILIERE: "Holding / immobilière",
    Prereglage.PME_OPERATIONNELLE: "PME opérationnelle",
    Prereglage.CROISSANCE: "Croissance",
    Prereglage.DIFFICULTE: "Difficulté / liquidation",
    Prereglage.MINORITAIRE: "Minoritaire",
    Prereglage.PERSONNALISE: "Personnalisé",
}

#: méthodes du catalogue non encore livrées (cartes grisées) : toutes livrées en phase 5
METHODES_A_VENIR: dict[str, tuple[str, str, str]] = {}

#: préréglage → {instance: (methode_id, poids)}
PREREGLAGES: dict[Prereglage, dict[str, tuple[str, Decimal]]] = {
    # patrimoine important (phase 16) : actif net corrigé seul ; ANC comptable et forfait
    # fiscal art. 102 affichés pour comparaison, hors pondération
    Prereglage.PATRIMONIAL: {
        "M2-continuite": ("M2", D("1")),
        "M1": ("M1", D("0")),
        "M11": ("M11", D("0")),
    },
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


#: motifs d'exclusion propres au préréglage patrimonial (repris dans le rapport)
EXCLUSIONS: dict[Prereglage, dict[str, str]] = {
    Prereglage.PATRIMONIAL: {
        "M4": "La valeur repose avant tout sur le patrimoine ; les flux futurs d'une PME "
        "dépendent fortement de son dirigeant et les projections seraient peu fiables.",
        "M5": "Société à patrimoine important : des multiples de résultats ne traduisent pas "
        "la valeur des actifs détenus.",
        "M6": "Société à patrimoine important : des multiples de transactions ne traduisent "
        "pas la valeur des actifs détenus.",
    }
}


def prereglage_propose(
    profil: ProfilSociete | None, objet: ObjetEvaluation | None, patrimonial: bool = False
) -> Prereglage:
    """Préréglage proposé à partir de l'objet, du profil du dossier et, à défaut de profil, de
    la détection d'un patrimoine important (phase 16)."""
    if objet is ObjetEvaluation.MINORITAIRE:
        return Prereglage.MINORITAIRE
    if profil is None and patrimonial:
        return Prereglage.PATRIMONIAL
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


def configs_prereglage(prereglage: Prereglage, ctx: ContexteMethode) -> list[MethodeConfig]:
    """Configuration complète issue d'un préréglage : méthodes du préréglage actives avec leurs
    poids ; toutes les autres méthodes livrées inactives, avec une justification préremplie."""
    from app.methodes import registry  # noqa: PLC0415 — évite l'import circulaire

    registry.decouvrir()
    connues = registry.methodes()
    contenu = {i: v for i, v in PREREGLAGES[prereglage].items() if v[0] in connues}
    configs: list[MethodeConfig] = []
    for instance, (mid, poids) in contenu.items():
        m = connues[mid]()
        configs.append(
            MethodeConfig(
                instance=instance,
                methode_id=mid,
                active=True,
                poids=poids,
                parametres=m.parametres_defaut(ctx, instance).model_dump(mode="json"),
            )
        )
    presentes = {c.methode_id for c in configs}
    for mid, cls in sorted(connues.items(), key=lambda x: int(x[0][1:])):
        if mid in presentes:
            continue
        m = cls()
        instance = f"{mid}-continuite" if mid == "M2" else mid
        configs.append(
            MethodeConfig(
                instance=instance,
                methode_id=mid,
                active=False,
                parametres=m.parametres_defaut(ctx, instance).model_dump(mode="json"),
                justification_exclusion=(
                    f"Non retenue par le préréglage « {LIBELLES[prereglage]} » — "
                    + EXCLUSIONS.get(prereglage, {}).get(mid, m.pertinence(ctx).raison)
                ),
            )
        )
    return configs

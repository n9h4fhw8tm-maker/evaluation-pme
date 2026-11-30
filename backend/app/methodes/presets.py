"""Préréglages de sélection des méthodes (SPEC §9.2, poids validés en phase 0 — Q7).

Les identifiants d'instance permettent d'activer deux fois la même méthode (M2 continuité et
liquidation). Les poids sont des fractions ; le moteur les renormalise sur les méthodes actives
chiffrées. Une méthode du préréglage non encore livrée (M5, M6, M10 : phase 5) est ignorée.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from app.models.dossier import MethodeConfig, ObjetEvaluation, ProfilSociete

if TYPE_CHECKING:
    from app.methodes.base import ContexteMethode


class Prereglage(StrEnum):
    HOLDING_IMMOBILIERE = "holding_immobiliere"
    PME_OPERATIONNELLE = "pme_operationnelle"
    CROISSANCE = "croissance"
    DIFFICULTE = "difficulte"
    MINORITAIRE = "minoritaire"
    PERSONNALISE = "personnalise"


D = Decimal

LIBELLES = {
    Prereglage.HOLDING_IMMOBILIERE: "Holding / immobilière",
    Prereglage.PME_OPERATIONNELLE: "PME opérationnelle",
    Prereglage.CROISSANCE: "Croissance",
    Prereglage.DIFFICULTE: "Difficulté / liquidation",
    Prereglage.MINORITAIRE: "Minoritaire",
    Prereglage.PERSONNALISE: "Personnalisé",
}

#: méthodes du catalogue SPEC §9.3 non encore livrées (cartes grisées « phase 5 »)
METHODES_A_VENIR: dict[str, tuple[str, str, str]] = {
    "M5": (
        "Multiples de sociétés cotées",
        "marche",
        "EV/CA, EV/EBITDA, EV/EBIT, P/E de pairs cotés, décotes de taille et d'illiquidité.",
    ),
    "M6": (
        "Multiples de transactions",
        "marche",
        "Multiples de transactions comparables (prime de contrôle incluse).",
    ),
    "M7": (
        "Méthode des praticiens",
        "mixte",
        "Moyenne pondérée de l'ANCC et de la valeur de rendement.",
    ),
    "M8": ("Rente de goodwill", "mixte", "ANCC + valeur actualisée des superprofits."),
    "M9": (
        "Capacité de reprise (LBO)",
        "acheteur",
        "Prix finançable par la dette d'acquisition et l'apport du repreneur.",
    ),
    "M10": (
        "Actualisation des dividendes",
        "rendement",
        "Valeur des dividendes futurs, pour les minoritaires.",
    ),
}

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
                    f"{m.pertinence(ctx).raison}"
                ),
            )
        )
    return configs

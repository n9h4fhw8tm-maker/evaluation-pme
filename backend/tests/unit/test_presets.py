from decimal import Decimal

import pytest

from app.methodes.presets import PREREGLAGES, Prereglage, prereglage_propose
from app.models.dossier import ObjetEvaluation, ProfilSociete


@pytest.mark.parametrize("prereglage", [p for p in Prereglage if PREREGLAGES[p]])
def test_poids_somment_a_un(prereglage: Prereglage) -> None:
    assert sum(p for _, p in PREREGLAGES[prereglage].values()) == Decimal(1)


def test_familles_multiples_et_double_m2() -> None:
    difficulte = PREREGLAGES[Prereglage.DIFFICULTE]
    assert {m for m, _ in difficulte.values()} == {"M2"}
    assert set(difficulte) == {"M2-liquidation", "M2-continuite"}


@pytest.mark.parametrize(
    ("profil", "objet", "attendu"),
    [
        (ProfilSociete.HOLDING, None, Prereglage.HOLDING_IMMOBILIERE),
        (ProfilSociete.IMMOBILIERE, ObjetEvaluation.CESSION_100, Prereglage.HOLDING_IMMOBILIERE),
        (ProfilSociete.PME_OPERATIONNELLE, None, Prereglage.PME_OPERATIONNELLE),
        (ProfilSociete.CROISSANCE, None, Prereglage.CROISSANCE),
        (ProfilSociete.DIFFICULTE, None, Prereglage.DIFFICULTE),
        (ProfilSociete.PME_OPERATIONNELLE, ObjetEvaluation.MINORITAIRE, Prereglage.MINORITAIRE),
        (None, None, Prereglage.PERSONNALISE),
    ],
)
def test_prereglage_propose(
    profil: ProfilSociete | None, objet: ObjetEvaluation | None, attendu: Prereglage
) -> None:
    assert prereglage_propose(profil, objet) is attendu

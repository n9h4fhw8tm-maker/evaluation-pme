"""Passage valeur d'entreprise → titres (phase 15) : trésorerie minimale, dettes assimilées
proposées, décisions de l'analyste. Données fictives, résultats calculés à la main."""

from __future__ import annotations

from decimal import Decimal

from app.models.dossier import DecisionPont, ParametresPont
from app.ratios.analyse import analyser
from app.retraitements.normalisation import SyntheseNormative
from tests.unit.test_analyse import COMPTES_2024, COMPTES_2025
from tests.unit.test_methodes import PARAMETRES, ctx_de

D = Decimal
# 2025 : 178/9 = 40 (prêt d'associé), 450/3 = 12 (dont impôts), 454/9 = 18
AVEC_DETTES = COMPTES_2025 | {"178/9": 40, "450/3": 12, "454/9": 18}


def _normatif(jours: int, exercices: list[dict[str, int]] | None = None) -> SyntheseNormative:
    n = ctx_de(exercices or [COMPTES_2024, COMPTES_2025], jours_tresorerie=jours).analyse.normatif
    assert n is not None
    return n


def test_tresorerie_minimale() -> None:
    n = _normatif(30)
    t = n.tresorerie_minimale
    assert t is not None
    # activité (marge brute, CA non publié) 500 − EBITDA (115 + 50 + 10) 175 = 325 de charges
    # décaissées ; 30 ÷ 365 × 325 = 26,71 € (trésorerie 200 suffisante)
    assert t.valeur == D(30) / D(365) * D(325)
    assert "achats non compris" in " ".join(t.notes)
    # dette nette ajustée = dette financière nette 100 + 26,71 + dettes assimilées 40
    assert n.dette_nette_ajustee is not None
    assert n.dette_nette_ajustee.valeur == D(100) + t.valeur + D(40)
    # plafonnée à la trésorerie disponible
    pauvre = _normatif(365, [COMPTES_2024, COMPTES_2025 | {"54/58": 10, "20/58": 710}])
    assert pauvre.tresorerie_minimale is not None
    assert pauvre.tresorerie_minimale.valeur == D(10)
    # 0 jour : aucune trésorerie minimale
    assert _normatif(0).tresorerie_minimale is None


def test_propositions_et_decisions() -> None:
    n = _normatif(0, [COMPTES_2024, AVEC_DETTES])
    props = {p.id: p for p in n.propositions_pont}
    assert set(props) == {
        "autres_dettes_long_terme",
        "impots_resultat_dus",
        "pecules_vacances",
        "comptes_courants_crediteurs",
    }
    assert props["autres_dettes_long_terme"].montant_propose == D(40)
    assert props["impots_resultat_dus"].montant_propose == D(12)  # min(450/3 = 12 ; 67/77 = 25)
    assert props["pecules_vacances"].montant_propose is None  # à saisir (compte 456)
    assert all(p.statut == "a_verifier" for p in props.values())
    base = n.dette_nette_ajustee.valeur if n.dette_nette_ajustee else None
    assert base == D(100) + D(40)  # rien n'est inclus sans décision

    ctx = ctx_de([COMPTES_2024, AVEC_DETTES])
    dossier = ctx.dossier.model_copy(
        update={
            "pont_titres": ParametresPont(
                jours_tresorerie_minimale=D(0),
                decisions={
                    "autres_dettes_long_terme": DecisionPont(statut="inclus", justification="prêt"),
                    "pecules_vacances": DecisionPont(
                        statut="inclus", montant=D(7), justification="balance, compte 456"
                    ),
                    "impots_resultat_dus": DecisionPont(statut="ecarte", justification="payés"),
                },
            )
        }
    )
    n2 = analyser(dossier, PARAMETRES).normatif
    assert n2 is not None and n2.dette_nette_ajustee is not None
    props2 = {p.id: p for p in n2.propositions_pont}
    assert props2["autres_dettes_long_terme"].montant_retenu == D(40)
    assert props2["pecules_vacances"].montant_retenu == D(7)
    assert props2["impots_resultat_dus"].statut == "ecarte"
    assert props2["impots_resultat_dus"].montant_retenu is None
    # 100 + dettes assimilées automatiques 40 + 40 (178/9) + 7 (pécules)
    assert n2.dette_nette_ajustee.valeur == D(187)

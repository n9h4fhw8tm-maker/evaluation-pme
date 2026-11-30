"""Modèles de risque de défaillance (SPEC §8), avec code couleur feu tricolore.

1. Modèle belge Ooghe-Verbaere 1982, version « générale » (une seule fonction pour 1 à 3 ans
   avant faillite), coefficients non standardisés publiés dans :
   H. Ooghe, C. Spaenjers, P. Vandermoere, « Business failure prediction: simple-intuitive
   models versus statistical models », Vlerick Leuven Gent Working Paper 2005/22, annexe 6 ;
   seuils de classement validés dans le même document (tables 12 et 13) :
   0,1904 (un an avant faillite) et 0,3939 (trois ans). Un score plus élevé = plus sain.
   Copie : reference/defaillance/vlerick_2005_22_ooghe_spaenjers_vandermoere.pdf.
   Choix (décision Q5) : le modèle Ooghe-Joos-De Vos 1991 n'est pas utilisable, ses
   coefficients n'étant pas publiés (licence exclusive Graydon, même source, annexe 6).
2. Altman Z'' (sociétés non industrielles / non cotées) : coefficients d'E. Altman,
   « Predicting financial distress of companies: revisiting the Z-score and ZETA models »,
   2000 (reference/defaillance/altman2000.pdf) ; zones 1,10 / 2,60 issues de sources
   secondaires (à vérifier). Complément, conçu sur des sociétés américaines.
"""

from __future__ import annotations

from decimal import Decimal

from app.core.comptes import Calcul, ComptesExercice
from app.models.dossier import Schema
from app.ratios.base import ContexteRatio, FamilleRatio, ratio

SOURCE_OV82 = (
    "Ooghe & Verbaere (1982), modèle général, coefficients et seuils : Ooghe, "
    "Spaenjers & Vandermoere, Vlerick WP 2005/22, annexe 6 et tables 12-13"
)
SOURCE_ALTMAN = (
    "Altman (2000), Revisiting the Z-score and ZETA models (coefficients) ; zones "
    "1,10 / 2,60 : sources secondaires, à vérifier"
)

OV82 = {
    "constante": Decimal("0.2324"),
    "x1": Decimal("4.3178"),
    "x2": Decimal("-11.6782"),
    "x3": Decimal("3.1676"),
    "x4": Decimal("-1.6200"),
    "x5": Decimal("-0.8353"),
}
SEUIL_OV82_1AN = Decimal("0.1904")
SEUIL_OV82_3ANS = Decimal("0.3939")
ALTMAN = {
    "x1": Decimal("6.56"),
    "x2": Decimal("3.26"),
    "x3": Decimal("6.72"),
    "x4": Decimal("1.05"),
}


def _variables(
    ce: ComptesExercice, definitions: dict[str, tuple[list[tuple[int, str]], list[tuple[int, str]]]]
) -> tuple[dict[str, Decimal | None], list[str]]:
    valeurs: dict[str, Decimal | None] = {}
    notes: list[str] = []
    for nom, (num, den) in definitions.items():
        n, d = ce.somme(num), ce.somme(den)
        notes.extend(n.notes + d.notes)
        valeurs[nom] = None if n.valeur is None or not d.valeur else n.valeur / d.valeur
    return valeurs, list(dict.fromkeys(notes))


def _score(
    constante: Decimal,
    coef: dict[str, Decimal],
    valeurs: dict[str, Decimal | None],
    formule: str,
    notes: list[str],
) -> Calcul:
    if any(v is None for v in valeurs.values()):
        manquantes = [k for k, v in valeurs.items() if v is None]
        return Calcul(
            valeur=None,
            formule=formule,
            entrees=valeurs,
            notes=[*notes, f"variables non calculables : {', '.join(manquantes)}"],
        )
    total = constante + sum((coef[k] * v for k, v in valeurs.items() if v is not None), Decimal(0))
    return Calcul(valeur=total, formule=formule, entrees=valeurs, notes=notes)


@ratio(
    id="ooghe_verbaere",
    libelle="Score de défaillance Ooghe-Verbaere (1982)",
    famille=FamilleRatio.DEFAILLANCE,
    formule="0,2324 + 4,3178·X1 − 11,6782·X2 + 3,1676·X3 − 1,6200·X4 − 0,8353·X5",
    codes=(
        "13",
        "14",
        "10/49",
        "9072",
        "9076",
        "42/48",
        "492/3",
        "54/58",
        "29/58",
        "29",
        "3",
        "40/41",
        "490/1",
        "430/8",
    ),
    interpretation="Modèle belge de prédiction de faillite. Rouge < 0,1904 (profil proche des "
    "faillites à un an), orange jusqu'à 0,3939, vert au-delà.",
    source=SOURCE_OV82,
    unite="score",
    sens="haut",
    bon="0.3939",
    alerte="0.1904",
    seuil="< 0,1904 risque élevé ; 0,1904–0,3939 vigilance ; ≥ 0,3939 sain",
)
def ooghe_verbaere(x: ContexteRatio) -> Calcul:
    """Ooghe-Verbaere 1982, modèle général (1 à 3 ans avant faillite).

    X1 = (13 + 14) ÷ 10/49 (réserves et résultat reporté ; |140| − |141| = code 14)
    X2 = (9072 + 9076) ÷ (42/48 + 492/3) (dettes fiscales et ONSS échues)
    X3 = 54/58 ÷ (29/58 − 29) (disponible / actifs circulants restreints)
    X4 = (32 + 33 + 37) ÷ (3 + 40/41 + 490/1) en complet ; 3 ÷ (3 + 40/41 + 490/1) sinon
    X5 = 430/8 ÷ (42/48 + 492/3) (le document publie « |429/3| », coquille pour 492/3)
    Source : Ooghe, Spaenjers & Vandermoere, Vlerick WP 2005/22, annexe 6.
    """
    complet = x.ce.schema == Schema.COMPLET
    stocks = [(1, "32"), (1, "33"), (1, "37")] if complet else [(1, "3")]
    courants = [(1, "3"), (1, "40/41"), (1, "490/1")]
    dettes_ct = [(1, "42/48"), (1, "492/3")]
    valeurs, notes = _variables(
        x.ce,
        {
            "X1": ([(1, "13"), (1, "14")], [(1, "10/49")]),
            "X2": ([(1, "9072"), (1, "9076")], dettes_ct),
            "X3": ([(1, "54/58")], [(1, "29/58"), (-1, "29")]),
            "X4": (stocks, courants),
            "X5": ([(1, "430/8")], dettes_ct),
        },
    )
    if x.ce.exercice.comparatif:
        notes.append("exercice reconstitué depuis un comparatif : annexe (9072, 9076) absente")
    coefficients = {f"X{i}": OV82[f"x{i}"] for i in range(1, 6)}
    return _score(
        OV82["constante"],
        coefficients,
        valeurs,
        "0,2324 + 4,3178·X1 − 11,6782·X2 + 3,1676·X3 − 1,6200·X4 − 0,8353·X5",
        notes,
    )


@ratio(
    id="altman_z2",
    libelle="Altman Z'' (non industriel)",
    famille=FamilleRatio.DEFAILLANCE,
    formule="6,56·X1 + 3,26·X2 + 6,72·X3 + 1,05·X4",
    codes=("29/58", "29", "42/48", "13", "14", "9901", "10/15", "16", "17/49", "20/58"),
    interpretation="Complément international. Rouge < 1,10 ; orange 1,10–2,60 ; vert > 2,60.",
    source=SOURCE_ALTMAN,
    unite="score",
    sens="haut",
    bon="2.60",
    alerte="1.10",
)
def altman_z2(x: ContexteRatio) -> Calcul:
    """Altman Z'' = 6,56·X1 + 3,26·X2 + 6,72·X3 + 1,05·X4.

    X1 = (29/58 − 29 − 42/48) ÷ 20/58 (fonds de roulement / actif)
    X2 = (13 + 14) ÷ 20/58 (bénéfices mis en réserve / actif)
    X3 = 9901 ÷ 20/58 (EBIT / actif ; annualisé si besoin)
    X4 = 10/15 ÷ (16 + 17/49) (fonds propres comptables / dettes)
    Source : Altman (2000).
    """
    valeurs, notes = _variables(
        x.ce,
        {
            "X1": ([(1, "29/58"), (-1, "29"), (-1, "42/48")], [(1, "20/58")]),
            "X2": ([(1, "13"), (1, "14")], [(1, "20/58")]),
            "X3": ([(1, "9901")], [(1, "20/58")]),
            "X4": ([(1, "10/15")], [(1, "16"), (1, "17/49")]),
        },
    )
    return _score(
        Decimal(0),
        {"X1": ALTMAN["x1"], "X2": ALTMAN["x2"], "X3": ALTMAN["x3"], "X4": ALTMAN["x4"]},
        valeurs,
        "6,56·X1 + 3,26·X2 + 6,72·X3 + 1,05·X4",
        notes,
    )

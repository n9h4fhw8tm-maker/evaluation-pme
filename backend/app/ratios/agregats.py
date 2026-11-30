"""Agrégats d'analyse calculés à partir des rubriques BNB d'un exercice.

Chaque agrégat est un `Calcul` (valeur, formule en codes, entrées, notes). Définitions retenues
(décisions de la phase 3, voir CLAUDE.md « Faits métier ») :

| Agrégat | Complet | Abrégé / micro |
|---|---|---|
| chiffre_affaires | 70 | 70 (mention facultative : souvent inconnu) |
| marge_brute | 70 + 71 + 72 + 74 + 76A − 60 − 61 | 9900 (qui inclut 76A) |
| marge_brute_recurrente / valeur_ajoutee | marge brute − 76A | 9900 − 76A |
| ebitda | 9901 + 630 + 631/4 + 635/8 | idem |
| ebitda_recurrent | ebitda − 76A + 66A | idem |
| ebit / ebit_recurrent | 9901 / 9901 − 76A + 66A | idem |
| resultat_financier_recurrent | 75 − 65 | idem |
| charges_interets | 650 | 65 (approximation : toutes charges financières récurrentes) |
| caf | 9904 + 630 + 631/4 + 635/8 + 680 − 780 | idem |
| dettes_financieres | 170/4 + 42 + 43 | idem (42 peut inclure des dettes non financières) |
| tresorerie | 50/53 + 54/58 | idem |
| bfr_exploitation | 3 + 40 − 44 − 46 − 45 | idem |
| capex | Σ 8021…8025 + Σ 8161…8166 | 8029 + 8169 |
| valeur_brute_corporelle | Σ 8191…8196 | 8199 |
| amortissements_cumules_corporels | Σ 8321…8326 | 8329 |
| etp | 9087, sinon 1003 (bilan social) | idem (pas de 9087 en micro) |
"""

from __future__ import annotations

from app.core.comptes import Calcul, ComptesExercice
from app.models.dossier import Schema

CAPEX_COMPLET = (
    "8021",
    "8022",
    "8023",
    "8024",
    "8025",
    "8161",
    "8162",
    "8163",
    "8164",
    "8165",
    "8166",
)
BRUT_COMPLET = ("8191", "8192", "8193", "8194", "8195", "8196")
AMORT_COMPLET = ("8321", "8322", "8323", "8324", "8325", "8326")


def _plus(*codes: str) -> list[tuple[int, str]]:
    return [(1, c) for c in codes]


def calculer_agregats(ce: ComptesExercice) -> dict[str, Calcul]:
    complet = ce.schema == Schema.COMPLET
    a: dict[str, Calcul] = {}
    a["chiffre_affaires"] = ce.somme(_plus("70"), "70")
    if complet:
        a["marge_brute"] = ce.somme(
            [(1, "70"), (1, "71"), (1, "72"), (1, "74"), (1, "76A"), (-1, "60"), (-1, "61")]
        )
    else:
        a["marge_brute"] = ce.somme(_plus("9900"), "9900")
    a["marge_brute_recurrente"] = _combiner(
        a["marge_brute"], ce.somme(_plus("76A")), -1, f"({a['marge_brute'].formule}) − 76A"
    )
    a["valeur_ajoutee"] = a["marge_brute_recurrente"].model_copy(
        update={
            "notes": [
                *a["marge_brute_recurrente"].notes,
                "valeur ajoutée assimilée à la marge brute hors non récurrent",
            ]
        }
    )
    a["base_activite"] = (
        a["chiffre_affaires"]
        if a["chiffre_affaires"].valeur is not None
        else a["marge_brute"].model_copy(
            update={
                "notes": [
                    *a["marge_brute"].notes,
                    "chiffre d'affaires non publié : bascule sur la marge brute",
                ]
            }
        )
    )
    a["ebitda"] = ce.somme(_plus("9901", "630", "631/4", "635/8"))
    a["ebitda_recurrent"] = ce.somme(
        [(1, "9901"), (1, "630"), (1, "631/4"), (1, "635/8"), (-1, "76A"), (1, "66A")]
    )
    a["ebit"] = ce.somme(_plus("9901"), "9901")
    a["ebit_recurrent"] = ce.somme([(1, "9901"), (-1, "76A"), (1, "66A")])
    a["amortissements"] = ce.somme(_plus("630"), "630")
    a["resultat_financier_recurrent"] = ce.somme([(1, "75"), (-1, "65")])
    if complet:
        a["charges_interets"] = ce.somme(_plus("650"), "650")
    else:
        c = ce.somme(_plus("65"), "65")
        c.notes.append("650 non publié en abrégé / micro : charges financières récurrentes (65)")
        a["charges_interets"] = c
    a["resultat_avant_impots"] = ce.somme(_plus("9903"), "9903")
    a["resultat_net"] = ce.somme(_plus("9904"), "9904")
    a["caf"] = ce.somme(
        [(1, "9904"), (1, "630"), (1, "631/4"), (1, "635/8"), (1, "680"), (-1, "780")]
    )
    a["caf"].notes.append("plus- et moins-values de cession non neutralisées")
    a["dividendes"] = ce.somme(_plus("694"), "694")
    a["benefice_distribue"] = ce.somme(_plus("694/7"), "694/7")
    a["capitaux_propres"] = ce.somme(_plus("10/15"), "10/15")
    a["total_bilan"] = ce.somme(_plus("20/58"), "20/58")
    a["dettes_financieres"] = ce.somme(_plus("170/4", "42", "43"))
    a["dettes_financieres"].notes.append(
        "42 peut inclure des dettes à plus d'un an non financières"
    )
    a["tresorerie"] = ce.somme(_plus("50/53", "54/58"))
    a["dette_financiere_nette"] = _combiner(
        a["dettes_financieres"], a["tresorerie"], -1, "(170/4 + 42 + 43) − (50/53 + 54/58)"
    )
    a["bfr_exploitation"] = ce.somme([(1, "3"), (1, "40"), (-1, "44"), (-1, "46"), (-1, "45")])
    a["capex"] = ce.somme(_plus(*CAPEX_COMPLET)) if complet else ce.somme(_plus("8029", "8169"))
    a["valeur_brute_corporelle"] = (
        ce.somme(_plus(*BRUT_COMPLET)) if complet else ce.somme(_plus("8199"), "8199")
    )
    a["amortissements_cumules_corporels"] = (
        ce.somme(_plus(*AMORT_COMPLET)) if complet else ce.somme(_plus("8329"), "8329")
    )
    code_etp = ce.premier_publie(("9087", "1003"))
    a["etp"] = (
        ce.somme(_plus(code_etp), code_etp)
        if code_etp
        else Calcul(valeur=None, formule="9087 ou 1003", notes=["effectif ETP non publié"])
    )
    return a


def _combiner(a: Calcul, b: Calcul, signe: int, formule: str) -> Calcul:
    valeur = None if a.valeur is None or b.valeur is None else a.valeur + signe * b.valeur
    return Calcul(
        valeur=valeur,
        formule=formule,
        entrees={**a.entrees, **b.entrees},
        notes=list(dict.fromkeys([*a.notes, *b.notes])),
    )

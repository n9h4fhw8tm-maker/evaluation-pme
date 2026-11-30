"""Génère les dépôts CSV fictifs du test de bout en bout (frontend/e2e/donnees/).

Société fictive (« Exemple Logistique SRL », BCE fictif à clé modulo 97 valide), modèle abrégé
SRL (m81-f), trois exercices 2023 à 2025 cohérents : identités du bilan et des résultats, et
variation des capitaux propres = résultat − dividendes. Aucune donnée réelle : ces fichiers sont
versionnés (contrairement à fixtures/).

Usage : backend/.venv/bin/python tools/generer_donnees_e2e.py
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

CIBLE = Path(__file__).resolve().parent.parent / "frontend" / "e2e" / "donnees"
BCE = "0123456749"
D = Decimal


def exercice(annee: int, marge_brute: int, reporte_debut: Decimal) -> tuple[dict[str, Decimal], Decimal]:
    mb = D(marge_brute)
    l: dict[str, Decimal] = {}
    l["9900"] = mb
    l["62"] = (mb * D("0.58")).quantize(D(1))
    l["630"] = D(80_000)
    l["640/8"] = D(20_000)
    l["9901"] = mb - l["62"] - l["630"] - l["640/8"]
    l["65/66B"] = D(15_000) - D(2_500) * (annee - 2023)
    l["9903"] = l["9901"] - l["65/66B"]
    l["67/77"] = (l["9903"] * D("0.25")).quantize(D(1))
    l["9904"] = l["9903"] - l["67/77"]
    l["9905"] = l["9904"]
    l["694/7"] = l["694"] = D(100_000)
    l["9087"] = D("12.4") + annee - 2023
    # capitaux propres : apport + réserves + bénéfice reporté (résultat − dividendes)
    l["110"] = l["10/11"] = D(100_000)
    l["13"] = D(10_000)
    l["14"] = reporte_debut + l["9904"] - l["694/7"]
    l["10/15"] = l["10/11"] + l["13"] + l["14"]
    # dettes
    l["170/4"] = l["17"] = D(300_000) - D(50_000) * (annee - 2023)
    l["42"] = D(50_000)
    l["44"] = (mb * D("0.20")).quantize(D(1))
    l["45"] = D(60_000)
    l["42/48"] = l["42"] + l["44"] + l["45"]
    l["17/49"] = l["17"] + l["42/48"]
    l["10/49"] = l["10/15"] + l["17/49"]
    # actif : immobilisations, stocks, créances, trésorerie (solde)
    l["22/27"] = l["21/28"] = D(600_000)
    l["3"] = D(100_000)
    l["40/41"] = l["40"] = (mb * D("0.25")).quantize(D(1))
    l["54/58"] = l["10/49"] - l["21/28"] - l["3"] - l["40/41"]
    l["29/58"] = l["3"] + l["40/41"] + l["54/58"]
    l["20/58"] = l["21/28"] + l["29/58"]
    return l, l["14"]


def csv(annee: int, lignes: dict[str, Decimal]) -> str:
    entete = {
        "Reference number": f"{annee + 1}-9{annee:07d}",
        "Entity number": BCE,
        "Accounting period start date": f"{annee}-01-01",
        "Accounting period end date": f"{annee}-12-31",
        "Model code": "m81-f",
        "Deposit type": "Initial",
        "Language": "fr",
        "Currency": "EUR",
        "Entity name": "EXEMPLE LOGISTIQUE",
        "Entity address street": "Rue de l'Exemple",
        "Entity address number": "1",
        "Entity postal code": "1000",
        "Entity city": "Bruxelles",
        "General assembly date": f"{annee + 1}-05-15",
        "Correction flag": "FALSE",
        "Legal form": "Société à responsabilité limitée",
    }
    valeurs = {**entete, **{k: f"{v:f}" for k, v in lignes.items()}}
    return "\n" + "".join(f'"{k}","{v}"\n' for k, v in valeurs.items())


def main() -> None:
    CIBLE.mkdir(parents=True, exist_ok=True)
    reporte = D(300_000)
    for annee, mb in ((2023, 1_000_000), (2024, 1_100_000), (2025, 1_200_000)):
        lignes, reporte = exercice(annee, mb, reporte)
        assert lignes["54/58"] > 0  # noqa: S101 — trésorerie positive
        (CIBLE / f"exemple_{annee}.csv").write_text(csv(annee, lignes), encoding="utf-8")
        print(f"{annee} : 9904 = {lignes['9904']}, 10/15 = {lignes['10/15']}, 54/58 = {lignes['54/58']}")


if __name__ == "__main__":
    main()

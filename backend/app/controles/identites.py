"""Contrôle des identités comptables d'un exercice (sous-totaux = somme des rubriques).

Fonction pure, utilisée à l'extraction (score de confiance) et à l'étape « Contrôles » (phase 3).

Convention : dans un dépôt BNB, une rubrique vide n'est pas publiée. Un terme absent vaut donc 0,
à condition que le total soit publié et qu'au moins un terme le soit.

Tolérance : montants exacts (XBRL, CSV) → 0,01 € ; montants publiés arrondis à l'euro (PDF, ou
égalité dont tous les montants sont entiers) → (nombre de termes + 1) × 0,50 €, car chaque montant
arrondi peut s'écarter de 0,50 €.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from app.core.types import Modele, MontantOpt
from app.extraction.mapping_codes import IDENTITES, Identite
from app.models.dossier import Schema

TOLERANCE_EXACTE = Decimal("0.01")
DEMI = Decimal("0.5")


class ResultatIdentite(Modele):
    id: str
    description: str
    total: str
    valeur_publiee: MontantOpt
    valeur_calculee: MontantOpt
    ecart: MontantOpt
    tolerance: MontantOpt
    conforme: bool
    codes: list[str]


def verifier_identite(
    identite: Identite, valeurs: Mapping[str, Decimal | None], arrondi_unite: bool
) -> ResultatIdentite | None:
    """`None` si l'identité n'est pas vérifiable (total ou tous les termes absents)."""
    total = valeurs.get(identite.total)
    presents = [c for _, c in identite.termes if valeurs.get(c) is not None]
    if total is None or not presents:
        return None
    if any(c.endswith("P") and valeurs.get(c) is None for _, c in identite.termes):
        return None  # donnée de l'exercice précédent non publiée dans ce dépôt
    calcule = sum(
        (Decimal(s) * (valeurs.get(c) or Decimal(0)) for s, c in identite.termes), Decimal(0)
    )
    impliques = [total, *(valeurs.get(c) for c in presents)]
    # montants publiés à l'euro (support arrondi, ou tous les montants de l'égalité entiers :
    # constaté sur des comparatifs republiés en euros) → tolérance d'arrondi
    entiers = all(v is not None and v == v.to_integral_value() for v in impliques)
    arrondi = arrondi_unite or entiers
    tolerance = (DEMI * (len(identite.termes) + 1)) if arrondi else TOLERANCE_EXACTE
    ecart = total - calcule
    return ResultatIdentite(
        id=identite.id,
        description=identite.description,
        total=identite.total,
        valeur_publiee=total,
        valeur_calculee=calcule,
        ecart=ecart,
        tolerance=tolerance,
        conforme=abs(ecart) <= tolerance,
        codes=[identite.total, *(c for _, c in identite.termes)],
    )


def verifier_exercice(
    valeurs: Mapping[str, Decimal | None], schema: Schema | None, arrondi_unite: bool
) -> list[ResultatIdentite]:
    resultats = []
    for identite in IDENTITES:
        if schema is not None and schema not in identite.schemas:
            continue
        r = verifier_identite(identite, valeurs, arrondi_unite)
        if r is not None:
            resultats.append(r)
    return resultats


#: Rubriques indispensables à l'analyse : leur absence est signalée à l'import.
CODES_ESSENTIELS: dict[Schema, tuple[str, ...]] = {
    Schema.COMPLET: ("20/58", "10/49", "10/15", "70", "9901", "9903", "9904"),
    Schema.ABREGE: ("20/58", "10/49", "10/15", "9900", "9901", "9903", "9904"),
    Schema.MICRO: ("20/58", "10/49", "10/15", "9900", "9901", "9903", "9904"),
}

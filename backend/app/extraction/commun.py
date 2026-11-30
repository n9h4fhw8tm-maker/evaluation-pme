"""Outils communs aux extracteurs : empreinte, création de lignes tracées, formes juridiques."""

from __future__ import annotations

import csv
import hashlib
from decimal import Decimal
from functools import cache
from importlib import resources

from app.core.types import NiveauAlerte, Source, StatutLigne, TypeSource, ValeurTracee
from app.extraction.mapping_codes import est_code_connu, referentiel
from app.extraction.resultat import ExerciceExtrait, ResultatExtraction
from app.models.dossier import Schema


def empreinte(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()


@cache
def formes_juridiques() -> dict[str, str]:
    """Code CBSO de forme juridique (ex. « 014 ») → libellé FR (liste officielle CBSO)."""
    fichier = resources.files("app.extraction").joinpath("data/formes_juridiques.csv")
    with fichier.open(encoding="utf-8") as f:
        return {ligne["code"]: ligne["libelle_fr"] for ligne in csv.DictReader(f)}


def ajouter_ligne(
    resultat: ResultatExtraction,
    exercice: ExerciceExtrait,
    code: str,
    valeur: Decimal | None,
    source: Source,
    confiance: Decimal = Decimal(1),
) -> None:
    """Ajoute une ligne tracée ; signale code inconnu et doublon contradictoire."""
    if not est_code_connu(code):
        if code not in resultat.codes_inconnus:
            resultat.codes_inconnus.append(code)
    existante = exercice.lignes.get(code)
    if existante is not None:
        if existante.valeur != valeur:
            resultat.alerter(
                "valeur_contradictoire",
                NiveauAlerte.ATTENTION,
                f"Code {code} ({exercice.date_cloture:%d/%m/%Y}) : deux valeurs différentes "
                f"({existante.valeur} et {valeur}) — la première est conservée.",
            )
        return
    exercice.lignes[code] = ValeurTracee(
        valeur=valeur,
        source=source.model_copy(update={"code_bnb": code, "exercice": exercice.date_cloture}),
        confiance=confiance,
        statut=StatutLigne.EXTRAIT,
    )


def code_dans_schema(code: str, schema: Schema | None) -> bool:
    """Vrai si le code appartient au schéma (ou si le schéma est inconnu)."""
    if schema is None:
        return True
    base = code[:-1] if code.endswith("P") and code not in referentiel() else code
    info = referentiel().get(base)
    return info is None or schema in info.schemas


def source(type_source: TypeSource, fichier: str, **champs: object) -> Source:
    return Source.model_validate({"type": type_source, "fichier": fichier, **champs})

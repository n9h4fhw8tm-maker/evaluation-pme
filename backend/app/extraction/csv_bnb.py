"""Lecture du CSV publié par consult.cbso.nbb.be (un dépôt par fichier).

Format constaté sur les fixtures : lignes « "clé","valeur" ». D'abord l'identification (Reference
number, Entity number, dates, Model code, Language…), puis une ligne par code de rubrique avec le
montant au format machine. Les codes suffixés « P » (8199P, 14P…) désignent des montants de
l'exercice précédent publiés dans le dépôt de l'exercice ; ils sont conservés tels quels.
"""

from __future__ import annotations

import csv
import io
from decimal import Decimal

from app.core.types import NiveauAlerte, TypeSource
from app.extraction.commun import ajouter_ligne, empreinte, source
from app.extraction.mapping_codes import schema_depuis_code_modele
from app.extraction.nombres import lire_date, lire_montant_point
from app.extraction.resultat import (
    ExerciceExtrait,
    ExtractionError,
    FormatDepot,
    MetadonneesDepot,
    ResultatExtraction,
    duree_en_mois,
)
from app.models.dossier import Langue

CLE_REFERENCE = "Reference number"


def est_csv_cbso(contenu: bytes) -> bool:
    return CLE_REFERENCE.encode() in contenu[:300]


def extraire_csv(contenu: bytes, nom_fichier: str) -> ResultatExtraction:
    try:
        texte = contenu.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ExtractionError("CSV non lisible en UTF-8.") from exc
    entete: dict[str, str] = {}
    montants: list[tuple[int, str, str]] = []
    for numero, ligne in enumerate(csv.reader(io.StringIO(texte)), start=1):
        if len(ligne) != 2:
            continue
        cle, valeur = ligne[0].strip(), ligne[1].strip()
        if cle[:1].isdigit():
            montants.append((numero, cle, valeur))
        else:
            entete[cle] = valeur
    if CLE_REFERENCE not in entete:
        raise ExtractionError("Ce CSV n'est pas un export de dépôt CBSO (en-tête absent).")
    fin = lire_date(entete.get("Accounting period end date"))
    if fin is None:
        raise ExtractionError("Date de clôture absente du CSV.")
    debut = lire_date(entete.get("Accounting period start date"))
    code_modele = entete.get("Model code") or None
    schema = schema_depuis_code_modele(code_modele) if code_modele else None
    langue = (entete.get("Language") or "").lower()

    resultat = ResultatExtraction(
        format=FormatDepot.CSV_CBSO,
        fichier=nom_fichier,
        sha256=empreinte(contenu),
        metadonnees=MetadonneesDepot(
            reference=entete.get("Reference number"),
            bce=entete.get("Entity number"),
            denomination=entete.get("Entity name"),
            forme_juridique=entete.get("Legal form"),
            adresse=" ".join(
                v
                for k in (
                    "Entity address street",
                    "Entity address number",
                    "Entity postal code",
                    "Entity city",
                )
                if (v := entete.get(k, ""))
            )
            or None,
            code_modele=code_modele,
            schema_comptes=schema[0] if schema else None,
            avec_capital=schema[1] if schema else None,
            langue=Langue(langue) if langue in Langue._value2member_map_ else None,
            devise=entete.get("Currency"),
            date_assemblee=lire_date(entete.get("General assembly date")),
            type_depot=entete.get("Deposit type"),
            rectificatif=(entete.get("Correction flag", "").upper() == "TRUE") or None,
        ),
    )
    if code_modele and schema is None:
        resultat.alerter(
            "modele_hors_perimetre",
            NiveauAlerte.CRITIQUE,
            f"Modèle {code_modele} hors du périmètre V1 (sociétés, schémas 2020+).",
        )
    if entete.get("Currency") not in (None, "", "EUR"):
        resultat.alerter(
            "devise",
            NiveauAlerte.ATTENTION,
            f"Comptes publiés en {entete.get('Currency')}, pas en EUR.",
        )
    exercice = ExerciceExtrait(
        date_debut=debut, date_cloture=fin, duree_mois=duree_en_mois(debut, fin)
    )
    detail = f"dépôt {entete.get('Reference number')}"
    for numero, code, brut in montants:
        montant = lire_montant_point(brut)
        if montant is None:
            resultat.alerter(
                "montant_illisible",
                NiveauAlerte.ATTENTION,
                f"Ligne {numero} : montant illisible pour le code {code} ({brut!r}).",
            )
        src = source(
            TypeSource.CSV, nom_fichier, texte_brut=brut, detail=f"{detail}, ligne {numero}"
        )
        ajouter_ligne(
            resultat,
            exercice,
            code,
            montant,
            src,
            Decimal(1) if montant is not None else Decimal(0),
        )
    resultat.exercices.append(exercice)
    return resultat

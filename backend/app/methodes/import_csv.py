"""Import CSV des comparables (M5) et des transactions (M6).

Séparateur détecté (; , tabulation), encodage UTF-8 ou Windows-1252, montants au format belge
(« 1.234,5 ») ou machine (« 1234.5 »), jamais convertis en float. En-têtes reconnus sans tenir
compte des accents ni de la casse (alias français / néerlandais / anglais ci-dessous). Chaque
ligne est validée par le modèle de la méthode ; une ligne invalide est signalée, pas importée.
"""

from __future__ import annotations

import csv
import io
import unicodedata
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ValidationError

from app.core.types import Modele
from app.extraction.nombres import lire_date, lire_montant_belge, lire_montant_point
from app.methodes.m5_comparables import Comparable
from app.methodes.m6_transactions import Transaction

ALIAS_COMPARABLES = {
    "nom": ("nom", "societe", "comparable", "naam", "name", "company"),
    "pays": ("pays", "land", "country"),
    "date": ("date", "datum"),
    "source": ("source", "bron"),
    "valeur_entreprise": ("valeur_entreprise", "ev", "enterprise_value", "vo"),
    "capitalisation": (
        "capitalisation",
        "market_cap",
        "marktkapitalisatie",
        "capitalisation_boursiere",
    ),
    "chiffre_affaires": ("chiffre_affaires", "ca", "omzet", "revenue", "sales"),
    "ebitda": ("ebitda",),
    "ebit": ("ebit",),
    "resultat_net": ("resultat_net", "net_income", "nettowinst"),
    "croissance": ("croissance", "groei", "growth"),
    "dette_nette": ("dette_nette", "net_debt", "netto_schuld"),
    "ev_ca": ("ev_ca", "ev/ca", "ev/sales", "ev_sales"),
    "ev_ebitda": ("ev_ebitda", "ev/ebitda"),
    "ev_ebit": ("ev_ebit", "ev/ebit"),
    "pe": ("pe", "p/e", "per"),
}
ALIAS_TRANSACTIONS = {
    "date": ("date", "datum"),
    "cible": ("cible", "target", "doelwit", "societe"),
    "acquereur": ("acquereur", "acquirer", "koper"),
    "secteur": ("secteur", "sector"),
    "pays": ("pays", "land", "country"),
    "type_multiple": ("type_multiple", "type", "multiple_type"),
    "multiple": ("multiple", "valeur", "waarde", "value"),
    "source": ("source", "bron"),
}
CHAMPS_DATE = {"date"}
CHAMPS_TEXTE = {"nom", "pays", "source", "cible", "acquereur", "secteur", "type_multiple"}
TYPES_MULTIPLE = {
    "ev/ca": "ev_ca",
    "ev/sales": "ev_ca",
    "ev/ebitda": "ev_ebitda",
    "ev/ebit": "ev_ebit",
    "p/e": "pe",
    "per": "pe",
}
POURCENTAGES = {"croissance"}


class ResultatImportCsv(Modele):
    lignes: list[dict[str, Any]]
    erreurs: list[str]


def _normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().strip().lower()
    return t.replace(" ", "_").replace("-", "_")


def _decimal(texte: str) -> str | None:
    t = texte.strip().replace("%", "").replace(" ", "").replace("€", "").strip()
    if not t:
        return None
    v = lire_montant_belge(t) or lire_montant_point(t.replace(" ", ""))
    if v is None:
        raise ValueError(f"nombre illisible « {texte} »")
    return str(v)


def _convertir(brut: dict[str, str | None], correspondance: dict[str, str]) -> dict[str, Any]:
    """Ligne CSV → champs du modèle (dates, textes, nombres en chaînes décimales)."""
    donnees: dict[str, Any] = {}
    for entete, champ in correspondance.items():
        valeur = (brut.get(entete) or "").strip()
        if not valeur:
            continue
        if champ in CHAMPS_DATE:
            donnees[champ] = lire_date(valeur)
        elif champ == "type_multiple":
            donnees[champ] = TYPES_MULTIPLE.get(valeur.lower(), _normaliser(valeur))
        elif champ in CHAMPS_TEXTE:
            donnees[champ] = valeur
        else:
            nombre = _decimal(valeur)
            if nombre is not None and champ in POURCENTAGES and "%" in valeur:
                nombre = str(Decimal(nombre) / 100)
            donnees[champ] = nombre
    return donnees


def _message(e: ValueError) -> str:
    if isinstance(e, ValidationError):
        return "; ".join(f"{'.'.join(map(str, x['loc']))} : {x['msg']}" for x in e.errors())
    return str(e)


def importer(contenu: bytes, modele: type[BaseModel]) -> ResultatImportCsv:
    alias = ALIAS_COMPARABLES if modele is Comparable else ALIAS_TRANSACTIONS
    try:
        texte = contenu.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = contenu.decode("cp1252")
    try:
        separateur = csv.Sniffer().sniff(texte[:4000], delimiters=";,\t").delimiter
    except csv.Error:
        separateur = ";"
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=separateur)
    correspondance = {
        entete: champ
        for entete in lecteur.fieldnames or []
        for champ, noms in alias.items()
        if _normaliser(entete) in {_normaliser(n) for n in noms}
    }
    lignes: list[dict[str, Any]] = []
    erreurs: list[str] = [] if correspondance else ["Aucune colonne reconnue (voir le modèle CSV)."]
    for i, brut in enumerate(lecteur, start=2):
        if not any((v or "").strip() for v in brut.values()):
            continue
        try:
            lignes.append(
                modele.model_validate(_convertir(brut, correspondance)).model_dump(mode="json")
            )
        except ValueError as e:  # ValidationError en hérite
            erreurs.append(f"Ligne {i} : {_message(e)}")
    return ResultatImportCsv(lignes=lignes, erreurs=erreurs)


def importer_comparables(contenu: bytes) -> ResultatImportCsv:
    return importer(contenu, Comparable)


def importer_transactions(contenu: bytes) -> ResultatImportCsv:
    return importer(contenu, Transaction)

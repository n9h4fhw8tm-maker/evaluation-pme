"""Orchestration de l'extraction : détection → extraction → OCR → contrôles → IA de secours.

Ordre de fiabilité des formats (SPEC §5) : XBRL / CSV > export Excel > PDF natif > PDF océrisé >
IA de secours. Chaque valeur garde sa source ; les contrôles d'identité abaissent la confiance des
valeurs en cause et produisent des alertes.
"""

from __future__ import annotations

from decimal import Decimal

from app.controles.identites import CODES_ESSENTIELS, verifier_exercice
from app.core.types import NiveauAlerte, TypeSource
from app.extraction.balance_pcmn import est_balance, extraire_balance
from app.extraction.csv_bnb import est_csv_cbso, extraire_csv
from app.extraction.excel_export import est_export_excel, extraire_export_excel
from app.extraction.llm_fallback import ClientMessages, completer_par_llm
from app.extraction.mapping_codes import referentiel
from app.extraction.ocr import oceriser, ocr_disponible
from app.extraction.pdf_bnb import PdfSansTexteError, extraire_pdf
from app.extraction.pdf_comptable import est_pdf_comptable, extraire_pdf_comptable
from app.extraction.resultat import ExtractionError, FormatDepot, ResultatExtraction
from app.extraction.xbrl import est_xbrl, extraire_xbrl

CONFIANCE_ECART = Decimal("0.5")


def detecter_format(contenu: bytes, nom_fichier: str) -> FormatDepot:
    nom = nom_fichier.lower()
    if contenu.startswith(b"%PDF"):
        return FormatDepot.PDF_COMPTABLE if est_pdf_comptable(contenu) else FormatDepot.PDF
    if est_xbrl(contenu) or nom.endswith((".xbrl", ".xml")) and b"xbrl" in contenu[:4000]:
        return FormatDepot.XBRL
    if est_csv_cbso(contenu):
        return FormatDepot.CSV_CBSO
    if contenu.startswith(b"PK") and nom.endswith((".xlsx", ".xlsm")):
        return FormatDepot.EXCEL_MULTI if est_export_excel(contenu) else FormatDepot.BALANCE
    if nom.endswith((".csv", ".txt")) and est_balance(contenu):
        return FormatDepot.BALANCE
    return FormatDepot.INCONNU


def extraire(
    contenu: bytes,
    nom_fichier: str,
    client_llm: ClientMessages | None = None,
    modele_llm: str | None = None,
) -> ResultatExtraction:
    """Extrait un dépôt. `client_llm` absent → pas d'IA de secours (fonction désactivée)."""
    fmt = detecter_format(contenu, nom_fichier)
    pages: list[str] = []
    if fmt is FormatDepot.XBRL:
        resultat = extraire_xbrl(contenu, nom_fichier)
    elif fmt is FormatDepot.CSV_CBSO:
        resultat = extraire_csv(contenu, nom_fichier)
    elif fmt is FormatDepot.EXCEL_MULTI:
        resultat = extraire_export_excel(contenu, nom_fichier)
    elif fmt is FormatDepot.PDF:
        resultat, pages = _extraire_pdf(contenu, nom_fichier)
    elif fmt is FormatDepot.PDF_COMPTABLE:
        resultat = extraire_pdf_comptable(contenu, nom_fichier)
    elif fmt is FormatDepot.BALANCE:
        resultat = extraire_balance(contenu, nom_fichier)
    else:
        raise ExtractionError(
            f"Format de « {nom_fichier} » non reconnu (attendu : XBRL, CSV ou PDF de la BNB, "
            "export Excel multi-exercices, ou balance comptable PCMN en Excel / CSV)."
        )
    _controler(resultat)
    if client_llm is not None and modele_llm and pages:
        _completer(resultat, pages, client_llm, modele_llm)
    return resultat


def _extraire_pdf(contenu: bytes, nom_fichier: str) -> tuple[ResultatExtraction, list[str]]:
    pages: list[str] = []
    try:
        resultat = extraire_pdf(contenu, nom_fichier, textes_pages=pages)
    except PdfSansTexteError:
        if not ocr_disponible():
            raise ExtractionError(
                "PDF scanné (sans texte) et OCR indisponible sur ce poste (ocrmypdf / Tesseract "
                "fra+nld). Importez le XBRL ou le CSV du dépôt, ou saisissez les valeurs."
            ) from None
        pages = []
        try:
            resultat = extraire_pdf(
                oceriser(contenu), nom_fichier, TypeSource.OCR, textes_pages=pages
            )
        except PdfSansTexteError:
            raise ExtractionError(
                "L'OCR n'a pu lire aucun texte dans ce document scanné (qualité insuffisante). "
                "Importez le XBRL ou le CSV du dépôt, ou saisissez les valeurs."
            ) from None
        resultat.alerter(
            "ocr",
            NiveauAlerte.ATTENTION,
            "Document scanné lu par OCR : confiance réduite, vérifier chaque valeur.",
        )
    return resultat, pages


def _controler(resultat: ResultatExtraction) -> None:
    schema = resultat.metadonnees.schema_comptes
    for ex in resultat.exercices:
        valeurs = {c: v.valeur for c, v in ex.lignes.items()}
        arrondi = any((v.source.precision or 0) >= 1 for v in ex.lignes.values())
        for r in verifier_exercice(valeurs, schema, arrondi):
            if r.conforme:
                continue
            for code in r.codes:
                ligne = ex.lignes.get(code)
                if ligne is not None and ligne.confiance > CONFIANCE_ECART:
                    ex.lignes[code] = ligne.model_copy(update={"confiance": CONFIANCE_ECART})
            resultat.alerter(
                "identite_non_verifiee",
                NiveauAlerte.ATTENTION,
                f"{ex.date_cloture:%d/%m/%Y} — {r.description} : {r.total} publié "
                f"{r.valeur_publiee}, somme des rubriques {r.valeur_calculee} "
                f"(écart {r.ecart}).",
            )
        if schema is not None and not ex.comparatif:
            manquants = [c for c in CODES_ESSENTIELS[schema] if ex.lignes.get(c) is None]
            if schema is not None and "70" in manquants and schema.value != "complet":
                manquants.remove("70")
            if resultat.format == FormatDepot.PDF_COMPTABLE:
                # document d'un seul état (bilan ou compte de résultats) : l'autre état n'est
                # pas « absent », il est fourni par un autre document (informations manquantes)
                manquants = [c for c in manquants if _etat(c) in {_etat(x) for x in ex.lignes}]
            if manquants:
                resultat.alerter(
                    "codes_essentiels_absents",
                    NiveauAlerte.ATTENTION,
                    f"{ex.date_cloture:%d/%m/%Y} — rubriques clés absentes : "
                    f"{', '.join(manquants)} (à compléter ou à confirmer comme nulles).",
                )
        if ex.duree_mois is not None and ex.duree_mois != 12 and not ex.comparatif:
            resultat.alerter(
                "exercice_non_annuel",
                NiveauAlerte.ATTENTION,
                f"Exercice clôturé le {ex.date_cloture:%d/%m/%Y} : {ex.duree_mois} mois. "
                "Le compte de résultats sera annualisé pour l'analyse.",
            )


def _etat(code: str) -> str:
    info = referentiel().get(code)
    section = info.section if info else ""
    return "bilan" if section.startswith("3") else "resultats" if section == "4" else "autre"


def _completer(
    resultat: ResultatExtraction, pages: list[str], client: ClientMessages, modele: str
) -> None:
    ex = resultat.exercice_principal()
    schema = resultat.metadonnees.schema_comptes
    if ex is None or schema is None:
        return
    manquants = [c for c in CODES_ESSENTIELS[schema] if ex.lignes.get(c) is None]
    if manquants:
        completer_par_llm(resultat, pages, manquants, client, modele)
        _controler_apres_llm(resultat)


def _controler_apres_llm(resultat: ResultatExtraction) -> None:
    resultat.alertes = [a for a in resultat.alertes if a.code != "codes_essentiels_absents"]
    resultat.alertes = [a for a in resultat.alertes if a.code != "identite_non_verifiee"]
    resultat.alertes = [a for a in resultat.alertes if a.code != "exercice_non_annuel"]
    _controler(resultat)

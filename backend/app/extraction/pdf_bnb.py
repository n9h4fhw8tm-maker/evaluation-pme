"""Lecture des comptes annuels BNB en PDF natif (couche texte), par code de rubrique.

Méthode (mise en page constatée sur les fixtures FR et NL, plateformes 2021 à 2026) :
1. chaque page porte un en-tête de tableau « Codes | Exercice | Exercice précédent »
   (NL « Codes | Boekjaar | Vorig boekjaar », DE « Codes | Geschäftsjahr | Vorhergehendes… ») ;
2. un code est un mot situé dans la colonne « Codes » et conforme au format des rubriques ;
3. les montants sont les nombres au format belge situés sur la même ligne (± 4 pt), à droite de
   la colonne des codes ; ils sont affectés à l'exercice ou à l'exercice précédent selon qu'ils
   finissent avant ou après le début de l'en-tête « Exercice précédent ».
Les tableaux à plusieurs colonnes (bilan social, formations) ne sont pas lus en PDF : le XBRL ou le
CSV les fournissent.

Les PDF publiés affichent les montants **arrondis à l'euro** : chaque valeur porte
`precision = 1` et une confiance inférieure à celle du XBRL / CSV.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from decimal import Decimal

import pdfplumber

from app.core.types import NiveauAlerte, TypeSource
from app.extraction.commun import ajouter_ligne, code_dans_schema, empreinte, source
from app.extraction.mapping_codes import referentiel, schema_depuis_code_modele
from app.extraction.nombres import lire_date, lire_montant_belge
from app.extraction.resultat import (
    ExerciceExtrait,
    ExtractionError,
    FormatDepot,
    MetadonneesDepot,
    ResultatExtraction,
    duree_en_mois,
)
from app.models.dossier import Langue, Schema

CONFIANCE_PDF = Decimal("0.95")
CONFIANCE_AMBIGUE = Decimal("0.6")
CONFIANCE_OCR_LIGNE = Decimal("0.75")
TOLERANCE_LIGNE = 4  # points PDF
MOTIF_CODE = re.compile(r"^\(?(\d{1,5}[A-Z]?P?(?:/\d{1,5}[A-Z]?)?)\)?$")
MOTIF_ENTETE_V2 = re.compile(
    r"^(?P<ref>\d{4}-\d{8}) (?P<bce>\d{10}) (?P<annee>\d{4}) (?P<devise>[A-Z]{3}) "
    r"(?P<taxo>[\d.]+) (?P<modele>m\d+-\w)"
)
MOTIF_PERIODE = re.compile(r"(\d{2}-\d{2}-\d{4})\s+(?:au|tot|bis|to)\s+(\d{2}-\d{2}-\d{4})")
MOTIF_AG = re.compile(
    r"(?:assembl[ée]e|algemene\s+vergadering|Generalversammlung|general\s+meeting)"
    r"\D{0,40}?(\d{2}-\d{2}-\d{4})",
    re.IGNORECASE | re.DOTALL,
)
MOTIF_BCE = re.compile(r"\b(\d{4}\.\d{3}\.\d{3})\b")
MOTIF_SECTION = re.compile(
    r"\b(?P<modele>[A-Za-z]{1,5}-[A-Za-z]{1,4}) (?P<section>\d+(?:\.\d+)*)\s*$"
)
CHAMPS_TEXTE = {
    "denomination": re.compile(r"^(?:Dénomination|Naam|Name)\s*:\s*(.+)$", re.MULTILINE),
    "forme_juridique": re.compile(
        r"^(?:Forme juridique|Rechtsvorm|Rechtsform)\s*:\s*(.+)$", re.MULTILINE
    ),
}
MOTS_EXERCICE = {"Exercice", "Boekjaar", "Geschäftsjahr", "Period"}
MOTS_PRECEDENT = {"précédent": -1, "Vorig": 0, "Vorhergehendes": 0, "Preceding": 0}

#: Libellé court de modèle (en-tête de page) → (code de modèle CBSO, langue)
MODELES_COURTS: dict[str, tuple[str, Langue]] = {
    "C-cap": ("m02-f", Langue.FR),
    "C-app": ("m82-f", Langue.FR),
    "A-cap": ("m01-f", Langue.FR),
    "A-app": ("m81-f", Langue.FR),
    "M-cap": ("m07-f", Langue.FR),
    "M-app": ("m87-f", Langue.FR),
    "VOL-kap": ("m02-f", Langue.NL),
    "VOL-inb": ("m82-f", Langue.NL),
    "VKT-kap": ("m01-f", Langue.NL),
    "VKT-inb": ("m81-f", Langue.NL),
    "MIC-kap": ("m07-f", Langue.NL),
    "MIC-inb": ("m87-f", Langue.NL),
    "Voll-K": ("m02-f", Langue.DE),
    "Voll-E": ("m82-f", Langue.DE),
    "Verk-K": ("m01-f", Langue.DE),
    "Verk-E": ("m81-f", Langue.DE),
    "Mikro-K": ("m07-f", Langue.DE),
    "Mikro-E": ("m87-f", Langue.DE),
}


class PdfSansTexteError(ExtractionError):
    """PDF sans couche texte exploitable : OCR nécessaire."""


@dataclass(frozen=True, slots=True)
class Mot:
    texte: str
    x0: Decimal
    x1: Decimal
    haut: Decimal
    bas: Decimal

    @property
    def centre_y(self) -> Decimal:
        return (self.haut + self.bas) / 2


def _coord(v: object) -> Decimal:
    # coordonnée graphique (pas un montant) : représentation décimale de la valeur pdfplumber
    return Decimal(repr(v)).quantize(Decimal("0.01"))


def _mots(page: pdfplumber.page.Page) -> list[Mot]:
    return [
        Mot(w["text"], _coord(w["x0"]), _coord(w["x1"]), _coord(w["top"]), _coord(w["bottom"]))
        for w in page.extract_words()
    ]


def _lignes(mots: list[Mot]) -> list[list[Mot]]:
    lignes: list[list[Mot]] = []
    for m in sorted(mots, key=lambda m: (m.haut, m.x0)):
        if lignes and abs(lignes[-1][0].haut - m.haut) <= 1:
            lignes[-1].append(m)
        else:
            lignes.append([m])
    return lignes


@dataclass(frozen=True, slots=True)
class Colonnes:
    codes_x0: Decimal
    debut_precedent: Decimal | None  # None : tableau à une seule colonne de montants
    haut: Decimal


def _entete(lignes: list[list[Mot]]) -> Colonnes | None:
    """En-tête « Codes | Exercice | Exercice précédent » (ou variante NL/DE/EN)."""
    for ligne in lignes:
        textes = [m.texte for m in ligne]
        if "Codes" not in textes:
            continue
        i = textes.index("Codes")
        suite = ligne[i + 1 :]
        if not suite or suite[0].texte not in MOTS_EXERCICE:
            continue  # tableau multi-colonnes (bilan social…) : non lu en PDF
        debut_prec = None
        for j, m in enumerate(suite):
            if m.texte in MOTS_PRECEDENT:
                k = j + MOTS_PRECEDENT[m.texte]
                debut_prec = suite[k].x0
        return Colonnes(ligne[i].x0, debut_prec, ligne[i].haut)
    return None


def _colonnes_inferees(mots: list[Mot]) -> Colonnes | None:
    """Colonnes déduites sans en-tête (OCR : l'en-tête grisé est souvent perdu).

    Colonne des codes : abscisse la plus fréquente des mots au format code, entre le libellé et
    les montants. Séparation exercice / exercice précédent : plus grand écart entre les bords
    droits des montants.
    """
    codes = [
        m
        for m in mots
        if Decimal(250) <= m.x0 <= Decimal(400) and MOTIF_CODE.match(_nettoyer_code_ocr(m.texte))
    ]
    if len(codes) < 3:
        return None
    frequences: dict[Decimal, int] = {}
    for m in codes:
        cle = (m.x0 / 5).quantize(Decimal(1)) * 5
        frequences[cle] = frequences.get(cle, 0) + 1
    codes_x0 = max(frequences, key=lambda k: frequences[k])
    bords = sorted(
        {
            (m.x1 / 5).quantize(Decimal(1)) * 5
            for m in mots
            if m.x0 > codes_x0 + 30 and lire_montant_belge(m.texte) is not None
        }
    )
    debut_prec = None
    if len(bords) >= 2:
        ecarts = [(b - a, a, b) for a, b in zip(bords, bords[1:], strict=False)]
        ecart, a, b = max(ecarts)
        if ecart >= 40:
            debut_prec = (a + b) / 2
    return Colonnes(codes_x0, debut_prec, Decimal(0))


def _nettoyer_code_ocr(texte: str) -> str:
    return texte.strip("[]|!{}.,;:'\"")


def _corriger_code_ocr(texte: str, schema: Schema | None) -> tuple[str, bool] | None:
    """Code lu par OCR → (code, corrigé ?). Corrige uniquement si une seule correction plausible
    (insertion de « / » ou lecture « l » / « I » / « O ») donne un code connu du référentiel."""
    brut = _nettoyer_code_ocr(texte).replace("O", "0").replace("l", "1").replace("I", "1")
    m = MOTIF_CODE.match(brut)
    if m and m[1] in referentiel():
        return m[1], brut != texte.strip("()")
    chiffres = brut.strip("()")
    if not chiffres.isdigit() or len(chiffres) < 3:
        return None
    candidats = {
        f"{chiffres[:i]}/{chiffres[i:]}"
        for i in range(1, len(chiffres))
        if f"{chiffres[:i]}/{chiffres[i:]}" in referentiel()
        and code_dans_schema(f"{chiffres[:i]}/{chiffres[i:]}", schema)
    }
    return (candidats.pop(), True) if len(candidats) == 1 else None


def _metadonnees(texte_p1: str, premiere_ligne: str) -> MetadonneesDepot:
    md = MetadonneesDepot()
    m = MOTIF_ENTETE_V2.match(premiere_ligne)
    if m:
        md.reference, md.bce, md.devise = m["ref"], m["bce"], m["devise"]
        md.version_taxonomie, md.code_modele = m["taxo"], m["modele"]
    for champ, motif in CHAMPS_TEXTE.items():
        if (t := motif.search(texte_p1)) is not None:
            setattr(md, champ, t[1].strip())
    if md.bce is None and (b := MOTIF_BCE.search(texte_p1)) is not None:
        md.bce = b[1].replace(".", "")
    if (ag := MOTIF_AG.search(texte_p1)) is not None:
        md.date_assemblee = lire_date(ag[1])
    return md


def extraire_pdf(
    contenu: bytes,
    nom_fichier: str,
    type_source: TypeSource = TypeSource.PDF,
    textes_pages: list[str] | None = None,
) -> ResultatExtraction:
    """Extrait le dépôt ; si `textes_pages` est fourni, y ajoute le texte de chaque page."""
    try:
        pdf = pdfplumber.open(io.BytesIO(contenu))
    except Exception as exc:  # noqa: BLE001 — pdfminer lève des exceptions variées
        raise ExtractionError(f"PDF illisible : {exc}") from exc
    with pdf:
        textes = [p.extract_text() or "" for p in pdf.pages]
        if textes_pages is not None:
            textes_pages.extend(textes)
        if sum(len(t.strip()) for t in textes) < 200:
            raise PdfSansTexteError("PDF sans couche texte (document scanné) : OCR nécessaire.")
        p1 = textes[0]
        md = _metadonnees(p1, p1.splitlines()[0] if p1 else "")
        # Modèle et langue d'après l'en-tête de page (« A-cap 3.1 », « MIC-inb 3.2 »…)
        for t in textes:
            sec = MOTIF_SECTION.search(t.splitlines()[0]) if t else None
            if sec and sec["modele"] in MODELES_COURTS:
                code_mod, langue = MODELES_COURTS[sec["modele"]]
                md.code_modele = md.code_modele or code_mod
                md.langue = langue
                break
        schema = schema_depuis_code_modele(md.code_modele) if md.code_modele else None
        if schema:
            md.schema_comptes, md.avec_capital = schema
        periodes = MOTIF_PERIODE.findall(p1)
        if not periodes:
            raise ExtractionError("Période de l'exercice introuvable en page 1 du PDF.")
        debut, fin = lire_date(periodes[0][0]), lire_date(periodes[0][1])
        if fin is None:
            raise ExtractionError("Date de clôture illisible en page 1 du PDF.")
        resultat = ResultatExtraction(
            format=FormatDepot.PDF, fichier=nom_fichier, sha256=empreinte(contenu), metadonnees=md
        )
        if schema is None:
            resultat.alerter(
                "modele_non_reconnu",
                NiveauAlerte.ATTENTION,
                "Modèle de dépôt non reconnu dans le PDF : schéma à préciser.",
            )
        exercice = ExerciceExtrait(
            date_debut=debut, date_cloture=fin, duree_mois=duree_en_mois(debut, fin)
        )
        comparatif = None
        if len(periodes) > 1 and (fin_p := lire_date(periodes[1][1])) is not None:
            debut_p = lire_date(periodes[1][0])
            comparatif = ExerciceExtrait(
                date_debut=debut_p,
                date_cloture=fin_p,
                comparatif=True,
                duree_mois=duree_en_mois(debut_p, fin_p),
            )
        sections_ignorees: set[str] = set()
        for num, page in enumerate(pdf.pages, start=1):
            _lire_page(
                page,
                num,
                resultat,
                exercice,
                comparatif,
                schema,
                nom_fichier,
                type_source,
                sections_ignorees,
            )
    if sections_ignorees:
        resultat.alerter(
            "sections_non_lues",
            NiveauAlerte.INFO,
            "Tableaux à plusieurs colonnes non lus en PDF (bilan social…) : "
            f"pages {', '.join(sorted(sections_ignorees, key=int))}. "
            "Importez le XBRL ou le CSV pour ces données.",
        )
    resultat.exercices.append(exercice)
    if comparatif is not None and comparatif.lignes:
        resultat.exercices.append(comparatif)
    return resultat


def _lire_page(
    page: pdfplumber.page.Page,
    num: int,
    resultat: ResultatExtraction,
    exercice: ExerciceExtrait,
    comparatif: ExerciceExtrait | None,
    schema: tuple[Schema, bool] | None,
    nom_fichier: str,
    type_source: TypeSource,
    sections_ignorees: set[str],
) -> None:
    mots = _mots(page)
    lignes = _lignes(mots)
    ocr = type_source is TypeSource.OCR
    colonnes = _entete(lignes)
    if colonnes is None and ocr:
        colonnes = _colonnes_inferees(mots)
    if colonnes is None:
        if any(m.texte == "Codes" for m in mots):
            sections_ignorees.add(str(num))
        return
    zone_codes = (colonnes.codes_x0 - 10, colonnes.codes_x0 + 15)
    montants = [
        m
        for m in mots
        if m.haut > colonnes.haut
        and m.x0 > colonnes.codes_x0 + 30
        and (lire_montant_belge(m.texte) is not None or set(m.texte) == {"X"})
    ]
    precision = Decimal(1)
    for m in mots:
        if m.haut <= colonnes.haut or not zone_codes[0] <= m.x0 <= zone_codes[1]:
            continue
        schema_code = schema[0] if schema else None
        corrige = False
        if ocr:
            lu = _corriger_code_ocr(m.texte, schema_code)
            if lu is None:
                continue
            code, corrige = lu
        else:
            correspondance = MOTIF_CODE.match(m.texte)
            if correspondance is None:
                continue
            code = correspondance[1]
        voisins = [v for v in montants if abs(v.centre_y - m.centre_y) <= TOLERANCE_LIGNE]
        confiance = CONFIANCE_PDF if code_dans_schema(code, schema_code) else CONFIANCE_AMBIGUE
        if ocr:
            confiance = min(confiance, CONFIANCE_OCR_LIGNE if not corrige else CONFIANCE_AMBIGUE)
        p_annexe = code.endswith("P") and code not in referentiel()
        par_colonne: dict[str, list[Mot]] = {"N": [], "N-1": []}
        for v in voisins:
            colonne = (
                "N-1"
                if colonnes.debut_precedent is not None and v.x1 > colonnes.debut_precedent
                else "N"
            )
            par_colonne[colonne].append(v)
        for colonne, candidats in par_colonne.items():
            valeurs = [v for v in candidats if set(v.texte) != {"X"}]  # cases « XXXXXXXX »
            if not valeurs:
                continue
            conf = confiance if len(valeurs) == 1 else CONFIANCE_AMBIGUE
            v = valeurs[0]
            detail = f"colonne {'exercice' if colonne == 'N' else 'exercice précédent'}"
            if corrige:
                detail += f" ; code lu « {m.texte} » par l'OCR, corrigé en {code}"
            src = source(
                type_source,
                nom_fichier,
                page=num,
                texte_brut=v.texte,
                bbox=(v.x0, v.haut, v.x1, v.bas),
                precision=precision,
                detail=detail,
            )
            if colonne == "N" or p_annexe:
                ajouter_ligne(resultat, exercice, code, lire_montant_belge(v.texte), src, conf)
            elif comparatif is not None:
                ajouter_ligne(resultat, comparatif, code, lire_montant_belge(v.texte), src, conf)

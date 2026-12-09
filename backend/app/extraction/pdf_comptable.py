"""Lecture d'un compte de résultats ou d'un bilan en PDF produit par un logiciel comptable.

Exemples : rapports « Compte de résultats » / « Bilan » des logiciels belges (présentation par
rubrique du schéma légal, avec ou sans le détail des comptes du PCMN, colonne « Solde »).
Ce n'est pas un dépôt de la Centrale des bilans : rang de fiabilité égal à celui d'une balance
(un dépôt publié l'emporte toujours ; le document ne fait que compléter les rubriques absentes).

Principes (identiques à la balance, `balance_pcmn.py`) :
- **Par numéro de compte, jamais par libellé** : chaque compte (6 à 10 chiffres) est rattaché à
  la rubrique BNB du préfixe le plus long de `data/pcmn_mapping.csv` ; les reclassements prévus
  par le PCMN (clients créditeurs, banques créditrices…) s'appliquent.
- **Sans détail des comptes**, la rubrique du document est reprise. Les logiciels présentent
  encore l'**ancien schéma** (76 « produits exceptionnels » / 66 « charges exceptionnelles »,
  9902 « bénéfice courant ») : ses sous-rubriques sont converties vers le schéma 2016+ (AR du
  18/12/2015, PCMN : 760, 7620, 7630, 764-768 = non récurrents d'exploitation 76A ; 761, 7621,
  7631, 769 = financiers 76B ; idem 66A / 66B). Sans détail, les sous-rubriques mixtes (762,
  763, 764/9, 662, 663, 664/8, 669) sont rattachées à l'exploitation : hypothèse signalée.
- **Signes** : la colonne « Solde » présente charges et produits en positif ; une reprise ou un
  produit négatif garde son signe. Solde débit − crédit : + pour la classe 6, − pour la classe 7.
- **Contrôles** : somme des comptes = total de chaque rubrique du document ; 9904, 9903 et
  9901 recalculés = montants du document (9901 du document hors exceptionnels : comparé après
  ajout de 76A − 66A). Écart > 1 € : alerte.
- **Période** : année du rapport (« 2023 ») → exercice civil supposé (01/01 au 31/12), signalé ;
  à l'import, rattaché à l'exercice du dossier clôturé la même année s'il existe. Une période
  explicite (« du … au … ») est reprise telle quelle.
- **Traçabilité** : page et zone (bbox) du montant de chaque compte ou rubrique.
- Schéma produit : abrégé 2020+ (70 et 60/61 publiés, comme la balance). Montants : Decimal.
"""

from __future__ import annotations

import io
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

import pdfplumber

from app.core.types import NiveauAlerte, TypeSource
from app.extraction.balance_pcmn import (
    AGREGATS_AFFECTATION,
    AGREGATS_BILAN,
    AGREGATS_RESULTAT,
    APPORT_CAPITAL,
    APPORT_SANS_CAPITAL,
    CAPITAUX,
    MOTIF_PERIODE,
    Compte,
    _code_compte,
    correspondance,
    correspondance_code,
)
from app.extraction.commun import ajouter_ligne, empreinte, source
from app.extraction.mapping_codes import referentiel
from app.extraction.nombres import lire_date, lire_montant_belge
from app.extraction.pdf_bnb import Mot, _coord
from app.extraction.resultat import (
    ExerciceExtrait,
    ExtractionError,
    FormatDepot,
    MetadonneesDepot,
    ResultatExtraction,
    duree_en_mois,
)
from app.models.dossier import Schema

ZERO = Decimal(0)
TOLERANCE = Decimal(1)
ECART_LIGNE = Decimal("2.5")  # points : mots d'une même ligne
COLONNE_MONTANTS = Decimal("0.55")  # part de la largeur au-delà de laquelle sont les montants
CONFIANCE_HYPOTHESE = Decimal("0.7")
MIN_RUBRIQUES = 5  # lignes « code - libellé » pour reconnaître le document

MOTIF_MONTANT = re.compile(r"^\(?-?[\d.]+,\d{2}\)?€?$")
MOTIF_COMPTE = re.compile(r"^(\d{6,10})\s+(?!-)(.*)$")
MOTIF_RUBRIQUE = re.compile(r"^(Total\s+)?(\d{2,4}(?:/\d{1,4}){0,2}[AB]?P?)\s+-\s+(.*)$")
#: rubriques du bilan présentées sous un autre code que celui des modèles BNB 2020+
ALIAS_BILAN = {"47/8": "47/48", "490/1/6": "490/1"}
#: reclassements faits sur le solde net de la rubrique (et non compte par compte) : un compte de
#: réductions de valeur (409) ou un sous-compte de paiements en circulation d'une banque fait
#: partie de la rubrique ; seul le solde net de sens contraire est reclassé (PCMN, notes 14, 18,
#: 21 ; compensation interdite entre créances et dettes)
RECLASSEMENTS_NETS = (
    ("40", "440/4", "créances commerciales de solde net créditeur → dettes commerciales"),
    ("440/4", "40", "fournisseurs de solde net débiteur → créances commerciales"),
    ("54/58", "430/8", "valeurs disponibles de solde net créditeur → dettes financières"),
)
MOTIF_TOTAL_GENERAL = re.compile(r"^TOTAL\s+(?:DE\s+L'|DU\s+)?(ACTIF|PASSIF)\b", re.I)
MOTIF_ANNEE = re.compile(r"^(20\d{2})$")
#: bilan « À la date du 31/12/2023 » : date de clôture explicite, début non indiqué
MOTIF_A_LA_DATE = re.compile(r"(?:À|A) la date du\s+(\d{1,2}/\d{1,2}/\d{4})", re.I)
MOTIF_TVA = re.compile(
    r"(?:VAT|TVA|BTW)\s*(?:n°|nr)?\s*:?\s*BE\s*0?(\d{3})\.?(\d{3})\.?(\d{3})", re.I
)

#: rubriques du document → rubrique BNB 2020+ (ancien schéma converti ; hypothèses marquées *)
RUBRIQUES_RESULTATS: dict[str, tuple[str, bool]] = {
    "70": ("70", False),
    "71": ("71", False),
    "72": ("72", False),
    "73": ("74", True),  # cotisations, dons, legs et subsides : autres produits d'exploitation
    "74": ("74", False),
    "60/61": ("60/61", False),
    "60": ("60/61", False),
    "61": ("60/61", False),
    "62": ("62", False),
    "630": ("630", False),
    "631/4": ("631/4", False),
    "635/8": ("635/8", False),
    "640/8": ("640/8", False),
    "649": ("649", False),
    "750": ("75", False),
    "751": ("75", False),
    "752/9": ("75", False),
    "650": ("65", False),
    "651": ("65", False),
    "652/9": ("65", False),
    "760": ("76A", False),
    "761": ("76B", False),
    "762": ("76A", True),
    "763": ("76A", True),
    "764/9": ("76A", True),
    "660": ("66A", False),
    "661": ("66B", False),
    "662": ("66A", True),
    "663": ("66A", True),
    "664/8": ("66A", True),
    "669": ("66A", True),
    "780": ("780", False),
    "680": ("680", False),
    "670/3": ("67/77", False),
    "77": ("67/77", False),
    "789": ("789", False),
    "689": ("689", False),
}
#: totaux du document qui remplacent leurs sous-rubriques absentes
TOTAUX_GROUPES = {"75": ("750", "751", "752/9"), "65": ("650", "651", "652/9"),
                  "67/77": ("670/3", "77"), "76": ("760", "761", "762", "763", "764/9"),
                  "66": ("660", "661", "662", "663", "664/8", "669")}  # fmt: skip
RUBRIQUES_AFFECTATION = {"14P", "691", "6920", "6921", "694", "695", "696", "697", "791/2",
                         "794"}  # fmt: skip
CONTROLES = ("9903", "9904", "9905")


@dataclass
class Ligne:  # noqa: D101 — ligne lue : texte, montant et position
    texte: str
    montant: Decimal | None
    page: int
    bbox: Boite | None
    brut: str | None
    section: str
    rubrique: str | None = None  # rubrique du document sous laquelle figure le compte


@dataclass
class Lecture:
    type_document: str  # « resultats » ou « bilan »
    annee: int | None
    periode: tuple[date, date] | None
    bce: str | None
    cloture: date | None = None  # « À la date du … » (bilan)
    #: « TOTAL DE L'ACTIF » / « TOTAL DU PASSIF » du document (contrôle du bilan)
    totaux_generaux: dict[str, Decimal] = field(default_factory=dict)
    lignes: list[Ligne] = field(default_factory=list)


Boite = tuple[Decimal, Decimal, Decimal, Decimal]


def _lignes_page(
    page: pdfplumber.page.Page,
) -> list[tuple[str, Decimal | None, Boite | None, str | None]]:  # noqa: E501
    """Lignes (texte, montant, zone, texte brut) d'une page ; montant = colonne de droite."""
    mots = [
        Mot(str(w["text"]), _coord(w["x0"]), _coord(w["x1"]), _coord(w["top"]), _coord(w["bottom"]))
        for w in page.extract_words(keep_blank_chars=False, use_text_flow=False)
    ]
    rangs: list[list[Mot]] = []
    for m in sorted(mots, key=lambda m: (m.haut, m.x0)):
        if rangs and abs(rangs[-1][0].haut - m.haut) <= ECART_LIGNE:
            rangs[-1].append(m)
        else:
            rangs.append([m])
    limite = _coord(page.width) * COLONNE_MONTANTS
    resultat = []
    for rang in rangs:
        rang.sort(key=lambda m: m.x0)
        montant: Decimal | None = None
        bbox: Boite | None = None
        brut: str | None = None
        retenus = rang
        droite = [m for m in rang if m.x0 > limite and m.texte != "€"]
        if droite and MOTIF_MONTANT.match(droite[-1].texte):
            w = droite[-1]
            brut = w.texte.rstrip("€")
            montant = lire_montant_belge(brut)
            bbox = (w.x0, w.haut, w.x1, w.bas)
            retenus = [m for m in rang if m is not w]
        texte = " ".join(m.texte for m in retenus if m.texte != "€").strip()
        resultat.append((texte, montant, bbox, brut))
    return resultat


def lire(contenu: bytes) -> Lecture:  # noqa: PLR0912, PLR0915 — une règle par cas de ligne
    with pdfplumber.open(io.BytesIO(contenu)) as pdf:
        pages = list(pdf.pages)
        if not pages:
            raise ExtractionError("PDF vide.")
        tete = pages[0].extract_text() or ""
        type_document = "bilan" if re.search(r"^\s*Bilan\b", tete, re.M) else "resultats"
        annee = next(
            (int(m.group(1)) for x in tete.splitlines() if (m := MOTIF_ANNEE.match(x.strip()))),
            None,
        )
        p = MOTIF_PERIODE.search(tete.replace("\n", " "))
        periode = None
        if p:
            debut, fin = lire_date(p.group(1)), lire_date(p.group(2))
            if debut and fin:
                periode = (debut, fin)
        t = MOTIF_TVA.search(tete)
        bce = f"0{t.group(1)}{t.group(2)}{t.group(3)}"[-10:] if t else None
        lecture = Lecture(type_document, annee, periode, bce)
        a = MOTIF_A_LA_DATE.search(tete)
        if a is not None:
            lecture.cloture = lire_date(a.group(1))
        section = "actif" if type_document == "bilan" else "resultats"
        en_attente: Ligne | None = None
        rubrique: str | None = None
        for i, page in enumerate(pages, start=1):
            for texte, montant, bbox, brut in _lignes_page(page):
                bas = texte.lower()
                t_gen = MOTIF_TOTAL_GENERAL.match(texte)
                if t_gen is not None and montant is not None:
                    lecture.totaux_generaux[t_gen.group(1).lower()] = montant
                if bas.startswith("affectations et prélèvements"):
                    section = "affectations"
                elif type_document == "bilan" and bas.startswith(("passif", "total passif")):
                    section = "passif"
                elif type_document == "bilan" and bas.startswith(("actif", "total actif")):
                    section = "actif"
                if not texte and montant is not None and en_attente is not None:
                    # montant centré sous un libellé sur deux lignes
                    en_attente.montant, en_attente.bbox, en_attente.brut = montant, bbox, brut
                    en_attente.page = i
                    en_attente = None
                    continue
                if not texte:
                    continue
                code_ou_compte = MOTIF_RUBRIQUE.match(texte) or MOTIF_COMPTE.match(texte)
                if code_ou_compte is None:
                    # suite d'un libellé sur deux lignes (minuscule) portant le montant ; tout
                    # autre texte (« Total Coûts des ventes… », en-tête, pied de page) l'interrompt
                    if montant is not None and en_attente is not None and texte[0].islower():
                        en_attente.montant, en_attente.bbox, en_attente.brut = montant, bbox, brut
                        en_attente.page = i
                    if not texte[0].islower():
                        en_attente = None
                    continue
                r = MOTIF_RUBRIQUE.match(texte)
                if r is not None and not r.group(1):
                    rubrique = r.group(2)
                ligne = Ligne(texte, montant, i, bbox, brut, section, rubrique)
                lecture.lignes.append(ligne)
                en_attente = ligne if montant is None else None
    rubriques = [x for x in lecture.lignes if MOTIF_RUBRIQUE.match(x.texte)]
    if len(rubriques) < MIN_RUBRIQUES:
        raise ExtractionError("Document comptable non reconnu (rubriques « code - libellé »).")
    return lecture


def est_pdf_comptable(contenu: bytes) -> bool:
    """Rapport « Compte de résultats » / « Bilan » d'un logiciel comptable (pas un dépôt BNB)."""
    try:
        with pdfplumber.open(io.BytesIO(contenu)) as pdf:
            tete = (pdf.pages[0].extract_text() or "") if pdf.pages else ""
    except Exception:  # noqa: BLE001 — PDF illisible : laissé au lecteur BNB
        return False
    premieres = "\n".join(tete.splitlines()[:6])
    if not re.search(r"^\s*(Compte de résultats|Bilan)\b", premieres, re.M):
        return False
    return len(re.findall(r"^(?:Total\s+)?\d{2,4}(?:/\d{1,4})?P?\s+-\s+", tete, re.M)) >= 3  # noqa: PLR2004


@dataclass
class Rubrique:
    valeur: Decimal = ZERO
    origines: list[str] = field(default_factory=list)
    hypothese: bool = False
    page: int | None = None
    bbox: Boite | None = None


def _solde(ligne: Ligne, montant: Decimal) -> Decimal:
    """Solde débit − crédit du compte d'après la présentation du document.

    Le signe dépend de la rubrique sous laquelle le compte est présenté, pas de sa classe :
    sous une rubrique de charges (6…, 67/77, 77), un montant positif est débiteur (une reprise
    ou une régularisation d'impôt y figure en négatif) ; sous une rubrique de produits (7…),
    un montant positif est créditeur. Bilan : actif débiteur, passif créditeur.
    """
    if ligne.section in ("actif", "passif"):
        return -montant if ligne.section == "passif" else montant
    charge = ligne.rubrique is not None and (
        ligne.rubrique.startswith("6") or ligne.rubrique in ("67/77", "77")
    )
    return montant if charge else -montant


def _controler_bilan(  # noqa: PLR0913, PLR0917
    resultat: ResultatExtraction,
    valeurs: dict[str, Decimal],
    lecture: Lecture,
    totaux_doc: dict[str, Decimal],
    montant_reclasse: Decimal,
    reclasses: list[str],
    hors_rubrique: dict[str, Decimal],
) -> None:
    """Équilibre, totaux généraux et capitaux propres recalculés contre le document.

    Les comptes sans rubrique BNB (compte d'attente 499…) ne sont pas importés : les totaux
    attendus en sont diminués, et l'écart est signalé pour qu'ils soient classés à la main.
    """
    if reclasses:
        resultat.alerter(
            "pdf_comptable_reclassements",
            NiveauAlerte.INFO,
            "Reclassements du schéma légal (compensation interdite entre créances et dettes, "
            f"PCMN) : {'; '.join(reclasses[:8])}. Les totaux de l'actif et du passif augmentent "
            f"de {montant_reclasse} € par rapport au document.",
        )
    ecarts = []
    actif, passif = valeurs.get("20/58"), valeurs.get("10/49")
    hors = hors_rubrique["actif"] - hors_rubrique["passif"]
    if actif is not None and passif is not None and abs(actif - passif + hors) > TOLERANCE:
        ecarts.append(f"actif {actif} € / passif {passif} €")
    for cle, code in (("actif", "20/58"), ("passif", "10/49")):
        attendu = lecture.totaux_generaux.get(cle)
        if attendu is not None and code in valeurs:
            attendu = attendu - hors_rubrique[cle]
            if abs(valeurs[code] - (attendu + montant_reclasse)) > TOLERANCE:
                ecarts.append(f"{code} recalculé {valeurs[code]} € / total du document {attendu} €")
    if "10/15" in totaux_doc and "10/15" in valeurs:
        if abs(valeurs["10/15"] - totaux_doc["10/15"]) > TOLERANCE:
            ecarts.append(
                f"10/15 recalculé {valeurs['10/15']} € / document {totaux_doc['10/15']} €"
            )
    if ecarts:
        resultat.alerter(
            "pdf_comptable_controle",
            NiveauAlerte.CRITIQUE,
            "Bilan recalculé différent du document : "
            + " ; ".join(ecarts)
            + ". Vérifiez l'extraction à l'étape Validation.",
        )
    else:
        resultat.alerter(
            "pdf_comptable_controle_ok",
            NiveauAlerte.INFO,
            "Contrôles conformes : bilan équilibré ; total de l'actif, total du passif et capitaux "
            "propres recalculés égaux au document (à 1 € près, après reclassements).",
        )
    if any(hors_rubrique.values()):
        resultat.alerter(
            "pdf_comptable_hors_rubrique",
            NiveauAlerte.ATTENTION,
            "Comptes sans rubrique du schéma légal non importés (compte d'attente…) : "
            f"{hors_rubrique['actif']} € à l'actif, {hors_rubrique['passif']} € au passif. Le "
            "bilan importé est déséquilibré d'autant : classez-les à l'étape Validation.",
        )


def extraire_pdf_comptable(contenu: bytes, nom_fichier: str) -> ResultatExtraction:  # noqa: PLR0912, PLR0914, PLR0915
    lecture = lire(contenu)
    resultat = ResultatExtraction(
        format=FormatDepot.PDF_COMPTABLE, fichier=nom_fichier, sha256=empreinte(contenu)
    )
    if lecture.periode is not None:
        debut, cloture = lecture.periode
    elif lecture.cloture is not None:
        cloture = lecture.cloture
        debut = date(cloture.year - 1, cloture.month, cloture.day) + timedelta(days=1)
        resultat.alerter(
            "pdf_comptable_debut_suppose",
            NiveauAlerte.INFO,
            f"Bilan au {cloture:%d/%m/%Y} : exercice de 12 mois supposé (début non indiqué). À "
            "l'import, il complète l'exercice du dossier clôturé à cette date.",
        )
    elif lecture.annee is not None:
        debut, cloture = date(lecture.annee, 1, 1), date(lecture.annee, 12, 31)
        resultat.alerter(
            "pdf_comptable_periode_supposee",
            NiveauAlerte.ATTENTION,
            f"Le document indique l'année {lecture.annee} sans dates : exercice civil supposé "
            f"(01/01 au 31/12/{lecture.annee}). À l'import, il est rattaché à l'exercice du "
            "dossier clôturé la même année s'il existe ; sinon, vérifiez la date de clôture.",
        )
    else:
        raise ExtractionError("Période du document comptable introuvable (année ou dates).")

    comptes: list[tuple[Compte, Ligne]] = []
    doc: dict[str, Ligne] = {}
    totaux_doc: dict[str, Decimal] = {}
    for ligne in lecture.lignes:
        m = MOTIF_RUBRIQUE.match(ligne.texte)
        if m is not None:
            code = m.group(2)
            if lecture.type_document == "bilan":
                code = ALIAS_BILAN.get(code, code)
            if ligne.montant is None:
                continue
            if ligne.section == "affectations" and code in ("9905", "9906"):
                continue
            if m.group(1):  # « Total X - … » : prime sur l'en-tête de la rubrique
                totaux_doc[code] = ligne.montant
                doc[code] = ligne
            else:
                doc.setdefault(code, ligne)
            continue
        c = MOTIF_COMPTE.match(ligne.texte)
        if c is not None and ligne.montant is not None and ligne.section != "affectations":
            numero = c.group(1)
            comptes.append((Compte(numero, c.group(2), _solde(ligne, ligne.montant), 0), ligne))

    rubriques: dict[str, Rubrique] = {}
    non_rattaches: list[str] = []
    avec_capital = any(x.numero.startswith("100") and x.solde for x, _ in comptes) or any(
        doc[c].montant for c in ("100", "10") if c in doc
    )
    rubriques_detaillees: set[str] = set()
    reclasses: list[str] = []
    montant_reclasse = ZERO
    #: comptes du bilan sans rubrique (499 compte d'attente…) : montant par section
    hors_rubrique = {"actif": ZERO, "passif": ZERO}
    for compte, ligne in comptes:
        corr = correspondance(compte.numero)
        if corr is None:
            non_rattaches.append(f"{compte.numero} {compte.libelle}")
            if ligne.section in hors_rubrique:
                hors_rubrique[ligne.section] += ligne.montant or ZERO
            continue
        if corr.code is not None:
            rubriques_detaillees.add(corr.code)  # détaillée même si le compte est reclassé
        if compte.numero.startswith(("40", "44", "55", "57", "58")):
            code, motif = corr.code, None  # reclassement sur le solde net de la rubrique
        elif compte.numero.startswith("48") and compte.solde > 0:
            code, motif = "41", "dette diverse débitrice → autres créances (41)"
        else:
            code, motif = _code_compte(compte, corr, avec_capital)
        if code is None:
            continue
        if motif is not None and lecture.type_document == "bilan":
            reclasses.append(f"{compte.numero} ({motif})")
            if code == "41":
                montant_reclasse += compte.solde
        debit = correspondance_code(code)
        debit = corr.debit if debit is None else debit
        r = rubriques.setdefault(code, Rubrique(page=ligne.page, bbox=ligne.bbox))
        r.valeur += compte.solde if debit else -compte.solde
        r.origines.append(compte.numero)
        r.hypothese |= corr.a_verifier
        rubriques_detaillees.add(code)

    if lecture.type_document == "bilan":
        # annexe 6.1.2 reconstituée par numéro de compte : valeur d'acquisition (soldes
        # débiteurs des comptes 22 à 27) et amortissements (soldes créditeurs : comptes x9)
        brut = amorti = ZERO
        premiere: Ligne | None = None
        for compte, ligne in comptes:
            if compte.numero[:2] in {"22", "23", "24", "25", "26", "27"}:
                premiere = premiere or ligne
                if compte.solde > 0:
                    brut += compte.solde
                else:
                    amorti -= compte.solde
        if brut > 0 and premiere is not None:
            for code, montant, libelle in (
                ("8199", brut, "soldes débiteurs des comptes 22 à 27"),
                ("8329", amorti, "soldes créditeurs (amortissements) des comptes 22 à 27"),
            ):
                rubriques[code] = Rubrique(
                    valeur=montant, origines=[libelle], page=premiere.page, bbox=premiere.bbox
                )
        for depuis, vers, motif in RECLASSEMENTS_NETS:
            r_depuis = rubriques.get(depuis)
            if r_depuis is not None and r_depuis.valeur < 0:
                r_vers = rubriques.setdefault(
                    vers, Rubrique(page=r_depuis.page, bbox=r_depuis.bbox)
                )
                r_vers.valeur += -r_depuis.valeur
                r_vers.origines.append(f"solde net de {depuis}")
                rubriques_detaillees.add(vers)
                reclasses.append(f"{depuis} ({motif} : {-r_depuis.valeur} €)")
                montant_reclasse += -r_depuis.valeur
                r_depuis.valeur = ZERO

    # Rubriques sans détail des comptes : montant du document (ancien schéma converti)
    def ajouter_doc(code_doc: str, cible: str, hypothese: bool) -> None:
        if cible in rubriques_detaillees:
            return
        ligne = doc[code_doc]
        r = rubriques.setdefault(cible, Rubrique(page=ligne.page, bbox=ligne.bbox))
        r.valeur += ligne.montant or ZERO
        r.origines.append(f"rubrique {code_doc} du document")
        r.hypothese |= hypothese

    if lecture.type_document == "resultats":
        presents = set(doc)
        for code_doc, (cible, hyp) in RUBRIQUES_RESULTATS.items():
            if code_doc in presents:
                ajouter_doc(code_doc, cible, hyp)
        for total, sous in TOTAUX_GROUPES.items():
            if total in presents and not any(s in presents for s in sous):
                cible = {"76": "76A", "66": "66A"}.get(total, total)
                ajouter_doc(total, cible, total in ("76", "66"))
        for code_doc in RUBRIQUES_AFFECTATION & presents:
            ligne_doc = doc[code_doc]
            rubriques[code_doc] = Rubrique(
                valeur=ligne_doc.montant or ZERO,
                origines=[f"rubrique {code_doc} du document"],
                page=ligne_doc.page,
                bbox=ligne_doc.bbox,
            )
    else:
        ref = referentiel()
        for code_doc, ligne_doc in doc.items():
            if code_doc in ref and code_doc not in rubriques_detaillees:
                rubriques[code_doc] = Rubrique(
                    valeur=ligne_doc.montant or ZERO,
                    origines=[f"rubrique {code_doc}"],
                    page=ligne_doc.page,
                    bbox=ligne_doc.bbox,
                )

    # Contrôle : somme des comptes = total de la rubrique du document
    ecarts_totaux = []
    for code_doc, montant_total in totaux_doc.items():
        cible = RUBRIQUES_RESULTATS.get(code_doc, (code_doc, False))[0]
        controle = code_doc in ("70", "74", "62", "630", "631/4", "635/8", "640/8", "60/61")
        if controle and cible in rubriques_detaillees:
            if abs(rubriques[cible].valeur - montant_total) > TOLERANCE:
                ecarts_totaux.append(
                    f"{code_doc} : comptes {rubriques[cible].valeur} € / total {montant_total} €"
                )
    if ecarts_totaux:
        resultat.alerter(
            "pdf_comptable_total_rubrique",
            NiveauAlerte.ATTENTION,
            "Somme des comptes différente du total du document : " + " ; ".join(ecarts_totaux),
        )

    valeurs: dict[str, Decimal] = {k: r.valeur for k, r in rubriques.items()}
    calculs: dict[str, str] = {}
    etapes = (
        AGREGATS_RESULTAT
        if lecture.type_document == "resultats"
        else (AGREGATS_BILAN + (APPORT_CAPITAL if avec_capital else APPORT_SANS_CAPITAL) + CAPITAUX)
    )
    if lecture.type_document == "resultats" and RUBRIQUES_AFFECTATION & set(valeurs):
        etapes = etapes + AGREGATS_AFFECTATION
    for code, termes in etapes:
        if code in valeurs and not any(t in valeurs for _, t in termes):
            continue  # total du document sans détail : repris tel quel
        valeurs[code] = sum((s * valeurs.get(t, ZERO) for s, t in termes), ZERO)
        calculs[code] = " ".join(f"{'+' if s > 0 else '−'} {t}" for s, t in termes).removeprefix(
            "+ "
        )

    # Contrôle des résultats recalculés contre ceux du document
    if lecture.type_document == "resultats":
        ecarts = []
        for code in CONTROLES:
            if code in doc and doc[code].montant is not None and code in valeurs:
                if abs(valeurs[code] - (doc[code].montant or ZERO)) > TOLERANCE:
                    ecarts.append(f"{code} recalculé {valeurs[code]} € / document "
                                  f"{doc[code].montant} €")  # fmt: skip
        if "9901" in doc and doc["9901"].montant is not None and "9901" in valeurs:
            attendu = doc["9901"].montant + valeurs.get("76A", ZERO) - valeurs.get("66A", ZERO)
            if abs(valeurs["9901"] - attendu) > TOLERANCE:
                ecarts.append(
                    f"9901 recalculé {valeurs['9901']} € / document {doc['9901'].montant} € "
                    "+ 76A − 66A"
                )
        if ecarts:
            resultat.alerter(
                "pdf_comptable_controle",
                NiveauAlerte.CRITIQUE,
                "Résultats recalculés différents du document : "
                + " ; ".join(ecarts)
                + ". Vérifiez l'extraction à l'étape Validation.",
            )
        else:
            resultat.alerter(
                "pdf_comptable_controle_ok",
                NiveauAlerte.INFO,
                "Contrôles conformes : bénéfice d'exploitation, résultat avant impôts et résultat "
                "de l'exercice recalculés égaux au document (à 1 € près).",
            )
        if "9901" in doc and (valeurs.get("76A") or valeurs.get("66A")):
            resultat.alerter(
                "pdf_comptable_ancien_schema",
                NiveauAlerte.INFO,
                "Présentation de l'ancien schéma (résultats exceptionnels hors exploitation) : "
                "convertie vers le schéma 2016+ (76A / 66A dans le résultat d'exploitation, AR du "
                "18/12/2015). Le 9901 importé inclut donc les non-récurrents d'exploitation, que "
                "le pont normatif exclut de l'EBITDA.",
            )
    if lecture.type_document == "bilan":
        _controler_bilan(
            resultat, valeurs, lecture, totaux_doc, montant_reclasse, reclasses, hors_rubrique
        )
    hypotheses = sorted(k for k, r in rubriques.items() if r.hypothese)
    if hypotheses:
        resultat.alerter(
            "pdf_comptable_hypotheses",
            NiveauAlerte.ATTENTION,
            "Rubriques alimentées sans détail suffisant (rattachement supposé, confiance "
            f"réduite) : {', '.join(hypotheses)}.",
        )
    if non_rattaches:
        resultat.alerter(
            "pdf_comptable_comptes_non_rattaches",
            NiveauAlerte.ATTENTION,
            f"{len(non_rattaches)} compte(s) sans rubrique PCMN : {', '.join(non_rattaches[:8])}.",
        )
    if lecture.type_document == "resultats":
        resultat.alerter(
            "pdf_comptable_sans_bilan",
            NiveauAlerte.INFO,
            "Compte de résultats seul : le bilan de cet exercice doit venir d'un dépôt BNB ou "
            "d'un bilan détaillé (sinon les rubriques du bilan restent inconnues, jamais nulles).",
        )

    exercice = ExerciceExtrait(
        date_debut=debut,
        date_cloture=cloture,
        duree_mois=duree_en_mois(debut, cloture),
        cloture_supposee=lecture.periode is None,
    )
    resultat.metadonnees = MetadonneesDepot(
        bce=lecture.bce,
        schema_comptes=Schema.ABREGE,
        avec_capital=avec_capital,
        devise="EUR",
        type_depot="document comptable",
    )
    for code in sorted(valeurs):
        if code in ("71", "72", "74"):
            continue  # comprises dans 9900 (schéma abrégé)
        rub = rubriques.get(code)
        if rub is not None:
            detail = (
                "comptes "
                + ", ".join(rub.origines[:12])
                + (
                    " …" if len(rub.origines) > 12 else ""  # noqa: PLR2004
                )
            )
        else:
            detail = f"calculé : {calculs.get(code, '')}"
        src = source(
            TypeSource.DOCUMENT_COMPTABLE,
            nom_fichier,
            page=rub.page if rub else None,
            bbox=rub.bbox if rub else None,
            detail=detail,
            precision=Decimal("0.01"),
        )
        confiance = CONFIANCE_HYPOTHESE if rub is not None and rub.hypothese else Decimal(1)
        ajouter_ligne(resultat, exercice, code, valeurs[code], src, confiance)
    resultat.exercices.append(exercice)
    return resultat


def codes_documents(lignes: Iterable[Ligne]) -> list[str]:  # pragma: no cover — diagnostic
    return [m.group(2) for x in lignes if (m := MOTIF_RUBRIQUE.match(x.texte))]

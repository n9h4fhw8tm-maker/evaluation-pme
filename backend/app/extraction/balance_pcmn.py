"""Lecture d'une balance comptable (PCMN belge) en Excel ou CSV → rubriques du schéma abrégé.

Référence du plan comptable : PCMN (AR 12/09/1983 adapté par l'AR 18/12/2015), copie enregistrée
dans `reference/pcmn/plancomptablebelge_be.html` (https://plancomptablebelge.be/).

Principes :
- **Correspondance par numéro de compte**, jamais par libellé : chaque compte est rattaché à la
  rubrique BNB du préfixe le plus long de `data/pcmn_mapping.csv` (préfixe, rubrique, sens D/C,
  statut). Les préfixes `A_VERIFIER` (sous-comptes absents de la référence) baissent la confiance
  de la rubrique alimentée et génèrent un signalement.
- **Sous-totaux écartés** : un compte dont le numéro est le préfixe d'un autre compte présent
  (ex. « 40 » et « 400000 ») est une ligne de regroupement ; il n'est pas additionné.
- **Reclassements prévus par le PCMN** (notes 14, 18 et 21 de la référence), compte par compte :
  client (40) créditeur → fournisseurs (440/4) ; fournisseur (44, sauf 441) débiteur → créances
  commerciales (40) ; établissement de crédit (55) créditeur → dettes financières (430/8).
- **Schéma produit : abrégé 2020+** (m01 « avec capital » si un compte 100 est mouvementé, sinon
  m81). 70 et 60/61 sont publiés ; 71, 72 et 74 n'entrent que dans 9900 (qui inclut 76A).
- **Balance avant affectation** (classes 6/7 non soldées, pas de comptes 69/79) : le bilan n'est
  équilibré qu'en ajoutant le résultat. Il est porté au résultat reporté (14) et signalé : la
  décision d'affectation de l'assemblée reste à saisir.
- Montants : jamais de `float` (cellules Excel converties par leur représentation exacte).
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import cache
from importlib import resources

import openpyxl

from app.core.types import NiveauAlerte, TypeSource
from app.extraction.commun import ajouter_ligne, empreinte, source
from app.extraction.nombres import lire_date, lire_montant_belge, lire_montant_point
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
TOLERANCE = Decimal(1)  # écart d'équilibre toléré (arrondis du logiciel comptable)
CONFIANCE_A_VERIFIER = Decimal("0.7")
LIGNES_ENTETE = 40
MOTIF_COMPTE = re.compile(r"^\s*(\d{2,10})(?:\D|$)")
MOTIF_DATE = re.compile(r"(\d{2}[/.-]\d{2}[/.-]\d{4}|\d{4}-\d{2}-\d{2})")
MOTIF_DATE_COMPACTE = re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)")
_D = r"(\d{2}[/.-]\d{2}[/.-]\d{4}|\d{4}-\d{2}-\d{2})"
MOTIF_PERIODE = re.compile(rf"(?:du|van|from|periode)?\s*{_D}\s*(?:au|tot|to|a|-|–)\s*{_D}")

# Agrégats du schéma abrégé (ordre de calcul). Termes : (signe, code).
AGREGATS_BILAN: tuple[tuple[str, tuple[tuple[int, str], ...]], ...] = (
    ("22/27", tuple((1, c) for c in ("22", "23", "24", "25", "26", "27"))),
    ("21/28", ((1, "21"), (1, "22/27"), (1, "28"))),
    ("29", ((1, "290"), (1, "291"))),
    ("3", ((1, "30/36"), (1, "37"))),
    ("40/41", ((1, "40"), (1, "41"))),
    ("29/58", ((1, "29"), (1, "3"), (1, "40/41"), (1, "50/53"), (1, "54/58"), (1, "490/1"))),
    ("20/58", ((1, "20"), (1, "21/28"), (1, "29/58"))),
    ("130/1", ((1, "130"), (1, "1311"), (1, "1312"), (1, "1313"), (1, "1319"))),
    ("13", ((1, "130/1"), (1, "132"), (1, "133"))),
    ("160/5", ((1, "160"), (1, "161"), (1, "162"), (1, "163"), (1, "164/5"))),
    ("16", ((1, "160/5"), (1, "168"))),
    ("170/4", ((1, "172/3"), (1, "174/0"))),
    ("17", ((1, "170/4"), (1, "175"), (1, "176"), (1, "178/9"))),
    ("43", ((1, "430/8"), (1, "439"))),
    ("44", ((1, "440/4"), (1, "441"))),
    ("45", ((1, "450/3"), (1, "454/9"))),
    ("42/48", ((1, "42"), (1, "43"), (1, "44"), (1, "46"), (1, "45"), (1, "47/48"))),
    ("17/49", ((1, "17"), (1, "42/48"), (1, "492/3"))),
)
APPORT_CAPITAL = (
    ("10", ((1, "100"), (-1, "101"))),
    ("11", ((1, "1100/10"), (1, "1109/19"))),
    ("10/11", ((1, "10"), (1, "11"))),
)
APPORT_SANS_CAPITAL = (("10/11", ((1, "110"), (1, "111"))),)
CAPITAUX = (
    ("10/15", ((1, "10/11"), (1, "12"), (1, "13"), (1, "14"), (1, "15"), (-1, "19"))),
    ("10/49", ((1, "10/15"), (1, "16"), (1, "17/49"))),
)
AGREGATS_RESULTAT = (
    ("9900", ((1, "70"), (1, "71"), (1, "72"), (1, "74"), (1, "76A"), (-1, "60/61"))),
    (
        "9901",
        (
            (1, "9900"),
            (-1, "62"),
            (-1, "630"),
            (-1, "631/4"),
            (-1, "635/8"),
            (-1, "640/8"),
            (1, "649"),
            (-1, "66A"),
        ),
    ),
    ("75/76B", ((1, "75"), (1, "76B"))),
    ("65/66B", ((1, "65"), (1, "66B"))),
    ("9903", ((1, "9901"), (1, "75/76B"), (-1, "65/66B"))),
    ("9904", ((1, "9903"), (1, "780"), (-1, "680"), (-1, "67/77"))),
    ("9905", ((1, "9904"), (1, "789"), (-1, "689"))),
)
AGREGATS_AFFECTATION = (
    ("9906", ((1, "9905"), (1, "14P"))),
    ("691/2", ((1, "691"), (1, "6920"), (1, "6921"))),
    ("694/7", ((1, "694"), (1, "695"), (1, "696"), (1, "697"))),
)
# Rubriques internes au calcul, absentes du schéma abrégé (comprises dans 9900)
INTERNES = frozenset({"71", "72", "74"})
CODES_AFFECTATION = frozenset(
    {"14P", "691", "6920", "6921", "694", "695", "696", "697", "791/2", "794"}
)
DONT = {"753": ("753",)}  # « dont » : rubrique publiée en plus de son total (753 ⊂ 75)


@dataclass(frozen=True)
class Correspondance:
    prefixe: str
    code: str | None
    debit: bool  # sens normal : True = solde débiteur positif
    a_verifier: bool
    reference: str


@cache
def correspondances() -> tuple[Correspondance, ...]:
    """Table PCMN → rubrique (data/pcmn_mapping.csv), du préfixe le plus long au plus court."""
    fichier = resources.files("app.extraction").joinpath("data/pcmn_mapping.csv")
    with fichier.open(encoding="utf-8") as f:
        lignes = [
            Correspondance(
                prefixe=r["prefixe"],
                code=r["code"] or None,
                debit=r["sens"] == "D",
                a_verifier=r["statut"] == "A_VERIFIER",
                reference=r["reference"],
            )
            for r in csv.DictReader(f)
        ]
    return tuple(sorted(lignes, key=lambda c: -len(c.prefixe)))


def correspondance(compte: str) -> Correspondance | None:
    return next((c for c in correspondances() if compte.startswith(c.prefixe)), None)


# --- Lecture du fichier ------------------------------------------------------------------------


@dataclass
class Compte:
    numero: str
    libelle: str
    solde: Decimal  # débit − crédit
    ligne: int


def _normaliser(texte: object) -> str:
    t = unicodedata.normalize("NFKD", str(texte or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.lower()).strip()


def _decimal(valeur: object) -> Decimal | None:
    """Cellule → Decimal, sans calcul en float (représentation exacte de la cellule)."""
    if valeur is None or isinstance(valeur, bool):
        return None
    if isinstance(valeur, int | Decimal):
        return Decimal(valeur)
    if isinstance(valeur, float):
        return Decimal(repr(valeur))
    texte = str(valeur).strip().replace("€", "").replace(" ", " ").strip()
    if not texte or texte in {"-", "—"}:
        return None
    return lire_montant_belge(texte) or lire_montant_point(texte.replace(" ", ""))


def _lire_classeur(contenu: bytes) -> list[list[object]]:
    try:
        classeur = openpyxl.load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 — tout classeur illisible
        raise ExtractionError(f"Classeur Excel illisible : {e}") from e
    feuilles = [[list(r) for r in ws.iter_rows(values_only=True)] for ws in classeur.worksheets]
    # La feuille utile est celle qui contient le plus de numéros de compte
    return max(feuilles, key=lambda f: sum(1 for r in f if _numero_ligne(r)))


def _lire_csv(contenu: bytes) -> list[list[object]]:
    for encodage in ("utf-8-sig", "cp1252"):
        try:
            texte = contenu.decode(encodage)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover — cp1252 décode presque tout
        raise ExtractionError("Encodage du CSV non reconnu.")
    try:
        dialecte = csv.Sniffer().sniff(texte[:5000], delimiters=";,\t|")
        separateur = dialecte.delimiter
    except csv.Error:
        separateur = ";"
    return [list(r) for r in csv.reader(io.StringIO(texte), delimiter=separateur)]


def _numero(valeur: object) -> str | None:
    if isinstance(valeur, int) and not isinstance(valeur, bool):
        valeur = str(valeur)
    if not isinstance(valeur, str):
        return None
    m = MOTIF_COMPTE.match(valeur)
    return m.group(1) if m else None


def _numero_ligne(ligne: Sequence[object]) -> str | None:
    return next((n for v in ligne[:3] if (n := _numero(v))), None)


@dataclass(frozen=True)
class Colonnes:
    compte: int
    libelle: int | None
    debit: int | None
    credit: int | None
    solde: int | None


MOTS_COMPTE = ("compte", "numero", "account", "rekening", "nummer", "code")
ABREGES_COMPTE = frozenset({"n", "no", "nr", "num", "n compte"})
MOTS_LIBELLE = ("libelle", "intitule", "description", "omschrijving", "label", "nom", "naam")


def _est_debit(n: str) -> bool:
    return "debit" in n or "debet" in n


def _est_credit(n: str) -> bool:
    return "credit" in n


def _est_solde(n: str) -> bool:
    return "solde" in n or "saldo" in n or n == "balance"


def _colonnes(entete: Sequence[object]) -> Colonnes | None:
    """Repère les colonnes. Priorité : soldes débit/crédit > solde final > solde > mouvements."""
    noms = [_normaliser(v) for v in entete]

    def trouver(predicat: Callable[[str], bool]) -> list[int]:
        return [i for i, n in enumerate(noms) if n and predicat(n)]

    libelles = trouver(lambda n: any(m in n for m in MOTS_LIBELLE))
    comptes = [
        i
        for i in trouver(lambda n: n in ABREGES_COMPTE or any(m in n for m in MOTS_COMPTE))
        if i not in libelles
    ]
    if not comptes:
        return None
    libelle = libelles[0] if libelles else None
    sd = trouver(lambda n: _est_solde(n) and _est_debit(n))
    sc = trouver(lambda n: _est_solde(n) and _est_credit(n))
    if sd and sc:
        return Colonnes(comptes[0], libelle, sd[-1], sc[-1], None)
    soldes = trouver(lambda n: _est_solde(n) and not _est_debit(n) and not _est_credit(n))
    finals = [i for i in soldes if any(m in noms[i] for m in ("fin", "clotur", "eind", "final"))]
    if finals or soldes:
        return Colonnes(comptes[0], libelle, None, None, (finals or soldes)[-1])
    debits, credits = trouver(_est_debit), trouver(_est_credit)
    if debits and credits:
        return Colonnes(comptes[0], libelle, debits[-1], credits[-1], None)
    return None


def _cellule(ligne: Sequence[object], i: int | None) -> object:
    return ligne[i] if i is not None and i < len(ligne) else None


def lire_comptes(lignes: list[list[object]]) -> tuple[list[Compte], Colonnes, int]:
    """Comptes de la balance (numéro, libellé, solde débit − crédit) et ligne d'en-tête."""
    for i, ligne in enumerate(lignes[:LIGNES_ENTETE]):
        cols = _colonnes(ligne)
        if cols is None:
            continue
        comptes: list[Compte] = []
        for j, r in enumerate(lignes[i + 1 :], start=i + 2):
            numero = _numero(_cellule(r, cols.compte))
            if numero is None:
                continue  # totaux, titres de classe, lignes vides
            if cols.solde is not None:
                solde = _decimal(_cellule(r, cols.solde)) or ZERO
            else:
                solde = (_decimal(_cellule(r, cols.debit)) or ZERO) - (
                    _decimal(_cellule(r, cols.credit)) or ZERO
                )
            libelle = str(_cellule(r, cols.libelle) or "").strip()
            comptes.append(Compte(numero, libelle, solde, j))
        if comptes:
            return comptes, cols, i
    raise ExtractionError(
        "Balance comptable (PCMN) non reconnue : en-tête introuvable. Colonnes attendues : "
        "numéro de compte et "
        "débit / crédit (ou solde)."
    )


def est_balance(contenu: bytes) -> bool:
    """Vrai si le fichier (CSV ou Excel) ressemble à une balance : en-tête + comptes PCMN."""
    try:
        lignes = _lire_classeur(contenu) if contenu.startswith(b"PK") else _lire_csv(contenu)
        comptes, _, _ = lire_comptes(lignes)
    except (ExtractionError, ValueError):
        return False
    return len(comptes) >= 3  # noqa: PLR2004 — au moins trois comptes


# --- Dates -------------------------------------------------------------------------------------


def _dates(valeurs: Iterable[object]) -> list[date]:
    trouvees: list[date] = []
    for v in valeurs:
        if isinstance(v, datetime):
            trouvees.append(v.date())
        elif isinstance(v, date):
            trouvees.append(v)
        elif isinstance(v, str):
            trouvees += [d for t in MOTIF_DATE.findall(v) if (d := lire_date(t.replace(".", "/")))]
            for a, m, j in MOTIF_DATE_COMPACTE.findall(v):
                try:
                    trouvees.append(date(int(a), int(m), int(j)))
                except ValueError:
                    continue
    return trouvees


def _periode_explicite(texte: str) -> tuple[date, date] | None:
    for a, b in MOTIF_PERIODE.findall(_normaliser(texte)):
        d1, d2 = lire_date(a.replace(".", "/")), lire_date(b.replace(".", "/"))
        if d1 and d2 and d1 < d2:
            return d1, d2
    return None


def periode(entete: list[list[object]], nom_fichier: str) -> tuple[date | None, date, bool]:
    """(début, clôture, début supposé). Ordre : « du … au … » dans l'en-tête, puis dans le nom du
    fichier, puis une date seule dans le nom, enfin la plus récente date de l'en-tête."""
    texte_entete = " ".join(
        v.isoformat() if isinstance(v, date) else str(v) for ligne in entete for v in ligne if v
    )
    for texte in (texte_entete, nom_fichier):
        if (p := _periode_explicite(texte)) is not None:
            return p[0], p[1], False
    dates = _dates([nom_fichier]) or _dates(v for ligne in entete for v in ligne)
    if not dates:
        raise ExtractionError(
            "Date de clôture introuvable dans la balance. Indiquez la période dans l'en-tête "
            "(« du 01/01/2025 au 31/12/2025 ») ou dans le nom du fichier (« balance 2025-12-31 »)."
        )
    cloture = max(dates)
    debut = min(dates)
    if debut < cloture:
        return debut, cloture, False
    try:
        suppose = cloture.replace(year=cloture.year - 1) + timedelta(days=1)
    except ValueError:  # 29 février
        suppose = cloture.replace(year=cloture.year - 1, day=28) + timedelta(days=1)
    return suppose, cloture, True


# --- Rattachement aux rubriques ----------------------------------------------------------------


@dataclass
class Rubrique:
    valeur: Decimal = ZERO
    comptes: list[str] = field(default_factory=list)
    a_verifier: bool = False


def _sous_totaux(comptes: list[Compte]) -> set[str]:
    numeros = sorted({c.numero for c in comptes})
    return {
        n
        for i, n in enumerate(numeros)
        if any(m.startswith(n) and m != n for m in numeros[i + 1 : i + 2])
    }


def _code_compte(  # noqa: PLR0911 — un retour par règle de reclassement
    c: Compte, corr: Correspondance, avec_capital: bool
) -> tuple[str | None, str | None]:
    """Rubrique du compte (après reclassements PCMN) et motif du reclassement éventuel."""
    n, code = c.numero, corr.code
    if n.startswith(("110", "111")):
        if not avec_capital:
            return ("110" if n.startswith("110") else "111"), None
        if corr.prefixe in {"110", "111"}:
            return "1109/19", "apport hors capital sans sous-compte → « Autres » (1109/19)"
    if n.startswith("130") and not avec_capital:
        return "1319", "réserve légale d'une société sans capital → autres réserves indisponibles"
    if n.startswith("40") and c.solde < 0:
        return "440/4", "client créditeur → fournisseurs (PCMN, note 14)"
    if n.startswith("44") and not n.startswith("441") and c.solde > 0:
        return "40", "fournisseur débiteur → créances commerciales (PCMN, note 18)"
    if n.startswith("55") and c.solde < 0:
        return "430/8", "banque créditrice → dettes financières (PCMN, note 21)"
    return code, None


def extraire_balance(contenu: bytes, nom_fichier: str) -> ResultatExtraction:  # noqa: PLR0912, PLR0915
    lignes = _lire_classeur(contenu) if contenu.startswith(b"PK") else _lire_csv(contenu)
    comptes, cols, i_entete = lire_comptes(lignes)
    debut, cloture, debut_suppose = periode(lignes[: i_entete + 1], nom_fichier)
    resultat = ResultatExtraction(
        format=FormatDepot.BALANCE, fichier=nom_fichier, sha256=empreinte(contenu)
    )

    ignores = _sous_totaux(comptes)
    if ignores:
        resultat.alerter(
            "balance_sous_totaux",
            NiveauAlerte.INFO,
            f"{len(ignores)} ligne(s) de regroupement écartée(s) pour éviter un double comptage "
            f"({', '.join(sorted(ignores)[:8])}{'…' if len(ignores) > 8 else ''}).",  # noqa: PLR2004
        )
    retenus = [c for c in comptes if c.numero not in ignores and c.numero[0] in "1234567"]
    if cols.solde is not None:
        # Colonne « solde » unique : convention débit positif vérifiée sur les classes 6 et 7
        charges = sum((c.solde for c in retenus if c.numero[0] == "6"), ZERO)
        produits = sum((c.solde for c in retenus if c.numero[0] == "7"), ZERO)
        if charges < 0 < produits:
            retenus = [Compte(c.numero, c.libelle, -c.solde, c.ligne) for c in retenus]
            resultat.alerter(
                "balance_signe_inverse",
                NiveauAlerte.INFO,
                "Colonne « solde » en convention crédit positif : signes inversés à la lecture.",
            )
    equilibre = sum((c.solde for c in retenus), ZERO)
    if abs(equilibre) > TOLERANCE:
        resultat.alerter(
            "balance_desequilibree",
            NiveauAlerte.CRITIQUE,
            f"Balance non équilibrée : total débit − total crédit = {equilibre} €. Vérifiez "
            "qu'elle est complète (toutes les classes 1 à 7).",
        )

    avec_capital = any(c.numero.startswith("100") and c.solde != 0 for c in retenus)
    rubriques: dict[str, Rubrique] = {}
    non_rattaches: list[Compte] = []
    reclasses: list[str] = []
    for c in retenus:
        if c.solde == 0:
            continue
        corr = correspondance(c.numero)
        if corr is None:
            non_rattaches.append(c)
            continue
        code, motif = _code_compte(c, corr, avec_capital)
        if code is None:
            continue  # 693 / 793 : contrepartie de 14, déjà au bilan
        if motif:
            reclasses.append(f"{c.numero} ({motif})")
        info = correspondance_code(code)
        debit = info if info is not None else corr.debit
        r = rubriques.setdefault(code, Rubrique())
        r.valeur += c.solde if debit else -c.solde
        r.comptes.append(c.numero)
        r.a_verifier |= corr.a_verifier
        for dont, prefixes in DONT.items():
            if c.numero.startswith(prefixes):
                d = rubriques.setdefault(dont, Rubrique())
                d.valeur += -c.solde
                d.comptes.append(c.numero)

    if reclasses:
        resultat.alerter(
            "balance_reclassements",
            NiveauAlerte.INFO,
            f"Reclassements selon le signe du solde : {'; '.join(reclasses[:6])}"
            f"{' …' if len(reclasses) > 6 else ''}.",  # noqa: PLR2004
        )
    if non_rattaches:
        total = sum((c.solde for c in non_rattaches), ZERO)
        resultat.alerter(
            "balance_comptes_non_rattaches",
            NiveauAlerte.ATTENTION,
            f"{len(non_rattaches)} compte(s) sans rubrique (solde net {total} €) : "
            + ", ".join(f"{c.numero} {c.libelle}".strip() for c in non_rattaches[:8])
            + ". Ex. comptes d'attente (499) ou de liaison (18) à solder avant l'import.",
        )
    douteux = sorted(k for k, r in rubriques.items() if r.a_verifier)
    if douteux:
        resultat.alerter(
            "balance_correspondance_a_verifier",
            NiveauAlerte.ATTENTION,
            "Rubriques alimentées par des sous-comptes dont le rattachement n'est pas confirmé "
            f"par la référence PCMN : {', '.join(douteux)} (confiance réduite, à valider).",
        )

    # Affectation : comptes 69/79 présents (balance après affectation) ou résultat à reporter
    resultat_classes_67 = -sum(
        (c.solde for c in retenus if c.numero[0] in "67" and not c.numero.startswith(("69", "79"))),
        ZERO,
    )
    affectee = any(c.numero.startswith(("69", "79")) and c.solde != 0 for c in retenus)
    ajout_14 = ZERO
    if not affectee and any(c.numero[0] in "67" for c in retenus):
        ajout_14 = resultat_classes_67
        if ajout_14 != 0:
            resultat.alerter(
                "balance_avant_affectation",
                NiveauAlerte.ATTENTION,
                f"Balance avant affectation : le résultat de l'exercice ({ajout_14} €) est porté "
                "au résultat reporté (14) pour équilibrer le bilan. Saisissez l'affectation "
                "décidée (réserves, dividendes en 47/48) à l'étape Validation.",
            )
    elif not any(c.numero[0] in "67" for c in retenus):
        resultat.alerter(
            "balance_sans_resultats",
            NiveauAlerte.ATTENTION,
            "Aucun compte de charges ni de produits (classes 6 et 7) : compte de résultats vide.",
        )

    # Valeurs par code, puis agrégats
    valeurs: dict[str, Decimal] = {k: r.valeur for k, r in rubriques.items()}
    if ajout_14:
        valeurs["14"] = valeurs.get("14", ZERO) + ajout_14
    calculs: dict[str, str] = {}
    etapes = (
        AGREGATS_BILAN
        + (APPORT_CAPITAL if avec_capital else APPORT_SANS_CAPITAL)
        + CAPITAUX
        + AGREGATS_RESULTAT
        + (AGREGATS_AFFECTATION if affectee else ())
    )
    for code, termes in etapes:
        valeurs[code] = sum((s * valeurs.get(t, ZERO) for s, t in termes), ZERO)
        calculs[code] = " ".join(f"{'+' if s > 0 else '−'} {t}" for s, t in termes).removeprefix(
            "+ "
        )

    duree = duree_en_mois(debut, cloture)
    exercice = ExerciceExtrait(date_debut=debut, date_cloture=cloture, duree_mois=duree)
    resultat.metadonnees = MetadonneesDepot(
        schema_comptes=Schema.ABREGE,
        avec_capital=avec_capital,
        code_modele="m01-f" if avec_capital else "m81-f",
        devise="EUR",
        type_depot="balance",
    )
    if debut_suppose:
        resultat.alerter(
            "balance_debut_suppose",
            NiveauAlerte.ATTENTION,
            f"Date de début introuvable : exercice de 12 mois supposé (du {debut:%d/%m/%Y} au "
            f"{cloture:%d/%m/%Y}). Corrigez-la si l'exercice est plus court ou plus long.",
        )
    for code in sorted(valeurs):
        if code in INTERNES or (code in CODES_AFFECTATION and not affectee):
            continue
        rub = rubriques.get(code)
        if rub is not None:
            detail = f"comptes {', '.join(rub.comptes[:12])}{' …' if len(rub.comptes) > 12 else ''}"  # noqa: PLR2004
        elif code in calculs:
            detail = f"calculé : {calculs[code]}"
        else:
            detail = "aucun compte mouvementé"
        if code == "14" and ajout_14:
            detail += f" ; + résultat de l'exercice non affecté ({ajout_14})"
        src = source(TypeSource.BALANCE, nom_fichier, detail=detail)
        confiance = CONFIANCE_A_VERIFIER if rub is not None and rub.a_verifier else Decimal(1)
        ajouter_ligne(resultat, exercice, code, valeurs[code], src, confiance)
    resultat.exercices.append(exercice)
    return resultat


@cache
def _sens_par_code() -> dict[str, bool]:
    sens: dict[str, bool] = {}
    for c in correspondances():
        if c.code is not None:
            sens.setdefault(c.code, c.debit)
    return sens


def correspondance_code(code: str) -> bool | None:
    """Sens normal (débit ?) de la rubrique : sert aux comptes reclassés (ex. 55 → 430/8)."""
    return _sens_par_code().get(code)

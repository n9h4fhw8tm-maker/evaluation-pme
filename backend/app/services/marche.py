"""Paramètres de marché mis à jour en un clic depuis les sources publiques (phase 16).

Sources (téléchargées par le serveur local, aucune donnée du dossier n'est envoyée) :
- taux sans risque `rf_olo_10_ans` : BCE, série IRS.M.BE.L.L40.CI.0000.EUR.N.Z (Belgique,
  taux à long terme — obligations d'État à 10 ans, critère de convergence ; moyenne mensuelle) ;
- coût du crédit aux entreprises `taux_credit_entreprises` : BCE, série
  MIR.M.BE.B.A2I.AM.R.A.2240.EUR.N (Belgique, indicateur composite du coût d'emprunt des
  sociétés non financières, nouveaux crédits) ;
- prime de risque du marché `prime_risque_marche` : A. Damodaran (NYU Stern), « Country Risk
  Premiums », prime d'un marché mature (implied ERP) ; la prime pays de la Belgique est
  indiquée sans être ajoutée, le taux OLO l'intégrant déjà.

Règles : valeur de la période de la date d'évaluation (à défaut d'une date, la dernière
publiée) ; jamais appliquée sans validation de l'analyste ; chaque valeur appliquée devient
une hypothèse du dossier avec sa source (série, période, date de téléchargement). Les taux
légaux (ISOC, précompte, droits d'enregistrement, ONSS…) n'ont pas de source téléchargeable :
ils sont signalés à vérifier, avec le lien officiel.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation

import openpyxl
from pydantic import Field

from app.core.parametres import JeuParametres
from app.core.types import Modele, MontantOpt
from app.retraitements.hypotheses import HypotheseEffective

BCE = "https://data-api.ecb.europa.eu/service/data"
SERIE_OLO = "IRS/M.BE.L.L40.CI.0000.EUR.N.Z"
SERIE_CREDIT = "MIR/M.BE.B.A2I.AM.R.A.2240.EUR.N"
DAMODARAN = "https://pages.stern.nyu.edu/~adamodar/pc/datasets/ctryprem.xlsx"
ECART_DAMODARAN_JOURS = 183  # au-delà : estimation éloignée de la date d'évaluation

#: paramètres légaux, sans source téléchargeable : lien officiel à consulter
LIENS_LEGAUX = {
    "isoc_taux_normal": "https://finances.belgium.be/fr/entreprises/impot_des_societes/taux_d_imposition",
    "isoc_taux_reduit_pme": "https://finances.belgium.be/fr/entreprises/impot_des_societes/taux_d_imposition",
    "isoc_tranche_taux_reduit": "https://finances.belgium.be/fr/entreprises/impot_des_societes/taux_d_imposition",
    "isoc_remuneration_minimale_dirigeant": "https://finances.belgium.be/fr/entreprises/impot_des_societes/taux_d_imposition",
    "isoc_remuneration_minimale_dirigeant_2027": "https://finances.belgium.be/fr/entreprises/impot_des_societes/taux_d_imposition",
    "precompte_mobilier_dividendes": "https://eservices.minfin.fgov.be/myminfin-web/pages/fisconet",
    "tva_taux_normal": "https://finances.belgium.be/fr/entreprises/tva",
    "onss_taux_patronal_marchand": "https://www.socialsecurity.be/employer/instructions/dmfa/fr/latest/instructions/socialsecuritycontributions/contributions/workercontributions.html",
    "droits_enregistrement_wallonie": "https://finances.wallonie.be",
    "droits_enregistrement_bruxelles": "https://fiscalite.brussels",
    "droits_enregistrement_flandre": "https://www.vlaanderen.be/belastingen-en-begroting/vlaamse-belastingen",
}  # fmt: skip
ANCIENNETE_MAX_JOURS = 365

Telecharger = Callable[[str], bytes]


class MarcheIndisponibleError(RuntimeError):
    """Source injoignable ou réponse illisible."""


class PropositionMarche(Modele):
    cle: str
    libelle: str
    valeur_actuelle: MontantOpt = None
    source_actuelle: str | None = None
    valeur_proposee: MontantOpt = None
    periode: str | None = None  # « 2026-10 », « mise à jour du 01/01/2026 »
    date_source: date | None = None
    source: str | None = None
    lien: str | None = None
    avertissement: str | None = None
    erreur: str | None = None


class ParametreAVerifier(Modele):
    cle: str
    description: str
    valeur: MontantOpt = None
    date_valeur: date | None = None
    source: str
    lien: str
    motif: str


class PropositionsMarche(Modele):
    date_reference: date
    date_evaluation: bool  # la date de référence est la date d'évaluation du dossier
    propositions: list[PropositionMarche] = Field(default_factory=list)
    a_verifier: list[ParametreAVerifier] = Field(default_factory=list)


# --- Lecture des sources (fonctions pures, testées hors ligne) -----------------------------------


def lire_serie_bce(contenu: bytes) -> tuple[Decimal, str]:
    """(taux en fraction, période « AAAA-MM ») de la dernière observation d'un CSV de la BCE."""
    lignes = list(csv.DictReader(io.StringIO(contenu.decode("utf-8-sig"))))
    obs = [x for x in lignes if (x.get("OBS_VALUE") or "").strip()]
    if not obs:
        raise MarcheIndisponibleError("aucune observation publiée pour cette période")
    dernier = max(obs, key=lambda x: x["TIME_PERIOD"])
    try:
        return Decimal(dernier["OBS_VALUE"].strip()) / 100, dernier["TIME_PERIOD"]
    except InvalidOperation as exc:
        raise MarcheIndisponibleError("valeur illisible dans la réponse de la BCE") from exc


def lire_damodaran(contenu: bytes) -> tuple[Decimal, Decimal | None, Decimal | None, date | None]:
    """(prime d'un marché mature, prime pays Belgique, prime totale Belgique, date de mise à
    jour) depuis la feuille « ERPs by country » de ctryprem.xlsx."""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
        ws = wb["ERPs by country"]
    except Exception as exc:  # noqa: BLE001 — fichier modifié ou illisible
        raise MarcheIndisponibleError("fichier Damodaran illisible") from exc
    mature: Decimal | None = None
    maj: date | None = None
    pays = total = None
    for ligne in ws.iter_rows(values_only=True):
        tete = str(ligne[0] or "").strip().lower()
        if tete.startswith("date of update") and len(ligne) > 1 and hasattr(ligne[1], "date"):
            maj = ligne[1].date()
        elif tete.startswith("enter the current risk premium for a mature equity market"):
            mature = next((Decimal(str(v)) for v in ligne[1:] if isinstance(v, int | float)), None)
        elif tete == "belgium":
            total = Decimal(str(ligne[4])) if isinstance(ligne[4], int | float) else None
            pays = Decimal(str(ligne[5])) if isinstance(ligne[5], int | float) else None
    if mature is None:
        raise MarcheIndisponibleError("prime d'un marché mature introuvable dans le fichier")
    return mature, pays, total, maj


def _texte_taux(v: Decimal) -> str:
    return f"{(v * 100).quantize(Decimal('0.01'))} %".replace(".", ",")


def _fin_de_mois(periode: str) -> date:
    annee, mois = (int(x) for x in periode.split("-"))
    suivant = date(annee + mois // 12, mois % 12 + 1, 1)
    return date.fromordinal(suivant.toordinal() - 1)


# --- Propositions ---------------------------------------------------------------------------------


def _bce(  # noqa: PLR0913, PLR0917 — une série de la BCE et son libellé
    cle: str,
    libelle: str,
    serie: str,
    description: str,
    reference: date,
    telecharger: Telecharger,
) -> PropositionMarche:
    url = f"{BCE}/{serie}?format=csvdata&endPeriod={reference:%Y-%m}&lastNObservations=1"
    jeu_donnees, cle_serie = serie.split("/")
    p = PropositionMarche(
        cle=cle,
        libelle=libelle,
        lien=f"https://data.ecb.europa.eu/data/datasets/{jeu_donnees}/{jeu_donnees}.{cle_serie}",
    )
    try:
        valeur, periode = lire_serie_bce(telecharger(url))
    except MarcheIndisponibleError as exc:
        p.erreur = f"BCE : {exc}"
        return p
    p.valeur_proposee, p.periode, p.date_source = valeur, periode, _fin_de_mois(periode)
    p.source = f"BCE, série {jeu_donnees}.{cle_serie} ({description}), {periode}"
    if periode < f"{reference:%Y-%m}":
        p.avertissement = (
            f"Dernière donnée publiée : {periode} (la période du {reference:%d/%m/%Y} n'est "
            "pas encore disponible)."
        )
    return p


def _damodaran(reference: date, telecharger: Telecharger) -> PropositionMarche:
    p = PropositionMarche(
        cle="prime_risque_marche",
        libelle="Prime de risque du marché",
        lien="https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ctryprem.html",
    )
    try:
        mature, pays, total, maj = lire_damodaran(telecharger(DAMODARAN))
    except MarcheIndisponibleError as exc:
        p.erreur = f"Damodaran : {exc}"
        return p
    p.valeur_proposee, p.date_source = mature, maj
    p.periode = f"mise à jour du {maj:%d/%m/%Y}" if maj else "dernière mise à jour"
    p.source = (
        f"A. Damodaran (NYU Stern), Country Risk Premiums, {p.periode} : prime d'un marché "
        f"mature {_texte_taux(mature)}"
        + (
            f" ; Belgique : prime pays {_texte_taux(pays)}, prime totale {_texte_taux(total)}"
            " (prime pays non ajoutée : comprise dans l'OLO)"
            if pays is not None and total is not None
            else ""
        )
    )
    if maj is not None and abs((reference - maj).days) > ECART_DAMODARAN_JOURS:
        p.avertissement = (
            f"Estimation du {maj:%d/%m/%Y}, éloignée de plus de 6 mois de la date de référence "
            f"({reference:%d/%m/%Y}) : à confronter à l'estimation de la période."
        )
    return p


def a_verifier(
    jeu: JeuParametres, hyp: dict[str, HypotheseEffective], reference: date
) -> list[ParametreAVerifier]:
    """Taux légaux sans source téléchargeable : à vérifier (marqués « à vérifier » ou datés de
    plus de 12 mois), avec le lien officiel. Une valeur saisie pour le dossier n'est pas listée."""
    resultat = []
    for cle, lien in LIENS_LEGAUX.items():
        p = jeu.parametres.get(cle)
        h = hyp.get(cle)
        if p is None or (h is not None and h.surchargee):
            continue
        ancien = p.date is not None and (reference - p.date).days > ANCIENNETE_MAX_JOURS
        if not (p.a_verifier or ancien):
            continue
        resultat.append(
            ParametreAVerifier(
                cle=cle,
                description=p.description,
                valeur=p.valeur,
                date_valeur=p.date,
                source=p.source,
                lien=lien,
                motif="valeur datée de plus de 12 mois" if ancien else "marqué « à vérifier »",
            )
        )
    return resultat


def propositions(
    jeu: JeuParametres,
    hyp: dict[str, HypotheseEffective],
    date_evaluation: date | None,
    telecharger: Telecharger,
    aujourd_hui: date,
) -> PropositionsMarche:
    reference = date_evaluation or aujourd_hui
    resultat = PropositionsMarche(
        date_reference=reference,
        date_evaluation=date_evaluation is not None,
        propositions=[
            _bce(
                "rf_olo_10_ans",
                "Taux sans risque (OLO 10 ans)",
                SERIE_OLO,
                "Belgique, obligations d'État à 10 ans, moyenne mensuelle",
                reference,
                telecharger,
            ),
            _damodaran(reference, telecharger),
            _bce(
                "taux_credit_entreprises",
                "Coût du crédit aux entreprises",
                SERIE_CREDIT,
                "Belgique, coût composite des nouveaux crédits aux sociétés non financières",
                reference,
                telecharger,
            ),
        ],
        a_verifier=a_verifier(jeu, hyp, reference),
    )
    for p in resultat.propositions:
        h = hyp.get(p.cle)
        if h is not None:
            p.valeur_actuelle, p.source_actuelle = h.valeur, h.source
    return resultat


def telecharger_http(url: str) -> bytes:
    """Téléchargement réel (proxy et certificats du système respectés)."""
    import httpx  # noqa: PLC0415 — chargé seulement à la demande

    try:
        r = httpx.get(url, timeout=30, follow_redirects=True)
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise MarcheIndisponibleError(f"source injoignable ({type(exc).__name__})") from exc
    return r.content

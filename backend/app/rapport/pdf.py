"""Rapport d'évaluation PDF (SPEC §11) : gabarit Jinja2 rendu par WeasyPrint.

Sections : 1 identification ; 2 date, contexte et objet ; 3 analyse historique et ratios ;
4 retraitements ; 5 méthodes retenues (étapes, ratios clés, tableaux) ; 6 méthodes écartées et
justification ; 7 synthèse (football field, fourchette, pondération, commentaire) ; 8 hypothèses
et sources ; 9 limites. Mêmes chiffres que l'écran (`synthese.dossier.evaluer_dossier`).
"""

from __future__ import annotations

import base64
from datetime import UTC, date, datetime
from decimal import Decimal
from importlib import resources
from typing import Any

import jinja2

from app.core.types import Modele
from app.models.dossier import Dossier
from app.rapport.format import date_be, montant, nombre, selon_unite, taux
from app.rapport.graphique import football_field
from app.synthese.dossier import EvaluationComplete
from app.synthese.sensibilite import Sensibilite

AGREGATS_CLES = [
    ("chiffre_affaires", "Chiffre d'affaires (70)"),
    ("base_activite", "Activité retenue (70 ou marge brute 9900)"),
    ("ebitda", "EBITDA"),
    ("ebit", "EBIT (9901)"),
    ("resultat_net", "Résultat de l'exercice (9904)"),
    ("capitaux_propres", "Capitaux propres (10/15)"),
    ("dette_financiere_nette", "Dette financière nette"),
    ("bfr_exploitation", "BFR d'exploitation"),
    ("total_bilan", "Total du bilan"),
]
LIGNES_PONT = [
    ("ebitda_comptable", "EBITDA comptable", False),
    ("ebitda_normatif", "EBITDA normatif", True),
    ("amortissements_et_provisions", "Amortissements, réductions de valeur, provisions", False),
    ("ebit_normatif", "EBIT normatif", True),
    ("resultat_financier_normatif", "Résultat financier normatif", False),
    ("impot_normatif", "Impôt normatif", False),
    ("resultat_net_normatif", "Résultat net normatif", True),
    ("capex", "Investissements", False),
    ("variation_bfr", "Variation du BFR", False),
    ("fcf_normatif", "FCF normatif", True),
]
FAMILLES = {
    "rentabilite": "Rentabilité",
    "croissance": "Croissance et stabilité",
    "liquidite": "Liquidité",
    "activite": "Activité",
    "solvabilite": "Solvabilité",
    "investissement": "Investissement",
    "defaillance": "Risque de défaillance",
}
OBJETS = {
    "cession_100": "Cession à 100 %",
    "minoritaire": "Participation minoritaire",
    "succession_donation": "Succession / donation",
    "apport": "Apport",
    "litige": "Litige",
    "levee_de_fonds": "Levée de fonds",
    "restructuration": "Restructuration",
}
PROFILS = {
    "holding": "Holding",
    "immobiliere": "Société immobilière",
    "pme_operationnelle": "PME opérationnelle",
    "croissance": "Croissance",
    "difficulte": "Difficulté",
}
REGIONS = {"bruxelles": "Bruxelles-Capitale", "wallonie": "Wallonie", "flandre": "Flandre"}
PERTINENCES = {"recommandee": "recommandée", "possible": "possible", "deconseillee": "déconseillée"}


class DocumentSource(Modele):
    nom: str
    format: str
    importe_le: date | None = None


STATUTS_PISTES = {
    "a_traiter": "À traiter",
    "retraitee": "Retraitée",
    "ecartee": "Écartée",
    "verifiee": "Vérifiée",
    "automatique": "Exclue automatiquement",
}
ALERTES_ANALYSE_EXCLUES = frozenset({"pistes_normalisation"})  # détaillées en section 4
RESULTATS_REVUE = {
    "anomalie_detectee": "Anomalie détectée",
    "aucune_anomalie": "Aucune anomalie",
    "non_verifiable": "Non vérifiable",
}


def _environnement() -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.PackageLoader("app.rapport", "templates"),
        autoescape=jinja2.select_autoescape(["html"]),
        undefined=jinja2.StrictUndefined,
    )
    env.filters |= {
        "montant": montant,
        "taux": taux,
        "nombre": nombre,
        "date_be": date_be,
        "unite": selon_unite,
    }
    return env


def contexte_rapport(
    dossier: Dossier,
    c: EvaluationComplete,
    *,
    fichiers: list[DocumentSource],
    version_parametres: str,
    date_secteurs: str | None,
    sensibilite: Sensibilite | None = None,
) -> dict[str, Any]:
    a = c.analyse
    ratios_par_famille: dict[str, list[Any]] = {}
    for serie in a.ratios:
        ratios_par_famille.setdefault(serie.famille, []).append(serie)
    alertes = [
        {"niveau": al.niveau.value, "message": al.message, "date": ctrl.date_cloture}
        for ctrl in a.controles
        for al in ctrl.alertes
        if al.niveau.value != "info"
    ] + [
        {"niveau": al.niveau.value, "message": al.message, "date": None}
        for al in a.alertes
        if al.code not in ALERTES_ANALYSE_EXCLUES
    ]
    ajustements = list(
        dict.fromkeys(
            lg.libelle for p in (a.normatif.ponts if a.normatif else []) for lg in p.lignes
        )
    )
    retenues = [r for r in c.evaluation.resultats if r.active or r.intermediaire]
    catalogue = {e.methode_id: e for e in c.evaluation.catalogue}
    ecartees = []
    for cfg in c.evaluation.configs:
        if cfg.active:
            continue
        entree = catalogue.get(cfg.methode_id)
        ecartees.append(
            {
                "methode_id": cfg.methode_id,
                "nom": (entree.nom if entree else cfg.methode_id)
                + (" — valeur liquidative" if cfg.instance.endswith("liquidation") else ""),
                "pertinence": PERTINENCES.get(entree.pertinence.niveau.value, "")
                if entree and entree.pertinence
                else "",
                "justification": cfg.justification_exclusion or "(justification à compléter)",
            }
        )
    hypotheses = [
        {
            "cle": h.cle,
            "valeur_texte": "à saisir"
            if h.valeur is None
            else nombre(h.valeur, 4).rstrip("0").rstrip(","),
            "source": h.source,
            "surchargee": h.surchargee,
            "a_verifier": h.a_verifier,
        }
        for h in a.hypotheses.values()
    ]
    limites = [
        f"{r.instance} non chiffrée : "
        + "; ".join(al.message for al in r.alertes if al.niveau.value == "critique")
        for r in c.evaluation.resultats
        if r.active and r.centrale is None
    ]
    ouvertes = [p for p in a.pistes if p.statut == "a_traiter" and p.type == "anomalie"]
    if ouvertes:
        limites.append(
            f"{len(ouvertes)} anomalie(s) de normalisation non traitée(s) "
            "(voir section 4) : le niveau de résultat récurrent retenu peut en être affecté."
        )
    if a.normatif and a.normatif.bfr_saisie_requise:
        limites.append(
            "BFR normatif non saisi : les méthodes qui en dépendent ne sont pas chiffrées."
        )
    pont_lignes: list[tuple[str, str]] = []
    if a.qoe:
        vues: dict[str, str] = {}
        for p in a.qoe.pont:
            for lg in p.lignes:
                cle = f"{lg.famille}|{int(lg.automatique)}"
                prefixe = f"{lg.famille}. " if lg.famille != "saisi" else ""
                vues.setdefault(cle, prefixe + lg.libelle)
        pont_lignes = list(vues.items())

    def pont_montant(p: Any, cle: str) -> Any:  # noqa: ANN401 — ligne du pont (Decimal ou None)
        return next(
            (lg.montant for lg in p.lignes if f"{lg.famille}|{int(lg.automatique)}" == cle),
            None,
        )

    logo = resources.files("app.rapport").joinpath("templates/logo-optivy.png").read_bytes()
    bce = dossier.societe.bce
    return {
        "d": dossier,
        "c": c,
        "bce": f"{bce[:4]}.{bce[4:7]}.{bce[7:]}" if bce and len(bce) == 10 else bce,
        "css": resources.files("app.rapport").joinpath("templates/rapport.css").read_text("utf-8"),
        "logo": "data:image/png;base64," + base64.b64encode(logo).decode(),
        "genere_le": datetime.now(UTC).strftime("%d/%m/%Y"),
        "version_parametres": version_parametres,
        "date_secteurs": date_secteurs,
        "agregats_cles": AGREGATS_CLES,
        "ratios_par_famille": list(ratios_par_famille.items()),
        "familles": FAMILLES,
        "objets": OBJETS,
        "profils": PROFILS,
        "regions": REGIONS,
        "alertes_analyse": alertes,
        "lignes_pont": LIGNES_PONT,
        "ajustements": ajustements,
        "retenues": retenues,
        "ecartees": ecartees,
        "graphique": football_field(c.synthese),
        "renvois": list(dict.fromkeys(lg.renvoi for lg in c.synthese.lignes if lg.renvoi)),
        "hypotheses": hypotheses,
        "fichiers": fichiers,
        "limites": limites,
        "statuts_pistes": STATUTS_PISTES,
        "resultats_revue": RESULTATS_REVUE,
        "pont_lignes": pont_lignes,
        "pont_montant": pont_montant,
        "questions_ouvertes": [q for q in (a.qoe.questions if a.qoe else []) if not q.repondue],
        "questions_repondues": [q for q in (a.qoe.questions if a.qoe else []) if q.repondue],
        "sensibilite": sensibilite,
    }


def rendre_html(dossier: Dossier, c: EvaluationComplete, **options: Any) -> str:  # noqa: ANN401
    return (
        _environnement()
        .get_template("rapport.html")
        .render(contexte_rapport(dossier, c, **options))
    )


def generer_pdf(
    dossier: Dossier,
    c: EvaluationComplete,
    *,
    fichiers: list[DocumentSource],
    version_parametres: str,
    date_secteurs: str | None,
    sensibilite: Sensibilite | None = None,
) -> bytes:
    import weasyprint  # noqa: PLC0415 — dépendance lourde, chargée à la demande

    html = rendre_html(
        dossier,
        c,
        fichiers=fichiers,
        version_parametres=version_parametres,
        date_secteurs=date_secteurs,
        sensibilite=sensibilite,
    )
    return bytes(weasyprint.HTML(string=html).write_pdf())


__all__ = ["Decimal", "DocumentSource", "generer_pdf", "rendre_html"]

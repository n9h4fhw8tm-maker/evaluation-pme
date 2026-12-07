"""Contenu de la présentation client « prête à remettre » (style banque d'affaires).

Construit à partir de l'évaluation complète (`synthese.dossier.evaluer_dossier`) : aucun calcul
nouveau, seulement une sélection et une mise en forme des résultats déjà tracés. Chaque page porte
une phrase-message (le constat principal) et sa source.

Plan : couverture, avertissement, sommaire ; 1. Synthèse ; 2. La société (profil, performance,
structure financière, normalisation) ; 3. Évaluation (méthodologie, une page par méthode retenue,
football field, de la valeur 100 % à la valeur par action) ; 4. Conclusion ; annexes (hypothèses,
ratios, sources) ; contact.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from app.methodes.base import MethodResult, Tableau
from app.models.dossier import Dossier
from app.presentation.modele import (
    BarreFourchette,
    Bloc,
    BlocGraphique,
    BlocKpis,
    BlocPuces,
    BlocTableau,
    Diapositive,
    Emetteur,
    EtapeCascade,
    GraphiqueBarres,
    GraphiqueCascade,
    GraphiqueFourchettes,
    Kpi,
    Presentation,
    Serie,
    TableauDiapo,
)
from app.rapport.format import VIDE, date_be, montant, nombre, selon_unite, taux
from app.rapport.pdf import FAMILLES, OBJETS, PROFILS, DocumentSource
from app.synthese.commentaire import SECTIONS
from app.synthese.dossier import EvaluationComplete

SOURCE_COMPTES = (
    "Source : comptes annuels déposés à la Banque nationale de Belgique ; calculs Optivy."
)
SOURCE_EVALUATION = (
    "Source : calculs Optivy sur la base des comptes annuels et des hypothèses listées en annexe."
)
MAX_ETAPES = 7
MAX_LIGNES_TABLEAU = 11
MAX_COLONNES_TABLEAU = 6
MAX_PUCES = 6
UN = Decimal(1)
FAMILLES_METHODES = {
    "patrimoniale": "Patrimoniale",
    "rendement": "Rendement",
    "flux": "Flux actualisés",
    "marche": "Marché",
    "mixte": "Mixte",
    "acheteur": "Vision acheteur",
    "fiscale": "Fiscale (art. 102 CIR)",
}
RATIOS_ANNEXE = [
    "tcam_activite",
    "marge_ebitda",
    "marge_ebit",
    "marge_nette",
    "roe",
    "roce",
    "solvabilite",
    "gearing",
    "dette_nette_ebitda",
    "liquidite_generale",
    "bfr_jours",
    "capex_activite",
]
RATIOS_PERFORMANCE = ["marge_ebitda", "marge_nette", "roe"]
RATIOS_STRUCTURE = [
    "solvabilite",
    "gearing",
    "dette_nette_ebitda",
    "liquidite_generale",
    "bfr_jours",
]
LIBELLES_HYPOTHESES = {
    "rf_olo_10_ans": "Taux sans risque (OLO 10 ans)",
    "prime_risque_marche": "Prime de risque du marché",
    "prime_taille": "Prime de taille",
    "prime_specifique": "Prime spécifique",
    "croissance_terminale": "Croissance terminale",
    "decote_illiquidite": "Décote d'illiquidité",
    "decote_minoritaire": "Décote minoritaire",
    "prime_controle": "Prime de contrôle",
    "isoc_taux_normal": "Impôt des sociétés (taux normal)",
    "dscr_minimum": "DSCR minimum (LBO)",
}
AVERTISSEMENT = [
    "Ce document a été préparé par {emetteur} à l'attention exclusive de son destinataire, dans le "
    "cadre de la mission décrite en page de synthèse. Il est strictement confidentiel et ne peut "
    "être communiqué à des tiers, reproduit ou utilisé à d'autres fins sans accord écrit "
    "préalable.",
    "Les analyses reposent sur les comptes annuels publiés à la Banque nationale de Belgique, sur "
    "les informations communiquées et sur les hypothèses détaillées en annexe. Ces informations "
    "n'ont fait l'objet ni d'un audit ni d'une vérification indépendante.",
    "Les valeurs présentées constituent une estimation à la date d'évaluation indiquée. Elles "
    "dépendent d'hypothèses de marché et de projections par nature incertaines ; elles ne "
    "constituent ni une attestation d'équité (fairness opinion), ni un conseil en investissement, "
    "ni une garantie quant au prix qui pourrait être obtenu lors d'une transaction.",
    "Les hypothèses retenues sous-jacentes aux informations financières prospectives sont "
    "susceptibles de différer des réalisations, puisque des événements anticipés ne se "
    "produisent souvent pas comme prévu, et l'écart pourrait être significatif.",
]


# --- Accès aux données -------------------------------------------------------------------------


def _dates(c: EvaluationComplete) -> list[str]:
    return [e.date_cloture for e in c.analyse.exercices]


def _agregat(c: EvaluationComplete, cle: str, date_iso: str) -> Decimal | None:
    calc = c.analyse.agregats.get(date_iso, {}).get(cle)
    return calc.valeur if calc else None


def _ratio(c: EvaluationComplete, rid: str, date_iso: str) -> str:
    serie = next((s for s in c.analyse.ratios if s.id == rid), None)
    if serie is None:
        return VIDE
    v = next((v for v in serie.valeurs if v.date_cloture.isoformat() == date_iso), None)
    return selon_unite(v.calcul.valeur, serie.unite) if v else VIDE


def _libelle_ratio(c: EvaluationComplete, rid: str) -> str:
    serie = next((s for s in c.analyse.ratios if s.id == rid), None)
    return serie.libelle if serie else rid


def _annee(date_iso: str) -> str:
    return date_iso[:4]


def _fourchette(basse: Decimal | None, haute: Decimal | None, decimales: int = 0) -> str:
    return f"{montant(basse, decimales)} – {montant(haute, decimales)}"


def _retenues(c: EvaluationComplete) -> list[MethodResult]:
    poids = {lg.instance for lg in c.synthese.lignes}
    return [r for r in c.evaluation.resultats if r.instance in poids]


def _nom_methode(r: MethodResult) -> str:
    variante = " — liquidation" if r.instance.endswith("liquidation") else ""
    return f"{r.methode_id} — {r.nom}{variante}{'*' if r.renvoi else ''}"


def _projet(dossier: Dossier) -> str:
    return dossier.contexte.nom_code or dossier.societe.denomination


def _puces_commentaire(texte: str) -> dict[str, list[str]]:
    """Découpe le commentaire (trame ou texte de l'analyste) par rubrique de la trame."""
    puces: dict[str, list[str]] = {}
    courante = "Commentaire"
    for brut in texte.splitlines():
        ligne = brut.strip()
        if not ligne:
            continue
        if ligne in SECTIONS:
            courante = ligne
            continue
        puces.setdefault(courante, []).append(ligne.removeprefix("- ").strip())
    return puces


# --- Pages -------------------------------------------------------------------------------------


def _couverture(dossier: Dossier, c: EvaluationComplete, emetteur: Emetteur) -> Diapositive:
    objet = dossier.contexte.objet
    return Diapositive(
        genre="couverture",
        titre=f"Évaluation de {_projet(dossier)}",
        message=OBJETS.get(objet.value, "") if objet else "Évaluation des fonds propres",
        source=f"Date d'évaluation : {date_be(dossier.contexte.date_evaluation)}",
        gauche=[BlocPuces(puces=[emetteur.societe] + ([emetteur.nom] if emetteur.nom else []))],
    )


def _avertissement(emetteur: Emetteur) -> Diapositive:
    return Diapositive(
        genre="avertissement",
        titre="Avertissement",
        gauche=[BlocPuces(puces=[p.format(emetteur=emetteur.societe) for p in AVERTISSEMENT])],
    )


def _synthese(dossier: Dossier, c: EvaluationComplete) -> Diapositive:
    s = c.synthese
    v = s.valeur_100
    kpis = [
        Kpi(
            libelle="Valeur de 100 % des fonds propres",
            valeur=montant(v.centrale),
            detail=f"Fourchette {montant(v.basse)} – {montant(v.haute)}",
            accent=True,
        )
    ]
    if s.quote_part != UN:
        kpis.append(
            Kpi(
                libelle=f"Valeur de la quote-part ({taux(s.quote_part, 0)})",
                valeur=montant(s.valeur_quote_part.centrale),
                detail=_fourchette(s.valeur_quote_part.basse, s.valeur_quote_part.haute),
            )
        )
    if s.nombre_actions:
        kpis.append(
            Kpi(
                libelle=f"Valeur par action ({nombre(s.nombre_actions, 0)} actions)",
                valeur=montant(s.valeur_par_action.centrale, 2),
                detail=_fourchette(s.valeur_par_action.basse, s.valeur_par_action.haute, 2),
            )
        )
    dates = _dates(c)
    puces = [
        "Approche retenue : "
        + ", ".join(f"{lg.methode_id} {lg.nom} ({taux(lg.poids, 0)})" for lg in s.lignes)
        + ".",
        (
            "Contexte : participation minoritaire, décote appliquée selon les méthodes."
            if s.contexte == "minoritaire"
            else "Contexte : acquisition du contrôle."
        ),
    ]
    if dates:
        n = dates[-1]
        puces.append(
            f"Exercice {_annee(n)} : activité {montant(_agregat(c, 'base_activite', n))}, "
            f"EBITDA {montant(_agregat(c, 'ebitda', n))}, résultat net "
            f"{montant(_agregat(c, 'resultat_net', n))}."
        )
        puces.append(
            f"Capitaux propres {montant(_agregat(c, 'capitaux_propres', n))} ; dette financière "
            f"nette {montant(_agregat(c, 'dette_financiere_nette', n))}."
        )
    if s.ecarts:
        e = max(s.ecarts, key=lambda x: x.ecart)
        puces.append(
            f"Écart de {taux(e.ecart, 0)} entre {e.instance_a} et {e.instance_b} : {e.causes}."
        )
    return Diapositive(
        genre="contenu",
        titre="Synthèse de l'évaluation",
        message=f"Une valeur de {montant(v.centrale)} pour 100 % des fonds propres de "
        f"{_projet(dossier)}, dans une fourchette de {montant(v.basse)} à {montant(v.haute)}",
        gauche=[
            BlocKpis(kpis=kpis),
            BlocTableau(
                tableau=TableauDiapo(
                    titre="Méthodes retenues",
                    colonnes=["Méthode", "Valeur centrale", "Poids"],
                    lignes=[
                        [f"{lg.methode_id} — {lg.nom}", montant(lg.centrale), taux(lg.poids, 0)]
                        for lg in s.lignes
                    ],
                    largeur_premiere=Decimal("0.55"),
                )
            ),
        ],
        droite=[BlocPuces(titre="Points clés", puces=puces[:MAX_PUCES])],
        proportion=Decimal("0.48"),
        source=SOURCE_EVALUATION,
    )


def _profil(dossier: Dossier, c: EvaluationComplete) -> Diapositive:
    soc, ctx = dossier.societe, dossier.contexte
    bce = soc.bce
    lignes = [
        ["Dénomination", soc.denomination],
        [
            "Numéro d'entreprise",
            f"{bce[:4]}.{bce[4:7]}.{bce[7:]}" if bce and len(bce) == 10 else VIDE,
        ],  # noqa: PLR2004
        ["Forme juridique", soc.forme_juridique or VIDE],
        ["Siège", soc.siege or VIDE],
        ["Profil", PROFILS.get(ctx.profil.value, VIDE) if ctx.profil else VIDE],
        ["Secteur de référence", ctx.secteur_reference or VIDE],
        ["Objet de l'évaluation", OBJETS.get(ctx.objet.value, VIDE) if ctx.objet else VIDE],
        ["Date d'évaluation", date_be(ctx.date_evaluation)],
        ["Quote-part évaluée", taux(ctx.quote_part_evaluee, 0)],
    ]
    dates = _dates(c)
    kpis: list[Kpi] = []
    if dates:
        n = dates[-1]
        prec = dates[-2] if len(dates) > 1 else None

        def kpi(cle: str, libelle: str) -> Kpi:
            return Kpi(
                libelle=libelle,
                valeur=montant(_agregat(c, cle, n)),
                detail=f"{_annee(prec)} : {montant(_agregat(c, cle, prec))}" if prec else None,
            )

        kpis = [
            kpi("base_activite", f"Activité {_annee(n)}"),
            kpi("ebitda", "EBITDA"),
            kpi("resultat_net", "Résultat net"),
            kpi("capitaux_propres", "Capitaux propres"),
        ]
    return Diapositive(
        genre="contenu",
        titre="Profil de la société",
        message=f"{soc.denomination} : {len(dates)} exercice(s) analysé(s), "
        f"de {_annee(dates[0]) if dates else VIDE} à {_annee(dates[-1]) if dates else VIDE}",
        gauche=[
            BlocTableau(
                tableau=TableauDiapo(
                    colonnes=["", ""], lignes=lignes, entete=False, largeur_premiere=Decimal("0.4")
                )
            )
        ],
        droite=[BlocKpis(kpis=kpis)] if kpis else [],
        proportion=Decimal("0.55"),
        source=SOURCE_COMPTES,
    )


def _table_ratios(c: EvaluationComplete, ids: list[str], dates: list[str]) -> TableauDiapo:
    return TableauDiapo(
        colonnes=["", *(_annee(d) for d in dates)],
        lignes=[[_libelle_ratio(c, rid), *(_ratio(c, rid, d) for d in dates)] for rid in ids],
    )


def _performance(c: EvaluationComplete) -> Diapositive | None:
    dates = _dates(c)
    if not dates:
        return None
    graphique = GraphiqueBarres(
        titre="Activité, EBITDA et résultat net (€)",
        categories=[_annee(d) for d in dates],
        series=[
            Serie(nom=nom, valeurs=[_agregat(c, cle, d) for d in dates])
            for cle, nom in (
                ("base_activite", "Activité"),
                ("ebitda", "EBITDA"),
                ("resultat_net", "Résultat net"),
            )
        ],
    )
    tcam = _ratio(c, "tcam_activite", dates[-1])
    return Diapositive(
        genre="contenu",
        titre="Performance historique",
        message=f"Activité de {montant(_agregat(c, 'base_activite', dates[-1]))} en "
        f"{_annee(dates[-1])}, croissance annuelle moyenne de {tcam} sur la période",
        gauche=[BlocGraphique(graphique=graphique)],
        droite=[
            BlocTableau(
                tableau=_table_ratios(c, ["tcam_activite", *RATIOS_PERFORMANCE], dates[-3:])
            )
        ],
        proportion=Decimal("0.6"),
        source=SOURCE_COMPTES + " Activité = chiffre d'affaires, ou marge brute (9900) s'il n'est "
        "pas publié.",
    )


def _structure(c: EvaluationComplete) -> Diapositive | None:
    dates = _dates(c)
    if not dates:
        return None
    graphique = GraphiqueBarres(
        titre="Capitaux propres et dette financière nette (€)",
        categories=[_annee(d) for d in dates],
        series=[
            Serie(
                nom="Capitaux propres", valeurs=[_agregat(c, "capitaux_propres", d) for d in dates]
            ),
            Serie(
                nom="Dette financière nette",
                valeurs=[_agregat(c, "dette_financiere_nette", d) for d in dates],
            ),
        ],
    )
    dfn = _agregat(c, "dette_financiere_nette", dates[-1])
    constat = (
        f"une trésorerie nette de {montant(-dfn)}"
        if dfn is not None and dfn < 0
        else f"une dette financière nette de {montant(dfn)}"
    )
    return Diapositive(
        genre="contenu",
        titre="Structure financière",
        message=f"Solvabilité de {_ratio(c, 'solvabilite', dates[-1])} et {constat} à la clôture "
        f"{_annee(dates[-1])}",
        gauche=[BlocGraphique(graphique=graphique)],
        droite=[BlocTableau(tableau=_table_ratios(c, RATIOS_STRUCTURE, dates[-3:]))],
        proportion=Decimal("0.6"),
        source=SOURCE_COMPTES + " Dette financière nette négative = trésorerie nette.",
    )


def _normalisation(c: EvaluationComplete) -> Diapositive | None:
    n = c.analyse.normatif
    if n is None or not n.ponts:
        return None
    p = n.ponts[-1]
    if p.ebitda_comptable.valeur is None or p.ebitda_normatif.valeur is None:
        return None
    etapes = [
        EtapeCascade(libelle="EBITDA comptable", montant=p.ebitda_comptable.valeur, total=True)
    ]
    etapes += [
        EtapeCascade(libelle=lg.libelle, montant=lg.montant)
        for lg in p.lignes
        if lg.montant is not None and lg.montant != 0 and lg.niveau.value == "exploitation"
    ]
    etapes.append(
        EtapeCascade(libelle="EBITDA normatif", montant=p.ebitda_normatif.valeur, total=True)
    )
    lignes = [
        ["EBITDA normatif", montant(p.ebitda_normatif.valeur)],
        ["EBIT normatif", montant(p.ebit_normatif.valeur)],
        ["Résultat net normatif", montant(p.resultat_net_normatif.valeur)],
        ["Investissements", montant(p.capex.valeur)],
        ["Variation du BFR", montant(p.variation_bfr.valeur)],
        ["Flux de trésorerie disponible normatif", montant(p.fcf_normatif.valeur)],
    ]
    ecart = p.ebitda_normatif.valeur - p.ebitda_comptable.valeur
    annee = _annee(p.date_cloture.isoformat())
    return Diapositive(
        genre="contenu",
        titre="Normalisation des résultats",
        message=f"EBITDA normatif {annee} de {montant(p.ebitda_normatif.valeur)} après "
        f"{montant(ecart)} d'ajustements de normalisation",
        gauche=[
            BlocGraphique(
                graphique=GraphiqueCascade(
                    titre=f"Pont EBITDA comptable → normatif {annee} (€)",
                    etapes=etapes,
                )
            )
        ],
        droite=[
            BlocTableau(
                tableau=TableauDiapo(
                    titre="Agrégats normatifs",
                    colonnes=["", _annee(p.date_cloture.isoformat())],
                    lignes=lignes,
                    totaux=[len(lignes) - 1],
                )
            )
        ],
        proportion=Decimal("0.6"),
        source="Source : comptes annuels ; retraitements justifiés par l'analyste (détail en "
        "annexe du rapport d'évaluation).",
    )


LIGNES_PLURIANNUELLES = [
    ("ebitda", True),
    ("amortissements", False),
    ("ebit", True),
    ("resultat_net", True),
    ("capex", False),
    ("fcf", True),
]


def _normalisation_pluriannuelle(c: EvaluationComplete) -> Diapositive | None:
    """Compte de résultats normalisé par exercice, moyenne pondérée et valeurs retenues."""
    nr = c.analyse.normalisation
    if nr is None or not nr.poids:
        return None
    dates = [d for d in nr.poids if nr.poids[d] > 0] or list(nr.poids)[-1:]
    detail = {lg.cle: lg for lg in nr.detail}
    lignes: list[list[str]] = []
    totaux: list[int] = []
    activite = nr.ligne("activite")
    if activite is not None:
        lignes.append(
            [
                activite.libelle + (" *" if activite.manuelle else ""),
                *(montant(activite.valeurs.get(d)) for d in dates),
                montant(activite.moyenne.valeur),
                montant(activite.retenue.valeur),
            ]
        )
    ebitda_compt = detail.get("ebitda_comptable")
    if ebitda_compt:
        lignes.append(
            [
                "EBITDA comptable",
                *(montant(ebitda_compt.valeurs.get(d)) for d in dates),
                montant(ebitda_compt.moyenne.valeur),
                "",
            ]
        )
    for lg in nr.detail:
        if lg.niveau == "exploitation":
            lignes.append(
                [
                    f"   {lg.libelle}",
                    *(montant(lg.valeurs.get(d)) for d in dates),
                    montant(lg.moyenne.valeur),
                    "",
                ]
            )
    for cle, total in LIGNES_PLURIANNUELLES:
        ligne = nr.ligne(cle)
        if ligne is None:
            continue
        if total:
            totaux.append(len(lignes))
        lignes.append(
            [
                ligne.libelle + (" *" if ligne.manuelle else ""),
                *(montant(ligne.valeurs.get(d)) for d in dates),
                "" if ligne.derivee else montant(ligne.moyenne.valeur),
                montant(ligne.retenue.valeur),
            ]
        )
    notes = [
        f"* {lg.libelle} fixé par l'analyste : {lg.manuelle.justification}"
        for lg in nr.lignes
        if lg.manuelle
    ]
    ebitda = nr.ligne("ebitda")
    return Diapositive(
        genre="contenu",
        titre="Compte de résultats normalisé",
        message=f"EBITDA normalisé retenu de {montant(ebitda.retenue.valeur if ebitda else None)} "
        f"({nr.description()})",
        gauche=[
            BlocTableau(
                tableau=TableauDiapo(
                    colonnes=[
                        "",
                        *(f"{_annee(d)} ({taux(nr.poids[d], 0)})" for d in dates),
                        "Moyenne pondérée",
                        "Retenu",
                    ],
                    lignes=lignes,
                    totaux=totaux,
                    largeur_premiere=Decimal("0.34"),
                    note=" ".join(notes) or None,
                )
            )
        ],
        proportion=UN,
        source="Années de référence et poids fixés par l'analyste ; EBIT, résultat net et FCF "
        "recalculés à partir des valeurs retenues. " + SOURCE_COMPTES,
    )


def _methodologie(c: EvaluationComplete) -> Diapositive:
    s = c.synthese
    retenues = TableauDiapo(
        titre="Méthodes retenues",
        colonnes=["Méthode", "Approche", "Valeur centrale", "Pondération", "Ajustement"],
        lignes=[
            [
                f"{lg.methode_id} — {lg.nom}{'*' if lg.renvoi else ''}",
                FAMILLES_METHODES.get(lg.famille, lg.famille),
                montant(lg.centrale),
                taux(lg.poids, 0),
                f"× {nombre(lg.facteur_contexte, 2)}",
            ]
            for lg in s.lignes
        ],
    )
    catalogue = {e.methode_id: e for e in c.evaluation.catalogue}
    ecartees = [
        [
            f"{cfg.methode_id} — {catalogue[cfg.methode_id].nom}"
            if cfg.methode_id in catalogue
            else cfg.instance,
            _motif(cfg.justification_exclusion),
        ]
        for cfg in c.evaluation.configs
        if not cfg.active and not cfg.instance.endswith("liquidation")
    ]
    renvois = list(dict.fromkeys(lg.renvoi for lg in s.lignes if lg.renvoi))
    if renvois:
        retenues.note = " ".join(f"* {r}" for r in renvois)
    blocs: list[Bloc] = [BlocTableau(tableau=retenues)]
    if ecartees:
        blocs.append(
            BlocTableau(
                tableau=TableauDiapo(
                    titre="Méthodes écartées",
                    colonnes=["Méthode", "Motif"],
                    lignes=ecartees,
                    largeur_premiere=Decimal("0.3"),
                )
            )
        )
    return Diapositive(
        genre="contenu",
        titre="Méthodologie et pondération",
        message=f"{len(s.lignes)} méthode(s) retenue(s), pondérées selon leur pertinence pour "
        "le profil de la société",
        gauche=blocs,
        proportion=UN,
        source="Pondération et exclusions justifiées par l'analyste.",
    )


MOTIF_MAX = 120


def _motif(justification: str | None) -> str:
    """Motif d'exclusion, sans le préfixe automatique du préréglage, raccourci pour la page."""
    if not justification:
        return "Non retenue."
    texte = justification.split(" — ", 1)[1] if " — " in justification else justification
    texte = texte[:1].upper() + texte[1:]
    return texte if len(texte) <= MOTIF_MAX else texte[: MOTIF_MAX - 1].rsplit(" ", 1)[0] + "…"


def _belge(libelle: str) -> str:
    """Libellé produit par une méthode (« WACC 7.60% ») au format belge (« WACC 7,60 % »)."""
    return re.sub(r"(\d)%", r"\1 %", re.sub(r"(\d)\.(\d)", r"\1,\2", libelle))


def _tableau_methode(t: Tableau) -> TableauDiapo:
    colonnes = [_belge(c) for c in t.colonnes[:MAX_COLONNES_TABLEAU]]
    unites = t.unites or [t.unite] * len(t.colonnes)
    lignes = [
        [
            _belge(lg.libelle),
            *(selon_unite(v, unites[i].value) for i, v in enumerate(lg.valeurs[: len(colonnes)])),
        ]
        for lg in t.lignes[:MAX_LIGNES_TABLEAU]
    ]
    return TableauDiapo(
        titre=t.titre,
        colonnes=["", *colonnes],
        lignes=lignes,
        totaux=[i for i, lg in enumerate(t.lignes[:MAX_LIGNES_TABLEAU]) if lg.total],
        note=t.note,
    )


def _sensibilite(t: Tableau) -> TableauDiapo:
    """Tableau de sensibilité : la cellule centrale (cas de base) est la plus marquée."""
    tab = _tableau_methode(t)
    # montants sans le symbole (indiqué en note) : cellules plus lisibles
    tab.lignes = [[ligne[0], *(v.removesuffix(" €") for v in ligne[1:])] for ligne in tab.lignes]
    tab.note = "Valeur des fonds propres en €, scénario base ; cas de base surligné."
    milieu_l = len(tab.lignes) // 2
    milieu_c = (len(tab.colonnes) - 1) // 2
    tab.intensites = [
        [
            0 if j == 0 else max(0, 3 - abs(i - milieu_l) - abs(j - 1 - milieu_c))
            for j in range(len(tab.colonnes))
        ]
        for i in range(len(tab.lignes))
    ]
    return tab


def _page_methode(r: MethodResult) -> Diapositive:
    kpis = [
        Kpi(
            libelle="Valeur centrale",
            valeur=montant(r.centrale),
            detail=None if r.basse == r.haute else f"Fourchette {_fourchette(r.basse, r.haute)}",
            accent=True,
        ),
        Kpi(libelle="Pondération", valeur=taux(r.poids_normalise, 0)),
    ]
    etapes = [e for e in r.etapes if e.valeur is not None][-MAX_ETAPES:]
    calcul = TableauDiapo(
        titre="Principales étapes du calcul",
        colonnes=["Étape", "Valeur"],
        lignes=[[e.libelle, selon_unite(e.valeur, e.unite.value)] for e in etapes],
        totaux=[len(etapes) - 1] if etapes else [],
    )
    droite: list[Bloc] = []
    tableaux = {t.id: t for t in r.tableaux}
    if "plan_base" in tableaux:
        plan = tableaux["plan_base"]
        fcff = next((lg for lg in plan.lignes if lg.libelle == "FCFF"), None)
        if fcff is not None:
            droite.append(
                BlocGraphique(
                    graphique=GraphiqueBarres(
                        titre="Flux de trésorerie disponibles projetés — scénario base (€)",
                        categories=plan.colonnes[: len(fcff.valeurs) - 1],
                        series=[Serie(nom="FCFF", valeurs=fcff.valeurs[:-1])],
                    )
                )
            )
        if "sensibilite_wacc_g" in tableaux:
            droite.append(BlocTableau(tableau=_sensibilite(tableaux["sensibilite_wacc_g"])))
    elif r.tableaux:
        droite.append(BlocTableau(tableau=_tableau_methode(r.tableaux[0])))
    elif r.ratios_cles:
        droite.append(
            BlocTableau(
                tableau=TableauDiapo(
                    titre="Indicateurs clés",
                    colonnes=["", ""],
                    lignes=[
                        [k.libelle, selon_unite(k.valeur, k.unite.value)] for k in r.ratios_cles
                    ],
                )
            )
        )
    return Diapositive(
        genre="contenu",
        titre=_nom_methode(r),
        message=f"{r.nom} : {montant(r.centrale)}"
        + ("" if r.basse == r.haute else f" (fourchette {_fourchette(r.basse, r.haute)})"),
        gauche=[BlocKpis(kpis=kpis), BlocTableau(tableau=calcul)],
        droite=droite,
        proportion=Decimal("0.45") if droite else UN,
        source=(f"* {r.renvoi} " if r.renvoi else "") + SOURCE_EVALUATION,
    )


def _football_field(c: EvaluationComplete) -> Diapositive | None:
    s = c.synthese
    v = s.valeur_100
    if v.basse is None or v.centrale is None or v.haute is None:
        return None
    barres = [
        BarreFourchette(
            libelle=f"{lg.methode_id} — {lg.nom}{'*' if lg.renvoi else ''}",
            basse=lg.basse if lg.basse is not None else lg.centrale or Decimal(0),
            centrale=lg.centrale or Decimal(0),
            haute=lg.haute if lg.haute is not None else lg.centrale or Decimal(0),
            detail=f"{taux(lg.poids, 0)} · {montant(lg.centrale)}",
        )
        for lg in s.lignes
    ]
    barres.append(
        BarreFourchette(
            libelle="Fourchette retenue",
            basse=v.basse,
            centrale=v.centrale,
            haute=v.haute,
            detail=montant(v.centrale),
            finale=True,
        )
    )
    return Diapositive(
        genre="contenu",
        titre="Synthèse des valeurs — football field",
        message=(
            f"Valeur centrale pondérée de {montant(v.centrale)} ; écart marqué entre méthodes, "
            "analysé en conclusion"
            if s.ecarts
            else f"Les méthodes convergent vers une valeur centrale de {montant(v.centrale)}"
        ),
        gauche=[
            BlocGraphique(
                graphique=GraphiqueFourchettes(
                    titre="Valeur des fonds propres (100 %) par méthode (€)", barres=barres
                )
            )
        ],
        source="Barres : valeur basse à haute de chaque méthode avant ajustement de contexte ; "
        "fourchette retenue après pondération et ajustements. " + SOURCE_EVALUATION,
    )


def _de_la_valeur(c: EvaluationComplete) -> Diapositive:
    s = c.synthese
    v = s.valeur_100
    lignes = [
        [
            "Valeur de 100 % des fonds propres",
            montant(v.basse),
            montant(v.centrale),
            montant(v.haute),
        ]
    ]
    if s.quote_part != UN:
        q = s.valeur_quote_part
        lignes.append(
            [
                f"Quote-part évaluée ({taux(s.quote_part, 0)})",
                montant(q.basse),
                montant(q.centrale),
                montant(q.haute),
            ]
        )
    if s.nombre_actions:
        a = s.valeur_par_action
        lignes.append(
            [
                f"Par action ({nombre(s.nombre_actions, 0)} actions)",
                montant(a.basse, 2),
                montant(a.centrale, 2),
                montant(a.haute, 2),
            ]
        )
    puces = [
        f"Contexte : {'participation minoritaire' if s.contexte == 'minoritaire' else 'contrôle'} "
        f"({s.motif_contexte}).",
        *(
            f"{lg.methode_id} : × {nombre(lg.facteur_contexte, 2)} — {lg.motif_facteur}."
            for lg in s.lignes
        ),
        *dict.fromkeys(f"* {lg.renvoi}" for lg in s.lignes if lg.renvoi),
    ]
    return Diapositive(
        genre="contenu",
        titre="De la valeur des fonds propres à la valeur par titre",
        message="Valeur retenue après pondération des méthodes et ajustement de contexte",
        gauche=[
            BlocTableau(
                tableau=TableauDiapo(
                    colonnes=["", "Basse", "Centrale", "Haute"], lignes=lignes, totaux=[0]
                )
            )
        ],
        droite=[BlocPuces(titre="Ajustements de contexte", puces=puces)],
        proportion=Decimal("0.6"),
        source=SOURCE_EVALUATION,
    )


def _conclusion(dossier: Dossier, c: EvaluationComplete) -> Diapositive:
    puces = _puces_commentaire(dossier.synthese.commentaire or c.trame_commentaire)
    gauche: list[Bloc] = []
    droite: list[Bloc] = []
    for rubrique in ("Facteurs de valeur", "Forces", "Commentaire"):
        if puces.get(rubrique):
            gauche.append(BlocPuces(titre=rubrique, puces=puces[rubrique][:MAX_PUCES]))
    for rubrique in ("Faiblesses", "Points de due diligence"):
        if puces.get(rubrique):
            droite.append(BlocPuces(titre=rubrique, puces=puces[rubrique][:MAX_PUCES]))
    if dossier.synthese.justification_ponderation:
        gauche.append(
            BlocPuces(titre="Pondération", puces=[dossier.synthese.justification_ponderation])
        )
    return Diapositive(
        genre="contenu",
        titre="Conclusion et points d'attention",
        message="Facteurs de valeur, risques et points à approfondir",
        gauche=gauche,
        droite=droite,
        proportion=Decimal("0.5") if droite else UN,
        source="Analyse Optivy."
        if dossier.synthese.commentaire
        else "Trame factuelle préparée par l'outil, à valider par l'analyste.",
    )


def _hypotheses(c: EvaluationComplete) -> Diapositive:
    hyp = c.analyse.hypotheses
    lignes = [
        [
            libelle,
            selon_unite(h.valeur, "multiple" if cle == "dscr_minimum" else "pourcentage"),
            h.source,
            "saisie pour le dossier" if h.surchargee else "valeur par défaut",
        ]
        for cle, libelle in LIBELLES_HYPOTHESES.items()
        if (h := hyp.get(cle)) is not None
    ]
    return Diapositive(
        genre="contenu",
        titre="Annexe — Hypothèses de marché",
        message="Paramètres retenus à la date d'évaluation et leurs sources",
        gauche=[
            BlocTableau(
                tableau=TableauDiapo(
                    colonnes=["Paramètre", "Valeur", "Source", "Statut"], lignes=lignes
                )
            )
        ],
        proportion=UN,
        source="Paramètres par défaut : config/parametres_belgique.yaml (sources et dates "
        "indiquées) ; bêtas et multiples sectoriels : Damodaran, Europe.",
    )


def _annexe_ratios(c: EvaluationComplete) -> Diapositive | None:
    dates = _dates(c)
    if not dates:
        return None
    return Diapositive(
        genre="contenu",
        titre="Annexe — Indicateurs financiers",
        message="Principaux ratios sur la période analysée",
        gauche=[BlocTableau(tableau=_table_ratios(c, RATIOS_ANNEXE, dates))],
        proportion=UN,
        source=SOURCE_COMPTES,
    )


def _sources(fichiers: list[DocumentSource], date_secteurs: str | None) -> Diapositive:
    lignes = [[f.nom, f.format.upper(), date_be(f.importe_le)] for f in fichiers]
    return Diapositive(
        genre="contenu",
        titre="Annexe — Sources",
        message="Documents analysés et références utilisées",
        gauche=[
            BlocTableau(
                tableau=TableauDiapo(
                    titre="Documents analysés",
                    colonnes=["Document", "Format", "Importé le"],
                    lignes=lignes or [["Aucun document importé", VIDE, VIDE]],
                )
            )
        ],
        droite=[
            BlocPuces(
                titre="Références",
                puces=[
                    "Comptes annuels : Centrale des bilans de la Banque nationale de Belgique.",
                    "Données sectorielles : A. Damodaran, Europe "
                    f"({date_secteurs or 'date non communiquée'}).",
                    "Défaillance : modèle d'Ooghe-Verbaere (1982) et Altman Z''.",
                    "Fiscalité : Code des impôts sur les revenus 1992.",
                ],
            )
        ],
        proportion=Decimal("0.6"),
    )


def _intercalaire(numero: int, titre: str) -> Diapositive:
    return Diapositive(genre="intercalaire", titre=titre, numero_section=numero)


SECTIONS_PLAN = ["Synthèse", "La société", "Évaluation", "Conclusion", "Annexes"]


def construire(
    dossier: Dossier,
    c: EvaluationComplete,
    *,
    emetteur: Emetteur,
    fichiers: list[DocumentSource],
    date_secteurs: str | None,
    aujourdhui: date,
) -> Presentation:
    """Présentation complète d'un dossier (mêmes chiffres que l'écran Synthèse)."""
    pages: list[Diapositive] = [
        _couverture(dossier, c, emetteur),
        _avertissement(emetteur),
        Diapositive(
            genre="sommaire",
            titre="Sommaire",
            gauche=[BlocPuces(puces=SECTIONS_PLAN)],
        ),
    ]

    def section(numero: int, contenu: list[Diapositive | None]) -> None:
        titre = SECTIONS_PLAN[numero - 1]
        pages.append(_intercalaire(numero, titre))
        for d in contenu:
            if d is not None:
                d.section = titre
                pages.append(d)

    section(1, [_synthese(dossier, c)])
    section(
        2,
        [
            _profil(dossier, c),
            _performance(c),
            _structure(c),
            _normalisation(c),
            _normalisation_pluriannuelle(c),
        ],
    )
    section(
        3,
        [
            _methodologie(c),
            *(_page_methode(r) for r in _retenues(c)),
            _football_field(c),
            _de_la_valeur(c),
        ],
    )
    section(4, [_conclusion(dossier, c)])
    section(5, [_hypotheses(c), _annexe_ratios(c), _sources(fichiers, date_secteurs)])
    pages.append(Diapositive(genre="contact", titre="Contact"))
    objet = dossier.contexte.objet
    return Presentation(
        projet=_projet(dossier),
        societe=dossier.societe.denomination,
        sous_titre=OBJETS.get(objet.value, "Évaluation des fonds propres")
        if objet
        else "Évaluation des fonds propres",
        date=date_be(aujourdhui),
        emetteur=emetteur,
        diapositives=pages,
    )


__all__ = ["FAMILLES", "construire"]

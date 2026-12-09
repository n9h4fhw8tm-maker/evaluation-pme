"""Synthèse du moteur de retraitement (processus OPTIVY v1.0, §5.N, §6.8 à §6.10), fonction pure.

- Contrôles de cohérence (famille N) : 9901 recalculé à partir de ses composantes (schéma complet :
  70/76A − 60/66A ; abrégé et micro : 9900 − 62 − 630 − 631/4 − 635/8 − 640/8 + 649 − 66A),
  tolérance d'arrondi (nombre de termes + 1) × 0,50 € ; rubriques négatives inattendues ;
  exercices manquants.
- Revue des familles A à N : anomalie détectée, aucune anomalie ou non vérifiable.
- Pont « EBITDA publié → EBITDA normalisé » par exercice et par famille : seuls les retraitements
  acceptés (et l'exclusion automatique des 76A / 66A) y entrent ; variantes « avec les
  suggestions à valider » et « avec les pro forma », présentées à part.
- Alertes globales (P10) : retraitements en valeur absolue > `seuil_qoe_alerte_ajustements` de
  l'EBITDA publié ; EBITDA négatif devenu positif ; données incomplètes ; incohérences.
- Questions au client, priorisées par impact (élevé, moyen, faible).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from app.core.comptes import ComptesExercice
from app.core.decimal_utils import ZERO, texte_entier, texte_pourcentage
from app.core.types import NiveauAlerte
from app.models.dossier import Contexte, NiveauRetraitement, Retraitement, Schema
from app.models.questionnaire import Questionnaire
from app.retraitements.detection import marquer_reponse
from app.retraitements.normalisation import SyntheseNormative
from app.retraitements.qoe_modele import (
    LIBELLES_FAMILLES,
    AlerteQoE,
    AnalyseQoE,
    ControleDonnees,
    LigneFamille,
    PisteNormalisation,
    PointMineur,
    PontFamillesExercice,
    QuestionClient,
    RevueFamille,
    Seuils,
)

DEMI = Decimal("0.5")
MOIS_MAX_ENTRE_CLOTURES = 13
ORDRE = "ABCDEFGHIJKLMN"
RANG_IMPACT = {"eleve": 0, "moyen": 1, "faible": 2}

#: famille d'un retraitement saisi sans alerte, d'après son modèle de bibliothèque
MODELE_FAMILLE: dict[str, str] = {
    "remuneration_dirigeant": "A",
    "aidants_familiaux": "A",
    "remuneration_variable_exceptionnelle": "A",
    "tantiemes_remuneration": "A",
    "indemnites_licenciement": "B",
    "honoraires_non_recurrents": "B",
    "litiges_sinistres": "B",
    "plus_values_cession": "B",
    "reintegration_non_recurrent": "B",
    "autres_charges_inhabituelles": "B",
    "chiffre_affaires_exceptionnel": "B",
    "loyer_partie_liee": "C",
    "mise_a_disposition": "C",
    "locations_post_ifrs16": "D",
    "frais_intragroupe": "E",
    "avantages_nature": "F",
    "frais_personnel": "G",
    "subsides_ponctuels": "H",
    "cout_normatif_reductions_valeur": "I",
    "reductions_valeur_exceptionnelles": "I",
    "provisions_inhabituelles": "I",
    "production_immobilisee": "J",
    "charges_restructuration_activees": "J",
    "ajustements_non_comptabilises": "K",
    "cut_off": "K",
    "reclassement_exploitation": "K",
    "variation_perimetre": "L",
    "activite_arretee": "L",
    "autres_produits_inhabituels": "M",
    "indemnites_assurance": "M",
}
#: familles dont les rubriques ne sont publiées que dans le schéma complet
COMPLET_REQUIS = {
    "A": "rémunérations des administrateurs (9503) publiées seulement dans le schéma complet : "
    "à reconstituer avec le client",
    "H": "subsides d'exploitation (740) publiés seulement dans l'annexe du schéma complet",
    "J": "production immobilisée (72) publiée seulement dans le schéma complet",
    "M": "autres produits d'exploitation (74) publiés seulement dans le schéma complet",
}
QUESTIONS_NON_VERIFIABLES = {
    "H": (
        "Subsides d'exploitation perçus au cours des exercices analysés : nature, montant, "
        "caractère récurrent ou ponctuel.",
        "Décisions d'octroi des aides, grand livre du compte 740.",
    ),
    "J": (
        "La société a-t-elle produit des immobilisations pour elle-même (production "
        "immobilisée) ? Montants et projets concernés.",
        "Tableau des immobilisations produites.",
    ),
    "M": (
        "Détail des autres produits d'exploitation : refacturations, indemnités d'assurance, "
        "revenus locatifs, plus-values de cession courantes.",
        "Grand livre des comptes 74.",
    ),
}


def _annee(d: str) -> str:
    return d[:4]


def _euros(v: Decimal) -> str:
    return f"{texte_entier(v)} €"


# --- N. Contrôles de cohérence -------------------------------------------------------------------


def _recalcul_9901(ce: ComptesExercice) -> ControleDonnees:
    d = ce.date.isoformat()
    termes: tuple[tuple[int, str], ...]
    if ce.schema == Schema.COMPLET:
        termes = ((1, "70/76A"), (-1, "60/66A"))
    else:
        termes = (
            (1, "9900"), (-1, "62"), (-1, "630"), (-1, "631/4"), (-1, "635/8"), (-1, "640/8"),
            (1, "649"), (-1, "66A"),
        )  # fmt: skip
    publie = ce.valeur("9901") if ce.publie("9901") else None
    valeurs = [ce.valeur(c) for _, c in termes]
    if publie is None or any(v is None for v in valeurs):
        return ControleDonnees(
            exercice=d,
            controle="recalcul_9901",
            statut="non_verifiable",
            detail="9901 ou l'une de ses composantes n'est pas disponible.",
        )
    calcule = sum((s * (v or ZERO) for (s, _), v in zip(termes, valeurs, strict=True)), ZERO)
    tolerance = DEMI * (len(termes) + 1)
    ecart = publie - calcule
    formule = " ".join(f"{'+' if s > 0 else '−'} {c}" for s, c in termes).lstrip("+ ")
    if abs(ecart) <= tolerance:
        return ControleDonnees(
            exercice=d,
            controle="recalcul_9901",
            statut="ok",
            detail=f"9901 = {formule} ({_euros(publie)}).",
        )
    return ControleDonnees(
        exercice=d,
        controle="recalcul_9901",
        statut="ecart",
        detail=f"9901 publié {_euros(publie)}, recalculé {_euros(calcule)} ({formule}) : écart "
        f"de {_euros(ecart)}. Anomalie d'extraction probable : vérifier l'exercice à l'étape "
        "Validation avant d'exploiter son analyse.",
    )


def controles_donnees(comptes: Sequence[ComptesExercice]) -> list[ControleDonnees]:
    resultat: list[ControleDonnees] = []
    for ce in comptes:
        d = ce.date.isoformat()
        resultat.append(_recalcul_9901(ce))
        negatives = [
            c
            for c in ("70", "62", "9087", "20/58", "22")
            if (v := ce.valeur(c)) is not None and v < 0
        ]
        resultat.append(
            ControleDonnees(
                exercice=d,
                controle="rubriques_negatives",
                statut="ecart" if negatives else "ok",
                detail="Rubriques négatives inattendues : " + ", ".join(negatives) + "."
                if negatives
                else "Aucune rubrique négative inattendue (70, 62, 9087, 20/58, 22).",
            )
        )
    for a, b in zip(comptes, comptes[1:], strict=False):
        mois = (b.date.year - a.date.year) * 12 + b.date.month - a.date.month
        if mois > max(MOIS_MAX_ENTRE_CLOTURES, b.exercice.duree_mois + 1):
            resultat.append(
                ControleDonnees(
                    exercice=b.date.isoformat(),
                    controle="exercice_manquant",
                    statut="ecart",
                    detail=f"{mois} mois entre les clôtures du {a.date:%d/%m/%Y} et du "
                    f"{b.date:%d/%m/%Y} : un exercice semble manquer (dépôt à importer).",
                )
            )
    return resultat


# --- Pont par famille ----------------------------------------------------------------------------


def _famille_retraitement(r: Retraitement, pistes: dict[str, PisteNormalisation]) -> str:
    if r.piste:
        p = pistes.get(r.piste.split(":")[0])
        if p is not None and p.famille:
            return p.famille
    if r.modele and r.modele in MODELE_FAMILLE:
        return MODELE_FAMILLE[r.modele]
    return "saisi"


def _libelle(famille: str) -> str:
    return LIBELLES_FAMILLES.get(famille, "Retraitements saisis sans alerte")


def _regrouper(montants: list[tuple[str, Decimal, bool]]) -> list[LigneFamille]:
    totaux: dict[tuple[str, bool], Decimal] = {}
    for f, m, auto in montants:
        totaux[(f, auto)] = totaux.get((f, auto), ZERO) + m
    ordre = {f: i for i, f in enumerate(ORDRE)}
    return [
        LigneFamille(
            famille=f,
            libelle=_libelle(f) + (" — 76A / 66A exclus automatiquement" if auto else ""),
            montant=m,
            automatique=auto,
        )
        for (f, auto), m in sorted(totaux.items(), key=lambda x: (ordre.get(x[0][0], 99), x[0][1]))
    ]


def pont_familles(
    normatif: SyntheseNormative,
    pistes: Sequence[PisteNormalisation],
    retraitements: Sequence[Retraitement],
) -> list[PontFamillesExercice]:
    par_prefixe = {p.id.split(":")[0]: p for p in pistes}
    par_id = {r.id: r for r in retraitements if r.id}
    resultat: list[PontFamillesExercice] = []
    for pont in normatif.ponts:
        d = pont.date_cloture.isoformat()
        appliques: list[tuple[str, Decimal, bool]] = []
        for lg in pont.lignes:
            if lg.niveau is not NiveauRetraitement.EXPLOITATION or lg.montant is None:
                continue
            if lg.automatique:
                appliques.append(("B", lg.montant, True))
                continue
            r = par_id.get(lg.retraitement_id) if lg.retraitement_id else None
            appliques.append(
                (_famille_retraitement(r, par_prefixe) if r else "saisi", lg.montant, False)
            )
        a_valider: list[tuple[str, Decimal, bool]] = []
        pro_forma: list[tuple[str, Decimal, bool]] = []
        for p in pistes:
            if p.statut != "a_traiter" or p.statut_suggestion not in ("recommande", "a_valider"):
                continue
            rec = p.option(p.option_recommandee)
            if (
                rec is None
                or rec.ne_pas_retraiter
                or rec.niveau is not NiveauRetraitement.EXPLOITATION
            ):
                continue
            v = rec.montants.get(d)
            if v is not None:
                a_valider.append((p.famille or "saisi", v, False))
            for o in p.options:
                w = o.montants.get(d)
                if o.pro_forma and w is not None:
                    pro_forma.append((p.famille or "saisi", w, False))
        publie = pont.ebitda_comptable.valeur
        normalise = pont.ebitda_normatif.valeur
        avec = (
            normalise + sum((m for _, m, _ in a_valider), ZERO) if normalise is not None else None
        )
        resultat.append(
            PontFamillesExercice(
                exercice=d,
                ebitda_publie=publie,
                lignes=_regrouper(appliques),
                ebitda_normalise=normalise,
                a_valider=_regrouper(a_valider),
                ebitda_avec_a_valider=avec,
                pro_forma=_regrouper(pro_forma),
                ebitda_avec_pro_forma=(
                    avec + sum((m for _, m, _ in pro_forma), ZERO) if avec is not None else None
                ),
            )
        )
    return resultat


# --- Revue, alertes, questions -------------------------------------------------------------------


def revue_familles(
    pistes: Sequence[PisteNormalisation],
    mineurs: Sequence[PointMineur],
    controles: Sequence[ControleDonnees],
    complet: bool,
    contexte: Contexte,
) -> list[RevueFamille]:
    revue: list[RevueFamille] = []
    for f in ORDRE:
        libelle = LIBELLES_FAMILLES[f]
        if f == "N":
            ecarts = [c for c in controles if c.statut == "ecart"]
            ok = [c for c in controles if c.statut == "ok"]
            revue.append(
                RevueFamille(
                    famille="N",
                    libelle=libelle,
                    resultat="anomalie_detectee"
                    if ecarts
                    else "aucune_anomalie"
                    if ok
                    else "non_verifiable",
                    commentaire="; ".join(c.detail for c in ecarts)
                    if ecarts
                    else f"{len(ok)} contrôle(s) conforme(s) : recalcul de 9901, rubriques "
                    "négatives, continuité des exercices.",
                )
            )
            continue
        dans = [p for p in pistes if p.famille == f]
        anomalies = [p for p in dans if p.type == "anomalie" or p.statut == "automatique"]
        nb_mineurs = len([m for m in mineurs if m.famille == f])
        suffixe = (
            f" {nb_mineurs} écart(s) sous le seuil de matérialité (points mineurs)."
            if nb_mineurs
            else ""
        )
        if anomalies:
            resultat, commentaire = (
                "anomalie_detectee",
                "; ".join(f"{p.code} {p.titre}" for p in anomalies) + "." + suffixe,
            )
        elif f in COMPLET_REQUIS and not complet:
            resultat, commentaire = "non_verifiable", COMPLET_REQUIS[f].capitalize() + "." + suffixe
        elif any(p.statut == "a_traiter" for p in dans):
            resultat, commentaire = (
                "non_verifiable",
                "Aucun indicateur chiffré dans les comptes publiés ; point de diligence à "
                "confirmer avec le client : "
                + ", ".join(p.titre.lower() for p in dans)
                + "."
                + suffixe,
            )
        elif dans:
            resultat, commentaire = (
                "aucune_anomalie",
                "Points de contrôle examinés : "
                + ", ".join(p.titre.lower() for p in dans)
                + "."
                + suffixe,
            )
        elif f == "D":
            resultat, commentaire = (
                "aucune_anomalie",
                "Convention pre-IFRS 16 et aucune location-financement publiée.",
            )
        else:
            resultat, commentaire = (
                "aucune_anomalie",
                "Aucune anomalie détectée dans les comptes publiés." + suffixe,
            )
        revue.append(
            RevueFamille(famille=f, libelle=libelle, resultat=resultat, commentaire=commentaire)
        )
    return revue


def alertes_globales(
    pont: Sequence[PontFamillesExercice],
    references: Sequence[str],
    controles: Sequence[ControleDonnees],
    comptes: Sequence[ComptesExercice],
    seuils: Seuils,
) -> list[AlerteQoE]:
    alertes: list[AlerteQoE] = []
    for p in pont:
        if p.exercice not in references or p.ebitda_publie is None:
            continue
        brut = sum((abs(lg.montant) for lg in p.lignes), ZERO)
        base = abs(p.ebitda_publie)
        if base and brut > seuils.alerte_ajustements * base:
            alertes.append(
                AlerteQoE(
                    type="ajustements_excessifs",
                    niveau=NiveauAlerte.ATTENTION,
                    message=f"{_annee(p.exercice)} : retraitements de {_euros(brut)} en valeur "
                    f"absolue, soit {texte_pourcentage(brut / base)} de l'EBITDA publié (seuil "
                    f"{texte_pourcentage(seuils.alerte_ajustements)}). Une normalisation "
                    "agressive est le premier point attaqué en négociation : documenter chaque "
                    "retraitement.",
                )
            )
        if p.ebitda_publie < 0 and p.ebitda_normalise is not None and p.ebitda_normalise > 0:
            alertes.append(
                AlerteQoE(
                    type="ebitda_negatif_devenu_positif",
                    niveau=NiveauAlerte.ATTENTION,
                    message=f"{_annee(p.exercice)} : EBITDA publié négatif "
                    f"({_euros(p.ebitda_publie)}) rendu positif par les retraitements "
                    f"({_euros(p.ebitda_normalise)}) : justification renforcée nécessaire.",
                )
            )
    if any(c.statut == "ecart" and c.controle == "recalcul_9901" for c in controles):
        alertes.append(
            AlerteQoE(
                type="incoherence",
                niveau=NiveauAlerte.CRITIQUE,
                message="9901 publié différent de la somme de ses composantes pour au moins un "
                "exercice (famille N) : vérifier l'extraction avant d'exploiter les "
                "retraitements de cet exercice.",
            )
        )
    abreges = [ce for ce in comptes if ce.schema in (Schema.ABREGE, Schema.MICRO)]
    if abreges:
        alertes.append(
            AlerteQoE(
                type="donnees_incompletes",
                niveau=NiveauAlerte.INFO,
                message=f"{len(abreges)} exercice(s) en schéma abrégé ou micro : chiffre "
                "d'affaires, achats, rémunération des dirigeants et détail des non-récurrents "
                "souvent non publiés ; plusieurs familles exigent les informations du client.",
            )
        )
    if len(comptes) < 3:  # noqa: PLR2004
        alertes.append(
            AlerteQoE(
                type="donnees_incompletes",
                niveau=NiveauAlerte.ATTENTION,
                message=f"{len(comptes)} exercice(s) seulement : tests de récurrence et de "
                "variation peu fiables (importer au moins 3 exercices).",
            )
        )
    return alertes


def questions_client(
    pistes: Sequence[PisteNormalisation],
    revue: Sequence[RevueFamille],
    questionnaire: Questionnaire | None = None,
    comptables: Sequence[QuestionClient] = (),
) -> list[QuestionClient]:
    """Questions au client : informations comptables manquantes retenues par l'analyste (en
    tête), puis questions du moteur de retraitement, par impact et par famille."""
    questions = [q for p in pistes if p.statut == "a_traiter" for q in p.questions]
    for r in revue:
        if r.resultat == "non_verifiable" and r.famille in QUESTIONS_NON_VERIFIABLES:
            if any(q.code.startswith(r.famille) for q in questions):
                continue
            question, document = QUESTIONS_NON_VERIFIABLES[r.famille]
            questions.append(
                marquer_reponse(
                    QuestionClient(
                        piste=f"revue_{r.famille}",
                        code=r.famille,
                        question=question,
                        document=document,
                        impact="moyen",
                    ),
                    questionnaire or Questionnaire(),
                )
            )
    questions.sort(key=lambda q: (RANG_IMPACT[q.impact], ORDRE.find(q.code[:1]) if q.code else 99))
    q_ = questionnaire or Questionnaire()
    questions = [marquer_reponse(q, q_) for q in comptables] + questions
    return [q.model_copy(update={"priorite": i + 1}) for i, q in enumerate(questions)]


def _confiance(
    comptes: Sequence[ComptesExercice], controles: Sequence[ControleDonnees]
) -> tuple[str, str]:
    schemas = {ce.schema for ce in comptes}
    if any(c.statut == "ecart" and c.controle == "recalcul_9901" for c in controles):
        return "faible", "9901 incohérent avec ses composantes pour au moins un exercice."
    if Schema.MICRO in schemas or len(comptes) < 2:  # noqa: PLR2004
        return "faible", "Schéma micro ou un seul exercice : peu de rubriques exploitables."
    if Schema.ABREGE in schemas or len(comptes) < 3:  # noqa: PLR2004
        return "moyen", (
            "Schéma abrégé : chiffre d'affaires, rémunération des dirigeants et détail des "
            "non-récurrents souvent non publiés."
            if Schema.ABREGE in schemas
            else "Moins de trois exercices : tests de récurrence limités."
        )
    return "eleve", "Schéma complet sur au moins trois exercices, données cohérentes."


def analyser_qoe(  # noqa: PLR0913, PLR0917 — assemble les sorties du moteur
    comptes: Sequence[ComptesExercice],
    pistes: Sequence[PisteNormalisation],
    mineurs: Sequence[PointMineur],
    normatif: SyntheseNormative,
    retraitements: Sequence[Retraitement],
    contexte: Contexte,
    seuils: Seuils,
    references: Sequence[date],
    questionnaire: Questionnaire | None = None,
    comptables: Sequence[QuestionClient] = (),
) -> AnalyseQoE:
    controles = controles_donnees(comptes)
    complet = bool(comptes) and comptes[-1].schema == Schema.COMPLET
    revue = revue_familles(pistes, mineurs, controles, complet, contexte)
    pont = pont_familles(normatif, pistes, retraitements)
    refs = [d.isoformat() for d in references] or [p.exercice for p in pont]
    niveau, raison = _confiance(comptes, controles)
    attente = [
        p
        for p in pistes
        if p.statut == "a_traiter"
        and p.statut_suggestion == "recommande"
        and (o := p.option(p.option_recommandee)) is not None
        and (o.ne_pas_retraiter or o.chiffree)
    ]
    return AnalyseQoE(
        niveau_confiance=niveau,
        raison_confiance=raison,
        convention=contexte.convention_multiples,
        base_valeur=contexte.base_valeur,
        controles=controles,
        revue=revue,
        points_mineurs=list(mineurs),
        pont=pont,
        alertes=alertes_globales(pont, refs, controles, comptes, seuils),
        questions=questions_client(pistes, revue, questionnaire, comptables),
        recommandations_en_attente=len(attente),
    )

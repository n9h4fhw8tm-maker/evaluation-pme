"""Moteur de retraitement de l'EBITDA : détection des anomalies et options (fonction pure).

Processus de retraitement de l'EBITDA OPTIVY v1.0 (décembre 2026), appliqué par des règles
codées (aucune IA, décision utilisateur du 07/12/2026). Pour chaque famille A à M (la famille N,
contrôles de cohérence, est dans `qoe_synthese.py`) :

1. déclencheurs calculés sur les comptes publiés (codes de rubrique, jamais de libellés) ;
2. au moins deux options, dont « ne pas retraiter », chacune avec ses montants par exercice
   (effet sur l'EBITDA), sa défendabilité A à D (P8), ses avantages, ses risques, sa contrepartie
   dans le passage à la valeur des fonds propres (rappel, P6) et ses sources ;
3. une option recommandée : défendabilité la plus élevée, puis, à égalité, l'option la plus
   prudente (EBITDA le plus bas) ; les options D et pro forma ne sont jamais recommandées ;
4. un statut proposé : recommandé (A/B chiffré), à valider (C ou preuve partielle),
   information requise (montant à chiffrer), déconseillé (D) ou automatique (76A / 66A
   non récurrents, déjà exclus par le pont normatif de la phase 3) ;
5. le test de récurrence P3 (présent dans au moins 2 des 3 derniers exercices → présumé
   récurrent, la neutralisation n'est pas recommandée) et la matérialité P5 (plus petit de :
   3 % de l'EBITDA publié, 0,5 % du chiffre d'affaires s'il est publié, 5.000 €) ; en dessous,
   l'écart devient un « point mineur » sans retraitement ;
6. la localisation de chaque montant dans les comptes déposés (rubrique, libellé officiel,
   section) et les questions à poser au client, avec une recherche en ligne suggérée à
   l'utilisateur quand un repère de marché manque (l'outil n'est pas connecté à internet).

Rien n'entre dans l'EBITDA des méthodes sans l'accord de l'analyste : une option acceptée crée
des retraitements (`services/pistes.py`), une option « ne pas retraiter » acceptée ou un rejet
enregistre une décision justifiée.

Sources complémentaires (phase 10) :
    [QoE]  BDO USA, « Purchase Price Wars – EBITDA vs. Adjusted EBITDA and why it matters » (2016).
    [IRE]  IRE-ITAA, note technique sur la mission de valorisation (art. 102 CIR 92).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from datetime import date
from decimal import Decimal

from app.core.comptes import ComptesExercice
from app.core.decimal_utils import ZERO, mediane, texte_entier, texte_pourcentage
from app.core.types import Alerte, MontantOpt, NiveauAlerte
from app.extraction.mapping_codes import referentiel
from app.models.dossier import (
    Contexte,
    DecisionPiste,
    NiveauRetraitement,
    ObjetEvaluation,
    ProfilSociete,
    Retraitement,
    Schema,
)
from app.models.immeuble import ImmeubleDirigeant
from app.models.questionnaire import Questionnaire, piece_structuree, repondue_structuree
from app.ratios.agregats import calculer_agregats
from app.retraitements.bibliotheque import bibliotheque
from app.retraitements.fondements import fondement
from app.retraitements.hypotheses import HypotheseEffective, valeur
from app.retraitements.normalisation import SyntheseNormative
from app.retraitements.qoe_modele import (
    LIBELLES_FAMILLES,
    RANG_DEFENDABILITE,
    SRC_CNC_DIRIGEANTS,
    SRC_CNC_NON_RECURRENT,
    SRC_ISOC,
    SRC_PROCESSUS,
    Defendabilite,
    Famille,
    Localisation,
    Nature,
    OptionRetraitement,
    PisteNormalisation,
    PointMineur,
    Preuve,
    PropositionExercice,
    QuestionClient,
    RechercheSuggeree,
    Sens,
    SeriePubliee,
    Seuils,
    StatutPiste,
    StatutSuggestion,
)

__all__ = [
    "LIBELLES_FAMILLES",
    "PisteNormalisation",
    "PointMineur",
    "PropositionExercice",
    "Seuils",
    "StatutPiste",
    "alerte_synthese",
    "detecter",
    "detecter_pistes",
    "effet",
]

SRC_QOE = "Quality of Earnings — BDO USA, « Purchase Price Wars : EBITDA vs. Adjusted EBITDA »"
SRC_IRE = "IRE-ITAA, note technique sur la mission de valorisation (art. 102 CIR 92)"
SRC_PRATIQUE = "Pratique des rapports d'évaluation de PME"

#: variation des immobilisations financières significative : part du total du bilan
SEUIL_PERIMETRE = Decimal("0.05")
#: part des cinq premiers clients au-delà de laquelle la concentration est signalée (hypothèse)
CONCENTRATION_ELEVEE = Decimal("0.5")
UN = Decimal(1)
DEUX = 2
DIX_POURCENT = Decimal("0.1")
TROIS_POURCENT = Decimal("0.03")
ORDRE_FAMILLES = "ABCDEFGHIJKLMN"

#: détail des non-récurrents dans l'annexe du schéma complet (section 6.12)
DETAIL_76A = ("760", "7620", "7630", "764/8")
DETAIL_66A = ("660", "6620", "6630", "664/7", "6690")

EMPLACEMENTS = {
    "3.1": "Bilan — actif",
    "3.2": "Bilan — passif",
    "4": "Compte de résultats",
    "5": "Affectations et prélèvements",
}

CONSIGNE_RECHERCHE = (
    "L'outil n'est pas connecté à internet. Si vous ne disposez pas de cette information, "
    "recherchez-la sur l'un de ces sites, puis saisissez-la avec sa source (page Retraitements, "
    "« Repères de marché »)."
)
RECHERCHE_REMUNERATION = RechercheSuggeree(
    objet="Rémunération brute annuelle de marché d'un dirigeant exerçant les mêmes fonctions "
    "(taille de l'entreprise, secteur, temps consacré)",
    sites=[
        "statbel.fgov.be — Salaires et coût de la main-d'œuvre",
        "Études de rémunération des secrétariats sociaux (SD Worx, Securex, Partena Professional)",
        "Offres d'emploi de directeurs de PME comparables",
    ],
    consigne=CONSIGNE_RECHERCHE,
)
RECHERCHE_LOYER = RechercheSuggeree(
    objet="Loyer annuel de marché par m² de locaux comparables (même commune, même type de bien)",
    sites=[
        "immoweb.be ou zimmo.be — biens commerciaux et bureaux à louer",
        "Baromètres de marché des conseils immobiliers (bureaux, entrepôts, commerces)",
        "Un agent immobilier local",
    ],
    consigne=CONSIGNE_RECHERCHE,
)


def effet(nature: Nature, comptable: Decimal, normative: Decimal) -> Decimal:
    return comptable - normative if nature == "charge" else normative - comptable


def _annee(d: str) -> str:
    return d[:4]


def _euros(v: Decimal) -> str:
    return f"{texte_entier(v)} €"


def _etp(v: Decimal) -> str:
    return f"{v.normalize():f}".replace(".", ",") + " ETP"


def emplacement(section: str) -> str:
    if section in EMPLACEMENTS:
        return EMPLACEMENTS[section]
    if section.startswith("6"):
        return f"Annexe, section {section}"
    return f"Section {section}"


# --- Contexte ------------------------------------------------------------------------------------


class _Contexte:
    """Données communes aux règles (fenêtre, années de référence, seuils, réglages du dossier)."""

    def __init__(
        self,
        comptes: Sequence[ComptesExercice],
        poids: dict[str, Decimal],
        seuils: Seuils,
        *,
        normatif: SyntheseNormative | None,
        contexte: Contexte,
        hypotheses: dict[str, HypotheseEffective],
        questionnaire: Questionnaire | None = None,
    ) -> None:
        self.comptes = list(comptes)
        self.questionnaire = questionnaire or Questionnaire()
        self.immeuble = ImmeubleDirigeant()
        self.dates = [ce.date.isoformat() for ce in self.comptes]
        self.par_date = dict(zip(self.dates, self.comptes, strict=True))
        refs = [d for d in self.dates if poids.get(d, ZERO) > 0]
        self.references = refs or self.dates[-3:]
        self.seuils = seuils
        self.normatif = normatif
        self.contexte = contexte
        self.profil = contexte.profil
        self.hyp = hypotheses
        self.agregats = {d: calculer_agregats(ce) for d, ce in self.par_date.items()}
        self.ebitda = self.agregat("ebitda")
        self.dernier = self.comptes[-1] if self.comptes else None

    def serie(self, code: str) -> dict[str, MontantOpt]:
        return {d: ce.valeur(code) for d, ce in self.par_date.items()}

    def agregat(self, cle: str) -> dict[str, MontantOpt]:
        return {d: a[cle].valeur for d, a in self.agregats.items()}

    def publie_quelque_part(self, code: str) -> bool:
        return any(ce.publie(code) for ce in self.comptes)

    def complet(self, d: str | None = None) -> bool:
        ce = self.par_date.get(d) if d else self.dernier
        return ce is not None and ce.schema == Schema.COMPLET

    def derniers(self) -> list[str]:
        return self.dates[-self.seuils.annees_recurrence :]

    def p3_concluant(self) -> bool:
        """Le test de récurrence exige le nombre d'exercices paramétré (3 par défaut)."""
        return len(self.derniers()) >= self.seuils.annees_recurrence

    def seuil(self, d: str) -> Decimal:
        """Matérialité P5 de l'exercice : le plus petit des seuils applicables."""
        s = self.seuils
        candidats = [s.materialite_absolue]
        e = self.ebitda.get(d)
        if e is not None and e > 0:
            candidats.append(e * s.materialite_ebitda)
        ce = self.par_date[d]
        ca = ce.valeur("70") if ce.publie("70") else None
        if ca is not None and ca > 0:
            candidats.append(ca * s.materialite_ca)
        return min(candidats)

    def hypothese(self, cle: str) -> Decimal | None:
        return valeur(self.hyp, cle)

    def source(self, cle: str) -> str:
        h = self.hyp.get(cle)
        return f"{cle} : {h.source}" if h is not None else cle

    def localiser(self, codes: Iterable[str], dates: Iterable[str]) -> list[Localisation]:
        """Rubriques publiées (ou centrales) de chaque exercice, avec leur libellé officiel."""
        ref = referentiel()
        codes = list(codes)
        resultat: list[Localisation] = []
        for d in dates:
            ce = self.par_date.get(d)
            if ce is None:
                continue
            for i, c in enumerate(codes):
                info = ref.get(c)
                if info is None or (i > 0 and not ce.publie(c)):
                    continue  # rubrique de détail non publiée : rien à localiser
                resultat.append(
                    Localisation(
                        exercice=d,
                        code=c,
                        libelle=info.libelle,
                        emplacement=emplacement(info.section),
                        montant=ce.valeur(c),
                    )
                )
        return resultat


# --- Outils --------------------------------------------------------------------------------------


def _sens(montants: dict[str, MontantOpt]) -> Sens:
    connus = [v for v in montants.values() if v is not None]
    total = sum(connus, ZERO)
    if not connus or total == 0:
        return "neutre"
    return "hausse_ebitda" if total > 0 else "baisse_ebitda"


def _option(  # noqa: PLR0913 — description complète d'une option (processus §9)
    pid: str,
    n: int,
    libelle: str,
    methode: str,
    *,
    defendabilite: Defendabilite,
    avantages: str,
    risques: str,
    montants: dict[str, MontantOpt] | None = None,
    proposition: dict[str, PropositionExercice] | None = None,
    nature: Nature | None = None,
    contrepartie: str | None = None,
    hypotheses: Sequence[str] = (),
    modele: str | None = None,
    niveau: NiveauRetraitement = NiveauRetraitement.EXPLOITATION,
    pro_forma: bool = False,
) -> OptionRetraitement:
    prop = proposition or {}
    m = montants if montants is not None else {d: p.effet for d, p in prop.items()}
    if not prop and nature is not None and m and all(v is not None for v in m.values()):
        # préremplissage de l'éditeur (mode « neutraliser ») : montant comptable à éliminer
        prop = {
            d: PropositionExercice(
                valeur_comptable=v if nature == "charge" else -v,
                valeur_normative=ZERO,
                effet=v,
            )
            for d, v in m.items()
            if v is not None
        }
    return OptionRetraitement(
        id=f"{pid}#{n}",
        libelle=libelle,
        methode_calcul=methode,
        montants=m,
        proposition=prop,
        nature=nature,
        sens=_sens(m),
        defendabilite=defendabilite,
        avantages=avantages,
        risques=risques,
        contrepartie=contrepartie,
        hypotheses=list(hypotheses),
        modele=modele,
        niveau=niveau,
        pro_forma=pro_forma,
    )


def _ne_pas(  # noqa: PLR0917 — (piste, rang, défendabilité, avantages, risques)
    pid: str,
    n: int,
    defendabilite: Defendabilite,
    avantages: str,
    risques: str,
    contrepartie: str | None = None,
) -> OptionRetraitement:
    return OptionRetraitement(
        id=f"{pid}#{n}",
        libelle="Ne pas retraiter",
        methode_calcul="Aucun ajustement : le montant publié est conservé.",
        defendabilite=defendabilite,
        avantages=avantages,
        risques=risques,
        contrepartie=contrepartie,
        ne_pas_retraiter=True,
    )


def _recurrence(ctx: _Contexte, presents: Iterable[str]) -> tuple[bool, str]:
    """Test P3 : présent dans au moins 2 des N derniers exercices → présumé récurrent.

    Le test exige N exercices (3 par défaut) : la pratique de la due diligence juge la
    récurrence sur un historique suffisant ; avec moins d'exercices, il est non concluant
    (aucune présomption, importer les exercices antérieurs) — décision du 07/12/2026.
    """
    derniers = ctx.derniers()
    p = set(presents)
    k = len([d for d in derniers if d in p])
    if not ctx.p3_concluant():
        return False, (
            f"Test de récurrence (P3) non concluant : {len(derniers)} exercice(s) disponible(s) "
            f"sur les {ctx.seuils.annees_recurrence} requis ({k} occurrence(s)) ; importer les "
            "exercices antérieurs pour l'appliquer."
        )
    recurrent = k >= DEUX
    return recurrent, (
        f"Présent dans {k} des {len(derniers)} derniers exercices : "
        + ("présumé récurrent (P3)." if recurrent else "non récurrent au sens du test P3.")
    )


def _anomalies(ctx: _Contexte, serie: dict[str, MontantOpt]) -> list[tuple[str, Decimal, Decimal]]:
    """(date, valeur, médiane) des années de référence anormales.

    Médiane des années de référence s'il y en a au moins trois (le « normal » est défini par
    les années retenues pour l'évaluation), sinon de toute la fenêtre (au moins trois
    exercices connus). Anormal : écart > `seuil_qoe_variation` × |médiane| (ou médiane nulle)
    et écart ≥ seuil de matérialité P5 de l'exercice.
    """
    de_reference = [x for d, x in serie.items() if d in ctx.references and x is not None]
    connues = (
        de_reference if len(de_reference) >= 3 else [x for x in serie.values() if x is not None]  # noqa: PLR2004
    )
    if len(connues) < 3:  # noqa: PLR2004 — médiane significative : au moins trois exercices
        return []
    med = mediane(connues) or ZERO
    resultat: list[tuple[str, Decimal, Decimal]] = []
    for d in ctx.references:
        v = serie.get(d)
        if v is None:
            continue
        ecart = abs(v - med)
        if ecart == 0 or ecart < ctx.seuil(d):
            continue
        if med != 0 and ecart / abs(med) <= ctx.seuils.variation:
            continue
        resultat.append((d, v, med))
    return resultat


def _piste(**kw: object) -> PisteNormalisation:
    kw.setdefault("preuves", ["comptes_publies"])
    return PisteNormalisation.model_validate(kw)


def _recommander(p: PisteNormalisation, statut: StatutSuggestion | None = None) -> None:
    """Option recommandée (§6.6) et statut proposé (§6.7)."""
    if p.option_recommandee is None:
        candidats = [o for o in p.options if o.defendabilite != "D" and not o.pro_forma]
        if candidats:

            def cle(o: OptionRetraitement) -> tuple[int, Decimal]:
                total = sum((v for v in o.montants.values() if v is not None), ZERO)
                return RANG_DEFENDABILITE[o.defendabilite], total

            p.option_recommandee = min(candidats, key=cle).id
    rec = p.option(p.option_recommandee)
    premiere = next((o for o in p.options if not o.ne_pas_retraiter and o.modele), None)
    if rec is not None and rec.modele:
        p.modele = rec.modele
    elif premiere is not None:
        p.modele = premiere.modele
    # préremplissage de l'éditeur (« Modifier ») : option recommandée, sinon première option
    source = rec if rec is not None and rec.proposition else premiere
    if source is not None and source.proposition:
        p.proposition = source.proposition
        p.nature = source.nature or p.nature
    p.modeles_alternatifs = [
        o.modele for o in p.options if o.modele and o is not rec and o.modele != p.modele
    ]
    if statut is not None:
        p.statut_suggestion = statut
    elif rec is None:
        p.statut_suggestion = "information_requise"
    elif rec.defendabilite == "D":
        p.statut_suggestion = "deconseille"
    elif not rec.ne_pas_retraiter and not rec.chiffree:
        p.statut_suggestion = "information_requise"
    elif rec.defendabilite in ("A", "B") and _preuve_suffisante(p.preuves):
        p.statut_suggestion = "recommande"
    else:
        p.statut_suggestion = "a_valider"
    if p.justification_recommandation is None and rec is not None:
        p.justification_recommandation = (
            f"{rec.libelle} (défendabilité {rec.defendabilite}) : {rec.avantages}"
        )


def _preuves_declaration(piece: bool) -> list[Preuve]:
    """Réponse du questionnaire (déclaration), éventuellement étayée par une pièce reçue."""
    return ["declaration_dirigeant", "contrat"] if piece else ["declaration_dirigeant"]


def _preuve_suffisante(preuves: Sequence[Preuve]) -> bool:
    return any(x in ("comptes_publies", "annexe", "balance", "contrat") for x in preuves)


def _question(
    pid: str,
    question: str,
    document: str,
    recherche: RechercheSuggeree | None = None,
) -> QuestionClient:
    return QuestionClient(piste=pid, question=question, document=document, recherche=recherche)


# --- A. Rémunération des dirigeants --------------------------------------------------------------


def _plancher_isoc(ctx: _Contexte, d: str) -> tuple[Decimal | None, str]:
    """Rémunération minimale du taux réduit ISOC selon l'exercice d'imposition (année + 1)."""
    exercice_imposition = int(d[:4]) + 1
    cle = (
        "isoc_remuneration_minimale_dirigeant_2027"
        if exercice_imposition >= 2027  # noqa: PLR2004 — loi du 15/07/2026
        else "isoc_remuneration_minimale_dirigeant"
    )
    return ctx.hypothese(cle), cle


def _couts_dirigeants(
    ctx: _Contexte, brute: Decimal | None, onss: Decimal
) -> tuple[dict[str, MontantOpt], dict[str, MontantOpt]]:
    """Coût effectif déclaré et coût de marché des dirigeants, par exercice de référence.

    Coût de marché d'un dirigeant = rémunération brute de marché (propre à la fonction, sinon
    repère général) × temps consacré (temps plein par défaut) × (1 + taux ONSS patronal) ;
    nul pour un actionnaire passif (aucun coût de remplacement). Inconnu si un montant manque.
    """
    effectifs: dict[str, MontantOpt] = {}
    marches: dict[str, MontantOpt] = {}
    for x in ctx.references:
        jour = date.fromisoformat(x)
        couts = [dg.cout_total.get(jour) for dg in ctx.questionnaire.dirigeants]
        effectifs[x] = (
            None if any(c is None for c in couts) else sum((c or ZERO for c in couts), ZERO)
        )
        total: Decimal | None = ZERO
        for dg in ctx.questionnaire.dirigeants:
            if dg.actionnaire_passif:
                continue
            base = (
                dg.remuneration_marche_brute if dg.remuneration_marche_brute is not None else brute
            )
            if base is None or total is None:
                total = None
                continue
            total += (
                base * (dg.temps_consacre if dg.temps_consacre is not None else UN) * (UN + onss)
            )
        marches[x] = total
    return effectifs, marches


def _famille_a(ctx: _Contexte) -> list[PisteNormalisation]:  # noqa: PLR0912, PLR0915
    if ctx.dernier is None:
        return []
    pid = "remuneration_dirigeant"
    d = ctx.dates[-1]
    personnel = ctx.dernier.valeur("62")
    etp = ctx.agregats[d]["etp"].valeur
    # 9503 : annexe du schéma complet, et seulement si publié (l'information peut être omise
    # quand elle vise une seule personne identifiable) ; jamais supposé nul
    remu: dict[str, MontantOpt] = {
        x: ce.valeur("9503") if ce.schema == Schema.COMPLET and ce.publie("9503") else None
        for x, ce in ctx.par_date.items()
    }
    affectation = {
        x: (ctx.par_date[x].valeur("695") or ZERO) + (ctx.par_date[x].valeur("696") or ZERO)
        for x in ctx.dates
    }
    declencheurs: list[str] = []
    constat = f"Frais de personnel {_annee(d)} : " + (
        _euros(personnel) if personnel is not None else "non publiés"
    )
    if etp is not None:
        constat += f" ({_etp(etp)})"
    if remu.get(d):
        constat += (
            f" ; rémunérations des administrateurs et gérants (9503) : {_euros(remu[d] or ZERO)}"
        )
    constat += "."
    sans_personnel = personnel == 0 or etp == 0
    if sans_personnel:
        declencheurs.append(
            "aucun personnel salarié : le dirigeant est rémunéré hors 62 (société de "
            "management en services et biens divers, 61) ou ne l'est pas"
        )
    tantiemes = [x for x in ctx.references if affectation.get(x)]
    if tantiemes:
        declencheurs.append(
            "rémunération en affectation du résultat (695 administrateurs, 696 travailleurs) : "
            + ", ".join(f"{_annee(x)} : {_euros(affectation[x])}" for x in tantiemes)
            + " ; elle ne passe pas par le compte de résultats"
        )
    plancher, cle_plancher = _plancher_isoc(ctx, d)
    if remu.get(d) is not None and plancher is not None and (remu[d] or ZERO) < plancher:
        declencheurs.append(
            f"rémunérations 9503 ({_euros(remu[d] or ZERO)}) inférieures au plancher de "
            f"cohérence fiscal ({_euros(plancher)}, taux réduit ISOC) : dirigeant probablement "
            "sous-payé"
        )
    variations = []
    for a, b in zip(ctx.dates, ctx.dates[1:], strict=False):
        va, vb = remu.get(a), remu.get(b)
        if va and vb is not None and abs(vb - va) / abs(va) > ctx.seuils.variation:
            variations.append(f"{_annee(b)} : {_euros(va)} → {_euros(vb)}")
    if variations:
        declencheurs.append(
            "variation forte des rémunérations des dirigeants (ajustée au résultat ou au seuil "
            "fiscal ?) : " + ", ".join(variations)
        )
    if declencheurs:
        constat += " " + " ; ".join(declencheurs).capitalize() + "."
    elif not ctx.complet():
        constat += (
            " Schéma abrégé ou micro : la rémunération des dirigeants n'est pas publiée, elle "
            "doit être reconstituée (questionnaire) et n'est jamais supposée nulle."
        )

    brute = ctx.hypothese("benchmark_remuneration_dirigeant_brute")
    onss = ctx.hypothese("onss_taux_patronal_marchand") or ZERO
    q = ctx.questionnaire
    hyp_marche = [
        f"Coût de marché = rémunération brute de marché × temps consacré × (1 + taux ONSS "
        f"patronal) [{ctx.source('benchmark_remuneration_dirigeant_brute')} ; "
        f"{ctx.source('onss_taux_patronal_marchand')}]",
        f"Plancher de cohérence (jamais un repère de marché) : {ctx.source(cle_plancher)}",
    ]
    preuves_a: list[Preuve] = ["comptes_publies"]
    defendabilite_a: Defendabilite = "B"
    if q.dirigeants:
        effectifs, marches = _couts_dirigeants(ctx, brute, onss)
        preuves_a = ["declaration_dirigeant"]
        if q.dirigeants_piece:
            preuves_a.append("contrat")
        # P4 : une déclaration seule ne dépasse pas le niveau C
        defendabilite_a = "B" if q.dirigeants_piece else "C"
        hyp_marche += [
            f"{dg.fonction} : repère propre {_euros(dg.remuneration_marche_brute)} "
            f"({dg.source_marche or 'source non précisée'})"
            for dg in q.dirigeants
            if dg.remuneration_marche_brute is not None
        ]
        constat += (
            f" Questionnaire : {len(q.dirigeants)} dirigeant(s) déclaré(s) ("
            + ", ".join(
                dg.fonction + (", actionnaire passif" if dg.actionnaire_passif else "")
                for dg in q.dirigeants
            )
            + ")"
            + (" ; pièces reçues." if q.dirigeants_piece else " ; pièces non reçues.")
        )
    else:
        cout_marche = brute * (UN + onss) if brute is not None else None
        effectifs = {x: remu.get(x) if ctx.complet(x) else None for x in ctx.references}
        marches = dict.fromkeys(ctx.references, cout_marche)
    montants: dict[str, MontantOpt] = {}
    proposition: dict[str, PropositionExercice] = {}
    for x in ctx.references:
        effectif, marche = effectifs.get(x), marches.get(x)
        if effectif is not None and marche is not None:
            proposition[x] = PropositionExercice(
                valeur_comptable=effectif, valeur_normative=marche, effet=effectif - marche
            )
            montants[x] = effectif - marche
        else:
            montants[x] = None
    options = [
        _option(
            pid,
            1,
            "Remplacer le coût effectif par le coût de remplacement de marché",
            "Retraitement = coût effectif du dirigeant (rémunération, charges, avantages, "
            "assurance groupe, véhicule) − coût employeur de marché pour les fonctions "
            "réellement exercées ; négatif si le dirigeant est sous-payé.",
            montants=montants,
            proposition=proposition,
            nature="charge",
            defendabilite=defendabilite_a,
            avantages="Principe incontestable : un acquéreur doit rémunérer la direction au "
            "prix du marché (avis CNC 2016/15 pour la comptabilisation).",
            risques="Le repère de marché et le coût effectif doivent être documentés ; un "
            "dirigeant sous-payé donne un retraitement négatif (P2, symétrie).",
            hypotheses=hyp_marche,
            modele="remuneration_dirigeant",
        ),
    ]
    if ctx.contexte.objet is ObjetEvaluation.CESSION_100:
        options.append(
            _option(
                pid,
                len(options) + 1,
                "Coût d'un directeur recruté (départ du dirigeant)",
                "Coût annuel d'un directeur recruté, y compris le recrutement et la période de "
                "transition.",
                montants=dict.fromkeys(ctx.references),
                nature="charge",
                defendabilite="C",
                avantages="Adapté à une cession avec départ du dirigeant.",
                risques="Hypothèses de recrutement non vérifiables à la date d'évaluation.",
                hypotheses=["Finalité : cession à 100 %"],
                modele="remuneration_dirigeant",
            )
        )
    if tantiemes:
        options.append(
            _option(
                pid,
                len(options) + 1,
                "Porter en charge la rémunération versée en affectation (695, 696)",
                "Retraitement = −(695 + 696) de l'exercice : la rémunération qui remplace un "
                "salaire est portée en charge.",
                proposition={
                    x: PropositionExercice(
                        valeur_comptable=ZERO,
                        valeur_normative=affectation[x],
                        effet=-affectation[x],
                    )
                    for x in tantiemes
                },
                nature="charge",
                defendabilite="B",
                avantages="Montants publiés (affectations et prélèvements) ; corrige une "
                "surévaluation certaine de l'EBITDA si ces montants rémunèrent un travail.",
                risques="Sans objet si les tantièmes s'ajoutent à une rémunération de marché "
                "déjà en charges (double comptage avec l'option 1).",
                modele="tantiemes_remuneration",
            )
        )
    options.append(
        _ne_pas(
            pid,
            len(options) + 1,
            "C",
            "Seulement si la rémunération est documentée comme conforme au marché.",
            "Un acquéreur contestera une rémunération non documentée ; jamais supposée nulle.",
        )
    )
    p = _piste(
        id=pid,
        detecteur=pid,
        type="anomalie" if declencheurs else "controle",
        famille="A",
        niveau=NiveauAlerte.ATTENTION if declencheurs else NiveauAlerte.INFO,
        titre="Rémunération des dirigeants et de la famille au prix du marché",
        constat=constat,
        a_verifier="Coût complet de chaque dirigeant (salaire, société de management, "
        "avantages, pension) comparé au coût d'un dirigeant de remplacement. Membres de la "
        "famille non ou sous-rémunérés. Un dirigeant actionnaire passif n'a pas de coût de "
        "remplacement. Avantages en nature et dépenses privées : famille F.",
        codes_bnb=[c for c in ("62", "9087", "9503", "695", "696") if ctx.publie_quelque_part(c)],
        exercices=ctx.references,
        observations=remu,
        preuves=preuves_a,
        nature="charge",
        localisations=ctx.localiser(["62", "9503", "695", "696"], ctx.references),
        options=options,
        source=f"{SRC_PROCESSUS} §5.A ; {SRC_CNC_DIRIGEANTS} ; {SRC_ISOC}",
    )
    p.questions = [
        _question(
            pid,
            "Pour chaque dirigeant et membre de la famille actif : fonction, temps consacré, "
            "statut (salarié, mandataire, société de management), coût total supporté par la "
            "société (rémunération, charges sociales, avantages de toute nature, assurance "
            "groupe / EIP, véhicule) et compte utilisé (618, 6201, 613…).",
            "Fiches de rémunération, factures et convention de la société de management, "
            "fiches 281.20 / 281.10.",
            RECHERCHE_REMUNERATION if brute is None else None,
        )
    ]
    _recommander(p)
    rec = p.option(p.option_recommandee)
    if rec is not None and rec.modele == "tantiemes_remuneration":
        # montants publiés, mais leur nature (rémunération d'un travail ?) reste à confirmer
        p.statut_suggestion = "a_valider"
    return [p]


# --- B. Éléments non récurrents ------------------------------------------------------------------


def _non_recurrents(ctx: _Contexte) -> list[PisteNormalisation]:
    pistes: list[PisteNormalisation] = []
    for code, detail, nature, libelle in (
        ("76A", DETAIL_76A, "produit", "Produits d'exploitation non récurrents"),
        ("66A", DETAIL_66A, "charge", "Charges d'exploitation non récurrentes"),
    ):
        serie = ctx.serie(code)
        presents = [d for d in ctx.dates if serie.get(d)]
        refs = [d for d in ctx.references if serie.get(d)]
        if not refs:
            continue
        n: Nature = "produit" if nature == "produit" else "charge"
        recurrent, texte_p3 = _recurrence(ctx, presents)
        pid = f"non_recurrents_{code}" + (":recurrent" if recurrent else "")
        exclu: dict[str, MontantOpt] = {
            d: -(serie[d] or ZERO) if n == "produit" else serie[d] or ZERO for d in refs
        }
        constat = (
            "; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in refs)
            + f". {texte_p3} Exclus automatiquement de l'EBITDA normalisé par le pont normatif."
        )
        if ctx.complet():
            constat += (
                " Les plus-values de cession (7630) et les reprises de provisions non "
                "récurrentes (7620) restent toujours exclues."
                if code == "76A"
                else ""
            )
        options = [
            _option(
                pid,
                1,
                "Exclure de l'EBITDA normalisé (appliqué automatiquement)",
                f"{'−' if n == 'produit' else '+'}{code} de chaque exercice (pont normatif).",
                montants=exclu,
                defendabilite="D" if recurrent else "A",
                avantages="Montant identifiable dans les comptes publiés ; nature non récurrente "
                "déclarée par la société (avis CNC 2016/24).",
                risques="Un élément qui se répète n'est pas non récurrent (P3) : l'exclusion "
                "chaque année sera contestée par l'acquéreur.",
            ),
            _option(
                pid,
                2,
                "Réintégrer dans l'EBITDA (élément récurrent)",
                f"Réintégration de la part récurrente : {'+' if n == 'produit' else '−'}{code}.",
                proposition={
                    d: PropositionExercice(
                        valeur_comptable=ZERO,
                        valeur_normative=serie[d],
                        effet=effet(n, ZERO, serie[d] or ZERO),
                    )
                    for d in refs
                },
                nature=n,
                defendabilite="A" if recurrent else "C",
                avantages="Cohérent avec le test de récurrence P3 : l'élément se reproduit."
                if recurrent
                else "Seulement si l'élément se reproduit malgré sa classification.",
                risques="Sans preuve contraire, un élément récurrent reste dans l'EBITDA."
                if recurrent
                else "Contredit la classification publiée sans élément probant.",
                modele="reintegration_non_recurrent",
            ),
        ]
        p = _piste(
            id=pid,
            detecteur=f"non_recurrents_{code}",
            type="anomalie" if recurrent else "controle",
            famille="B",
            niveau=NiveauAlerte.ATTENTION if recurrent else NiveauAlerte.INFO,
            titre=f"{libelle} ({code})",
            constat=constat,
            a_verifier="Nature de chaque élément (plus-values de cession, sinistres, "
            "restructuration, litiges, indemnités). Une charge non récurrente qui a généré un "
            "produit récurrent (recrutement, lancement) ne se retraite pas si ce produit reste "
            "dans l'EBITDA.",
            codes_bnb=[code],
            exercices=refs,
            observations=serie,
            nature=n,
            recurrence=texte_p3,
            localisations=ctx.localiser([code, *detail], refs),
            preuves=["comptes_publies", "annexe"] if ctx.complet() else ["comptes_publies"],
            options=options,
            option_recommandee=options[1].id if recurrent else options[0].id,
            justification_recommandation=(
                f"{texte_p3} La réintégration est recommandée sauf preuve contraire documentée."
                if recurrent
                else "Élément publié en non récurrent, non répété : l'exclusion automatique du "
                "pont normatif est conservée (avis CNC 2016/24)."
            ),
            source=f"{SRC_PROCESSUS} §5.B ; {SRC_CNC_NON_RECURRENT} ; {SRC_QOE}",
        )
        # historique trop court et élément présent chaque année : à confirmer (P3)
        douteux = not ctx.p3_concluant() and len(presents) >= DEUX
        if recurrent or douteux:
            p.questions = [
                _question(
                    p.id,
                    f"Détail des {libelle.lower()} ({code}) de chaque exercice : s'agit-il "
                    "d'éléments réellement exceptionnels ou d'éléments habituels (cessions "
                    "régulières de véhicules, indemnités récurrentes) ?"
                    + (" Comptes des exercices antérieurs à fournir." if douteux else ""),
                    "Grand livre des comptes 76 / 66, pièces justificatives"
                    + (", comptes annuels antérieurs." if douteux else "."),
                )
            ]
        if douteux:
            p.type = "anomalie"
            p.niveau = NiveauAlerte.ATTENTION
        _recommander(p, None if recurrent else "a_valider" if douteux else "automatique")
        pistes.append(p)
    return pistes


def _variation(  # noqa: PLR0913 — description d'une règle de variation
    ctx: _Contexte,
    *,
    famille: Famille,
    detecteur: str,
    code: str,
    libelle: str,
    nature: Nature,
    modele: str,
    a_verifier: str,
    question: str,
    document: str,
    contrepartie: str | None = None,
    niveau: NiveauRetraitement = NiveauRetraitement.EXPLOITATION,
    portee: str = "l'EBITDA",
    source: str = SRC_QOE,
) -> PisteNormalisation | None:
    """Poste anormal par rapport à la médiane : neutraliser l'écart ou ne pas retraiter."""
    serie = ctx.serie(code)
    anomalies = _anomalies(ctx, serie)
    if not anomalies:
        return None
    exercices = [d for d, _, _ in anomalies]
    pid = f"{detecteur}:{'-'.join(_annee(d) for d in exercices)}"
    hausses = [d for d, v, m in anomalies if v > m]
    baisses = [d for d, v, m in anomalies if v < m]
    recurrent, texte_p3 = _recurrence(ctx, hausses if len(hausses) >= len(baisses) else baisses)
    proposition = {
        d: PropositionExercice(valeur_comptable=v, valeur_normative=m, effet=effet(nature, v, m))
        for d, v, m in anomalies
    }
    options = [
        _option(
            pid,
            1,
            "Ramener le poste à son niveau habituel (médiane)",
            f"Retraitement = écart entre {code} publié et la médiane des exercices de référence "
            + (
                "(charge : publié − médiane)."
                if nature == "charge"
                else "(produit : médiane − publié)."
            ),
            proposition=proposition,
            nature=nature,
            defendabilite="D" if recurrent else "B",
            avantages="Montant identifiable dans les comptes publiés ; le niveau normal est "
            "mesuré sur l'historique de la société.",
            risques="La nature de l'écart doit être documentée (pièces) ; un écart qui se répète "
            "est présumé récurrent (P3).",
            contrepartie=contrepartie,
            modele=modele,
            niveau=niveau,
        ),
        _ne_pas(
            pid,
            2,
            "A" if recurrent else "C",
            "Le poste se répète : il fait partie de l'exploitation normale (P3)."
            if recurrent
            else "Seulement si l'écart correspond à une évolution durable de l'activité.",
            "Un élément ponctuel serait multiplié par le multiple d'évaluation."
            if not recurrent
            else "À revoir si une pièce démontre le caractère exceptionnel.",
        ),
    ]
    morceaux = [
        f"{_annee(d)} : {_euros(v)} contre une médiane de {_euros(m)}" for d, v, m in anomalies
    ]
    p = _piste(
        id=pid,
        detecteur=detecteur,
        type="anomalie",
        famille=famille,
        niveau=NiveauAlerte.ATTENTION,
        titre=f"{libelle} ({code})",
        constat="; ".join(morceaux)
        + f" (écart supérieur à {texte_pourcentage(ctx.seuils.variation)} et au seuil de "
        f"matérialité). Effet potentiel sur {portee}. {texte_p3}",
        a_verifier=a_verifier,
        codes_bnb=[code],
        exercices=exercices,
        observations=serie,
        reference=anomalies[-1][2],
        nature=nature,
        proposition=proposition,
        recurrence=texte_p3,
        localisations=ctx.localiser([code], exercices),
        options=options,
        source=source,
    )
    p.questions = [_question(pid, question, document)]
    # nature non vérifiée sur pièce : la neutralisation reste « à valider » (P4)
    _recommander(p, None if recurrent else "a_valider")
    return p


def _autres_charges(ctx: _Contexte) -> list[PisteNormalisation]:
    p = _variation(
        ctx,
        famille="B",
        detecteur="autres_charges_exploitation",
        code="640/8",
        libelle="Autres charges d'exploitation inhabituelles",
        nature="charge",
        modele="autres_charges_inhabituelles",
        a_verifier="Détail du compte 64 : litiges, amendes, taxes ponctuelles, sinistres non "
        "couverts. Une charge ponctuelle se neutralise ; une charge anormalement basse se "
        "relève au niveau normal (P2, symétrie).",
        question="Détail des autres charges d'exploitation (64) des exercices signalés : "
        "nature, caractère ponctuel ou habituel.",
        document="Grand livre des comptes 64, pièces justificatives.",
        source=f"{SRC_PROCESSUS} §5.B ; {SRC_QOE}",
    )
    return [p] if p else []


def _activite(ctx: _Contexte) -> list[PisteNormalisation]:
    act = ctx.agregat("base_activite")
    croissances: dict[str, Decimal] = {}
    for prec, d in zip(ctx.dates, ctx.dates[1:], strict=False):
        a, b = act.get(prec), act.get(d)
        if a and b is not None and a > 0:
            croissances[d] = b / a - 1
    retenus: list[tuple[str, Decimal]] = []
    for d in ctx.references:
        g = croissances.get(d)
        if g is None or abs(g) <= ctx.seuils.variation:
            continue
        autres = [x for k, x in croissances.items() if k != d]
        med = mediane(autres)
        if med is not None and len(autres) >= DEUX and abs(g - med) <= ctx.seuils.variation:
            continue  # dans la tendance de la société
        retenus.append((d, g))
    if not retenus:
        return []
    exercices = [d for d, _ in retenus]
    pid = f"activite_exceptionnelle:{'-'.join(_annee(d) for d in exercices)}"
    code = "70" if ctx.publie_quelque_part("70") else "9900"
    p = _piste(
        id=pid,
        detecteur="activite_exceptionnelle",
        type="anomalie",
        famille="B",
        niveau=NiveauAlerte.ATTENTION,
        titre="Variation d'activité inhabituelle",
        constat="; ".join(
            f"{_annee(d)} : {'+' if g > 0 else '−'}{texte_pourcentage(abs(g))} par rapport à "
            "l'exercice précédent"
            for d, g in retenus
        )
        + f" (hors tendance, au-delà de {texte_pourcentage(ctx.seuils.variation)}).",
        a_verifier="Événement ponctuel (grosse commande unique, sinistre, crise sanitaire ou "
        "énergétique, arrêt temporaire) ou changement durable ? Si l'activité ne se reproduira "
        "pas, neutraliser la marge réalisée sur le surcroît (ou relever l'année anormalement "
        "basse). Perte ou gain d'un client majeur : famille L.",
        codes_bnb=[code],
        exercices=exercices,
        observations=act,
        localisations=ctx.localiser([code], exercices),
        options=[
            _option(
                pid,
                1,
                "Neutraliser la marge réalisée sur l'activité exceptionnelle",
                "Marge (et non chiffre d'affaires) réalisée sur le surcroît d'activité ponctuel, "
                "à chiffrer à partir de la comptabilité analytique ou des factures.",
                montants=dict.fromkeys(exercices),
                nature="produit",
                defendabilite="B",
                avantages="Évite de valoriser un surcroît d'activité qui ne se reproduira pas.",
                risques="Exige d'identifier la commande ou l'événement et sa marge.",
                modele="chiffre_affaires_exceptionnel",
            ),
            _ne_pas(
                pid,
                2,
                "C",
                "Si la variation traduit une évolution durable (nouveau marché, nouveau "
                "client récurrent).",
                "Un pic ponctuel multiplié par le multiple surévalue la société.",
            ),
        ],
        source=f"{SRC_PROCESSUS} §5.B ; {SRC_QOE}",
    )
    p.questions = [
        _question(
            pid,
            "Quelle est l'origine de la variation d'activité des exercices signalés (commande "
            "unique, client gagné ou perdu, événement ponctuel) et quelle marge a-t-elle "
            "générée ?",
            "Ventes par client et par affaire, comptabilité analytique.",
        )
    ]
    _recommander(p)
    return [p]


# --- C. Immobilier et loyers ---------------------------------------------------------------------


def _loyer_normatif(ctx: _Contexte) -> tuple[Decimal | None, list[str]]:
    """Loyer de marché annuel (famille C) et sa source : loyer saisi pour l'immeuble du
    dirigeant, sinon loyer de marché par m² × surface exploitée."""
    q, im = ctx.questionnaire, ctx.immeuble
    if im.present and im.loyer_marche_annuel is not None:
        # même loyer de marché que celui qui sert à valoriser l'immeuble du dirigeant (P6)
        return im.loyer_marche_annuel, [
            "Loyer normatif = loyer annuel de marché saisi pour l'immeuble du dirigeant "
            f"[{im.source_loyer or 'source non précisée'}]"
        ]
    loyer_m2 = ctx.hypothese("benchmark_loyer_m2")
    surface: Decimal | None
    if q.surface_m2 is not None:
        surface, source_surface = q.surface_m2, "surface : questionnaire client"
    elif im.present and im.surface_m2 is not None:
        surface, source_surface = im.surface_m2, "surface : immeuble du dirigeant (Synthèse)"
    else:
        surface = ctx.hypothese("surface_exploitee_m2")
        source_surface = ctx.source("surface_exploitee_m2")
    loyer = loyer_m2 * surface if loyer_m2 is not None and surface is not None else None
    return loyer, [
        f"Loyer normatif = loyer de marché par m² × surface exploitée "
        f"[{ctx.source('benchmark_loyer_m2')} ; {source_surface}]"
    ]


def _famille_c(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None:
        return []
    pistes: list[PisteNormalisation] = []
    d = ctx.dates[-1]
    terrains = ctx.dernier.valeur("22") or ZERO
    total = ctx.agregat("total_bilan").get(d)
    hors = ctx.contexte.traitement_immobilier == "hors_exploitation"
    q = ctx.questionnaire
    loyer, hyp_loyer = _loyer_normatif(ctx)
    recherche = RECHERCHE_LOYER if loyer is None else None
    immobilier_specifique = ctx.profil in (ProfilSociete.IMMOBILIERE, ProfilSociete.HOLDING)
    significatif = bool(terrains and total and terrains / total > ctx.seuils.immeuble)
    if terrains > 0 and (hors or (significatif and not immobilier_specifique)):
        pid = "immeuble"
        options = [
            _option(
                pid,
                1,
                "Déduire un loyer normatif de marché (immeuble valorisé à part)",
                "Retraitement = −(loyer de marché par m² × surface exploitée), chaque exercice.",
                proposition={
                    x: PropositionExercice(
                        valeur_comptable=ZERO, valeur_normative=loyer, effet=-loyer
                    )
                    for x in ctx.references
                }
                if loyer is not None
                else None,
                montants=None if loyer is not None else dict.fromkeys(ctx.references),
                nature="charge",
                defendabilite="B",
                avantages="Indispensable si l'immeuble est valorisé hors exploitation : sinon "
                "sa valeur serait comptée deux fois (P6).",
                risques="Le loyer et la surface doivent être documentés (bail, annonces "
                "comparables).",
                contrepartie="Immeuble valorisé séparément comme actif hors exploitation (valeur "
                "de marché nette de la fiscalité latente), ajouté à la valeur des fonds propres.",
                hypotheses=hyp_loyer,
                modele="mise_a_disposition",
            ),
            _ne_pas(
                pid,
                2,
                "D" if hors else "A",
                "L'immeuble reste dans le périmètre et dans l'exploitation : aucun loyer notionnel."
                if not hors
                else "Aucun.",
                "Incohérent avec une valorisation séparée de l'immeuble (double comptage)."
                if hors
                else "À revoir si l'immeuble est finalement valorisé à part.",
            ),
        ]
        p = _piste(
            id=pid,
            detecteur=pid,
            type="anomalie" if hors else "controle",
            famille="C",
            niveau=NiveauAlerte.ATTENTION,
            titre="Société propriétaire de son immeuble (22)",
            constat=f"Terrains et constructions {_annee(d)} : {_euros(terrains)}"
            + (f", soit {texte_pourcentage(terrains / total)} du total du bilan" if total else "")
            + ". Traitement retenu pour l'immobilier : "
            + ("hors exploitation (valorisé à part)." if hors else "dans l'exploitation."),
            a_verifier="Immeuble utilisé pour l'exploitation ou non ? Un immeuble valorisé à part "
            "impose de déduire un loyer de marché de l'EBITDA ; un immeuble non utilisé est un "
            "actif hors exploitation et ses revenus (74) sortent de l'EBITDA.",
            codes_bnb=["22", "20/58"],
            exercices=[d],
            observations=ctx.serie("22"),
            localisations=ctx.localiser(["22"], [d]),
            options=options,
            source=f"{SRC_PROCESSUS} §5.C ; {SRC_IRE}",
        )
        if hors:
            p.questions = [
                _question(
                    pid,
                    "Surface exploitée (m²), type de locaux et localisation, pour établir le "
                    "loyer de marché.",
                    "Plans, bail éventuel, estimation d'un agent immobilier.",
                    recherche,
                )
            ]
        _recommander(p)
        pistes.append(p)
    pid = "loyers_parties_liees"
    lie = q.locaux == "location_partie_liee"
    proposition_loyer: dict[str, PropositionExercice] = {}
    for x in ctx.references:
        paye = q.loyer_partie_liee.get(date.fromisoformat(x))
        if lie and paye is not None and loyer is not None:
            proposition_loyer[x] = PropositionExercice(
                valeur_comptable=paye, valeur_normative=loyer, effet=paye - loyer
            )
    constat_loyer = "Aucun indicateur chiffré dans les comptes publiés (les loyers sont compris "
    constat_loyer += "dans les services et biens divers) : point de diligence."
    if q.locaux is not None:
        constat_loyer = (
            "Questionnaire : "
            + {
                "proprietaire": "la société est propriétaire de ses locaux.",
                "location_tiers": "locaux loués à un tiers indépendant.",
                "location_partie_liee": "locaux loués à une partie liée"
                + (
                    " ; loyers déclarés : "
                    + ", ".join(
                        f"{j.year} : {_euros(v)}" for j, v in sorted(q.loyer_partie_liee.items())
                    )
                    if q.loyer_partie_liee
                    else ""
                )
                + (" ; bail reçu." if q.loyer_piece else " ; bail non reçu."),
            }[q.locaux]
        )
    preuves_loyer: list[Preuve] = ["comptes_publies"]
    if q.locaux is not None:
        preuves_loyer = ["declaration_dirigeant"]
        if q.loyer_piece:
            preuves_loyer.append("contrat")
    p = _piste(
        id=pid,
        detecteur=pid,
        type="anomalie" if lie else "controle",
        famille="C",
        niveau=NiveauAlerte.ATTENTION if lie else NiveauAlerte.INFO,
        titre="Loyers payés à un actionnaire, un dirigeant ou une société liée",
        constat=constat_loyer,
        preuves=preuves_loyer,
        a_verifier="Bail conclu avec une partie liée : loyer comparé au marché, dans les deux "
        "sens (un loyer inférieur au marché donne un retraitement négatif, P2).",
        exercices=ctx.dates[-1:],
        options=[
            _option(
                pid,
                1,
                "Aligner le loyer sur le marché",
                "Retraitement = loyer payé − loyer de marché (loyer par m² × surface), chaque "
                "exercice ; positif si le loyer est supérieur au marché.",
                montants={
                    x: (pr.effet if (pr := proposition_loyer.get(x)) else None)
                    for x in ctx.references
                },  # fmt: skip
                proposition=proposition_loyer,
                nature="charge",
                # sans bail lié déclaré, l'alignement n'a pas d'objet (D)
                defendabilite=(
                    ("B" if q.loyer_piece else "C") if lie else "D" if q.locaux is not None else "B"
                ),
                avantages="Principe de pleine concurrence ; le repreneur paiera un loyer de "
                "marché.",
                risques="Bail et repère de marché à documenter.",
                hypotheses=hyp_loyer,
                modele="loyer_partie_liee",
            ),
            _ne_pas(
                pid,
                2,
                "D" if lie else "C" if q.locaux is not None else "B",
                "Aucun bail avec une partie liée (déclaration du client, à confirmer)."
                if q.locaux is not None and not lie
                else "Aucun bail avec une partie liée, ou loyer documenté au prix du marché.",
                "Un loyer de complaisance fausse l'EBITDA.",
            ),
        ],
        source=f"{SRC_PROCESSUS} §5.C ; {SRC_QOE}",
    )
    p.questions = [
        _question(
            pid,
            "Les locaux sont-ils loués à un actionnaire, un dirigeant ou une société liée ? Si "
            "oui : loyer annuel, surface, durée du bail.",
            "Bail, quittances de loyer.",
            recherche,
        )
    ]
    _recommander(p, None if q.locaux is not None else "information_requise")
    pistes.append(p)
    return pistes


# --- D. Location-financement et IFRS 16 ----------------------------------------------------------


def _famille_d(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None:
        return []
    d = ctx.dates[-1]
    leasing = ctx.dernier.valeur("25") or ZERO
    post = ctx.contexte.convention_multiples == "post_ifrs16"
    if not post and leasing <= 0:
        return []
    pid = "convention_ifrs16"
    constat = (
        f"Location-financement (25) au {_annee(d)} : {_euros(leasing)}. "
        if leasing > 0
        else "Aucune location-financement publiée. "
    )
    constat += (
        "Convention des multiples : post-IFRS 16 (loyers hors EBITDA)."
        if post
        else "Convention des multiples : pre-IFRS 16 (défaut). En normes belges, la "
        "location-financement est déjà hors EBITDA (630 et 65) ; les locations simples et le "
        "renting restent dans l'EBITDA."
    )
    options = [
        _option(
            pid,
            1,
            "Rajouter les loyers de location simple et de renting (post-IFRS 16)",
            "Retraitement = loyers de location simple et de renting de l'exercice (61), à "
            "documenter.",
            montants=dict.fromkeys(ctx.references),
            nature="charge",
            defendabilite="C" if post else "D",
            avantages="Cohérent avec des multiples post-IFRS 16."
            if post
            else "Aucun : mélange des conventions.",
            risques="Montants à documenter ; les engagements de location doivent entrer dans "
            "la dette nette.",
            contrepartie="Engagements de location (valeur actuelle des loyers restants) inclus "
            "dans la dette nette.",
            modele="locations_post_ifrs16",
        ),
        _ne_pas(
            pid,
            2,
            "D" if post else "A",
            "Convention pre-IFRS 16 : la dette de location-financement (172/3) est déjà comprise "
            "dans les dettes financières de la dette nette."
            if not post
            else "Aucun.",
            "Mélange des conventions si les multiples sont post-IFRS 16."
            if post
            else "Aucun, si les multiples de référence sont bien pre-IFRS 16.",
            contrepartie=None if post else "Dette de location-financement dans la dette nette.",
        ),
    ]
    p = _piste(
        id=pid,
        detecteur=pid,
        type="anomalie" if post else "controle",
        famille="D",
        niveau=NiveauAlerte.ATTENTION if post else NiveauAlerte.INFO,
        titre="Location-financement et convention IFRS 16",
        constat=constat,
        a_verifier="Vérifier que la convention de l'EBITDA est la même que celle des multiples "
        "de référence ; ne jamais mélanger les deux conventions.",
        codes_bnb=["25"] if leasing > 0 else [],
        exercices=[d],
        localisations=ctx.localiser(["25", "172/3"], [d]) if leasing > 0 else [],
        options=options,
        source=f"{SRC_PROCESSUS} §5.D",
    )
    if post:
        p.questions = [
            _question(
                pid,
                "Montant annuel des loyers de location simple et de renting (véhicules, "
                "matériel, bâtiments) et durée restante des contrats.",
                "Contrats de location et de renting, échéanciers.",
            )
        ]
    _recommander(p)
    return [p]


# --- E. Parties liées et F. Charges personnelles -----------------------------------------------


def _famille_e(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None:
        return []
    d = ctx.dates[-1]
    pid = "parties_liees"
    indicateurs = {
        c: ctx.dernier.valeur(c)
        for c in ("28", "9501", "9502", "9294", "9295")
        if ctx.dernier.valeur(c)
    }
    constat = (
        "; ".join(
            f"{referentiel()[c].libelle.lower()} ({c}) : {_euros(v or ZERO)}"
            for c, v in indicateurs.items()
        )
        + f" au {_annee(d)}."
        if indicateurs
        else "Aucun indicateur chiffré dans les comptes publiés : point de diligence."
    )
    p = _piste(
        id=pid,
        detecteur=pid,
        type="controle",
        famille="E",
        niveau=NiveauAlerte.ATTENTION if indicateurs else NiveauAlerte.INFO,
        titre="Transactions avec des parties liées et intragroupe",
        constat=constat,
        a_verifier="Frais de gestion payés ou reçus, refacturations, achats ou ventes "
        "intragroupe, services rendus gratuitement par le groupe ou l'actionnaire "
        "(comptabilité, informatique, locaux, personnel détaché) : ramener chaque flux au "
        "prix de marché, ajouter le coût des services gratuits qui disparaîtront.",
        codes_bnb=list(indicateurs),
        exercices=[d],
        localisations=ctx.localiser(list(indicateurs), [d]),
        options=[
            _option(
                pid,
                1,
                "Retraiter aux conditions de pleine concurrence",
                "Retraitement = montant facturé − prix de marché du service (ou coût de "
                "remplacement d'un service gratuit), chaque exercice.",
                montants=dict.fromkeys(ctx.references),
                nature="charge",
                defendabilite="B",
                avantages="Principe de pleine concurrence ; neutralise les frais sans service "
                "réel.",
                risques="Contrats et prix de marché à documenter.",
                modele="frais_intragroupe",
            ),
            _option(
                pid,
                2,
                "Pro forma autonome (fonctions centralisées)",
                "Coût autonome estimé des fonctions aujourd'hui assurées par le groupe.",
                montants=dict.fromkeys(ctx.references),
                nature="charge",
                defendabilite="C",
                avantages="Adapté si une séparation du groupe est prévue.",
                risques="Estimation prospective non vérifiable.",
                modele="frais_intragroupe",
                pro_forma=True,
            ),
            _ne_pas(
                pid,
                3,
                "B",
                "Aucune transaction avec une partie liée, ou transactions documentées au prix "
                "du marché.",
                "Des frais de groupe hors marché faussent l'EBITDA dans les deux sens.",
            ),
        ],
        source=f"{SRC_PROCESSUS} §5.E ; {SRC_QOE}",
    )
    p.questions = [
        _question(
            pid,
            "Liste des flux avec les sociétés liées, l'actionnaire et les dirigeants (frais de "
            "gestion, refacturations, achats, ventes, services gratuits) et leurs conditions.",
            "Conventions de management, contrats intragroupe, factures.",
        )
    ]
    q = ctx.questionnaire
    if q.frais_groupe or q.frais_groupe_service_reel is not None:
        frais = {x: q.frais_groupe.get(date.fromisoformat(x)) for x in ctx.references}
        p.constat += (
            " Questionnaire : frais facturés par une partie liée "
            + (
                ", ".join(f"{_annee(x)} : {_euros(v)}" for x, v in frais.items() if v is not None)
                or "non chiffrés"
            )
            + {True: " ; service réel déclaré", False: " ; aucun service réel déclaré", None: ""}[
                q.frais_groupe_service_reel
            ]  # fmt: skip
            + (" ; pièces reçues." if q.frais_groupe_piece else " ; pièces non reçues.")
        )
        p.preuves = _preuves_declaration(q.frais_groupe_piece)
        if q.frais_groupe_service_reel is False:
            # pleine concurrence : un service inexistant a un prix de marché nul
            p.type, p.niveau = "anomalie", NiveauAlerte.ATTENTION
            p.options[0] = _option(
                pid,
                1,
                "Neutraliser les frais facturés sans service réel (pleine concurrence)",
                "Retraitement = frais facturés par la partie liée − prix de marché (nul : aucun "
                "service réel), chaque exercice.",
                montants=dict(frais),
                nature="charge",
                defendabilite="B" if q.frais_groupe_piece else "C",
                avantages="Frais sans contrepartie : un acquéreur ne les supportera pas.",
                risques="L'absence de service doit être démontrée (conventions, factures).",
                modele="frais_intragroupe",
            )
            ne_pas = p.options[-1]
            p.options[-1] = ne_pas.model_copy(
                update={
                    "defendabilite": "D",
                    "avantages": "Aucun : le client déclare qu'aucun service réel n'est rendu.",
                }
            )
        _recommander(p)
        return [p]
    _recommander(p, "information_requise")
    return [p]


def _famille_f(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None:
        return []
    d = ctx.dates[-1]
    pid = "frais_prives"
    creances = ctx.dernier.valeur("9500")
    constat = (
        f"Créances sur les administrateurs et gérants (9500) au {_annee(d)} : {_euros(creances)} "
        "(compte courant débiteur : indice de dépenses privées supportées par la société)."
        if creances
        else "Aucun indicateur chiffré dans les comptes publiés : point de diligence."
    )
    p = _piste(
        id=pid,
        detecteur=pid,
        type="controle",
        famille="F",
        niveau=NiveauAlerte.ATTENTION if creances else NiveauAlerte.INFO,
        titre="Dépenses personnelles ou non opérationnelles",
        constat=constat,
        a_verifier="Véhicules disproportionnés, voyages, réceptions, dons, sponsoring lié à des "
        "intérêts privés, dépenses non admises élevées (déclaration ISOC) : rajouter le montant "
        "prouvé, net de la part professionnelle.",
        codes_bnb=["9500"] if creances else [],
        exercices=[d],
        localisations=ctx.localiser(["9500"], [d]) if creances else [],
        options=[
            _option(
                pid,
                1,
                "Rajouter le montant prouvé des dépenses privées",
                "Retraitement = dépenses privées justifiées (pièces, balance), nettes de la part "
                "professionnelle, chaque exercice.",
                montants=dict.fromkeys(ctx.references),
                nature="charge",
                defendabilite="A",
                avantages="Fondé sur des pièces : incontestable.",
                risques="Exige la balance ou le grand livre détaillé.",
                modele="avantages_nature",
            ),
            _option(
                pid,
                2,
                "Estimation sans pièce justificative",
                "Montant estimé sans pièce : jamais appliqué par défaut, aucun pourcentage "
                "forfaitaire.",
                montants=dict.fromkeys(ctx.references),
                nature="charge",
                defendabilite="C",
                avantages="Aucun, tant qu'aucune pièce n'est produite.",
                risques="Hausse de l'EBITDA sans preuve : premier point attaqué en négociation.",
                modele="avantages_nature",
            ),
            _ne_pas(
                pid,
                3,
                "B",
                "Aucune dépense privée identifiée dans le grand livre.",
                "À revoir si la déclaration ISOC montre des dépenses non admises élevées.",
            ),
        ],
        source=f"{SRC_PROCESSUS} §5.F ; {SRC_QOE}",
    )
    p.questions = [
        _question(
            pid,
            "Dépenses à caractère privé supportées par la société (véhicules, voyages, "
            "réceptions, dons) et montant des dépenses non admises de la déclaration ISOC, par "
            "exercice.",
            "Grand livre des comptes 61 et 64, déclarations ISOC (relevé des dépenses non "
            "admises).",
        )
    ]
    q = ctx.questionnaire
    if q.depenses_privees or q.depenses_non_admises:
        privees = {x: q.depenses_privees.get(date.fromisoformat(x)) for x in ctx.references}
        if q.depenses_non_admises:
            p.constat += (
                " Dépenses non admises déclarées (ISOC) : "
                + ", ".join(
                    f"{j.year} : {_euros(v)}" for j, v in sorted(q.depenses_non_admises.items())
                )
                + "."
            )
        if q.depenses_privees:
            p.type, p.niveau = "anomalie", NiveauAlerte.ATTENTION
            p.constat += (
                " Dépenses privées déclarées : "
                + ", ".join(
                    f"{_annee(x)} : {_euros(v)}" for x, v in privees.items() if v is not None
                )
                + (" (pièces reçues)." if q.depenses_privees_piece else " (pièces non reçues).")
            )
            p.preuves = (
                ["declaration_dirigeant", "balance"]
                if q.depenses_privees_piece
                else ["declaration_dirigeant"]
            )
            # P4 : montant prouvé (A) seulement avec les pièces ; sinon estimation (C)
            cible = p.options[0] if q.depenses_privees_piece else p.options[1]
            p.options[p.options.index(cible)] = _option(
                pid,
                p.options.index(cible) + 1,
                cible.libelle,
                cible.methode_calcul,
                montants=dict(privees),
                nature="charge",
                defendabilite=cible.defendabilite,
                avantages=cible.avantages,
                risques=cible.risques,
                modele=cible.modele,
            )
        _recommander(p)
        return [p]
    _recommander(p, "information_requise")
    return [p]


# --- G. Personnel et run-rate, H. Subsides ------------------------------------------------------


def _famille_g(ctx: _Contexte) -> list[PisteNormalisation]:  # noqa: PLR0914
    if ctx.dernier is None:
        return []
    pistes: list[PisteNormalisation] = []
    serie = ctx.serie("62")
    d_der = ctx.dates[-1]
    niveau = serie.get(d_der)
    etp = ctx.agregat("etp")
    if niveau:
        retenus: list[tuple[str, Decimal]] = []
        for d in ctx.references:
            v = serie.get(d)
            if d == d_der or v is None:
                continue
            ecart = abs(niveau - v)
            if ecart >= ctx.seuil(d) and ecart / abs(niveau) > ctx.seuils.personnel:
                retenus.append((d, v))
        if retenus:
            pid = f"frais_personnel:{'-'.join(_annee(d) for d, _ in retenus)}"

            def texte(d: str, v: Decimal) -> str:
                e = etp.get(d)
                return f"{_annee(d)} : {_euros(v)}" + (f" ({_etp(e)})" if e is not None else "")

            e_der = etp.get(d_der)
            p = _piste(
                id=pid,
                detecteur="frais_personnel",
                type="anomalie",
                famille="G",
                niveau=NiveauAlerte.INFO,
                titre="Frais de personnel différents du niveau actuel (62)",
                constat="; ".join(texte(d, v) for d, v in retenus)
                + f" ; dernier exercice {_annee(d_der)} : {_euros(niveau)}"
                + (f" ({_etp(e_der)})" if e_der is not None else "")
                + ".",
                a_verifier="Évolution de l'effectif (embauches, départs, postes remplacés), "
                "indexation, intérim ponctuel, chômage temporaire. Si l'organisation actuelle "
                "est la référence, aligner les années antérieures sur le dernier exercice.",
                codes_bnb=["62", "9087"],
                exercices=[d for d, _ in retenus],
                observations=serie,
                reference=niveau,
                nature="charge",
                localisations=ctx.localiser(["62", "9087"], [*(d for d, _ in retenus), d_der]),
                options=[
                    _option(
                        pid,
                        1,
                        "Aligner les années de référence sur l'effectif actuel",
                        "Retraitement = frais de personnel de l'exercice − frais du dernier "
                        "exercice (62).",
                        proposition={
                            d: PropositionExercice(
                                valeur_comptable=v, valeur_normative=niveau, effet=v - niveau
                            )
                            for d, v in retenus
                        },
                        nature="charge",
                        defendabilite="C",
                        avantages="Les années de référence reflètent l'organisation actuelle.",
                        risques="Suppose que l'effectif actuel est durable (contrats à l'appui).",
                        modele="frais_personnel",
                    ),
                    _ne_pas(
                        pid,
                        2,
                        "B",
                        "Les frais publiés de chaque exercice sont des faits.",
                        "Une organisation qui a changé fausse la moyenne des années de référence.",
                    ),
                ],
                source=f"{SRC_PROCESSUS} §5.G ; {SRC_PRATIQUE}",
            )
            p.questions = [
                _question(
                    pid,
                    "Évolution de l'effectif au cours des exercices signalés (embauches, "
                    "départs, postes vacants, intérim, chômage temporaire).",
                    "Registre du personnel, bilans sociaux, contrats.",
                )
            ]
            _recommander(p)
            pistes.append(p)
    # run-rate : effectif du dernier exercice en forte évolution
    if len(ctx.dates) >= DEUX:
        e_av, e_der = etp.get(ctx.dates[-2]), etp.get(d_der)
        if e_av and e_der is not None and abs(e_der - e_av) / e_av > ctx.seuils.personnel:
            pid = f"run_rate_personnel:{_annee(d_der)}"
            p = _piste(
                id=pid,
                detecteur="run_rate_personnel",
                type="anomalie",
                famille="G",
                niveau=NiveauAlerte.INFO,
                titre="Effectif en évolution : coût en année pleine",
                constat=f"Effectif moyen (ETP) : {_etp(e_av)} en {_annee(ctx.dates[-2])}, "
                f"{_etp(e_der)} en {_annee(d_der)}.",
                a_verifier="Embauches ou départs intervenus en cours d'exercice : leur coût ne "
                "pèse pas sur une année pleine.",
                codes_bnb=["9087", "62"],
                exercices=[d_der],
                localisations=ctx.localiser(["9087", "62"], ctx.dates[-2:]),
                options=[
                    _option(
                        pid,
                        1,
                        "Pro forma en année pleine des embauches et départs",
                        "Coût annualisé des recrutements ou départs déjà intervenus, sur la base "
                        "des contrats (présenté séparément).",
                        montants={d_der: None},
                        nature="charge",
                        defendabilite="C",
                        avantages="Reflète le coût réel de l'organisation à la date d'évaluation.",
                        risques="Pro forma : contrats à l'appui, présenté séparément (P7).",
                        modele="frais_personnel",
                        pro_forma=True,
                    ),
                    _ne_pas(
                        pid,
                        2,
                        "B",
                        "Frais publiés conservés.",
                        "Sous-estime ou surestime le coût du personnel si l'effectif a changé "
                        "en cours d'année.",
                    ),
                ],
                source=f"{SRC_PROCESSUS} §5.G",
            )
            p.questions = [
                _question(
                    pid,
                    "Dates et coûts annuels des embauches et départs de l'exercice, postes "
                    "vacants à pourvoir.",
                    "Contrats de travail, registre du personnel.",
                )
            ]
            _recommander(p)
            pistes.append(p)
    return pistes


def _famille_h(ctx: _Contexte) -> list[PisteNormalisation]:
    serie = ctx.serie("740")
    if not ctx.publie_quelque_part("740"):
        return []
    refs = [d for d in ctx.references if (serie.get(d) or ZERO) > 0]
    if not refs:
        return []
    presents = [d for d in ctx.dates if (serie.get(d) or ZERO) > 0]
    recurrent, texte_p3 = _recurrence(ctx, presents)
    pid = "subsides_exploitation"
    p = _piste(
        id=pid,
        detecteur=pid,
        type="anomalie" if not recurrent else "controle",
        famille="H",
        niveau=NiveauAlerte.INFO if recurrent else NiveauAlerte.ATTENTION,
        titre="Subsides d'exploitation (740, inclus dans 74)",
        constat="; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in refs)
        + f". {texte_p3}",
        a_verifier="Aides récurrentes liées à l'activité (aides à l'emploi pérennes, réductions "
        "structurelles de cotisations) : restent dans l'EBITDA. Aides ponctuelles (primes de "
        "crise, indemnisations de sinistres, compensations énergie) : à retirer. Les subsides "
        "en capital (753) sont hors EBITDA.",
        codes_bnb=["740"],
        exercices=refs,
        observations=serie,
        nature="produit",
        recurrence=texte_p3,
        localisations=ctx.localiser(["740"], refs),
        preuves=["comptes_publies", "annexe"],
        options=[
            _option(
                pid,
                1,
                "Retirer les aides ponctuelles",
                "Retraitement = −740 de l'exercice (part ponctuelle).",
                proposition={
                    d: PropositionExercice(
                        valeur_comptable=serie[d], valeur_normative=ZERO, effet=-(serie[d] or ZERO)
                    )
                    for d in refs
                },
                nature="produit",
                defendabilite="D" if recurrent else "B",
                avantages="Montant publié en annexe ; une aide qui ne se reproduira pas ne fait "
                "pas partie de la rentabilité récurrente.",
                risques="Les aides pérennes doivent rester dans l'EBITDA.",
                modele="subsides_ponctuels",
            ),
            _ne_pas(
                pid,
                2,
                "A" if recurrent else "C",
                "Aides récurrentes liées à l'activité (P3)." if recurrent else "Aides pérennes.",
                "Une aide ponctuelle surévalue l'EBITDA récurrent.",
            ),
        ],
        source=f"{SRC_PROCESSUS} §5.H ; {SRC_PRATIQUE}",
    )
    p.questions = [
        _question(
            pid,
            "Nature, durée et caractère récurrent des subsides d'exploitation perçus (aides à "
            "l'emploi, primes de crise, compensations énergie, indemnisations de sinistres).",
            "Décisions d'octroi des aides.",
        )
    ]
    nature = ctx.questionnaire.subsides
    if nature is not None:
        p.constat += (
            " Questionnaire : subsides déclarés "
            + {
                "recurrents": "récurrents (liés à l'activité).",
                "ponctuels": "ponctuels.",
                "mixtes": "en partie ponctuels : montant ponctuel à préciser.",
            }[nature]
        )
        p.preuves = ["comptes_publies", "annexe", "declaration_dirigeant"]
        if nature == "ponctuels":
            p.option_recommandee = p.options[0].id
        elif nature == "recurrents":
            p.option_recommandee = p.options[1].id
    _recommander(
        p,
        "information_requise"
        if nature == "mixtes"
        else "a_valider"
        if nature is not None or not recurrent
        else None,
    )
    return [p]


# --- I. Provisions et réductions de valeur -------------------------------------------------------


def _famille_i(ctx: _Contexte) -> list[PisteNormalisation]:
    pistes: list[PisteNormalisation] = []
    serie = ctx.serie("631/4")
    dotations = [d for d in ctx.dates if (serie.get(d) or ZERO) > 0]
    structurel, texte_p3 = _recurrence(ctx, dotations)
    connues = [serie[d] for d in ctx.dates if serie.get(d) is not None]
    moyenne = sum((v for v in connues if v is not None), ZERO) / len(connues) if connues else ZERO
    if structurel and moyenne > 0 and any(moyenne >= ctx.seuil(d) for d in ctx.references):
        pid = "pertes_structurelles"
        p = _piste(
            id=pid,
            detecteur=pid,
            type="anomalie",
            famille="I",
            niveau=NiveauAlerte.ATTENTION,
            titre="Réductions de valeur structurelles sur créances et stocks (631/4)",
            constat="Dotations : "
            + "; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in dotations)
            + f" ; moyenne de la fenêtre : {_euros(moyenne)}. {texte_p3} Elles sont exclues de "
            "l'EBITDA alors qu'elles représentent un coût économique réel.",
            a_verifier="Créances irrécouvrables ou dépréciations de stocks récurrentes : coût "
            "normal de l'activité, à réintégrer à son niveau moyen.",
            codes_bnb=["631/4"],
            exercices=ctx.references,
            observations=serie,
            nature="charge",
            recurrence=texte_p3,
            localisations=ctx.localiser(["631/4"], dotations),
            options=[
                _option(
                    pid,
                    1,
                    "Réintégrer un coût normatif moyen dans l'EBITDA",
                    "Retraitement = −moyenne des dotations 631/4 de la fenêtre, chaque exercice "
                    "de référence.",
                    proposition={
                        d: PropositionExercice(
                            valeur_comptable=ZERO, valeur_normative=moyenne, effet=-moyenne
                        )
                        for d in ctx.references
                    },
                    nature="charge",
                    defendabilite="B",
                    avantages="Montants publiés ; un coût récurrent reste un coût pour "
                    "l'acquéreur.",
                    risques="Les dotations ponctuelles (faillite d'un client) doivent être "
                    "écartées de la moyenne.",
                    modele="cout_normatif_reductions_valeur",
                ),
                _ne_pas(
                    pid,
                    2,
                    "C",
                    "Indicateur « avant éléments non décaissés » conforme à la définition.",
                    "Surévalue l'EBITDA d'une activité qui perd structurellement des créances.",
                ),
            ],
            source=f"{SRC_PROCESSUS} §5.I",
        )
        _recommander(p)
        pistes.append(p)
    for code, detecteur, libelle, modele in (
        ("631/4", "reductions_valeur", "Réductions de valeur inhabituelles sur stocks et "
         "créances", "reductions_valeur_exceptionnelles"),
        ("635/8", "provisions", "Dotations ou reprises de provisions inhabituelles",
         "provisions_inhabituelles"),
    ):  # fmt: skip
        q = _variation(
            ctx,
            famille="I",
            detecteur=detecteur,
            code=code,
            libelle=libelle,
            nature="charge",
            modele=modele,
            a_verifier="Dotation ponctuelle (faillite d'un client, stock obsolète, litige) ou "
            "reprise de provision antérieure : ni l'une ni l'autre n'est récurrente. Provision "
            "manquante pour un risque connu : aucun retraitement de l'EBITDA, mais une dette "
            "assimilée dans le pont de valeur.",
            question=f"Origine des montants inhabituels du poste {code} des exercices "
            "signalés (dotation ou reprise, risque couvert).",
            document="Tableau des provisions et réductions de valeur, annexe.",
            contrepartie="Provision manquante pour un risque connu : dette assimilée dans la "
            "dette nette ajustée.",
            niveau=NiveauRetraitement.AMORTISSEMENTS,
            portee="l'EBIT et le résultat (l'EBITDA les exclut déjà)",
            source=f"{SRC_PROCESSUS} §5.I ; {SRC_QOE}",
        )
        if q:
            pistes.append(q)
    return pistes


# --- J. Production immobilisée, activation de charges --------------------------------------------


def _famille_j(ctx: _Contexte) -> list[PisteNormalisation]:
    pistes: list[PisteNormalisation] = []
    act = ctx.agregat("base_activite")
    prod = ctx.serie("72")
    signal = [
        d
        for d in ctx.references
        if (prod.get(d) or ZERO) > 0
        and act.get(d)
        and (prod[d] or ZERO) / abs(act[d] or UN) > ctx.seuils.production_immobilisee
        and (prod[d] or ZERO) >= ctx.seuil(d)
    ]
    if signal:
        pid = f"production_immobilisee:{'-'.join(_annee(d) for d in signal)}"
        p = _piste(
            id=pid,
            detecteur="production_immobilisee",
            type="anomalie",
            famille="J",
            niveau=NiveauAlerte.ATTENTION,
            titre="Production immobilisée significative (72)",
            constat="; ".join(
                f"{_annee(d)} : {_euros(prod[d] or ZERO)} "
                f"({texte_pourcentage((prod[d] or ZERO) / abs(act[d] or UN))} de l'activité)"
                for d in signal
            )
            + f" (seuil : {texte_pourcentage(ctx.seuils.production_immobilisee)}).",
            a_verifier="Projets identifiables et rentables (développement, construction pour "
            "compte propre) ou activation de charges courantes ? La production immobilisée "
            "gonfle le résultat d'exploitation.",
            codes_bnb=["72"],
            exercices=signal,
            observations=prod,
            nature="produit",
            localisations=ctx.localiser(["72"], signal),
            options=[
                _option(
                    pid,
                    1,
                    "Déduire la production immobilisée non soutenue par des projets",
                    "Retraitement = −72 de l'exercice (part non soutenue).",
                    proposition={
                        d: PropositionExercice(
                            valeur_comptable=prod[d],
                            valeur_normative=ZERO,
                            effet=-(prod[d] or ZERO),
                        )
                        for d in signal
                    },
                    nature="produit",
                    defendabilite="C",
                    avantages="Prudence : l'EBITDA ne comprend que des produits encaissables.",
                    risques="Une production immobilisée réelle (projet identifié) est un "
                    "investissement légitime.",
                    modele="production_immobilisee",
                ),
                _ne_pas(
                    pid,
                    2,
                    "C",
                    "Projets identifiables, documentés et rentables.",
                    "Une activation de charges courantes surévalue l'EBITDA.",
                ),
            ],
            source=f"{SRC_PROCESSUS} §5.J",
        )
        p.questions = [
            _question(
                pid,
                "Projets correspondant à la production immobilisée (72) : nature, coût, mise en "
                "service, rentabilité attendue.",
                "Fiches de projet, tableau des immobilisations produites.",
            )
        ]
        _recommander(p)
        pistes.append(p)
    serie = ctx.serie("649")
    refs = [d for d in ctx.references if serie.get(d)]
    if refs:
        pid = "charges_activees_649"
        p = _piste(
            id=pid,
            detecteur=pid,
            type="anomalie",
            famille="J",
            niveau=NiveauAlerte.ATTENTION,
            titre="Charges de restructuration portées à l'actif (649)",
            constat="; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in refs)
            + ". Ce montant réduit les charges d'exploitation : non récurrent par nature.",
            a_verifier="Vérifier qu'il n'est pas déjà compté dans les non-récurrents (66A, "
            "famille B).",
            codes_bnb=["649"],
            exercices=refs,
            observations=serie,
            localisations=ctx.localiser(["649"], refs),
            options=[
                _option(
                    pid,
                    1,
                    "Neutraliser les charges activées",
                    "Retraitement = −|649| de l'exercice (baisse de l'EBITDA).",
                    montants={d: -abs(serie[d] or ZERO) for d in refs},
                    nature="produit",
                    defendabilite="A",
                    avantages="Montant publié ; nature non récurrente certaine.",
                    risques="Double comptage si l'élément figure aussi en 66A.",
                    modele="charges_restructuration_activees",
                ),
                _ne_pas(
                    pid,
                    2,
                    "D",
                    "Aucun.",
                    "Une économie comptable ponctuelle serait multipliée par le multiple.",
                ),
            ],
            source=f"{SRC_PROCESSUS} §5.J",
        )
        _recommander(p)
        pistes.append(p)
    return pistes


# --- K. Cut-off et méthodes comptables -----------------------------------------------------------


def _famille_k(ctx: _Contexte) -> list[PisteNormalisation]:
    pistes: list[PisteNormalisation] = []
    for code, libelle in (("490/1", "actif"), ("492/3", "passif")):
        serie = ctx.serie(code)
        retenus: list[str] = []
        for a, b in zip(ctx.dates, ctx.dates[1:], strict=False):
            va, vb = serie.get(a), serie.get(b)
            if b not in ctx.references or va is None or vb is None:
                continue
            delta = abs(vb - va)
            if delta >= ctx.seuil(b) and (va == 0 or delta / abs(va) > ctx.seuils.variation):
                retenus.append(b)
        if not retenus:
            continue
        pid = f"cut_off_{code.replace('/', '')}:{'-'.join(_annee(d) for d in retenus)}"
        p = _piste(
            id=pid,
            detecteur=f"cut_off_{code}",
            type="anomalie",
            famille="K",
            niveau=NiveauAlerte.INFO,
            titre=f"Variation anormale des comptes de régularisation ({libelle}, {code})",
            constat="; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in retenus)
            + " (fin d'exercice).",
            a_verifier="Factures à établir ou à recevoir, produits ou charges à reporter : "
            "vérifier que chaque élément est rattaché à son exercice économique (cut-off).",
            codes_bnb=[code],
            exercices=retenus,
            observations=serie,
            localisations=ctx.localiser([code], retenus),
            options=[
                _option(
                    pid,
                    1,
                    "Reclasser dans l'exercice économique concerné",
                    "Montant reclassé d'un exercice à l'autre, selon les pièces.",
                    montants=dict.fromkeys(retenus),
                    defendabilite="A",
                    avantages="Documenté par les factures : rattachement incontestable.",
                    risques="Exige le détail des comptes de régularisation.",
                    modele="cut_off",
                ),
                _ne_pas(
                    pid,
                    2,
                    "B",
                    "Variation expliquée par l'activité (saisonnalité, gros contrat facturé "
                    "d'avance).",
                    "Un cut-off erroné déplace du résultat d'un exercice à l'autre.",
                ),
            ],
            source=f"{SRC_PROCESSUS} §5.K",
        )
        p.questions = [
            _question(
                pid,
                f"Détail des comptes de régularisation ({code}) en fin d'exercice et des "
                "factures à établir ou à recevoir.",
                "Balance détaillée, factures de début d'exercice suivant.",
            )
        ]
        _recommander(p)
        pistes.append(p)
    irreguliers = [d for d in ctx.references if ctx.par_date[d].exercice.duree_mois != 12]  # noqa: PLR2004
    if irreguliers:
        pid = f"exercice_irregulier:{'-'.join(_annee(d) for d in irreguliers)}"
        p = _piste(
            id=pid,
            detecteur="exercice_irregulier",
            type="controle",
            famille="K",
            niveau=NiveauAlerte.INFO,
            titre="Exercice de durée différente de 12 mois",
            constat="; ".join(
                f"{_annee(d)} : {ctx.par_date[d].exercice.duree_mois} mois (montants annualisés)"
                for d in irreguliers
            )
            + ". Annualisation pour l'analyse de tendance seulement : un multiple appliqué à un "
            "EBITDA annualisé doit être signalé.",
            a_verifier="L'annualisation suppose une activité régulière : saisonnalité, écritures "
            "de clôture concentrées. Réduire le poids de l'exercice si elle n'est pas "
            "représentative.",
            exercices=irreguliers,
            lien="poids",
            options=[
                _ne_pas(
                    pid,
                    1,
                    "B",
                    "Montants annualisés (× 12 / durée), signalés dans le pont.",
                    "Ne pas appliquer un multiple à un EBITDA annualisé sans le signaler.",
                ),
                _option(
                    pid,
                    2,
                    "Réduire le poids de l'exercice dans la moyenne",
                    "Poids de l'exercice ramené à 0 dans les années de référence.",
                    montants={},
                    defendabilite="B",
                    avantages="Évite d'extrapoler une saisonnalité.",
                    risques="Moins d'exercices de référence.",
                ),
            ],
            source=f"{SRC_PROCESSUS} §5.K ; {SRC_QOE}",
        )
        _recommander(p, "a_valider")
        pistes.append(p)
    for ident, titre, aide, modele, question, document in _DILIGENCES_K:
        p = _piste(
            id=ident,
            detecteur=ident,
            type="controle",
            famille="K",
            niveau=NiveauAlerte.INFO,
            titre=titre,
            constat="Aucun indicateur chiffré dans les comptes publiés : point de diligence "
            "(informations de la direction, grand livre, pièces justificatives).",
            a_verifier=aide,
            exercices=ctx.dates[-1:],
            options=[
                _option(
                    ident,
                    1,
                    "Corriger l'élément documenté",
                    "Montant établi sur pièces, rattaché à l'exercice concerné.",
                    montants=dict.fromkeys(ctx.references),
                    defendabilite="A",
                    avantages="Fondé sur des pièces.",
                    risques="Exige le détail des écritures.",
                    modele=modele,
                ),
                _ne_pas(ident, 2, "B", "Aucun élément identifié.", "Aucun, si la revue est faite."),
            ],
            source=f"{SRC_PROCESSUS} §5.K ; {SRC_QOE}",
        )
        p.questions = [_question(ident, question, document)]
        _recommander(p, "information_requise")
        pistes.append(p)
    return pistes


_DILIGENCES_K: tuple[tuple[str, str, str, str, str, str], ...] = (
    (
        "ajustements_audit",
        "Ajustements d'audit non comptabilisés, changements de règles d'évaluation",
        "Ajustements proposés par le réviseur mais non comptabilisés, écritures de "
        "régularisation de fin d'exercice, changement des règles d'évaluation (stocks, "
        "amortissements) ou redressement d'exercices antérieurs : retraiter pour que les "
        "exercices soient comparables.",
        "ajustements_non_comptabilises",
        "Les règles d'évaluation ont-elles changé au cours des exercices analysés ? Des "
        "ajustements proposés par le réviseur n'ont-ils pas été comptabilisés ?",
        "Annexe (règles d'évaluation), rapport du commissaire, lettre de recommandations.",
    ),
    (
        "reclassements",
        "Reclassements entre exploitation et financier",
        "Éléments d'exploitation comptabilisés en produits ou charges financiers (escomptes, "
        "différences de change commerciales, refacturations), ou l'inverse : les ramener au "
        "bon niveau. Les résultats financiers ne sont jamais retraités dans le pont de "
        "l'EBITDA.",
        "reclassement_exploitation",
        "Des produits ou charges d'exploitation sont-ils comptabilisés en financier (escomptes, "
        "différences de change commerciales), ou l'inverse ?",
        "Grand livre des comptes 65 et 75.",
    ),
)


# --- L. Périmètre et M. Autres produits ----------------------------------------------------------


def _famille_l(ctx: _Contexte) -> list[PisteNormalisation]:
    pistes: list[PisteNormalisation] = []
    serie = ctx.serie("28")
    total = ctx.agregat("total_bilan")
    retenus: list[str] = []
    for prec, d in zip(ctx.dates, ctx.dates[1:], strict=False):
        a, b, t = serie.get(prec), serie.get(d), total.get(d)
        if d not in ctx.references or a is None or b is None or not t:
            continue
        delta = abs(b - a)
        if delta > abs(t) * SEUIL_PERIMETRE and (a == 0 or delta / abs(a) > ctx.seuils.variation):
            retenus.append(d)
    pid = (
        f"variation_perimetre:{'-'.join(_annee(d) for d in retenus)}"
        if retenus
        else "perimetre_clients"
    )
    p = _piste(
        id=pid,
        detecteur="variation_perimetre" if retenus else "perimetre_clients",
        type="anomalie" if retenus else "controle",
        famille="L",
        niveau=NiveauAlerte.INFO,
        titre="Variation des immobilisations financières (28) : acquisition ou cession ?"
        if retenus
        else "Périmètre : activités arrêtées ou nouvelles, concentration des clients",
        constat="; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in retenus)
        + " (immobilisations financières en fin d'exercice)."
        if retenus
        else "Aucun indicateur chiffré dans les comptes publiés : point de diligence.",
        a_verifier="Arrêt d'une ligne d'activité, cession d'une branche, acquisition, perte ou "
        "gain d'un client majeur : retirer la contribution des activités arrêtées ; pro forma "
        "seulement pour un événement survenu et contractualisé (P7).",
        codes_bnb=["28"] if retenus else [],
        exercices=retenus or ctx.dates[-1:],
        observations=serie if retenus else {},
        localisations=ctx.localiser(["28"], retenus),
        options=[
            _option(
                pid,
                1,
                "Retirer la contribution des activités arrêtées ou cédées",
                "Contribution à l'EBITDA de l'activité arrêtée, chaque exercice de référence.",
                montants=dict.fromkeys(ctx.references),
                defendabilite="B",
                avantages="Les exercices de référence correspondent au périmètre actuel.",
                risques="Exige une comptabilité analytique par activité.",
                modele="activite_arretee",
            ),
            _option(
                pid,
                2,
                "Pro forma d'une acquisition ou d'un contrat signé",
                "EBITDA en année pleine de l'activité acquise ou du contrat signé (présenté "
                "séparément).",
                montants=dict.fromkeys(ctx.references),
                defendabilite="C",
                avantages="Reflète le périmètre à la date d'évaluation.",
                risques="Pro forma : uniquement pour un événement survenu et contractualisé.",
                modele="variation_perimetre",
                pro_forma=True,
            ),
            _ne_pas(
                pid,
                3,
                "B",
                "Périmètre inchangé sur les exercices analysés.",
                "Une activité arrêtée fausse les années de référence.",
            ),
        ],
        source=f"{SRC_PROCESSUS} §5.L ; {SRC_QOE}",
    )
    p.questions = [
        _question(
            pid,
            "Activités arrêtées, cédées ou lancées au cours des exercices analysés ; part des "
            "cinq premiers clients dans le chiffre d'affaires ; clients perdus ou gagnés "
            "récemment.",
            "Chiffre d'affaires par client et par activité, contrats.",
        )
    ]
    part = ctx.questionnaire.part_cinq_clients
    if part is not None:
        p.constat += (
            f" Questionnaire : les cinq premiers clients représentent "
            f"{texte_pourcentage(part)} du chiffre d'affaires"
            + (
                " (concentration élevée : risque à refléter dans le taux ou la prime, pas dans "
                "l'EBITDA)."
                if part >= CONCENTRATION_ELEVEE
                else "."
            )
        )
        if part >= CONCENTRATION_ELEVEE:
            p.niveau = NiveauAlerte.ATTENTION
        if not retenus:
            p.option_recommandee = next(o.id for o in p.options if o.ne_pas_retraiter)
    _recommander(p, "a_valider" if part is not None and not retenus else "information_requise")
    pistes.append(p)
    return pistes


def _famille_m(ctx: _Contexte) -> list[PisteNormalisation]:
    p = _variation(
        ctx,
        famille="M",
        detecteur="autres_produits_exploitation",
        code="74",
        libelle="Autres produits d'exploitation inhabituels",
        nature="produit",
        modele="autres_produits_inhabituels",
        a_verifier="Détail du compte 74 : refacturations (neutres si elles compensent une "
        "charge), indemnités d'assurance, récupérations de frais, revenus locatifs d'actifs "
        "non opérationnels, plus-values de cession courantes, gain de litige.",
        question="Détail des autres produits d'exploitation (74) : refacturations, indemnités "
        "d'assurance, revenus locatifs, plus-values de cession, subsides.",
        document="Grand livre des comptes 74.",
        source=f"{SRC_PROCESSUS} §5.M ; {SRC_QOE}",
    )
    return [p] if p else []


# --- Hors EBITDA : résultat financier et pont de valeur ------------------------------------------


def _hors_ebitda(ctx: _Contexte) -> list[PisteNormalisation]:
    pistes: list[PisteNormalisation] = []
    p = _variation(
        ctx,
        famille="M",
        detecteur="produits_financiers",
        code="75",
        libelle="Produits financiers inhabituels",
        nature="produit",
        modele="produits_financiers",
        a_verifier="Dividendes de filiales, plus-values sur placements, intérêts d'une "
        "trésorerie excédentaire (valorisée par ailleurs) : hors EBITDA, ils ne sont jamais "
        "retraités dans le pont de l'EBITDA mais affectent le résultat net normatif.",
        question="Détail des produits financiers (75) des exercices signalés.",
        document="Grand livre des comptes 75.",
        niveau=NiveauRetraitement.FINANCIER,
        portee="le résultat net (hors EBITDA)",
    )
    if p:
        pistes.append(p.model_copy(update={"famille": None}))
    if ctx.dernier is not None:
        d = ctx.dates[-1]
        codes = {
            "9149": "sûretés constituées pour dettes de tiers",
            "9501": "garanties en faveur des administrateurs et gérants",
            "9502": "autres engagements en faveur des administrateurs et gérants",
        }
        presents = {c: v for c in codes if (v := ctx.dernier.valeur(c))}
        if presents:
            pid = "engagements_hors_bilan"
            p = _piste(
                id=pid,
                detecteur=pid,
                type="controle",
                niveau=NiveauAlerte.ATTENTION,
                titre="Engagements hors bilan",
                constat="; ".join(f"{codes[c]} ({c}) : {_euros(v)}" for c, v in presents.items())
                + f" au {_annee(d)}.",
                a_verifier="Probabilité d'appel de la garantie, contrepartie, échéance. Un "
                "engagement susceptible d'être exécuté est assimilé à une dette.",
                codes_bnb=list(presents),
                exercices=[d],
                localisations=ctx.localiser(list(presents), [d]),
                options=[
                    _option(
                        pid,
                        1,
                        "Assimiler l'engagement probable à une dette",
                        "Montant probable à décaisser, ajouté à la dette nette ajustée (pas de "
                        "retraitement de l'EBITDA).",
                        montants={},
                        defendabilite="B",
                        avantages="Évite de surévaluer les fonds propres.",
                        risques="Probabilité d'appel à documenter.",
                        contrepartie="Dette assimilée dans la dette nette ajustée.",
                        modele="engagement_hors_bilan",
                        niveau=NiveauRetraitement.BILAN,
                    ),
                    _ne_pas(pid, 2, "B", "Engagement improbable.", "Risque non valorisé."),
                ],
                modele="engagement_hors_bilan",
                source=SRC_IRE,
            )
            _recommander(p, "a_valider")
            pistes.append(p)
    n = ctx.normatif
    if n is not None:
        anormaux = [p_.date_cloture.isoformat() for p_ in n.bfr_historique if p_.anomalie]
        if anormaux or n.bfr_saisie_requise:
            pid = f"bfr_anormal:{'-'.join(_annee(d) for d in anormaux)}"
            p = _piste(
                id=pid,
                detecteur="bfr_anormal",
                type="anomalie",
                niveau=NiveauAlerte.ATTENTION,
                titre="Besoin en fonds de roulement anormal",
                constat="BFR en jours d'activité éloigné de la référence historique : "
                + ", ".join(_annee(d) for d in anormaux)
                + (". Saisie du BFR normatif exigée." if n.bfr_saisie_requise else "."),
                a_verifier="Stock de sécurité exceptionnel, retards de paiement ponctuels, "
                "créances ou dettes non opérationnelles dans le BFR. L'écart entre le BFR réel "
                "et le BFR normatif corrige la valeur des fonds propres (pas l'EBITDA).",
                codes_bnb=["3", "40", "44", "45", "46"],
                exercices=anormaux,
                lien="bfr",
                source=SRC_IRE,
            )
            _recommander(p, "a_valider")
            pistes.append(p)
    return pistes


# --- Orchestration -------------------------------------------------------------------------------

REGLES: tuple[Callable[[_Contexte], list[PisteNormalisation]], ...] = (
    _famille_a,
    _non_recurrents,
    _autres_charges,
    _activite,
    _famille_c,
    _famille_d,
    _famille_e,
    _famille_f,
    _famille_g,
    _famille_h,
    _famille_i,
    _famille_j,
    _famille_k,
    _famille_l,
    _famille_m,
    _hors_ebitda,
)

#: pistes toujours conservées, quel que soit leur montant (signalement exercice par exercice
#: des non-récurrents publiés, demande de l'utilisateur du 07/12/2026)
TOUJOURS_VISIBLES = ("non_recurrents_76A", "non_recurrents_66A")


#: rubrique dont les montants sont reportés dans l'éditeur, par règle
RUBRIQUE_REPORTEE = {
    "autres_charges_exploitation": "640/8",
    "autres_produits_exploitation": "74",
    "reductions_valeur": "631/4",
    "provisions": "635/8",
    "produits_financiers": "75",
    "non_recurrents_76A": "76A",
    "non_recurrents_66A": "66A",
    "frais_personnel": "62",
    "run_rate_personnel": "62",
    "subsides_exploitation": "740",
    "pertes_structurelles": "631/4",
    "production_immobilisee": "72",
    "charges_activees_649": "649",
    "cut_off_490/1": "490/1",
    "cut_off_492/3": "492/3",
}
LIBELLES_QUESTIONNAIRE = {
    "remuneration_dirigeant": "Coût total des dirigeants déclaré (questionnaire client)",
    "loyers_parties_liees": "Loyer payé à la partie liée (questionnaire client)",
    "parties_liees": "Frais facturés par une partie liée (questionnaire client)",
    "frais_prives": "Dépenses privées déclarées (questionnaire client)",
}


def _serie(ctx: _Contexte, p: PisteNormalisation) -> SeriePubliee | None:
    """Montants à reporter : rubrique publiée, sinon réponse du questionnaire."""
    q = ctx.questionnaire
    code = RUBRIQUE_REPORTEE.get(p.detecteur)
    if p.detecteur == "activite_exceptionnelle":
        code = p.codes_bnb[0] if p.codes_bnb else None
    if p.detecteur == "remuneration_dirigeant" and not q.dirigeants:
        code = (
            "9503"
            if any(ce.schema == Schema.COMPLET and ce.publie("9503") for ce in ctx.comptes)
            else None
        )
    if code is not None:
        info = referentiel().get(code)
        if info is None or not ctx.publie_quelque_part(code):
            return None
        return SeriePubliee(
            code=code,
            libelle=info.libelle,
            emplacement=emplacement(info.section),
            valeurs={
                d: ce.valeur(code) if code != "9503" or ce.publie("9503") else None
                for d, ce in ctx.par_date.items()
            },
        )
    declarees: dict[date, Decimal] = {}
    if p.detecteur == "remuneration_dirigeant" and q.dirigeants:
        for d in ctx.dates:
            jour = date.fromisoformat(d)
            couts = [dg.cout_total.get(jour) for dg in q.dirigeants]
            if all(c is not None for c in couts):
                declarees[jour] = sum((c or ZERO for c in couts), ZERO)
    elif p.detecteur == "loyers_parties_liees":
        declarees = dict(q.loyer_partie_liee)
    elif p.detecteur == "parties_liees":
        declarees = dict(q.frais_groupe)
    elif p.detecteur == "frais_prives":
        declarees = dict(q.depenses_privees)
    if not declarees or p.detecteur not in LIBELLES_QUESTIONNAIRE:
        return None
    return SeriePubliee(
        libelle=LIBELLES_QUESTIONNAIRE[p.detecteur],
        emplacement="Non publié dans les comptes annuels",
        source="questionnaire",
        valeurs={d: declarees.get(date.fromisoformat(d)) for d in ctx.dates},
    )


def _completer_propositions(ctx: _Contexte, p: PisteNormalisation) -> None:
    """Préremplit chaque exercice de la fenêtre (rien n'est laissé vide quand le montant est
    connu) : exercice non retraité → montant publié en comptable et en normatif (effet nul, non
    enregistré) ; mode « neutraliser » → 0 à éliminer."""
    serie = _serie(ctx, p)
    p.serie_publiee = serie
    if serie is None:
        return
    modes = {m.id: m.mode for m in bibliotheque()}
    for i, o in enumerate(p.options):
        # 695 / 696 : série propre (affectation), sans rapport avec la rubrique reportée
        if o.ne_pas_retraiter or o.modele in (None, "tantiemes_remuneration"):
            continue
        prop = dict(o.proposition)
        for d in ctx.dates:
            if d in prop:
                continue
            v = serie.valeurs.get(d)
            if modes.get(o.modele) == "neutraliser":
                prop[d] = PropositionExercice(
                    valeur_comptable=ZERO, valeur_normative=ZERO, effet=ZERO
                )
            elif v is not None:
                normatif = v if serie.source == "comptes" else None
                prop[d] = PropositionExercice(
                    valeur_comptable=v,
                    valeur_normative=normatif,
                    effet=ZERO if normatif is not None else None,
                )
        p.options[i] = o.model_copy(update={"proposition": dict(sorted(prop.items()))})
    rec = p.option(p.option_recommandee)
    source = (
        rec
        if rec is not None and rec.proposition
        else next((o for o in p.options if not o.ne_pas_retraiter and o.proposition), None)
    )
    if source is not None:
        p.proposition = source.proposition


def _impact(p: PisteNormalisation) -> tuple[dict[str, Decimal], bool]:
    """Montants de l'option recommandée (ou de la première option chiffrée), chiffrés ?"""
    rec = p.option(p.option_recommandee)
    choix = rec if rec is not None and not rec.ne_pas_retraiter and rec.chiffree else None
    if choix is None:
        choix = next(
            (o for o in p.options if not o.ne_pas_retraiter and o.chiffree and o.montants),
            None,
        )
    if choix is None:
        return {}, False
    return {d: v for d, v in choix.montants.items() if v is not None}, True


def _materialite(
    ctx: _Contexte, pistes: list[PisteNormalisation]
) -> tuple[list[PisteNormalisation], list[PointMineur]]:
    """P5 : une anomalie chiffrée sous le seuil de chaque exercice devient un point mineur."""
    gardees: list[PisteNormalisation] = []
    mineurs: list[PointMineur] = []
    for p in pistes:
        montants, chiffree = _impact(p)
        ratios = [
            abs(v) / abs(e)
            for d, v in montants.items()
            if (e := ctx.ebitda.get(d)) is not None and e != 0
        ]
        p.materialite = max(ratios) if ratios else None
        if (
            not chiffree
            or p.type == "controle"
            or p.detecteur in TOUJOURS_VISIBLES
            or any(abs(v) >= ctx.seuil(d) for d, v in montants.items())
        ):
            gardees.append(p)
            continue
        for d, v in montants.items():
            mineurs.append(
                PointMineur(
                    piste=p.id, famille=p.famille, description=p.titre, montant=v, exercice=d
                )
            )
    return gardees, mineurs


def _impact_question(p: PisteNormalisation) -> str:
    rec = p.option(p.option_recommandee)
    m = p.materialite
    if m is not None and m >= DIX_POURCENT:
        return "eleve"
    if (rec is None or not rec.chiffree) and p.famille in ("A", "C", "E", "F"):
        return "eleve"
    if (m is not None and m >= TROIS_POURCENT) or rec is None or not rec.chiffree:
        return "moyen"
    return "faible"


def _statut(
    piste: PisteNormalisation,
    retraitements: Sequence[Retraitement],
    decisions: dict[str, DecisionPiste],
) -> PisteNormalisation:
    modeles = {m for m in (piste.modele, *piste.modeles_alternatifs) if m}
    lies = [
        r
        for r in retraitements
        if (r.piste is not None and r.piste.split(":")[0] == piste.id.split(":")[0])
        # retraitement saisi sans alerte : rattaché par son modèle aux pistes non datées
        # (points de contrôle, rémunération du dirigeant…)
        or (r.piste is None and r.modele in modeles and ":" not in piste.id)
    ]
    if lies:
        return piste.model_copy(
            update={"statut": "retraitee", "retraitements": [r.id for r in lies if r.id]}
        )
    decision = decisions.get(piste.id)
    if decision is not None:
        return piste.model_copy(update={"statut": decision.statut, "decision": decision})
    if piste.statut_suggestion == "automatique":
        return piste.model_copy(update={"statut": "automatique"})
    return piste


def _cle_tri(p: PisteNormalisation) -> tuple[int, int, int]:
    rang = {NiveauAlerte.CRITIQUE: 0, NiveauAlerte.ATTENTION: 1, NiveauAlerte.INFO: 2}
    f = ORDRE_FAMILLES.index(p.famille) if p.famille else len(ORDRE_FAMILLES)
    return f, p.type != "anomalie", rang[p.niveau]


def detecter(
    comptes: Sequence[ComptesExercice],
    poids: dict[str, Decimal],
    seuils: Seuils,
    *,
    normatif: SyntheseNormative | None = None,
    contexte: Contexte | None = None,
    hypotheses: dict[str, HypotheseEffective] | None = None,
    retraitements: Sequence[Retraitement] = (),
    decisions: dict[str, DecisionPiste] | None = None,
    questionnaire: Questionnaire | None = None,
    immeuble: ImmeubleDirigeant | None = None,
) -> tuple[list[PisteNormalisation], list[PointMineur]]:
    """Anomalies et points de contrôle (familles A à M et hors EBITDA), points mineurs."""
    if not comptes:
        return [], []
    ctx = _Contexte(
        comptes,
        poids,
        seuils,
        normatif=normatif,
        contexte=contexte or Contexte(),
        hypotheses=hypotheses or {},
        questionnaire=questionnaire,
    )
    ctx.immeuble = immeuble or ImmeubleDirigeant()
    pistes = [p for regle in REGLES for p in regle(ctx)]
    pistes, mineurs = _materialite(ctx, pistes)
    for p in pistes:
        _completer_propositions(ctx, p)
    pistes = sorted(pistes, key=_cle_tri)
    compteurs: dict[str, int] = {}
    resultat: list[PisteNormalisation] = []
    for p in pistes:
        prefixe = p.famille or "V"
        compteurs[prefixe] = compteurs.get(prefixe, 0) + 1
        p.code = f"{prefixe}-{compteurs[prefixe]:02d}"
        impact = _impact_question(p)
        p.pourquoi, p.fondements = fondement(p.detecteur)
        p.questions = [
            marquer_reponse(
                q.model_copy(
                    update={
                        "code": p.code,
                        "impact": impact,
                        "constat": p.constat,
                        "localisations": p.localisations,
                    }
                ),
                ctx.questionnaire,
            )
            for q in p.questions
        ]
        resultat.append(_statut(p, retraitements, decisions or {}))
    return resultat, mineurs


def marquer_reponse(q: QuestionClient, questionnaire: Questionnaire) -> QuestionClient:
    """Question répondue (champ structuré ou réponse libre) et document reçu."""
    cle = q.piste.split(":")[0]
    libre = questionnaire.reponses.get(cle)
    texte = libre.texte.strip() if libre else ""
    structuree = repondue_structuree(questionnaire, cle)
    return q.model_copy(
        update={
            "cle": cle,
            "repondue": structuree or bool(texte),
            "reponse": texte or None,
            "document_recu": piece_structuree(questionnaire, cle)
            or bool(libre and libre.document_recu),
        }
    )


def detecter_pistes(
    comptes: Sequence[ComptesExercice],
    poids: dict[str, Decimal],
    seuils: Seuils,
    *,
    normatif: SyntheseNormative | None = None,
    profil: ProfilSociete | None = None,
    contexte: Contexte | None = None,
    hypotheses: dict[str, HypotheseEffective] | None = None,
    retraitements: Sequence[Retraitement] = (),
    decisions: dict[str, DecisionPiste] | None = None,
    questionnaire: Questionnaire | None = None,
    immeuble: ImmeubleDirigeant | None = None,
) -> list[PisteNormalisation]:
    """Pistes seules (sans points mineurs) ; `profil` complète le contexte s'il est fourni."""
    ctx = contexte or Contexte()
    if profil is not None:
        ctx = ctx.model_copy(update={"profil": profil})
    return detecter(
        comptes,
        poids,
        seuils,
        normatif=normatif,
        contexte=ctx,
        hypotheses=hypotheses,
        retraitements=retraitements,
        decisions=decisions,
        questionnaire=questionnaire,
        immeuble=immeuble,
    )[0]


def alerte_synthese(pistes: Sequence[PisteNormalisation]) -> Alerte | None:
    """Alerte globale (écran Analyse, points à vérifier avant diffusion)."""
    ouvertes = [p for p in pistes if p.statut == "a_traiter"]
    if not ouvertes:
        return None
    anomalies = [p for p in ouvertes if p.type == "anomalie"]
    return Alerte(
        code="pistes_normalisation",
        niveau=NiveauAlerte.ATTENTION if anomalies else NiveauAlerte.INFO,
        message=f"{len(ouvertes)} alerte(s) de retraitement à traiter (page Retraitements), "
        f"dont {len(anomalies)} anomalie(s) chiffrée(s) : accepter une option, rejeter ou "
        "marquer vérifié.",
    )

"""Alertes de normalisation : détection automatique des retraitements à envisager (fonction pure).

But : signaler, exercice par exercice, chaque élément susceptible de fausser l'EBITDA récurrent
(« quality of earnings ») et laisser l'analyste décider : retraiter (éditeur prérempli),
écarter (élément jugé normal, justification obligatoire) ou marquer vérifié (point de contrôle).

Sources :
    [QoE]  BDO USA, « Purchase Price Wars – EBITDA vs. Adjusted EBITDA and why it matters »
           (2016) : EBITDA publié → ajustements de la direction → ajustements issus des
           diligences ; ajustements dans les deux sens, pièces justificatives, analyse des
           tendances de croissance et de marge ; liste type (litiges, frais de gestion de
           l'actionnaire, dépenses personnelles, créances douteuses et dépréciations de stocks
           inhabituelles, indemnités de licenciement, rémunérations variables non récurrentes,
           plus- et moins-values de cession, indemnités d'assurance, écarts aux normes
           comptables, ajustements d'audit non comptabilisés, écritures de clôture, reprises de
           provisions antérieures, reclassements, acquisitions et cessions).
    [IRE]  IRE-ITAA, note technique sur la mission de valorisation (art. 102 CIR 92) : EBITDA
           récurrent, actifs non opérationnels (immeuble non utilisé ; immeuble utilisé à
           traiter comme cash-like si un loyer de marché est budgété), BFR anormal, engagements
           hors bilan (debt-like).

Détecteurs « anomalie » (chiffrés, années de référence pondérées seulement) : un poste s'écarte
de la médiane des années de référence (à défaut, de la fenêtre) de plus de `seuil_piste_ecart`
(relatif) et de plus de `seuil_piste_materialite` × activité moyenne (absolu). Proposition :
valeur comptable de l'exercice, valeur normative = médiane (à ajuster par l'analyste).
Détecteurs « contrôle » : points de diligence sans signal chiffré suffisant dans les comptes
publiés (rémunération du dirigeant, frais privés, parties liées…), à confirmer ou retraiter.

Statut d'une alerte : « retraitée » si un retraitement y est rattaché (champ `piste`, ou, à
défaut, modèle de bibliothèque correspondant) ; sinon décision de l'analyste (écartée /
vérifiée) ; sinon « à traiter ». L'identifiant d'une anomalie inclut les années concernées :
une nouvelle année anormale rouvre l'alerte.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.comptes import ComptesExercice
from app.core.decimal_utils import ZERO, mediane, texte_entier, texte_pourcentage
from app.core.types import Alerte, Modele, MontantOpt, NiveauAlerte
from app.models.dossier import DecisionPiste, ProfilSociete, Retraitement, Schema
from app.ratios.agregats import calculer_agregats
from app.retraitements.hypotheses import HypotheseEffective, valeur
from app.retraitements.normalisation import SyntheseNormative

SRC_QOE = "Quality of Earnings — BDO USA, « Purchase Price Wars : EBITDA vs. Adjusted EBITDA »"
SRC_IRE = "IRE-ITAA, note technique sur la mission de valorisation (art. 102 CIR 92)"
SRC_PRATIQUE = "Pratique des rapports d'évaluation de PME"

#: variation des immobilisations financières significative : part du total du bilan
SEUIL_PERIMETRE = Decimal("0.05")

Nature = Literal["charge", "produit"]
StatutPiste = Literal["a_traiter", "retraitee", "ecartee", "verifiee"]


class Seuils(Modele):
    ecart: Decimal = Decimal("0.5")
    materialite: Decimal = Decimal("0.01")
    personnel: Decimal = Decimal("0.1")
    croissance: Decimal = Decimal("0.25")
    immeuble: Decimal = Decimal("0.3")

    @classmethod
    def depuis(cls, hyp: dict[str, HypotheseEffective]) -> Seuils:
        d = cls()
        return cls(
            ecart=valeur(hyp, "seuil_piste_ecart", d.ecart) or d.ecart,
            materialite=valeur(hyp, "seuil_piste_materialite", d.materialite) or d.materialite,
            personnel=valeur(hyp, "seuil_piste_personnel", d.personnel) or d.personnel,
            croissance=valeur(hyp, "seuil_piste_croissance", d.croissance) or d.croissance,
            immeuble=valeur(hyp, "seuil_piste_immeuble", d.immeuble) or d.immeuble,
        )


class PropositionExercice(Modele):
    """Montants proposés pour un exercice (préremplissage de l'éditeur, à ajuster)."""

    valeur_comptable: MontantOpt = None
    valeur_normative: MontantOpt = None
    effet: MontantOpt = None  # charge : comptable − normatif ; produit : normatif − comptable


class PisteNormalisation(Modele):
    id: str
    detecteur: str
    type: Literal["anomalie", "controle"]
    niveau: NiveauAlerte
    titre: str
    constat: str
    a_verifier: str  # diligences et questions à poser
    codes_bnb: list[str] = Field(default_factory=list)
    exercices: list[str] = Field(default_factory=list)  # dates ISO concernées
    observations: dict[str, MontantOpt] = Field(default_factory=dict)  # date ISO → rubrique
    reference: MontantOpt = None  # médiane servant de référence (anomalies)
    nature: Nature | None = None
    proposition: dict[str, PropositionExercice] = Field(default_factory=dict)
    modele: str | None = None  # modèle de la bibliothèque proposé
    modeles_alternatifs: list[str] = Field(default_factory=list)
    lien: Literal["bfr", "poids"] | None = None  # section de la page à consulter
    source: str
    statut: StatutPiste = "a_traiter"
    decision: DecisionPiste | None = None
    retraitements: list[str] = Field(default_factory=list)  # identifiants rattachés


def effet(nature: Nature, comptable: Decimal, normative: Decimal) -> Decimal:
    return comptable - normative if nature == "charge" else normative - comptable


def _annee(d: str) -> str:
    return d[:4]


def _euros(v: Decimal) -> str:
    return f"{texte_entier(v)} €"


def _etp(v: Decimal) -> str:
    return f"{v.normalize():f}".replace(".", ",") + " ETP"


class _Contexte:
    """Données communes aux détecteurs (fenêtre, années de référence, seuils)."""

    def __init__(
        self,
        comptes: Sequence[ComptesExercice],
        poids: dict[str, Decimal],
        seuils: Seuils,
        normatif: SyntheseNormative | None,
        profil: ProfilSociete | None,
    ) -> None:
        self.comptes = list(comptes)
        self.dates = [ce.date.isoformat() for ce in self.comptes]
        self.par_date = dict(zip(self.dates, self.comptes, strict=True))
        refs = [d for d in self.dates if poids.get(d, ZERO) > 0]
        self.references = refs or self.dates[-3:]
        self.seuils = seuils
        self.normatif = normatif
        self.profil = profil
        self.agregats = {d: calculer_agregats(ce) for d, ce in self.par_date.items()}
        activites = [
            abs(a["base_activite"].valeur)
            for a in self.agregats.values()
            if a["base_activite"].valeur is not None
        ]
        moyenne = sum(activites, ZERO) / len(activites) if activites else None
        self.materialite = moyenne * seuils.materialite if moyenne else ZERO
        self.dernier = self.comptes[-1] if self.comptes else None

    def serie(self, code: str) -> dict[str, MontantOpt]:
        return {d: ce.valeur(code) for d, ce in self.par_date.items()}

    def agregat(self, cle: str) -> dict[str, MontantOpt]:
        return {d: a[cle].valeur for d, a in self.agregats.items()}

    def publie_quelque_part(self, code: str) -> bool:
        return any(ce.publie(code) for ce in self.comptes)


# --- Anomalies chiffrées --------------------------------------------------------------------------


def _anomalies(ctx: _Contexte, serie: dict[str, MontantOpt]) -> list[tuple[str, Decimal, Decimal]]:
    """(date, valeur, médiane) des années de référence anormales.

    Médiane des années de référence s'il y en a au moins trois (le « normal » est défini par
    les années retenues pour l'évaluation : un niveau ancien, abandonné, ne déclenche rien),
    sinon de toute la fenêtre (au moins trois exercices connus).
    """
    de_reference = [x for d, x in serie.items() if d in ctx.references and x is not None]
    connues = (
        de_reference
        if len(de_reference) >= 3
        else [  # noqa: PLR2004
            x for x in serie.values() if x is not None
        ]
    )
    if len(connues) < 3:  # médiane significative : au moins trois exercices
        return []
    med = mediane(connues) or ZERO
    resultat: list[tuple[str, Decimal, Decimal]] = []
    for d in ctx.references:
        v = serie.get(d)
        if v is None:
            continue
        ecart = abs(v - med)
        if ecart <= ctx.materialite or ecart == 0:
            continue
        if med != 0 and ecart / abs(med) <= ctx.seuils.ecart:
            continue
        resultat.append((d, v, med))
    return resultat


def _piste_anomalie(
    ctx: _Contexte,
    *,
    detecteur: str,
    code: str,
    libelle: str,
    nature: Nature,
    modele: str,
    alternatifs: Sequence[str] = (),
    a_verifier: str,
    portee: str = "l'EBITDA",
    source: str = SRC_QOE,
) -> PisteNormalisation | None:
    serie = ctx.serie(code)
    anomalies = _anomalies(ctx, serie)
    if not anomalies:
        return None
    morceaux = [
        f"{_annee(d)} : {_euros(v)} contre une médiane de {_euros(m)}" for d, v, m in anomalies
    ]
    proposition = {
        d: PropositionExercice(valeur_comptable=v, valeur_normative=m, effet=effet(nature, v, m))
        for d, v, m in anomalies
    }
    exercices = [d for d, _, _ in anomalies]
    return PisteNormalisation(
        id=f"{detecteur}:{'-'.join(_annee(d) for d in exercices)}",
        detecteur=detecteur,
        type="anomalie",
        niveau=NiveauAlerte.ATTENTION,
        titre=f"{libelle} ({code})",
        constat="; ".join(morceaux)
        + f". Effet potentiel sur {portee} : le montant comptabilisé est repris tel quel dans "
        "la moyenne pondérée.",
        a_verifier=a_verifier,
        codes_bnb=[code],
        exercices=exercices,
        observations=serie,
        reference=anomalies[-1][2],
        nature=nature,
        proposition=proposition,
        modele=modele,
        modeles_alternatifs=list(alternatifs),
        source=source,
    )


def _autres_produits(ctx: _Contexte) -> list[PisteNormalisation]:
    p = _piste_anomalie(
        ctx,
        detecteur="autres_produits_exploitation",
        code="74",
        libelle="Autres produits d'exploitation inhabituels",
        nature="produit",
        modele="autres_produits_inhabituels",
        alternatifs=("plus_values_cession", "indemnites_assurance", "subsides_ponctuels"),
        a_verifier="Détail du compte 74 : plus-values de cession courantes, indemnités "
        "d'assurance, subsides ponctuels, refacturations exceptionnelles, gain de litige. "
        "Neutraliser la part non récurrente (un produit ponctuel serait multiplié par le "
        "multiple d'évaluation).",
    )
    return [p] if p else []


def _autres_charges(ctx: _Contexte) -> list[PisteNormalisation]:
    p = _piste_anomalie(
        ctx,
        detecteur="autres_charges_exploitation",
        code="640/8",
        libelle="Autres charges d'exploitation inhabituelles",
        nature="charge",
        modele="autres_charges_inhabituelles",
        alternatifs=("litiges_sinistres", "honoraires_non_recurrents"),
        a_verifier="Détail du compte 64 : litiges, amendes, moins-values de cession, taxes "
        "ponctuelles, sinistres non couverts. Une charge ponctuelle se neutralise ; une "
        "charge anormalement basse (ajustement dans l'autre sens) se relève au niveau normal.",
    )
    return [p] if p else []


def _reductions_valeur(ctx: _Contexte) -> list[PisteNormalisation]:
    p = _piste_anomalie(
        ctx,
        detecteur="reductions_valeur",
        code="631/4",
        libelle="Réductions de valeur inhabituelles sur stocks et créances",
        nature="charge",
        modele="reductions_valeur_exceptionnelles",
        portee="l'EBIT et le résultat (l'EBITDA les exclut déjà)",
        a_verifier="Créances douteuses ou dépréciations de stocks inhabituelles : faillite "
        "d'un client important, stock obsolète ponctuel. À l'inverse, des reprises "
        "(montant négatif) gonflent le résultat. Vérifier aussi l'absence de dépréciation "
        "non comptabilisée en dessous du seuil de matérialité de l'audit.",
    )
    return [p] if p else []


def _provisions(ctx: _Contexte) -> list[PisteNormalisation]:
    p = _piste_anomalie(
        ctx,
        detecteur="provisions",
        code="635/8",
        libelle="Dotations ou reprises de provisions inhabituelles",
        nature="charge",
        modele="provisions_inhabituelles",
        portee="l'EBIT et le résultat (l'EBITDA les exclut déjà)",
        a_verifier="Provision ou reprise de provision constituée lors d'exercices antérieurs "
        "(« reversal of reserves ») : la reprise n'est pas un résultat récurrent ; une "
        "dotation ponctuelle (litige, restructuration) non plus.",
    )
    return [p] if p else []


def _produits_financiers(ctx: _Contexte) -> list[PisteNormalisation]:
    p = _piste_anomalie(
        ctx,
        detecteur="produits_financiers",
        code="75",
        libelle="Produits financiers inhabituels",
        nature="produit",
        modele="produits_financiers",
        portee="le résultat net",
        a_verifier="Dividendes de filiales, plus-values sur placements, intérêts d'une "
        "trésorerie excédentaire (valorisée par ailleurs comme actif hors exploitation) : "
        "éviter un double comptage. Vérifier aussi qu'aucun produit d'exploitation n'est "
        "classé en financier (reclassement).",
    )
    return [p] if p else []


def _frais_personnel(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None:
        return []
    serie = ctx.serie("62")
    d_der = ctx.dates[-1]
    niveau = serie.get(d_der)
    if not niveau:
        return []
    etp = ctx.agregat("etp")
    retenus: list[tuple[str, Decimal]] = []
    for d in ctx.references:
        v = serie.get(d)
        if d == d_der or v is None:
            continue
        ecart = abs(niveau - v)
        if ecart > ctx.materialite and ecart / abs(niveau) > ctx.seuils.personnel:
            retenus.append((d, v))
    if not retenus:
        return []

    def texte(d: str, v: Decimal) -> str:
        e = etp.get(d)
        return f"{_annee(d)} : {_euros(v)}" + (f" ({_etp(e)})" if e is not None else "")

    morceaux = [texte(d, v) for d, v in retenus]
    e_der = etp.get(d_der)
    return [
        PisteNormalisation(
            id=f"frais_personnel:{'-'.join(_annee(d) for d, _ in retenus)}",
            detecteur="frais_personnel",
            type="anomalie",
            niveau=NiveauAlerte.INFO,
            titre="Frais de personnel différents du niveau actuel (62)",
            constat="; ".join(morceaux)
            + f" ; dernier exercice {_annee(d_der)} : {_euros(niveau)}"
            + (f" ({_etp(e_der)})" if e_der is not None else "")
            + ".",
            a_verifier="Évolution de l'effectif (embauches, départs, postes remplacés après une "
            "réduction d'effectif), indexation, effectif sous-dimensionné. Si l'organisation "
            "actuelle est la référence, aligner les années antérieures sur le dernier "
            "exercice.",
            codes_bnb=["62", "9087"],
            exercices=[d for d, _ in retenus],
            observations=serie,
            reference=niveau,
            nature="charge",
            proposition={
                d: PropositionExercice(
                    valeur_comptable=v, valeur_normative=niveau, effet=v - niveau
                )
                for d, v in retenus
            },
            modele="frais_personnel",
            source=SRC_PRATIQUE,
        )
    ]


def _non_recurrents(ctx: _Contexte) -> list[PisteNormalisation]:
    pistes: list[PisteNormalisation] = []
    for code, nature, libelle in (
        ("76A", "produit", "Produits d'exploitation non récurrents"),
        ("66A", "charge", "Charges d'exploitation non récurrentes"),
    ):
        serie = ctx.serie(code)
        presents = [d for d in ctx.dates if serie.get(d)]
        refs = [d for d in ctx.references if serie.get(d)]
        if not refs:
            continue
        recurrent = len(ctx.dates) >= 3 and len(presents) >= 3
        important = any(abs(serie[d] or ZERO) > ctx.materialite * 5 for d in refs)
        n: Nature = "produit" if nature == "produit" else "charge"
        constat = (
            "; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in refs)
            + ". Exclus automatiquement de l'EBITDA normatif."
        )
        if recurrent:
            constat += (
                f" Publiés dans {len(presents)} exercices sur {len(ctx.dates)} : leur caractère "
                "non récurrent est douteux."
            )
        pistes.append(
            PisteNormalisation(
                id=f"non_recurrents_{code}" + (":recurrent" if recurrent else ""),
                detecteur=f"non_recurrents_{code}",
                type="anomalie" if recurrent else "controle",
                niveau=NiveauAlerte.ATTENTION if recurrent or important else NiveauAlerte.INFO,
                titre=f"{libelle} ({code})",
                constat=constat,
                a_verifier="Nature des éléments (plus-values de cession, sinistres, "
                "restructuration, litiges). S'ils se reproduisent chaque année (cessions "
                "régulières de véhicules, indemnités habituelles), réintégrer la part "
                "récurrente dans l'EBITDA normatif.",
                codes_bnb=[code],
                exercices=refs,
                observations=serie,
                nature=n,
                proposition={
                    d: PropositionExercice(
                        valeur_comptable=ZERO,
                        valeur_normative=serie[d],
                        effet=effet(n, ZERO, serie[d] or ZERO),
                    )
                    for d in refs
                }
                if recurrent
                else {},
                modele="reintegration_non_recurrent",
                source=SRC_QOE,
            )
        )
    return pistes


def _subsides(ctx: _Contexte) -> list[PisteNormalisation]:
    serie = ctx.serie("740")
    refs = [d for d in ctx.references if (serie.get(d) or ZERO) > ctx.materialite]
    if not refs or not ctx.publie_quelque_part("740"):
        return []
    return [
        PisteNormalisation(
            id="subsides_exploitation",
            detecteur="subsides_exploitation",
            type="controle",
            niveau=NiveauAlerte.INFO,
            titre="Subsides d'exploitation (740, inclus dans 74)",
            constat="; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in refs) + ".",
            a_verifier="Aides publiques : récurrentes (réductions de cotisations structurelles, "
            "subsides liés à l'emploi) ou ponctuelles (primes de crise, aides à "
            "l'investissement) ? Neutraliser les aides qui ne se reproduiront pas.",
            codes_bnb=["740"],
            exercices=refs,
            observations=serie,
            nature="produit",
            proposition={
                d: PropositionExercice(
                    valeur_comptable=serie[d], valeur_normative=ZERO, effet=-(serie[d] or ZERO)
                )
                for d in refs
            },
            modele="subsides_ponctuels",
            source=SRC_PRATIQUE,
        )
    ]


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
        if g is None or abs(g) <= ctx.seuils.croissance:
            continue
        autres = [x for k, x in croissances.items() if k != d]
        med = mediane(autres)
        if med is not None and len(autres) >= 2 and abs(g - med) <= ctx.seuils.croissance:
            continue
        retenus.append((d, g))
    if not retenus:
        return []
    return [
        PisteNormalisation(
            id=f"activite_exceptionnelle:{'-'.join(_annee(d) for d, _ in retenus)}",
            detecteur="activite_exceptionnelle",
            type="anomalie",
            niveau=NiveauAlerte.ATTENTION,
            titre="Variation d'activité inhabituelle",
            constat="; ".join(
                f"{_annee(d)} : {'+' if g > 0 else '−'}{texte_pourcentage(abs(g))} par rapport à "
                "l'exercice précédent"
                for d, g in retenus
            )
            + ".",
            a_verifier="Événement ponctuel (grosse commande unique, événement exceptionnel, "
            "perte d'un client, arrêt temporaire) ou changement durable ? Analyser la tendance "
            "de croissance et de marge ; si l'activité ne se reproduira pas, neutraliser la "
            "marge réalisée sur le surcroît (ou relever l'année anormalement basse).",
            codes_bnb=["70", "9900"],
            exercices=[d for d, _ in retenus],
            observations=act,
            modele="chiffre_affaires_exceptionnel",
            modeles_alternatifs=["variation_perimetre"],
            source=SRC_QOE,
        )
    ]


def _perimetre(ctx: _Contexte) -> list[PisteNormalisation]:
    serie = ctx.serie("28")
    total = ctx.agregat("total_bilan")
    retenus: list[str] = []
    for prec, d in zip(ctx.dates, ctx.dates[1:], strict=False):
        a, b, t = serie.get(prec), serie.get(d), total.get(d)
        if d not in ctx.references or a is None or b is None or not t:
            continue
        delta = abs(b - a)
        if delta > abs(t) * SEUIL_PERIMETRE and (a == 0 or delta / abs(a) > ctx.seuils.ecart):
            retenus.append(d)
    if not retenus:
        return []
    return [
        PisteNormalisation(
            id=f"variation_perimetre:{'-'.join(_annee(d) for d in retenus)}",
            detecteur="variation_perimetre",
            type="anomalie",
            niveau=NiveauAlerte.INFO,
            titre="Variation des immobilisations financières (28) : acquisition ou cession ?",
            constat="; ".join(f"{_annee(d)} : {_euros(serie[d] or ZERO)}" for d in retenus)
            + " (immobilisations financières en fin d'exercice).",
            a_verifier="Acquisition ou cession d'une activité, d'une filiale ou d'une branche : "
            "établir des comptes pro forma (EBITDA de l'activité acquise sur 12 mois, "
            "retrait de l'activité cédée) pour que les années de référence soient comparables.",
            codes_bnb=["28"],
            exercices=retenus,
            observations=serie,
            modele="variation_perimetre",
            source=SRC_QOE,
        )
    ]


def _immeuble(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None or ctx.profil in (ProfilSociete.IMMOBILIERE, ProfilSociete.HOLDING):
        return []
    d = ctx.dates[-1]
    terrains = ctx.dernier.valeur("22")
    total = ctx.agregat("total_bilan").get(d)
    if not terrains or not total or terrains / total <= ctx.seuils.immeuble:
        return []
    return [
        PisteNormalisation(
            id="immeuble",
            detecteur="immeuble",
            type="controle",
            niveau=NiveauAlerte.ATTENTION,
            titre="Terrains et constructions importants (22)",
            constat=f"{_annee(d)} : {_euros(terrains)}, soit {texte_pourcentage(terrains / total)} "
            "du total du bilan.",
            a_verifier="Immeuble utilisé pour l'exploitation ou non ? Un immeuble non utilisé est "
            "un actif hors exploitation (ajouté à la valeur des fonds propres). Un immeuble "
            "utilisé peut être traité comme un actif hors exploitation à condition de "
            "budgéter un loyer de marché dans l'EBITDA normatif.",
            codes_bnb=["22", "20/58"],
            exercices=[d],
            observations=ctx.serie("22"),
            modele="immeuble_hors_exploitation",
            modeles_alternatifs=["mise_a_disposition"],
            source=SRC_IRE,
        )
    ]


def _hors_bilan(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None:
        return []
    d = ctx.dates[-1]
    codes = {
        "9149": "sûretés constituées pour dettes de tiers",
        "9501": "garanties en faveur des administrateurs et gérants",
        "9502": "autres engagements en faveur des administrateurs et gérants",
    }
    montants = {c: ctx.dernier.valeur(c) for c in codes}
    presents = {c: v for c, v in montants.items() if v}
    if not presents:
        return []
    return [
        PisteNormalisation(
            id="engagements_hors_bilan",
            detecteur="engagements_hors_bilan",
            type="controle",
            niveau=NiveauAlerte.ATTENTION,
            titre="Engagements hors bilan",
            constat="; ".join(f"{codes[c]} ({c}) : {_euros(v)}" for c, v in presents.items())
            + f" au {_annee(d)}.",
            a_verifier="Probabilité d'appel de la garantie, contrepartie, échéance. Un "
            "engagement susceptible d'être exécuté est assimilé à une dette (debt-like) et "
            "réduit la valeur des fonds propres.",
            codes_bnb=list(presents),
            exercices=[d],
            modele="engagement_hors_bilan",
            source=SRC_IRE,
        )
    ]


def _bfr(ctx: _Contexte) -> list[PisteNormalisation]:
    n = ctx.normatif
    if n is None:
        return []
    anormaux = [p.date_cloture.isoformat() for p in n.bfr_historique if p.anomalie]
    if not anormaux and not n.bfr_saisie_requise:
        return []
    return [
        PisteNormalisation(
            id=f"bfr_anormal:{'-'.join(_annee(d) for d in anormaux)}",
            detecteur="bfr_anormal",
            type="anomalie",
            niveau=NiveauAlerte.ATTENTION,
            titre="Besoin en fonds de roulement anormal",
            constat="BFR en jours d'activité éloigné de la référence historique : "
            + ", ".join(_annee(d) for d in anormaux)
            + (". Saisie du BFR normatif exigée." if n.bfr_saisie_requise else "."),
            a_verifier="Stock de sécurité exceptionnel, retards de paiement ponctuels, "
            "créances ou dettes non opérationnelles dans le BFR. L'écart entre le BFR réel et "
            "le BFR normatif corrige la valeur des fonds propres.",
            codes_bnb=["3", "40", "44", "45", "46"],
            exercices=anormaux,
            lien="bfr",
            source=SRC_IRE,
        )
    ]


def _exercice_irregulier(ctx: _Contexte) -> list[PisteNormalisation]:
    irreguliers = [d for d in ctx.references if ctx.par_date[d].exercice.duree_mois != 12]
    if not irreguliers:
        return []
    return [
        PisteNormalisation(
            id=f"exercice_irregulier:{'-'.join(_annee(d) for d in irreguliers)}",
            detecteur="exercice_irregulier",
            type="controle",
            niveau=NiveauAlerte.INFO,
            titre="Exercice de durée différente de 12 mois",
            constat="; ".join(
                f"{_annee(d)} : {ctx.par_date[d].exercice.duree_mois} mois (montants annualisés)"
                for d in irreguliers
            )
            + ".",
            a_verifier="L'annualisation suppose une activité régulière : saisonnalité, "
            "écritures de clôture ou de régularisation concentrées sur une période. Réduire "
            "le poids de l'exercice si l'annualisation n'est pas représentative.",
            exercices=irreguliers,
            lien="poids",
            source=SRC_QOE,
        )
    ]


# --- Points de contrôle (diligences) -------------------------------------------------------------


def _dirigeant(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None:
        return []
    d = ctx.dates[-1]
    personnel = ctx.dernier.valeur("62")
    etp = ctx.agregats[d]["etp"].valeur
    remu = ctx.dernier.valeur("9503") if ctx.dernier.schema == Schema.COMPLET else None
    sans_personnel = personnel == 0 or etp == 0
    constat = f"Frais de personnel {_annee(d)} : " + (
        _euros(personnel) if personnel is not None else "non publiés"
    )
    if etp is not None:
        constat += f" ({_etp(etp)})"
    if remu:
        constat += f" ; rémunérations des administrateurs et gérants (9503) : {_euros(remu)}"
    constat += "."
    if sans_personnel:
        constat += (
            " Aucun personnel salarié : le dirigeant est rémunéré par une société de "
            "management (en services et biens divers) ou ne l'est pas."
        )
    return [
        PisteNormalisation(
            id="remuneration_dirigeant",
            detecteur="remuneration_dirigeant",
            type="controle",
            niveau=NiveauAlerte.ATTENTION if sans_personnel else NiveauAlerte.INFO,
            titre="Rémunération du dirigeant au prix du marché",
            constat=constat,
            a_verifier="Coût complet de la direction (salaire, société de management, "
            "avantages, pension) comparé au coût d'un dirigeant de remplacement. Membres de "
            "la famille non ou sous-rémunérés. Rémunérations variables non récurrentes.",
            codes_bnb=["62", "9087"] + (["9503"] if remu else []),
            exercices=[d],
            nature="charge",
            modele="remuneration_dirigeant",
            modeles_alternatifs=["aidants_familiaux", "remuneration_variable_exceptionnelle"],
            source=SRC_PRATIQUE,
        )
    ]


def _parties_liees(ctx: _Contexte) -> list[PisteNormalisation]:
    if ctx.dernier is None:
        return []
    d = ctx.dates[-1]
    creances = ctx.dernier.valeur("9500")
    constat = (
        f"Créances sur les administrateurs et gérants (9500) au {_annee(d)} : {_euros(creances)}."
        if creances
        else "Aucun indicateur chiffré dans les comptes publiés : point de diligence."
    )
    return [
        PisteNormalisation(
            id="parties_liees",
            detecteur="parties_liees",
            type="controle",
            niveau=NiveauAlerte.ATTENTION if creances else NiveauAlerte.INFO,
            titre="Transactions avec des parties liées",
            constat=constat,
            a_verifier="Loyer payé à l'actionnaire ou à une société liée, frais de gestion "
            "facturés par l'actionnaire, biens mis à disposition gratuitement, achats ou "
            "ventes intragroupe : ramener chaque flux au prix de marché.",
            codes_bnb=["9500"] if creances else [],
            exercices=[d],
            nature="charge",
            modele="loyer_partie_liee",
            modeles_alternatifs=["frais_intragroupe", "mise_a_disposition"],
            source=SRC_QOE,
        )
    ]


_CONTROLES_DILIGENCE: tuple[tuple[str, str, str, str, Sequence[str]], ...] = (
    (
        "frais_prives",
        "Dépenses personnelles du propriétaire",
        "Véhicules, voyages, frais de représentation ou dépenses privées supportés par la "
        "société et qui disparaîtront après la cession : neutraliser.",
        "avantages_nature",
        (),
    ),
    (
        "litiges_restructuration",
        "Litiges, indemnités de licenciement, restructuration",
        "Frais de litige, indemnités de rupture, coûts de réorganisation hors charges non "
        "récurrentes (66A). Demander les pièces (factures, registre du personnel) et vérifier "
        "si les postes supprimés ont été remplacés : dans ce cas, l'ajustement doit être revu.",
        "indemnites_licenciement",
        ("litiges_sinistres", "honoraires_non_recurrents"),
    ),
    (
        "ajustements_audit",
        "Ajustements d'audit non comptabilisés et écritures de clôture",
        "Ajustements proposés par le réviseur mais non comptabilisés (sous le seuil de "
        "matérialité), écritures de régularisation de fin d'exercice, écarts aux règles "
        "d'évaluation (stocks, amortissements, provisions insuffisantes).",
        "ajustements_non_comptabilises",
        (),
    ),
    (
        "reclassements",
        "Reclassements entre exploitation et financier",
        "Éléments d'exploitation comptabilisés en produits ou charges financiers (escomptes, "
        "différences de change commerciales, refacturations), ou l'inverse : les ramener au "
        "bon niveau du compte de résultats.",
        "reclassement_exploitation",
        (),
    ),
)


def _diligences(ctx: _Contexte) -> list[PisteNormalisation]:
    d = ctx.dates[-1:] if ctx.dates else []
    return [
        PisteNormalisation(
            id=ident,
            detecteur=ident,
            type="controle",
            niveau=NiveauAlerte.INFO,
            titre=titre,
            constat="Aucun indicateur chiffré dans les comptes publiés : point de diligence "
            "(informations de la direction, grand livre, pièces justificatives).",
            a_verifier=aide,
            exercices=d,
            modele=modele,
            modeles_alternatifs=list(alternatifs),
            source=SRC_QOE,
        )
        for ident, titre, aide, modele, alternatifs in _CONTROLES_DILIGENCE
    ]


DETECTEURS: tuple[Callable[[_Contexte], list[PisteNormalisation]], ...] = (
    _activite,
    _non_recurrents,
    _autres_produits,
    _subsides,
    _autres_charges,
    _frais_personnel,
    _reductions_valeur,
    _provisions,
    _produits_financiers,
    _perimetre,
    _exercice_irregulier,
    _bfr,
    _immeuble,
    _hors_bilan,
    _dirigeant,
    _parties_liees,
    _diligences,
)


def _statut(
    piste: PisteNormalisation,
    retraitements: Sequence[Retraitement],
    decisions: dict[str, DecisionPiste],
) -> PisteNormalisation:
    modeles = {m for m in (piste.modele, *piste.modeles_alternatifs) if m}
    lies = [
        r
        for r in retraitements
        if (r.piste is not None and r.piste.split(":")[0] == piste.detecteur)
        or (r.piste is None and r.modele in modeles and piste.type == "controle")
    ]
    if lies:
        return piste.model_copy(
            update={"statut": "retraitee", "retraitements": [r.id for r in lies if r.id]}
        )
    decision = decisions.get(piste.id)
    if decision is not None:
        return piste.model_copy(update={"statut": decision.statut, "decision": decision})
    return piste


def detecter_pistes(
    comptes: Sequence[ComptesExercice],
    poids: dict[str, Decimal],
    seuils: Seuils,
    *,
    normatif: SyntheseNormative | None = None,
    profil: ProfilSociete | None = None,
    retraitements: Sequence[Retraitement] = (),
    decisions: dict[str, DecisionPiste] | None = None,
) -> list[PisteNormalisation]:
    """Alertes de normalisation du dossier, anomalies d'abord puis points de contrôle."""
    if not comptes:
        return []
    ctx = _Contexte(comptes, poids, seuils, normatif, profil)
    pistes = [p for detecteur in DETECTEURS for p in detecteur(ctx)]
    pistes = [_statut(p, retraitements, decisions or {}) for p in pistes]
    rang = {NiveauAlerte.CRITIQUE: 0, NiveauAlerte.ATTENTION: 1, NiveauAlerte.INFO: 2}
    return sorted(pistes, key=lambda p: (p.type != "anomalie", rang[p.niveau]))


def alerte_synthese(pistes: Sequence[PisteNormalisation]) -> Alerte | None:
    """Alerte globale (écran Analyse, points à vérifier avant diffusion)."""
    ouvertes = [p for p in pistes if p.statut == "a_traiter"]
    if not ouvertes:
        return None
    anomalies = [p for p in ouvertes if p.type == "anomalie"]
    return Alerte(
        code="pistes_normalisation",
        niveau=NiveauAlerte.ATTENTION if anomalies else NiveauAlerte.INFO,
        message=f"{len(ouvertes)} alerte(s) de normalisation à traiter (page Retraitements), "
        f"dont {len(anomalies)} anomalie(s) chiffrée(s) : retraiter, écarter ou marquer "
        "vérifié.",
    )

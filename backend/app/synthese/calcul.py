"""Synthèse de l'évaluation (SPEC §10), fonction pure.

Formules :
    Contexte : participation minoritaire si l'objet est « minoritaire » ou si la quote-part évaluée
        est < 50 % ; sinon contrôle.
    Facteur de contexte par méthode f_i :
        contrôle    → 1 + prime de contrôle, sauf M6 (transactions : prime déjà incluse dans les
                      prix), M9 (prix d'un repreneur qui prend le contrôle) et M10 (dividendes,
                      vision minoritaire) : 1 ;
        minoritaire → 1 − décote minoritaire, sauf M10 (déjà une valeur de minoritaire) : 1.
    Valeur de 100 % des fonds propres (basse, centrale, haute) = Σ wᵢ × fᵢ × Vᵢ, avec wᵢ les poids
        renormalisés par le moteur (méthodes actives chiffrées) ; une borne absente prend la
        valeur centrale de la méthode (signalé).
    Valeur de la quote-part = valeur 100 % × quote-part évaluée.
    Valeur par action = valeur 100 % ÷ nombre d'actions (si renseigné).
    Écarts : pour chaque paire de méthodes pondérées, (max − min) ÷ min des valeurs centrales ;
        au-delà du seuil (30 %, paramètre `seuil_ecart_methodes`), alerte avec les causes
        probables selon les familles des deux méthodes.
Sources : SPEC §10 ; décote minoritaire et prime de contrôle : paramètres du dossier (décision Q6 de
la phase 0 : 20 % et 0 % par défaut, à justifier).
"""

from __future__ import annotations

from decimal import Decimal
from itertools import combinations
from typing import Literal

from pydantic import Field

from app.core.comptes import Calcul
from app.core.decimal_utils import texte_pourcentage
from app.core.types import Alerte, Modele, MontantOpt, NiveauAlerte, Taux
from app.methodes.base import MethodResult
from app.models.dossier import Contexte, ObjetEvaluation

ZERO = Decimal(0)
UN = Decimal(1)
DEMI = Decimal("0.5")
SANS_PRIME_CONTROLE = {"M6", "M9", "M10"}
SANS_DECOTE_MINORITAIRE = {"M10"}

#: causes probables d'un écart entre deux familles de méthodes (clé : familles triées)
CAUSES: dict[tuple[str, str], str] = {
    ("patrimoniale", "rendement"): "la rentabilité diffère du rendement normal des actifs "
    "(goodwill si le rendement l'emporte, badwill sinon) ; vérifier la réévaluation des actifs "
    "(M2) et la normalisation des résultats",
    ("flux", "patrimoniale"): "les flux futurs intègrent croissance et rentabilité que le "
    "patrimoine ignore ; vérifier le plan d'affaires, le WACC et la réévaluation des actifs",
    ("marche", "patrimoniale"): "les multiples reflètent la rentabilité et la croissance "
    "attendues, pas le patrimoine ; vérifier la comparabilité des pairs et la réévaluation",
    ("mixte", "patrimoniale"): "la méthode mixte ajoute un goodwill (ou badwill) au patrimoine ; "
    "vérifier le superprofit et les taux r et k",
    ("flux", "rendement"): "le DCF repose sur des hypothèses de croissance et d'investissement, "
    "la valeur de rendement sur un bénéfice historique ; comparer k au WACC et le plan à "
    "l'historique",
    ("marche", "rendement"): "écart entre multiples observés et valeur intrinsèque ; vérifier la "
    "comparabilité (taille, croissance, marge), les décotes et le taux de capitalisation",
    ("flux", "marche"): "écart entre multiples observés et flux actualisés ; vérifier la "
    "comparabilité des pairs, les décotes et les hypothèses du plan",
}
CAUSE_ACHETEUR = (
    "la capacité de reprise dépend des conditions de financement (taux, durée, DSCR, apport), "
    "pas de la valeur intrinsèque"
)
CAUSE_MEME_FAMILLE = "paramètres différents d'une même approche ; comparer les hypothèses propres"
CAUSE_DEFAUT = "hypothèses de natures différentes ; comparer les paramètres clés des deux méthodes"


class LigneSynthese(Modele):
    instance: str
    methode_id: str
    nom: str
    famille: str
    basse: MontantOpt
    centrale: MontantOpt
    haute: MontantOpt
    poids: Taux
    facteur_contexte: Decimal
    motif_facteur: str


class Ecart(Modele):
    instance_a: str
    instance_b: str
    ecart: Decimal
    causes: str


class Fourchette(Modele):
    basse: MontantOpt = None
    centrale: MontantOpt = None
    haute: MontantOpt = None


class ResultatSynthese(Modele):
    contexte: Literal["controle", "minoritaire"]
    motif_contexte: str
    quote_part: Taux
    nombre_actions: int | None
    lignes: list[LigneSynthese] = Field(default_factory=list)
    valeur_100: Fourchette = Field(default_factory=Fourchette)
    valeur_quote_part: Fourchette = Field(default_factory=Fourchette)
    valeur_par_action: Fourchette = Field(default_factory=Fourchette)
    etapes: list[Calcul] = Field(default_factory=list)
    ecarts: list[Ecart] = Field(default_factory=list)
    seuil_ecart: Taux
    alertes: list[Alerte] = Field(default_factory=list)


def _cause(f1: str, f2: str) -> str:
    if "acheteur" in (f1, f2):
        return CAUSE_ACHETEUR
    if f1 == f2:
        return CAUSE_MEME_FAMILLE
    a, b = sorted((f1, f2))
    return CAUSES.get((a, b), CAUSE_DEFAUT)


def synthetiser(
    resultats: list[MethodResult],
    contexte: Contexte,
    *,
    decote_minoritaire: Decimal,
    prime_controle: Decimal,
    seuil_ecart: Decimal,
) -> ResultatSynthese:
    minoritaire = (
        contexte.objet is ObjetEvaluation.MINORITAIRE or contexte.quote_part_evaluee < DEMI
    )
    motif = (
        "objet « participation minoritaire »"
        if contexte.objet is ObjetEvaluation.MINORITAIRE
        else f"quote-part évaluée {texte_pourcentage(contexte.quote_part_evaluee)}"
    )
    s = ResultatSynthese(
        contexte="minoritaire" if minoritaire else "controle",
        motif_contexte=motif,
        quote_part=contexte.quote_part_evaluee,
        nombre_actions=contexte.nombre_actions,
        seuil_ecart=seuil_ecart,
    )
    retenus = [
        r
        for r in resultats
        if r.active and not r.intermediaire and r.centrale is not None and r.poids_normalise
    ]
    if not retenus:
        s.alertes.append(
            Alerte(
                code="synthese_vide",
                niveau=NiveauAlerte.CRITIQUE,
                message="Aucune méthode active chiffrée et pondérée : synthèse impossible.",
            )
        )
        return s
    for r in retenus:
        if minoritaire:
            exclu = r.methode_id in SANS_DECOTE_MINORITAIRE
            facteur = UN if exclu else UN - decote_minoritaire
            motif_f = (
                "valeur déjà minoritaire (dividendes)"
                if exclu
                else f"décote minoritaire {texte_pourcentage(decote_minoritaire)}"
            )
        else:
            exclu = r.methode_id in SANS_PRIME_CONTROLE
            facteur = UN if exclu else UN + prime_controle
            motif_f = (
                "prime de contrôle déjà incluse ou sans objet"
                if exclu
                else f"prime de contrôle {texte_pourcentage(prime_controle)}"
            )
        if r.basse is None or r.haute is None:
            s.alertes.append(
                Alerte(
                    code="borne_absente",
                    niveau=NiveauAlerte.INFO,
                    message=f"{r.instance} : borne basse ou haute non calculée, valeur centrale "
                    "retenue pour cette borne.",
                )
            )
        s.lignes.append(
            LigneSynthese(
                instance=r.instance,
                methode_id=r.methode_id,
                nom=r.nom,
                famille=r.famille,
                basse=r.basse,
                centrale=r.centrale,
                haute=r.haute,
                poids=r.poids_normalise or ZERO,
                facteur_contexte=facteur,
                motif_facteur=motif_f,
            )
        )

    def ponderer(borne: str) -> Decimal:
        total = ZERO
        for lg in s.lignes:
            v = getattr(lg, borne)
            total += lg.poids * lg.facteur_contexte * (v if v is not None else lg.centrale or ZERO)
        return total

    s.valeur_100 = Fourchette(
        basse=ponderer("basse"), centrale=ponderer("centrale"), haute=ponderer("haute")
    )
    s.etapes.append(
        Calcul(
            valeur=s.valeur_100.centrale,
            formule="Σ poids × facteur de contexte × valeur centrale",
            entrees={
                f"{lg.instance} (poids {lg.poids:.4f}, facteur {lg.facteur_contexte})": lg.centrale
                for lg in s.lignes
            },
            notes=[f"contexte : {s.contexte} ({motif})"],
        )
    )
    q = contexte.quote_part_evaluee
    s.valeur_quote_part = Fourchette(
        **{k: v * q for k, v in s.valeur_100.model_dump().items() if v is not None}
    )
    if contexte.nombre_actions:
        n = Decimal(contexte.nombre_actions)
        s.valeur_par_action = Fourchette(
            **{k: v / n for k, v in s.valeur_100.model_dump().items() if v is not None}
        )
    for a, b in combinations(s.lignes, 2):
        va, vb = a.centrale, b.centrale
        if va is None or vb is None or min(va, vb) <= 0:
            continue
        ecart = (max(va, vb) - min(va, vb)) / min(va, vb)
        if ecart > seuil_ecart:
            cause = _cause(a.famille, b.famille)
            s.ecarts.append(
                Ecart(instance_a=a.instance, instance_b=b.instance, ecart=ecart, causes=cause)
            )
            s.alertes.append(
                Alerte(
                    code="ecart_methodes",
                    niveau=NiveauAlerte.ATTENTION,
                    message=f"{a.instance} et {b.instance} s'écartent de "
                    f"{texte_pourcentage(ecart)} (seuil {texte_pourcentage(seuil_ecart)}) : "
                    f"{cause}.",
                )
            )
    return s

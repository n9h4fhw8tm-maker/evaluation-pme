"""Analyse de sensibilité de la valeur (phase 15), fonction pure.

Méthode : la valeur des titres évalués (valeur centrale de la synthèse) est recalculée en
faisant varier **un seul paramètre à la fois**, à la baisse puis à la hausse, toutes choses
égales par ailleurs (graphique « en tornade »). Les paramètres sont classés par amplitude :
ceux du haut sont ceux dont la justification compte le plus.

Paramètres et pas :
    EBITDA normatif ± 10 % (retraitement fictif de ± 10 % de l'EBITDA normatif de chaque
        exercice, sans effet si l'EBITDA retenu est fixé à la main) ;
    taux sans risque (OLO 10 ans) et prime de risque du marché ± 0,5 point ;
    primes de taille et spécifique ± 1 point ;
    décote d'illiquidité ± 5 points ; décote minoritaire ou prime de contrôle ± 5 points
        (selon le contexte retenu) ;
    trésorerie minimale d'exploitation ± 15 jours.
Un paramètre non renseigné (OLO non saisi…) n'est pas testé, et le motif est indiqué.
Aucun résultat n'est enregistré : le dossier n'est pas modifié.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from pydantic import Field

from app.core.decimal_utils import ZERO
from app.core.parametres import JeuParametres
from app.core.types import Modele, MontantOpt
from app.models.dossier import (
    CategorieRetraitement,
    Dossier,
    Hypothese,
    NiveauRetraitement,
    Retraitement,
)
from app.retraitements.hypotheses import HypotheseEffective, hypotheses_effectives, valeur
from app.synthese.dossier import EvaluationComplete, evaluer_dossier

PAS_EBITDA = Decimal("0.10")


class LigneSensibilite(Modele):
    id: str
    libelle: str
    variation: str  # « ± 0,5 point »
    parametre: str | None = None  # valeur de référence du paramètre (texte)
    valeur_moins: MontantOpt = None  # valeur des titres, paramètre diminué
    valeur_plus: MontantOpt = None  # valeur des titres, paramètre augmenté
    amplitude: MontantOpt = None  # |valeur_plus − valeur_moins|
    motif: str | None = None  # non testé : pourquoi


class Sensibilite(Modele):
    reference: MontantOpt = None
    lignes: list[LigneSensibilite] = Field(default_factory=list)


Variante = Callable[[Dossier, Decimal], Dossier]


def _hypothese(cle: str) -> Variante:
    def appliquer(d: Dossier, v: Decimal) -> Dossier:
        h = Hypothese(cle=cle, valeur=v, source="analyse de sensibilité", surchargee=True)
        return d.model_copy(update={"hypotheses": {**d.hypotheses, cle: h}})

    return appliquer


def _jours(d: Dossier, v: Decimal) -> Dossier:
    pont = d.pont_titres.model_copy(update={"jours_tresorerie_minimale": v})
    return d.model_copy(update={"pont_titres": pont})


def _texte_points(p: Decimal) -> str:
    v = (p * 100).normalize()
    return f"{v:f}".replace(".", ",") + " %"


def _texte_pas(pas: Decimal, points: bool) -> str:
    """« ± 0,5 point », « ± 5 points », « ± 15 jours »."""
    if not points:
        return f"± {pas} jours"
    v = _texte_points(pas).removesuffix(" %")
    return f"± {v} point" + ("s" if pas > Decimal("0.01") else "")


def _test(
    hyp: dict[str, HypotheseEffective], cle: str, libelle: str, pas: str
) -> tuple[str, str, Decimal, Variante, Decimal | None, bool]:
    return cle, libelle, Decimal(pas), _hypothese(cle), valeur(hyp, cle), True


def _centrale(c: EvaluationComplete) -> Decimal | None:
    return c.synthese.valeur_quote_part.centrale


def _ebitda(
    dossier: Dossier, base: EvaluationComplete, parametres: JeuParametres
) -> LigneSensibilite:
    ligne = LigneSensibilite(
        id="ebitda", libelle="EBITDA normatif", variation="± 10 %", parametre="tel que retenu"
    )
    n = base.analyse.normatif
    if n is None or not n.ponts:
        ligne.motif = "EBITDA normatif indisponible"
        return ligne
    for signe in (-1, 1):
        ajouts = [
            Retraitement(
                exercice=p.date_cloture,
                categorie=CategorieRetraitement.AUTRE,
                niveau=NiveauRetraitement.EXPLOITATION,
                libelle="Analyse de sensibilité de l'EBITDA",
                montant=p.ebitda_normatif.valeur * PAS_EBITDA * signe,
                justification="analyse de sensibilité (non enregistrée)",
            )
            for p in n.ponts
            if p.ebitda_normatif.valeur is not None
        ]
        variante = dossier.model_copy(update={"retraitements": [*dossier.retraitements, *ajouts]})
        v = _centrale(evaluer_dossier(variante, parametres))
        if signe < 0:
            ligne.valeur_moins = v
        else:
            ligne.valeur_plus = v
    return ligne


def sensibilite(dossier: Dossier, parametres: JeuParametres) -> Sensibilite:
    base = evaluer_dossier(dossier, parametres)
    resultat = Sensibilite(reference=_centrale(base))
    if resultat.reference is None:
        return resultat
    hyp = hypotheses_effectives(parametres, dossier)
    contexte = base.synthese.contexte
    # (id, libellé, pas, variante, valeur de référence, exprimé en points de pourcentage)
    tests: list[tuple[str, str, Decimal, Variante, Decimal | None, bool]] = [
        _test(hyp, "rf_olo_10_ans", "Taux sans risque (OLO 10 ans)", "0.005"),
        _test(hyp, "prime_risque_marche", "Prime de risque du marché", "0.005"),
        _test(hyp, "prime_taille", "Prime de taille", "0.01"),
        _test(hyp, "prime_specifique", "Prime de risque spécifique", "0.01"),
        _test(hyp, "decote_illiquidite", "Décote d'illiquidité", "0.05"),
        _test(hyp, "decote_minoritaire", "Décote minoritaire", "0.05")
        if contexte == "minoritaire"
        else _test(hyp, "prime_controle", "Prime de contrôle", "0.05"),
    ]
    jours = dossier.pont_titres.jours_tresorerie_minimale
    if jours is None:
        jours = valeur(hyp, "jours_tresorerie_minimale")
    tests.append(
        ("jours_tresorerie_minimale", "Trésorerie minimale d'exploitation", Decimal(15), _jours,
         jours, False)
    )  # fmt: skip

    resultat.lignes.append(_ebitda(dossier, base, parametres))
    for id_, libelle, pas, variante, ref, points in tests:
        ligne = LigneSensibilite(
            id=id_,
            libelle=libelle,
            variation=_texte_pas(pas, points),
            parametre=None if ref is None else (_texte_points(ref) if points else f"{ref} jours"),
        )
        if ref is None:
            ligne.motif = "paramètre non renseigné"
        else:
            ligne.valeur_moins = _centrale(
                evaluer_dossier(variante(dossier, max(ref - pas, ZERO)), parametres)
            )
            ligne.valeur_plus = _centrale(evaluer_dossier(variante(dossier, ref + pas), parametres))
        resultat.lignes.append(ligne)
    for ligne in resultat.lignes:
        if ligne.valeur_moins is not None and ligne.valeur_plus is not None:
            ligne.amplitude = abs(ligne.valeur_plus - ligne.valeur_moins)
            if ligne.amplitude == 0 and ligne.motif is None:
                ligne.motif = "sans effet sur les méthodes retenues"
    resultat.lignes.sort(key=lambda lg: -(lg.amplitude or ZERO))
    return resultat

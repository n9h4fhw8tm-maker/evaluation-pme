"""Normalisation pluriannuelle : agrégats normatifs retenus (moyenne pondérée), fonction pure.

Méthode (pratique courante des rapports d'évaluation de PME : années de référence pondérées, par
exemple 1 / 2 / 3 sur les trois derniers exercices ; colonne « normalisé » = moyenne pondérée
ligne à ligne, colonne « manuel » = valeur fixée par l'analyste) :

    Poids effectifs : poids saisis par exercice (0 = exclu), ramenés à une somme de 100 % ;
        à défaut, 1 / 2 / 3 sur les trois derniers exercices (renormalisés s'il y en a moins).
    Base recommandée (processus OPTIVY, étape 9) : EBITDA normatif des années de référence
        stable (écart maximal à la moyenne ≤ `seuil_stabilite_ebitda`) → moyenne simple ;
        tendance continue (hausse ou baisse chaque année) → moyenne pondérée (poids croissants) ;
        résultats irréguliers → moyenne pondérée (lissage, poids sur le récent). Proposition
        justifiée, appliquée seulement par l'analyste.
    Agrégats saisissables (chiffre d'affaires, activité, EBITDA normatif, amortissements normatifs,
        résultat financier normatif, investissements, variation du BFR) :
        retenu = valeur saisie par l'analyste (justifiée) sinon Σ poids × valeur ÷ Σ poids des
        exercices où la valeur est connue (poids d'un exercice sans valeur réparti, signalé).
    Agrégats dérivés (cohérents entre eux, jamais moyennés séparément) :
        EBIT normatif          = EBITDA − amortissements
        Résultat avant impôt   = EBIT + résultat financier
        Impôt normatif         = ISOC (taux du dossier) sur (résultat avant impôt − moyenne
                                 pondérée des ajustements sans impact fiscal), nul si négatif
        Résultat net normatif  = résultat avant impôt − impôt
        FCF normatif           = EBITDA − ISOC sur EBIT − investissements − variation du BFR
Interprétation : niveau de performance récurrent « soutenable » servant de base aux méthodes
(DCF, multiples, rendement, capacité de reprise) quand la base d'évaluation est la moyenne
pondérée (décision utilisateur du 01/12/2026 : défaut).
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.comptes import Calcul, ComptesExercice
from app.core.decimal_utils import ZERO
from app.core.types import Alerte, Modele, MontantOpt, NiveauAlerte, Taux, TauxOpt
from app.models.dossier import (
    AGREGATS_SAISISSABLES,
    POIDS_REFERENCE_DEFAUT,
    ParametresNormalisation,
    ValeurRetenue,
)
from app.ratios.agregats import calculer_agregats
from app.retraitements.normalisation import PontExercice, TauxImpot, impot

LIBELLES = {
    "chiffre_affaires": "Chiffre d'affaires",
    "activite": "Activité (CA ou marge brute)",
    "ebitda": "EBITDA normatif",
    "amortissements": "Amortissements normatifs",
    "ebit": "EBIT normatif",
    "resultat_financier": "Résultat financier normatif",
    "resultat_avant_impot": "Résultat avant impôt normatif",
    "impot": "Impôt normatif",
    "resultat_net": "Résultat net normatif",
    "capex": "Investissements",
    "variation_bfr": "Variation du BFR",
    "fcf": "Flux de trésorerie disponible normatif",
}
ORDRE = list(LIBELLES)


class LigneNormalisee(Modele):
    cle: str
    libelle: str
    valeurs: dict[str, MontantOpt] = Field(default_factory=dict)  # date ISO → valeur normative
    moyenne: Calcul
    manuelle: ValeurRetenue | None = None
    retenue: Calcul
    saisissable: bool
    derivee: bool


class LigneMoyenne(Modele):
    """Ligne du pont (montant comptable ou ajustement) et sa moyenne pondérée, pour affichage."""

    cle: str  # « ebitda_comptable », « amortissements_comptables », « niveau|libellé »
    libelle: str
    niveau: str | None = None
    automatique: bool = False
    valeurs: dict[str, MontantOpt] = Field(default_factory=dict)
    moyenne: Calcul


class RecommandationBase(Modele):
    """Base d'EBITDA recommandée pour les méthodes de rendement, avec sa justification."""

    methode: Literal["moyenne_simple", "moyenne_ponderee"]
    justification: str
    #: écart maximal (relatif) de l'EBITDA normatif d'une année de référence à leur moyenne
    ecart_max: TauxOpt = None
    seuil: Taux
    #: la pondération en vigueur correspond déjà à la recommandation
    appliquee: bool


class NormalisationRetenue(Modele):
    poids: dict[str, Taux] = Field(default_factory=dict)  # date ISO → poids (somme = 1)
    poids_par_defaut: bool = True
    base_evaluation: str = "moyenne_ponderee"
    base_multiples: str = "dernier_exercice"
    recommandation: RecommandationBase | None = None
    lignes: list[LigneNormalisee] = Field(default_factory=list)
    detail: list[LigneMoyenne] = Field(default_factory=list)
    alertes: list[Alerte] = Field(default_factory=list)

    def ligne(self, cle: str) -> LigneNormalisee | None:
        return next((lg for lg in self.lignes if lg.cle == cle), None)

    def valeur(self, cle: str) -> Decimal | None:
        lg = self.ligne(cle)
        return lg.retenue.valeur if lg else None

    def description(self) -> str:
        """« moyenne pondérée 2022 (20 %), 2023 (30 %), 2024 (50 %) »."""
        parts = [f"{d[:4]} ({texte_poids(p)})" for d, p in self.poids.items() if p > 0]
        return "moyenne pondérée " + ", ".join(parts) if parts else "moyenne pondérée"


def texte_poids(p: Decimal) -> str:
    """Poids en pourcentage, une décimale si utile (« 37,5 % », « 50 % »)."""
    v = (p * 100).quantize(Decimal("0.1"))
    texte = f"{v:.0f}" if v == v.to_integral_value() else f"{v:f}".replace(".", ",")
    return f"{texte}\u00a0%"


def poids_effectifs(
    dates: Sequence[str], parametres: ParametresNormalisation
) -> tuple[dict[str, Decimal], bool, list[Alerte]]:
    """Poids par exercice (somme 1), indicateur « par défaut » et alertes."""
    alertes: list[Alerte] = []
    saisis = {d.isoformat(): p for d, p in parametres.poids.items()}
    bruts = {d: saisis.get(d, ZERO) for d in dates} if saisis else {}
    par_defaut = not saisis or sum(bruts.values(), ZERO) == 0
    if saisis and par_defaut:
        alertes.append(
            Alerte(
                code="poids_nuls",
                niveau=NiveauAlerte.ATTENTION,
                message="Aucun exercice de référence pondéré : poids par défaut 1 / 2 / 3 "
                "appliqués.",
            )
        )
    if par_defaut:
        k = min(len(dates), len(POIDS_REFERENCE_DEFAUT))
        defaut = POIDS_REFERENCE_DEFAUT[len(POIDS_REFERENCE_DEFAUT) - k :]
        bruts = dict.fromkeys(dates, ZERO) | dict(zip(dates[len(dates) - k :], defaut, strict=True))
    total = sum(bruts.values(), ZERO)
    if total == 0:
        return {}, par_defaut, alertes
    return {d: p / total for d, p in bruts.items()}, par_defaut, alertes


def _moyenne(valeurs: dict[str, MontantOpt], poids: dict[str, Decimal]) -> Calcul:
    retenues = {d: v for d, v in valeurs.items() if v is not None and poids.get(d, ZERO) > 0}
    manquants = [d[:4] for d, v in valeurs.items() if v is None and poids.get(d, ZERO) > 0]
    total = sum((poids[d] for d in retenues), ZERO)
    notes = (
        [f"exercice(s) {', '.join(manquants)} sans valeur : poids réparti sur les autres"]
        if manquants
        else []
    )
    return Calcul(
        valeur=sum((v * poids[d] for d, v in retenues.items()), ZERO) / total if total else None,
        formule="Σ (poids × valeur normative de l'exercice) ÷ Σ poids",
        entrees={f"{d[:4]} (poids {texte_poids(poids[d])})": v for d, v in retenues.items()},
        notes=notes,
    )


def _sous(a: Decimal | None, b: Decimal | None) -> Decimal | None:
    return None if a is None or b is None else a - b


def _par_exercice(
    exercices: Sequence[ComptesExercice], ponts: Sequence[PontExercice]
) -> dict[str, dict[str, MontantOpt]]:
    valeurs: dict[str, dict[str, MontantOpt]] = {c: {} for c in [*ORDRE, "non_fiscal"]}
    for ce, p in zip(exercices, ponts, strict=True):
        d = ce.date.isoformat()
        a = calculer_agregats(ce)
        base = p.impot_normatif.entrees.get("base_imposable")
        rai = p.resultat_avant_impot_normatif.valeur
        for cle, v in (
            ("chiffre_affaires", a["chiffre_affaires"].valeur),
            ("activite", a["base_activite"].valeur),
            ("ebitda", p.ebitda_normatif.valeur),
            ("amortissements", _sous(p.ebitda_normatif.valeur, p.ebit_normatif.valeur)),
            ("ebit", p.ebit_normatif.valeur),
            ("resultat_financier", p.resultat_financier_normatif.valeur),
            ("resultat_avant_impot", rai),
            ("impot", p.impot_normatif.valeur),
            ("resultat_net", p.resultat_net_normatif.valeur),
            ("capex", p.capex.valeur),
            ("variation_bfr", p.variation_bfr.valeur),
            ("fcf", p.fcf_normatif.valeur),
            ("non_fiscal", _sous(rai, base)),
        ):
            valeurs[cle][d] = v
    return valeurs


def _detail(ponts: Sequence[PontExercice], poids: dict[str, Decimal]) -> list[LigneMoyenne]:
    """Montants comptables et ajustements du pont par exercice, avec leur moyenne pondérée."""
    lignes: dict[str, LigneMoyenne] = {}

    def ajouter(cle: str, libelle: str, d: str, v: MontantOpt, **attributs: object) -> None:
        lg = lignes.setdefault(
            cle,
            LigneMoyenne(
                cle=cle, libelle=libelle, moyenne=Calcul(valeur=None, formule=""), **attributs
            ),
        )
        lg.valeurs[d] = v if lg.valeurs.get(d) is None else (lg.valeurs[d] or ZERO) + (v or ZERO)

    for p in ponts:
        d = p.date_cloture.isoformat()
        ajouter("ebitda_comptable", "EBITDA comptable", d, p.ebitda_comptable.valeur)
        ajouter(
            "amortissements_comptables",
            "Amortissements, réductions de valeur, provisions",
            d,
            p.amortissements_et_provisions.valeur,
        )
        ajouter(
            "resultat_financier_comptable",
            "Résultat financier récurrent (75 − 65)",
            d,
            p.resultat_financier_normatif.entrees.get("resultat_financier_recurrent"),
        )
        for ajustement in p.lignes:
            ajouter(
                f"{ajustement.niveau.value}|{ajustement.libelle}",
                ajustement.libelle,
                d,
                ajustement.montant,
                niveau=ajustement.niveau.value,
                automatique=ajustement.automatique,
            )
    dates = [p.date_cloture.isoformat() for p in ponts]
    for ligne in lignes.values():
        # exercice sans ajustement de cette ligne : 0 (et non inconnu) pour la moyenne
        if "|" in ligne.cle:
            ligne.valeurs = {d: ligne.valeurs.get(d) or ZERO for d in dates}
        ligne.moyenne = _moyenne(ligne.valeurs, poids)
    return list(lignes.values())


SEUIL_STABILITE_DEFAUT = Decimal("0.10")


def recommander_base(
    valeurs: dict[str, MontantOpt], poids: dict[str, Decimal], seuil: Decimal
) -> RecommandationBase | None:
    """Moyenne simple si l'EBITDA normatif des années de référence est stable, sinon pondérée.

    Années de référence = exercices de poids non nul dont l'EBITDA normatif est connu (au moins
    deux). Écart = max |EBITDA de l'année − moyenne| ÷ |moyenne|.
    """
    refs = sorted(d for d, p in poids.items() if p > 0 and valeurs.get(d) is not None)
    if len(refs) < 2:  # noqa: PLR2004
        return None
    serie = [valeurs[d] or ZERO for d in refs]
    moyenne = sum(serie, ZERO) / len(serie)
    egaux = len({poids[d] for d in refs}) == 1
    annees = ", ".join(d[:4] for d in refs)
    ecart = max(abs(v - moyenne) for v in serie) / abs(moyenne) if moyenne != 0 else None
    if moyenne > 0 and ecart is not None and ecart <= seuil:
        return RecommandationBase(
            methode="moyenne_simple",
            justification=f"EBITDA normatif stable sur {annees} (écart maximal à la moyenne "
            f"{texte_poids(ecart)}, seuil {texte_poids(seuil)}) : la moyenne simple suffit ; "
            "pondérer davantage une année n'apporterait pas d'information.",
            ecart_max=ecart,
            seuil=seuil,
            appliquee=egaux,
        )
    hausses = [b > a for a, b in zip(serie, serie[1:], strict=False)]
    if all(hausses) or not any(b >= a for a, b in zip(serie, serie[1:], strict=False)):
        sens = "hausse" if all(hausses) else "baisse"
        motif = (
            f"tendance continue à la {sens} sur {annees} : la moyenne pondérée (poids croissants "
            "vers le dernier exercice) reflète mieux le niveau actuel de rentabilité."
        )
    else:
        motif = (
            f"résultats irréguliers sur {annees}"
            + (f" (écart maximal à la moyenne {texte_poids(ecart)})" if ecart is not None else "")
            + " : la moyenne pondérée lisse les écarts en donnant plus de poids au récent."
        )
    return RecommandationBase(
        methode="moyenne_ponderee",
        justification=motif[0].upper() + motif[1:],
        ecart_max=ecart,
        seuil=seuil,
        appliquee=not egaux,
    )


def normalisation_retenue(
    exercices: Sequence[ComptesExercice],
    ponts: Sequence[PontExercice],
    parametres: ParametresNormalisation,
    taux: TauxImpot,
    seuil_stabilite: Decimal = SEUIL_STABILITE_DEFAUT,
) -> NormalisationRetenue:
    """Agrégats normatifs retenus ; `exercices` et `ponts` du plus ancien au plus récent."""
    dates = [ce.date.isoformat() for ce in exercices]
    poids, par_defaut, alertes = poids_effectifs(dates, parametres)
    n = NormalisationRetenue(
        poids=poids,
        poids_par_defaut=par_defaut,
        base_evaluation=parametres.base_evaluation,
        base_multiples=parametres.base_multiples,
        alertes=alertes,
    )
    if not dates:
        return n
    valeurs = _par_exercice(exercices, ponts)
    n.detail = _detail(ponts, poids)
    n.recommandation = recommander_base(valeurs["ebitda"], poids, seuil_stabilite)
    moyennes = {c: _moyenne(valeurs[c], poids) for c in valeurs}
    retenu: dict[str, Calcul] = {}
    for cle in AGREGATS_SAISISSABLES:
        manuelle = parametres.valeurs_retenues.get(cle)
        retenu[cle] = (
            Calcul(
                valeur=manuelle.valeur,
                formule="valeur fixée par l'analyste",
                notes=[manuelle.justification],
            )
            if manuelle
            else moyennes[cle]
        )

    def v(cle: str) -> Decimal | None:
        return retenu[cle].valeur

    retenu["ebit"] = Calcul(
        valeur=_sous(v("ebitda"), v("amortissements")),
        formule="EBITDA normatif retenu − amortissements normatifs retenus",
        entrees={"ebitda": v("ebitda"), "amortissements": v("amortissements")},
    )
    ebit, financier = v("ebit"), v("resultat_financier")
    rai = None if ebit is None or financier is None else ebit + financier
    retenu["resultat_avant_impot"] = Calcul(
        valeur=rai,
        formule="EBIT normatif retenu + résultat financier normatif retenu",
        entrees={"ebit": v("ebit"), "resultat_financier": v("resultat_financier")},
    )
    non_fiscal = moyennes["non_fiscal"].valeur or ZERO
    base = None if rai is None else rai - non_fiscal
    retenu["impot"] = Calcul(
        valeur=impot(base, taux),
        formule="ISOC sur (résultat avant impôt retenu − ajustements sans impact fiscal moyens)",
        entrees={"base_imposable": base, "ajustements_sans_impact_fiscal": non_fiscal},
        notes=["base négative : impôt nul"] if base is not None and base <= 0 else [],
    )
    retenu["resultat_net"] = Calcul(
        valeur=_sous(rai, v("impot")),
        formule="résultat avant impôt retenu − impôt normatif retenu",
        entrees={"resultat_avant_impot": rai, "impot": v("impot")},
    )
    impot_ebit = impot(v("ebit"), taux)
    fcf = (
        None
        if None in (v("ebitda"), impot_ebit, v("capex"), v("variation_bfr"))
        else v("ebitda") - impot_ebit - v("capex") - v("variation_bfr")  # type: ignore[operator]
    )
    retenu["fcf"] = Calcul(
        valeur=fcf,
        formule="EBITDA retenu − ISOC sur EBIT retenu − investissements retenus − variation du BFR "
        "retenue",
        entrees={
            "ebitda": v("ebitda"),
            "impot_sur_ebit": impot_ebit,
            "capex": v("capex"),
            "variation_bfr": v("variation_bfr"),
        },
    )
    for cle in ORDRE:
        n.lignes.append(
            LigneNormalisee(
                cle=cle,
                libelle=LIBELLES[cle],
                valeurs=valeurs[cle],
                moyenne=moyennes[cle],
                manuelle=parametres.valeurs_retenues.get(cle),
                retenue=retenu[cle],
                saisissable=cle in AGREGATS_SAISISSABLES,
                derivee=cle not in AGREGATS_SAISISSABLES,
            )
        )
    return n

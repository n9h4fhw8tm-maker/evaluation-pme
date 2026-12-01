"""M3 — Valeur de rendement (capitalisation du bénéfice normatif), SPEC §9.3 M3.

Formule :
    B = moyenne pondérée des résultats nets normatifs (pont de la phase 3) des exercices de la
        fenêtre ; poids paramétrables (défaut : poids égaux, décision utilisateur du 30/11/2026)
    k = OLO 10 ans + prime de risque du marché + prime de taille + prime spécifique (− g option)
    V = B ÷ k ; fourchette : B ÷ (k + écart) et B ÷ (k − écart), écart paramétrable (1 point)
Codes BNB : via le pont normatif (9901, 630, 631/4, 635/8, 75, 65, 76A/B, 66A/B, ISOC normatif).
Interprétation : valeur d'une société dont la rentabilité passée est représentative du futur.
Seuils : B ≤ 0 → méthode inapplicable ; ROE comparé à k (ROE > k : création de valeur).
Source : SPEC §9.3 M3 (formule de praticiens, sans bêta).
"""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import NiveauAlerte, Taux
from app.methodes.base import (
    ContexteMethode,
    Famille,
    LigneTableau,
    MethodResult,
    NiveauPertinence,
    Pertinence,
    PrerequisResult,
    RatioCle,
    Tableau,
    UniteRatio,
    parametres_types,
)
from app.methodes.communs import (
    LIEN_MARCHE,
    ZERO,
    moyenne_ponderee,
    poids_reference,
    ratio_cle,
    resultats_normatifs,
)
from app.methodes.cout_capital import taux_capitalisation
from app.methodes.registry import register
from app.models.dossier import ProfilSociete

SEUIL_INSTABILITE = Decimal("0.5")  # coefficient de variation des résultats


class ParametresM3(BaseModel):
    model_config = ConfigDict(extra="forbid")

    poids_exercices: dict[str, Taux] = Field(default_factory=dict)  # date ISO → poids
    deduire_croissance: bool = False
    ecart_fourchette_k: Taux = Decimal("0.01")


def _serie(ctx: ContexteMethode) -> list[tuple[str, Decimal | None]]:
    return resultats_normatifs(ctx)


def _ratio_serie(ctx: ContexteMethode, ident: str) -> Decimal | None:
    serie = next((s for s in ctx.analyse.ratios if s.id == ident), None)
    if serie is None or not serie.valeurs:
        return None
    return serie.valeurs[-1].calcul.valeur


@register
class ValeurRendement:
    id: ClassVar[str] = "M3"
    nom: ClassVar[str] = "Valeur de rendement"
    famille: ClassVar[Famille] = "rendement"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = (
        "Bénéfice net normatif moyen capitalisé au taux OLO + primes de risque."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM3

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        manquants = []
        if not _serie(ctx):
            manquants.append("comptes annuels à importer (pont normatif)")
        if ctx.hypothese("rf_olo_10_ans") is None:
            manquants.append("taux sans risque (OLO 10 ans) à la date d'évaluation")
        return PrerequisResult(
            disponible=not manquants,
            donnees_manquantes=manquants,
            lien_champ=LIEN_MARCHE if manquants else None,
        )

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        profil = ctx.dossier.contexte.profil
        resultats = [v for _, v in _serie(ctx) if v is not None]
        if resultats and sum(resultats, ZERO) <= 0:
            return Pertinence(
                niveau=NiveauPertinence.DECONSEILLEE,
                raison="Résultats normatifs nuls ou négatifs : rien à capitaliser.",
            )
        if profil in (ProfilSociete.CROISSANCE, ProfilSociete.DIFFICULTE):
            return Pertinence(
                niveau=NiveauPertinence.DECONSEILLEE,
                raison="Croissance ou difficulté : la rentabilité passée n'est pas représentative.",
            )
        cv = _ratio_serie(ctx, "cv_resultats")
        if cv is not None and cv > SEUIL_INSTABILITE:
            return Pertinence(
                niveau=NiveauPertinence.POSSIBLE,
                raison="Résultats instables (coefficient de variation > 0,5) : moyenne fragile.",
            )
        return Pertinence(
            niveau=NiveauPertinence.RECOMMANDEE,
            raison="Résultats positifs et stables : la capitalisation est représentative.",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM3()  # poids vides : années de référence du dossier (page Retraitements)

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM3)
        serie = _serie(ctx)
        poids = prm.poids_exercices or poids_reference(ctx)
        origine = (
            "saisis dans la méthode" if prm.poids_exercices else "années de référence du dossier"
        )
        paires = [(v, poids.get(d, ZERO)) for d, v in serie]
        b = moyenne_ponderee(paires)
        resultat.etape(
            "benefice_normatif",
            "Bénéfice net normatif moyen pondéré",
            b,
            "Σ (résultat net normatif × poids) ÷ Σ poids",
            [f"poids {origine}"] + [f"{d} : poids {poids.get(d, ZERO):.2f}" for d, _ in serie],
            codes=dict(serie),
        )
        k_calc = taux_capitalisation(ctx, deduire_croissance=prm.deduire_croissance)
        k = resultat.etape(
            "taux",
            "Taux de capitalisation k",
            k_calc.valeur,
            k_calc.formule,
            k_calc.notes,
            unite=UniteRatio.POURCENTAGE,
            codes=k_calc.entrees,
        )
        e = prm.ecart_fourchette_k
        if b is None or k is None:
            return
        if b <= 0:
            resultat.alerter(
                "benefice_negatif",
                NiveauAlerte.CRITIQUE,
                "Bénéfice normatif moyen nul ou négatif : valeur de rendement non significative.",
            )
            return
        if k <= 0:
            resultat.alerter("taux_negatif", NiveauAlerte.CRITIQUE, "Taux k nul ou négatif.")
            return
        resultat.centrale = resultat.etape(
            "valeur", "Valeur de rendement", b / k, "B ÷ k", B=b, k=k
        )
        resultat.basse = b / (k + e)
        resultat.haute = b / (k - e) if k - e > 0 else None
        resultat.etape(
            "fourchette",
            "Fourchette (k ± écart)",
            resultat.haute,
            "basse : B ÷ (k + écart) ; haute : B ÷ (k − écart)",
            basse=resultat.basse,
            ecart=e,
        )
        resultat.tableaux.append(
            Tableau(
                id="benefices",
                titre="Résultats nets normatifs retenus",
                colonnes=["Résultat net normatif", "Poids"],
                unites=[UniteRatio.EUROS, UniteRatio.MULTIPLE],
                lignes=[
                    LigneTableau(libelle=d, valeurs=[v, prm.poids_exercices.get(d, ZERO)])
                    for d, v in serie
                ]
                + [LigneTableau(libelle="Moyenne pondérée", valeurs=[b, None], total=True)],
            )
        )
        roe = _ratio_serie(ctx, "roe")
        roe_cle = RatioCle(
            id="roe_k",
            libelle="ROE du dernier exercice",
            valeur=roe,
            unite=UniteRatio.POURCENTAGE,
            interpretation=None
            if roe is None
            else f"{'Supérieur' if roe > k else 'Inférieur'} à k ({k:.2%}) : "
            f"{'création' if roe > k else 'destruction'} de valeur.",
        )
        rn_dernier = serie[-1][1] if serie else None
        resultat.ratios_cles += [
            roe_cle,
            RatioCle(
                id="cv_resultats",
                libelle="Stabilité des résultats (coefficient de variation)",
                valeur=_ratio_serie(ctx, "cv_resultats"),
                unite=UniteRatio.MULTIPLE,
                interpretation="Plus il est faible, plus la moyenne est représentative.",
            ),
            ratio_cle(
                "taux_distribution",
                "Taux de distribution (bénéfice distribué ÷ résultat net)",
                ctx.agregat("benefice_distribue"),
                ctx.agregat("resultat_net"),
                UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "pe_implicite",
                "P/E implicite (valeur ÷ résultat net normatif du dernier exercice)",
                resultat.centrale,
                rn_dernier,
            ),
        ]

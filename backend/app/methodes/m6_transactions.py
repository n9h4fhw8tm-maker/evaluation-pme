"""M6 — Multiples de transactions comparables, SPEC §9.3 M6.

Formule : pour chaque type de multiple retenu (EV/CA, EV/EBITDA, EV/EBIT, P/E), Q1, médiane et
Q3 des transactions saisies ou importées (date, cible, secteur, multiple, source) ; fonds propres
= multiple × indicateur normatif de la cible (− dette nette ajustée + actifs hors exploitation +
écart de BFR pour les multiples de valeur d'entreprise) ; valeur = moyenne des multiples retenus.
Pas de prime de contrôle ni de décote d'illiquidité : les prix de transaction les incluent déjà
(pas de double comptage) ; une prime de contrôle n'est jamais ajoutée sur M6 en synthèse.
Fourchette : basse = Q1, centrale = médiane, haute = Q3.
Filtre facultatif : transactions de moins de N années à la date d'évaluation.
Codes BNB : 70 (CA), pont normatif (EBITDA, EBIT, résultat net), dette nette ajustée.
Interprétation : prix effectivement payés pour le contrôle de sociétés comparables.
Seuils : au moins une transaction ; dispersion Q3 ÷ Q1 élevée → fourchette peu informative.
Source : SPEC §9.3 M6 ; décision de la phase 0 (Q6) sur la prime de contrôle.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import NiveauAlerte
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
from app.methodes.communs import UN, comptes_requis
from app.methodes.m5_comparables import evaluer_multiples
from app.methodes.multiples import DEFAUT_RETENUS, LIBELLES, TypeMultiple, cible, statistiques
from app.methodes.registry import register

SEUIL_DISPERSION = Decimal(2)  # Q3 ÷ Q1


class Transaction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date | None = None
    cible: str = Field(min_length=1)
    acquereur: str | None = None
    secteur: str | None = None
    pays: str | None = None
    type_multiple: TypeMultiple
    multiple: Decimal = Field(gt=0)
    source: str = Field(min_length=1)


class ParametresM6(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transactions: list[Transaction] = Field(default_factory=list)
    multiples_retenus: list[TypeMultiple] = Field(default_factory=lambda: list(DEFAUT_RETENUS))
    anciennete_max_annees: int | None = Field(default=None, ge=1, le=30)


@register
class TransactionsComparables:
    id: ClassVar[str] = "M6"
    nom: ClassVar[str] = "Multiples de transactions"
    famille: ClassVar[Famille] = "marche"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = (
        "Multiples de transactions comparables (prime de contrôle incluse), médiane et quartiles."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM6

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        return comptes_requis(ctx, ["10/15"])

    def verifier_parametres(self, params: BaseModel) -> list[str]:
        prm = parametres_types(params, ParametresM6)
        return [] if prm.transactions else ["aucune transaction saisie"]

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        return Pertinence(
            niveau=NiveauPertinence.POSSIBLE,
            raison="Pertinente pour une cession du contrôle si des transactions récentes et "
            "comparables sont documentées.",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM6()

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM6)
        reference = ctx.dossier.contexte.date_evaluation or (
            ctx.dernier.date if ctx.dernier else None
        )
        retenues = prm.transactions
        if prm.anciennete_max_annees and reference:
            limite = reference.replace(year=reference.year - prm.anciennete_max_annees)
            retenues = [t for t in prm.transactions if t.date is None or t.date >= limite]
            ecartees = len(prm.transactions) - len(retenues)
            if ecartees:
                resultat.alerter(
                    "transactions_anciennes",
                    NiveauAlerte.INFO,
                    f"{ecartees} transaction(s) antérieure(s) au {limite:%d/%m/%Y} écartée(s).",
                )
        multiples = {
            t: [x.multiple for x in retenues if x.type_multiple is t] for t in TypeMultiple
        }
        c = cible(ctx)
        evaluer_multiples(resultat, c, multiples, prm.multiples_retenus, UN)
        resultat.tableaux.insert(
            0,
            Tableau(
                id="transactions",
                titre="Transactions retenues",
                colonnes=["Multiple"],
                lignes=[
                    LigneTableau(
                        libelle=f"{t.cible} — {LIBELLES[t.type_multiple]}",
                        valeurs=[t.multiple],
                        detail=" · ".join(
                            x
                            for x in (
                                t.date.strftime("%d/%m/%Y") if t.date else None,
                                t.acquereur,
                                t.secteur,
                                t.pays,
                                t.source,
                            )
                            if x
                        ),
                    )
                    for t in retenues
                ],
                unite=UniteRatio.MULTIPLE,
            ),
        )
        for t in prm.multiples_retenus:
            st = statistiques(multiples[t])
            if st.q1 and st.q3:
                dispersion = st.q3 / st.q1
                resultat.ratios_cles.append(
                    RatioCle(
                        id=f"dispersion_{t.value}",
                        libelle=f"Dispersion {LIBELLES[t]} (Q3 ÷ Q1)",
                        valeur=dispersion,
                        unite=UniteRatio.MULTIPLE,
                        interpretation="Au-delà de 2×, la fourchette est peu informative.",
                    )
                )
                if dispersion > SEUIL_DISPERSION:
                    resultat.alerter(
                        f"dispersion_{t.value}",
                        NiveauAlerte.ATTENTION,
                        f"{LIBELLES[t]} très dispersés (Q3 ÷ Q1 = {dispersion:.1f}×).",
                    )
        resultat.ratios_cles += [
            RatioCle(
                id="cible_marge_ebitda",
                libelle="Marge d'EBITDA de la cible",
                valeur=c.marge_ebitda,
                unite=UniteRatio.POURCENTAGE,
            ),
            RatioCle(
                id="cible_croissance",
                libelle="Croissance de l'activité de la cible",
                valeur=c.croissance,
                unite=UniteRatio.POURCENTAGE,
            ),
        ]

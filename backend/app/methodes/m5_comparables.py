"""M5 — Multiples de sociétés cotées comparables, SPEC §9.3 M5.

Formule (par multiple retenu : EV/CA, EV/EBITDA, EV/EBIT, P/E) :
    multiple de chaque comparable = valeur d'entreprise (ou capitalisation pour P/E) ÷ indicateur,
        ou multiple saisi directement (ex. multiple sectoriel Damodaran)
    Q1, médiane, Q3 des comparables (QUARTILE.INC)
    fonds propres = multiple × indicateur normatif de la cible (− dette nette ajustée + actifs
        hors exploitation + écart de BFR pour les multiples de valeur d'entreprise)
    valeur = moyenne des multiples retenus × (1 − décote de taille) × (1 − décote d'illiquidité)
Fourchette : basse = Q1, centrale = médiane, haute = Q3.
Codes BNB : 70 (CA), pont normatif (EBITDA, EBIT, résultat net normatifs), dette nette ajustée.
Interprétation : valeur relative au marché coté ; le positionnement de la cible face aux pairs
(marge, croissance, taille, levier) justifie sa place dans la fourchette.
Seuils : au moins un comparable ; indicateur de la cible ≤ 0 → multiple non applicable.
Sources : SPEC §9.3 M5 ; décote d'illiquidité : paramètre du dossier (SPEC §13, 20 à 30 %) ;
décote de taille : saisie de l'analyste (0 % par défaut, à justifier).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import MontantOpt, NiveauAlerte, Taux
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
from app.methodes.communs import UN, ZERO, comptes_requis
from app.methodes.multiples import (
    DEFAUT_RETENUS,
    INDICATEURS,
    LIBELLES,
    Cible,
    TypeMultiple,
    cible,
    fonds_propres,
    quantile,
    statistiques,
)
from app.methodes.registry import register
from app.models.dossier import ProfilSociete

DEMI = Decimal("0.5")


class Comparable(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nom: str = Field(min_length=1)
    pays: str | None = None
    date: dt.date | None = None
    source: str = Field(min_length=1)
    valeur_entreprise: MontantOpt = None
    capitalisation: MontantOpt = None
    chiffre_affaires: MontantOpt = None
    ebitda: MontantOpt = None
    ebit: MontantOpt = None
    resultat_net: MontantOpt = None
    croissance: Taux | None = None
    dette_nette: MontantOpt = None
    # multiples saisis directement (prioritaires sur le calcul)
    ev_ca: MontantOpt = None
    ev_ebitda: MontantOpt = None
    ev_ebit: MontantOpt = None
    pe: MontantOpt = None

    def multiple(self, t: TypeMultiple) -> Decimal | None:
        direct: Decimal | None = getattr(self, t.value)
        if direct is not None:
            return direct
        numerateur = self.capitalisation if t is TypeMultiple.PE else self.valeur_entreprise
        denominateur = {
            TypeMultiple.EV_CA: self.chiffre_affaires,
            TypeMultiple.EV_EBITDA: self.ebitda,
            TypeMultiple.EV_EBIT: self.ebit,
            TypeMultiple.PE: self.resultat_net,
        }[t]
        if numerateur is None or denominateur is None or denominateur <= 0:
            return None
        return numerateur / denominateur


class ParametresM5(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comparables: list[Comparable] = Field(default_factory=list)
    multiples_retenus: list[TypeMultiple] = Field(default_factory=lambda: list(DEFAUT_RETENUS))
    decote_taille: Taux = ZERO
    decote_illiquidite: Taux | None = None  # None : paramètre du dossier
    justification_decotes: str | None = None


def evaluer_multiples(
    resultat: MethodResult,
    c: Cible,
    multiples: dict[TypeMultiple, list[Decimal]],
    retenus: list[TypeMultiple],
    facteur: Decimal,
) -> None:
    """Fourchette commune à M5 et M6 : moyenne des multiples retenus applicables."""
    lignes = []
    bornes: dict[str, list[Decimal]] = {"q1": [], "mediane": [], "q3": []}
    for t in retenus:
        st = statistiques(multiples.get(t, []))
        valeurs = {}
        motif = None
        for borne in bornes:
            v, motif = fonds_propres(t, getattr(st, borne), c)
            valeurs[borne] = v
        applicable = all(v is not None for v in valeurs.values())
        if applicable:
            for borne, v in valeurs.items():
                if v is not None:
                    bornes[borne].append(v)
        else:
            resultat.alerter(
                f"multiple_{t.value}",
                NiveauAlerte.INFO,
                f"{LIBELLES[t]} non applicable : {motif}.",
            )
        lignes.append(
            LigneTableau(
                libelle=f"{LIBELLES[t]} ({st.nombre} obs.)",
                valeurs=[st.q1, st.mediane, st.q3, c.indicateurs[t], valeurs["mediane"]],
                detail=None if applicable else motif,
            )
        )
    resultat.tableaux.append(
        Tableau(
            id="multiples",
            titre="Multiples retenus et valeur des fonds propres (avant décotes)",
            colonnes=["Q1", "Médiane", "Q3", "Indicateur de la cible", "Fonds propres (médiane)"],
            lignes=lignes,
            note=f"Indicateurs normatifs de la cible : {c.base}.",
            unites=[
                UniteRatio.MULTIPLE,
                UniteRatio.MULTIPLE,
                UniteRatio.MULTIPLE,
                UniteRatio.EUROS,
                UniteRatio.EUROS,
            ],
        )
    )
    if not bornes["mediane"]:
        resultat.alerter(
            "aucun_multiple_applicable",
            NiveauAlerte.CRITIQUE,
            "Aucun multiple retenu n'est applicable à la cible.",
        )
        return

    def moyenne(vs: list[Decimal]) -> Decimal:
        return sum(vs, ZERO) / len(vs)

    avant = moyenne(bornes["mediane"])
    resultat.etape(
        "avant_decotes",
        "Fonds propres (moyenne des multiples, médianes)",
        avant,
        "moyenne des valeurs obtenues par multiple",
        codes={f"multiple {i + 1}": v for i, v in enumerate(bornes["mediane"])},
    )
    resultat.centrale = resultat.etape(
        "valeur",
        "Valeur après décotes",
        avant * facteur,
        "fonds propres × facteur de décote",
        None,
        facteur=facteur,
    )
    resultat.basse = moyenne(bornes["q1"]) * facteur
    resultat.haute = moyenne(bornes["q3"]) * facteur


def positionnement(c: Cible, pairs: dict[str, list[Decimal]], resultat: MethodResult) -> None:
    """Ratios clés : cible face à la médiane des pairs (marge, croissance, taille, levier)."""
    cible_valeurs = {
        "marge_ebitda": (c.marge_ebitda, UniteRatio.POURCENTAGE, "Marge d'EBITDA"),
        "croissance": (c.croissance, UniteRatio.POURCENTAGE, "Croissance de l'activité"),
        "taille": (c.indicateurs[TypeMultiple.EV_CA], UniteRatio.EUROS, "Taille (CA)"),
        "levier": (c.levier, UniteRatio.MULTIPLE, "Levier (dette nette ÷ EBITDA)"),
    }
    for cle, (valeur, unite, libelle) in cible_valeurs.items():
        mediane = quantile(pairs.get(cle, []), DEMI)
        interpretation = None
        if valeur is not None and mediane is not None:
            sens = (
                "au-dessus"
                if valeur > mediane
                else "en dessous"
                if valeur < mediane
                else "au niveau"
            )
            interpretation = f"Cible {sens} de la médiane des pairs."
        resultat.ratios_cles.append(
            RatioCle(
                id=f"cible_{cle}",
                libelle=f"{libelle} — cible",
                valeur=valeur,
                unite=unite,
                interpretation=interpretation,
            )
        )
        if mediane is not None:
            resultat.ratios_cles.append(
                RatioCle(
                    id=f"pairs_{cle}",
                    libelle=f"{libelle} — médiane des pairs",
                    valeur=mediane,
                    unite=unite,
                )
            )


@register
class ComparablesCotes:
    id: ClassVar[str] = "M5"
    nom: ClassVar[str] = "Multiples de sociétés cotées"
    famille: ClassVar[Famille] = "marche"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = (
        "EV/CA, EV/EBITDA, EV/EBIT, P/E de pairs cotés (médiane et quartiles), décotes de "
        "taille et d'illiquidité."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM5

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        return comptes_requis(ctx, ["10/15"])

    def verifier_parametres(self, params: BaseModel) -> list[str]:
        prm = parametres_types(params, ParametresM5)
        return [] if prm.comparables else ["aucun comparable saisi"]

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        if ctx.dossier.contexte.profil in (ProfilSociete.DIFFICULTE, ProfilSociete.HOLDING):
            return Pertinence(
                niveau=NiveauPertinence.DECONSEILLEE,
                raison="Holding ou société en difficulté : peu de pairs cotés comparables.",
            )
        return Pertinence(
            niveau=NiveauPertinence.POSSIBLE,
            raison="Référence de marché utile si des pairs cotés réellement comparables "
            "existent (secteur, taille, géographie).",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM5()

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM5)
        c = cible(ctx)
        multiples = {
            t: [m for comp in prm.comparables if (m := comp.multiple(t)) is not None and m > 0]
            for t in TypeMultiple
        }
        illiquidite = prm.decote_illiquidite
        if illiquidite is None:
            illiquidite = ctx.hypothese("decote_illiquidite") or ZERO
        facteur = resultat.etape(
            "decotes",
            "Facteur de décote",
            (UN - prm.decote_taille) * (UN - illiquidite),
            "(1 − décote de taille) × (1 − décote d'illiquidité)",
            [prm.justification_decotes] if prm.justification_decotes else ["décotes à justifier"],
            unite=UniteRatio.POURCENTAGE,
            decote_taille=prm.decote_taille,
            decote_illiquidite=illiquidite,
        )
        evaluer_multiples(resultat, c, multiples, prm.multiples_retenus, facteur or UN)
        resultat.tableaux.insert(
            0,
            Tableau(
                id="comparables",
                titre="Comparables",
                colonnes=[LIBELLES[t] for t in TypeMultiple],
                lignes=[
                    LigneTableau(
                        libelle=comp.nom,
                        valeurs=[comp.multiple(t) for t in TypeMultiple],
                        detail=" · ".join(
                            x
                            for x in (
                                comp.pays,
                                comp.date.strftime("%d/%m/%Y") if comp.date else None,
                                comp.source,
                            )
                            if x
                        ),
                    )
                    for comp in prm.comparables
                ],
                unite=UniteRatio.MULTIPLE,
            ),
        )
        pairs: dict[str, list[Decimal]] = {
            "marge_ebitda": [],
            "croissance": [],
            "taille": [],
            "levier": [],
        }
        for comp in prm.comparables:
            if comp.ebitda is not None and comp.chiffre_affaires:
                pairs["marge_ebitda"].append(comp.ebitda / comp.chiffre_affaires)
            if comp.croissance is not None:
                pairs["croissance"].append(comp.croissance)
            if comp.chiffre_affaires is not None:
                pairs["taille"].append(comp.chiffre_affaires)
            if comp.dette_nette is not None and comp.ebitda and comp.ebitda > 0:
                pairs["levier"].append(comp.dette_nette / comp.ebitda)
        positionnement(c, pairs, resultat)
        for t, valeurs in multiples.items():
            if t in prm.multiples_retenus and 0 < len(valeurs) < 3:
                resultat.alerter(
                    f"peu_de_pairs_{t.value}",
                    NiveauAlerte.ATTENTION,
                    f"{LIBELLES[t]} : {len(valeurs)} comparable(s) seulement ({INDICATEURS[t]}).",
                )

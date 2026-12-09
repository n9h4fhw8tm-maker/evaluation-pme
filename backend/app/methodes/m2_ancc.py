"""M2 — Actif net comptable corrigé (ANCC), réévaluation poste par poste (SPEC §9.3 M2).

Formule :
    actif corrigé = Σ postes de l'actif à leur valeur corrigée (valeur comptable si non corrigée)
    passif        = 16 + 17/49 + ajustements de passif (provisions insuffisantes, dettes non
                    comptabilisées, engagements hors bilan)
    latence       = Σ plus-values × ISOC, par poste selon l'option : pleine (100 %), actualisée
                    (÷ (1 + r)^horizon), nulle (justification obligatoire). Moins-values : actif
                    d'impôt seulement si l'option « bénéfices futurs suffisants » est cochée.
    ANCC          = actif corrigé − passif − latence
Variante liquidation : chaque poste subit sa décote de vente forcée, la latence est pleine
(réalisation), puis − frais de liquidation − coûts sociaux de rupture − précompte mobilier sur
le boni (ANCC liquidatif − apport 10/11), si l'option est cochée.
Fourchette : basse / haute = valeurs basse / haute saisies par poste (à défaut, valeur corrigée).
Codes BNB : postes de l'actif 20 à 490/1 (détail 22 à 27 si publié, sinon 22/27), 16, 17/49,
10/11 (apport, variante liquidation), 10/15 et 20 (ANC de référence).
Défauts : 20 éliminé (non-valeur) ; 21 éliminé (goodwill, frais de développement), à rétablir
si une valeur cessible est démontrée (SPEC §9.3 M2).
Interprétation : valeur patrimoniale des fonds propres ; rentabilité de l'ANCC (résultat net
normatif ÷ ANCC) supérieure au coût des fonds propres → goodwill, inférieure → badwill.
Sources : SPEC §9.3 M2 ; ISOC (CIR 92 art. 215) ; précompte mobilier (CIR 92 art. 269).
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.comptes import ComptesExercice
from app.core.decimal_utils import texte_entier, texte_pourcentage
from app.core.types import Montant, MontantOpt, NiveauAlerte, Taux
from app.methodes.base import (
    ContexteMethode,
    Famille,
    LigneTableau,
    MethodResult,
    NiveauPertinence,
    Pertinence,
    PrerequisResult,
    Tableau,
    UniteRatio,
    parametres_types,
)
from app.methodes.communs import (
    LIEN_MARCHE,
    UN,
    ZERO,
    comptes_requis,
    libelle_code,
    ratio_cle,
)
from app.methodes.cout_capital import taux_capitalisation
from app.methodes.registry import register
from app.models.dossier import ProfilSociete

#: décomposition de l'actif : une rubrique est remplacée par son détail si celui-ci la retrouve
ENFANTS = {
    "20/58": ("20", "21/28", "29/58"),
    "21/28": ("21", "22/27", "28"),
    "22/27": ("22", "23", "24", "25", "26", "27"),
    "29/58": ("29", "3", "40/41", "50/53", "54/58", "490/1"),
    "40/41": ("40", "41"),
}
#: immobilisations corporelles : immobilier (22), matériel et mobilier (23 à 27)
CORPORELS = {"22/27", "22", "23", "24", "25", "26", "27"}
CIRCULANTS = {"29/58", "29", "3", "40/41", "40", "41", "50/53", "54/58", "490/1"}
SEUIL_CAPITALISTIQUE = Decimal("0.25")  # (21/28 + 3) ÷ 20/58 : en dessous, peu capitalistique


class Variante(StrEnum):
    CONTINUITE = "continuite"
    LIQUIDATION = "liquidation"


class Latence(StrEnum):
    PLEINE = "pleine"
    ACTUALISEE = "actualisee"
    NULLE = "nulle"


class Preuve(StrEnum):
    """Origine de la valeur corrigée d'un poste, de la plus à la moins probante."""

    EXPERTISE_INDEPENDANTE = "expertise_independante"
    ESTIMATION_SOCIETE = "estimation_societe"
    ESTIMATION_ANALYSTE = "estimation_analyste"


LIBELLES_PREUVE = {
    Preuve.EXPERTISE_INDEPENDANTE: "expertise indépendante",
    Preuve.ESTIMATION_SOCIETE: "estimation de la société",
    Preuve.ESTIMATION_ANALYSTE: "estimation de l'analyste",
}


class PosteActif(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    libelle: str
    valeur_corrigee: MontantOpt = None  # None : valeur comptable conservée
    valeur_basse: MontantOpt = None
    valeur_haute: MontantOpt = None
    justification: str | None = None
    latence: Latence = Latence.PLEINE
    horizon_annees: int | None = Field(default=None, ge=1, le=50)
    #: niveau de preuve de la valeur corrigée (phase 16), affiché dans le rapport
    preuve: Preuve | None = None
    decote_liquidation: Taux | None = None  # variante liquidation : décote de vente forcée

    @model_validator(mode="after")
    def _justifier(self) -> PosteActif:
        corrige = any(
            v is not None for v in (self.valeur_corrigee, self.valeur_basse, self.valeur_haute)
        )
        if (corrige or self.latence is Latence.NULLE) and not (self.justification or "").strip():
            raise ValueError(
                f"Poste {self.code} : justification obligatoire pour une valeur corrigée ou une "
                "latence fiscale nulle."
            )
        return self


class AjustementPassif(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nature: Literal["provision", "dette_non_comptabilisee", "hors_bilan", "autre"]
    libelle: str = Field(min_length=1)
    montant: Montant  # positif = augmente le passif
    justification: str = Field(min_length=1)


class ParametresM2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variante: Variante = Variante.CONTINUITE
    postes: list[PosteActif] = Field(default_factory=list)
    ajustements_passif: list[AjustementPassif] = Field(default_factory=list)
    taux_actualisation_latence: Taux | None = None  # requis si une latence est « actualisée »
    actif_impot_moins_values: bool = False  # bénéfices futurs suffisants pour imputer les pertes
    frais_liquidation: Montant = ZERO
    couts_sociaux: Montant = ZERO
    fiscalite_boni: bool = True


def _postes(d: ComptesExercice, code: str) -> list[str]:
    """Postes non nuls de l'actif, au niveau de détail le plus fin qui retrouve le total."""
    valeur = d.valeur(code)
    if not valeur:
        return []
    enfants = ENFANTS.get(code)
    if enfants:
        valeurs = [d.valeur(e) for e in enfants]
        if (
            all(v is not None for v in valeurs)
            and sum((v for v in valeurs if v is not None), ZERO) == valeur
        ):
            return [p for e in enfants for p in _postes(d, e)]
    return [code]


class _Calcul:
    """Calcul d'un scénario (basse / centrale / haute) de l'ANCC."""

    def __init__(self, ctx: ContexteMethode, p: ParametresM2, resultat: MethodResult) -> None:
        self.ctx, self.p, self.r = ctx, p, resultat
        d = ctx.dernier_requis()
        self.d = d
        self.t = ctx.hypothese("isoc_taux_normal") or Decimal("0.25")

    def valeur_poste(self, poste: PosteActif, scenario: str) -> tuple[Decimal, Decimal]:
        """(valeur comptable, valeur retenue) d'un poste pour le scénario."""
        vc = self.d.valeur(poste.code) or ZERO
        choix = {"basse": poste.valeur_basse, "haute": poste.valeur_haute}.get(scenario)
        retenue = choix if choix is not None else poste.valeur_corrigee
        v = vc if retenue is None else retenue
        if self.p.variante is Variante.LIQUIDATION:
            v = v * (UN - (poste.decote_liquidation or ZERO))
        return vc, v

    def latence(self, poste: PosteActif, plus_value: Decimal) -> tuple[Decimal, str]:
        if plus_value == 0:
            return ZERO, ""
        if plus_value < 0 and not self.p.actif_impot_moins_values:
            return ZERO, "moins-value sans actif d'impôt"
        option = Latence.PLEINE if self.p.variante is Variante.LIQUIDATION else poste.latence
        if option is Latence.NULLE:
            return ZERO, "latence nulle (actif d'exploitation durable)"
        brute = plus_value * self.t
        if option is Latence.ACTUALISEE:
            r, h = self.p.taux_actualisation_latence, poste.horizon_annees
            if r is not None and h is not None:
                return brute / (UN + r) ** h, f"latence actualisée ({h} ans)"
            return brute, "latence pleine (taux ou horizon d'actualisation manquant)"
        return brute, "latence pleine"

    def scenario(self, scenario: str) -> dict[str, Decimal]:
        actif = latence = plus_values = circulants = immobilier = ZERO
        for poste in self.p.postes:
            vc, v = self.valeur_poste(poste, scenario)
            lat, _ = self.latence(poste, v - vc)
            actif += v
            latence += lat
            plus_values += v - vc
            circulants += v if poste.code in CIRCULANTS else ZERO
            immobilier += v if poste.code == "22" else ZERO
        if self.p.variante is Variante.LIQUIDATION:
            latence = max(plus_values * self.t, ZERO)
        ajouts = sum((a.montant for a in self.p.ajustements_passif), ZERO)
        passif = (self.d.valeur("16") or ZERO) + (self.d.valeur("17/49") or ZERO) + ajouts
        ancc = actif - passif - latence
        res = {
            "actif": actif,
            "passif": passif,
            "ajouts": ajouts,
            "latence": latence,
            "plus_values": plus_values,
            "circulants": circulants,
            "immobilier": immobilier,
            "ancc_brut": ancc,
            "ancc": ancc,
        }
        if self.p.variante is Variante.LIQUIDATION:
            apres_frais = ancc - self.p.frais_liquidation - self.p.couts_sociaux
            apport = self.d.valeur("10/11") or ZERO
            boni = max(apres_frais - apport, ZERO)
            taux_pm = self.ctx.hypothese("precompte_mobilier_dividendes") or ZERO
            precompte = boni * taux_pm if self.p.fiscalite_boni else ZERO
            res |= {
                "apres_frais": apres_frais,
                "apport": apport,
                "boni": boni,
                "taux_pm": taux_pm,
                "precompte": precompte,
                "ancc": apres_frais - precompte,
            }
        return res


@register
class ActifNetCorrige:
    id: ClassVar[str] = "M2"
    nom: ClassVar[str] = "Actif net comptable corrigé (ANCC)"
    famille: ClassVar[Famille] = "patrimoniale"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = (
        "Réévaluation poste par poste du bilan (valeur vénale, latence fiscale, passifs "
        "omis). Variantes continuité d'exploitation et valeur liquidative."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM2

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        return comptes_requis(ctx, ["10/15", "20/58"])

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        profil = ctx.dossier.contexte.profil
        if profil in (ProfilSociete.HOLDING, ProfilSociete.IMMOBILIERE, ProfilSociete.DIFFICULTE):
            return Pertinence(
                niveau=NiveauPertinence.RECOMMANDEE,
                raison="Holding, société immobilière ou en difficulté : la valeur est d'abord "
                "patrimoniale.",
            )
        d = ctx.dernier
        if d is not None:
            immobilise = (d.valeur("21/28") or ZERO) + (d.valeur("3") or ZERO)
            total = d.valeur("20/58")
            if total and immobilise / total < SEUIL_CAPITALISTIQUE:
                return Pertinence(
                    niveau=NiveauPertinence.DECONSEILLEE,
                    raison="Société peu capitalistique (immobilisations et stocks < 25 % du "
                    "bilan) : l'ANCC sous-évalue ; à garder comme plancher.",
                )
        return Pertinence(
            niveau=NiveauPertinence.POSSIBLE,
            raison="Valeur patrimoniale de référence ; plancher pour une société rentable.",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        variante = Variante.LIQUIDATION if instance.endswith("liquidation") else Variante.CONTINUITE
        d = ctx.dernier
        postes: list[PosteActif] = []
        if d is not None:
            for code in _postes(d, "20/58"):
                poste = PosteActif(code=code, libelle=libelle_code(code))
                if code == "20":
                    poste = poste.model_copy(
                        update={
                            "valeur_corrigee": ZERO,
                            "justification": "Frais d'établissement : non-valeur, éliminés.",
                        }
                    )
                elif code == "21":
                    poste = poste.model_copy(
                        update={
                            "valeur_corrigee": ZERO,
                            "justification": "Éliminé par défaut (goodwill, frais de "
                            "développement) ; à rétablir pour une marque, un brevet ou une "
                            "licence de valeur cessible démontrée.",
                        }
                    )
                postes.append(poste)
        return ParametresM2(variante=variante, postes=postes)

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM2)
        calc = _Calcul(ctx, prm, resultat)
        d = calc.d
        if prm.variante is Variante.LIQUIDATION:
            resultat.nom = f"{self.nom} — valeur liquidative"
            if not any(p.decote_liquidation for p in prm.postes):
                resultat.alerter(
                    "decotes_liquidation",
                    NiveauAlerte.CRITIQUE,
                    "Variante liquidative : aucune décote de vente forcée saisie ; la valeur "
                    "liquidative est surestimée.",
                )
        if any(p.latence is Latence.ACTUALISEE for p in prm.postes) and (
            prm.taux_actualisation_latence is None
        ):
            resultat.alerter(
                "latence_actualisee",
                NiveauAlerte.ATTENTION,
                "Latence actualisée demandée sans taux d'actualisation : latence pleine appliquée.",
            )
        couverts = {p.code for p in prm.postes}
        total_postes = sum((d.valeur(c) or ZERO for c in couverts), ZERO)
        total_actif = d.valeur("20/58") or ZERO
        if total_postes != total_actif:
            resultat.alerter(
                "postes_incomplets",
                NiveauAlerte.ATTENTION,
                f"Les postes repris totalisent {total_postes} € pour un total de l'actif de "
                f"{total_actif} € : ajoutez les postes manquants.",
            )
        corporels = [
            p
            for p in prm.postes
            if p.code in CORPORELS and p.valeur_corrigee is None and (d.valeur(p.code) or ZERO) > 0
        ]
        if corporels:
            total = sum((d.valeur(p.code) or ZERO for p in corporels), ZERO)
            resultat.alerter(
                "valeurs_marche",
                NiveauAlerte.ATTENTION,
                f"Immobilisations corporelles reprises à leur valeur comptable "
                f"({', '.join(p.code for p in corporels)} : {texte_entier(total)} €) : saisissez "
                "leur valeur de marché (expertise) ou demandez un rapport au client — carte "
                "« Valeur de marché de l'immobilier et du mobilier ».",
            )

        c = calc.scenario("centrale")
        resultat.basse = calc.scenario("basse")["ancc"]
        resultat.centrale = c["ancc"]
        resultat.haute = calc.scenario("haute")["ancc"]
        notes = [f"ISOC {calc.t}"]
        resultat.etape(
            "actif_corrige", "Actif corrigé", c["actif"], "Σ postes à leur valeur corrigée"
        )
        resultat.etape(
            "passif",
            "Provisions, dettes et ajustements de passif",
            c["passif"],
            "16 + 17/49 + ajustements de passif",
            None,
            codes={"16": d.valeur("16"), "17/49": d.valeur("17/49"), "ajustements": c["ajouts"]},
        )
        resultat.etape(
            "latence", "Latence fiscale", c["latence"], "Σ plus-values × ISOC selon l'option", notes
        )
        resultat.etape(
            "ancc_brut" if prm.variante is Variante.LIQUIDATION else "ancc",
            "ANCC"
            + (" avant frais de liquidation" if prm.variante is Variante.LIQUIDATION else ""),
            c["ancc_brut"],
            "actif corrigé − passif − latence",
            actif=c["actif"],
            passif=c["passif"],
            latence=c["latence"],
        )
        if prm.variante is Variante.LIQUIDATION:
            resultat.etape(
                "boni",
                "Boni de liquidation",
                c["boni"],
                "max(ANCC − frais de liquidation − coûts sociaux − apport 10/11 ; 0)",
                frais=prm.frais_liquidation,
                couts_sociaux=prm.couts_sociaux,
                apport=c["apport"],
            )
            resultat.etape(
                "ancc",
                "Valeur liquidative nette",
                c["ancc"],
                "ANCC − frais − coûts sociaux − précompte mobilier sur le boni",
                ["précompte non appliqué"] if not prm.fiscalite_boni else [],
                precompte=c["precompte"],
                taux_precompte=c["taux_pm"],
            )

        lignes = []
        par_preuve: dict[Preuve | None, Decimal] = {}
        for poste in prm.postes:
            vc, v = calc.valeur_poste(poste, "centrale")
            lat, motif = calc.latence(poste, v - vc)
            preuve = LIBELLES_PREUVE[poste.preuve] if poste.preuve else None
            if v != vc:
                par_preuve[poste.preuve] = par_preuve.get(poste.preuve, ZERO) + (v - vc)
            lignes.append(
                LigneTableau(
                    libelle=f"{poste.code} {poste.libelle}",
                    valeurs=[vc, v, v - vc, lat],
                    detail="; ".join(
                        x
                        for x in (
                            poste.justification,
                            f"preuve : {preuve}" if preuve else None,
                            motif,
                        )
                        if x
                    )
                    or None,  # fmt: skip
                )
            )
        fragiles = {
            p: m for p, m in par_preuve.items() if p is not Preuve.EXPERTISE_INDEPENDANTE and m
        }
        if fragiles:
            total = sum(fragiles.values(), ZERO)
            detail = " ; ".join(
                f"{LIBELLES_PREUVE[p] if p else 'origine non précisée'} {texte_entier(m)} €"
                for p, m in fragiles.items()
            )
            part = f" ({texte_pourcentage(total / c['ancc'])} de l'ANCC)" if c["ancc"] > 0 else ""
            resultat.alerter(
                "preuve_reevaluations",
                NiveauAlerte.ATTENTION,
                f"Réévaluations sans expertise indépendante : {texte_entier(total)} €{part} — "
                f"{detail}. À corroborer (expertise, offres, cotes de marché) ou à justifier "
                "dans le rapport.",
            )
        for a in prm.ajustements_passif:
            lignes.append(
                LigneTableau(
                    libelle=f"Passif — {a.libelle}",
                    valeurs=[ZERO, -a.montant, -a.montant, None],
                    detail=a.justification,
                )
            )
        anc = (d.valeur("10/15") or ZERO) - (d.valeur("20") or ZERO)
        lignes.append(
            LigneTableau(
                libelle="ANC → ANCC",
                valeurs=[anc, c["ancc"], c["ancc"] - anc, c["latence"]],
                total=True,
            )
        )
        resultat.tableaux.append(
            Tableau(
                id="pont_anc_ancc",
                titre="Pont ANC → ANCC, poste par poste",
                colonnes=["Valeur comptable", "Valeur corrigée", "Écart", "Latence fiscale"],
                lignes=lignes,
            )
        )
        self._ratios(ctx, resultat, c, anc)

    def _ratios(
        self, ctx: ContexteMethode, r: MethodResult, c: dict[str, Decimal], anc: Decimal
    ) -> None:
        ancc = c["ancc"]
        d = ctx.dernier_requis()
        normatif = ctx.analyse.normatif
        rn = (
            normatif.ponts[-1].resultat_net_normatif.valeur if normatif and normatif.ponts else None
        )
        k = taux_capitalisation(ctx, deduire_croissance=False).valeur
        rent = ratio_cle(
            "rentabilite_ancc",
            "Rentabilité de l'ANCC (résultat net normatif ÷ ANCC)",
            rn,
            ancc if ancc > 0 else None,
            UniteRatio.POURCENTAGE,
        )
        if rent.valeur is not None and k is not None:
            rent.interpretation = (
                f"{'Supérieure' if rent.valeur > k else 'Inférieure'} au coût des fonds propres "
                f"({k:.2%}) : {'goodwill' if rent.valeur > k else 'badwill'}."
            )
        elif k is None:
            rent.interpretation = f"Coût des fonds propres non calculable (voir {LIEN_MARCHE})."
        plus_values_positives = max(c["plus_values"], ZERO)
        r.ratios_cles += [
            ratio_cle("ancc_anc", "ANCC ÷ ANC (ampleur de la réévaluation)", ancc, anc or None),
            ratio_cle(
                "part_plus_values",
                "Part des plus-values latentes nettes dans l'ANCC",
                c["plus_values"] - c["latence"],
                ancc or None,
                UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "latence_plus_values",
                "Latence fiscale ÷ plus-values",
                c["latence"],
                plus_values_positives or None,
                UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "immobilier_ancc",
                "Immobilier (22) ÷ ANCC",
                c["immobilier"],
                ancc or None,
                UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "solvabilite_corrigee",
                "Solvabilité corrigée (ANCC ÷ actif corrigé)",
                ancc,
                c["actif"] or None,
                UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "liquidite_corrigee",
                "Liquidité corrigée (actifs circulants corrigés ÷ 42/48)",
                c["circulants"],
                d.valeur("42/48") or None,
            ),
            rent,
        ]

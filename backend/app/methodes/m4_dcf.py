"""M4 — Actualisation des flux de trésorerie disponibles (DCF, FCFF), SPEC §9.3 M4.

Plan à 5 ans par scénario (prudent, base, optimiste), construit sur des hypothèses annuelles :
croissance de l'activité, marge d'EBITDA, amortissements, investissements (en % de l'activité)
et BFR en jours d'activité. Point de départ : activité et BFR normatif du dernier exercice.

Formules :
    EBIT  = activité × marge d'EBITDA − amortissements
    FCFF  = EBIT × (1 − t) + amortissements − investissements − ΔBFR   (impôt nul si EBIT < 0)
    Ke    = OLO 10 ans + βL × ERP + prime de taille + prime spécifique,
            βL = βU × (1 + (1 − t) × D/E)  (Hamada ; βU et D/E cible : secteur Damodaran Europe)
    WACC  = Ke × E/V + Kd × (1 − t) × D/V
    VT    = FCFF₅ × (1 + g) ÷ (WACC − g)  (Gordon, g ≤ croissance nominale de long terme),
            actualisée en fin d'année 5 ; contrôle : multiple de sortie implicite VT ÷ EBITDA₅
            comparé au multiple EV/EBITDA du secteur
    VE    = Σ FCFF actualisés (fin d'année, ou mi-année en option) + VT actualisée
    Fonds propres = VE − dette nette ajustée + actifs hors exploitation + écart de BFR normatif
Fourchette : basse = scénario prudent, centrale = base, haute = optimiste.
Codes BNB : via la phase 3 (activité 70 ou 9900, EBITDA normatif, 630/631/4/635/8, capex
8029/8169…, BFR 3 + 40 − 44 − 46 − 45, dette nette 170/4 + 42 + 43 − 50/53 − 54/58).
Alertes : VT > 75 % de la VE (paramètre), g ≥ WACC (calcul impossible).
Préremplissage (modifiable) : croissance = TCAM historique de l'activité ; marges, amortissements
et investissements = moyennes historiques normatives ; BFR = BFR normatif en jours ; scénarios
prudent / optimiste = base ∓ 2 points de croissance et de marge ; Kd = charges d'intérêts ÷
dettes financières du dernier exercice.
Sources : SPEC §9.3 M4 ; A. Damodaran, Betas by Sector et EV multiples (Europe).
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from app.core.decimal_utils import diviser
from app.core.types import Montant, NiveauAlerte, Taux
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
    LIEN_RETRAITEMENTS,
    LIEN_SECTEUR,
    UN,
    ZERO,
    agregat_normatif,
    ratio_cle,
)
from app.methodes.cout_capital import beta_reendette, cout_fonds_propres, wacc
from app.methodes.registry import register
from app.methodes.secteurs import Secteur, secteur
from app.models.dossier import ProfilSociete

ANNEES = 5
JOURS = Decimal(365)
ECART_SCENARIO = Decimal("0.02")
DEMI = Decimal("0.5")
PAS_WACC = (Decimal("-0.01"), Decimal("-0.005"), ZERO, Decimal("0.005"), Decimal("0.01"))
PAS_G = (Decimal("-0.005"), Decimal("-0.0025"), ZERO, Decimal("0.0025"), Decimal("0.005"))
PAS_PLAN = (Decimal("-0.02"), Decimal("-0.01"), ZERO, Decimal("0.01"), Decimal("0.02"))


class Scenario(StrEnum):
    PRUDENT = "prudent"
    BASE = "base"
    OPTIMISTE = "optimiste"


class Hypotheses(BaseModel):
    """Hypothèses d'une année du plan."""

    model_config = ConfigDict(extra="forbid")

    croissance: Taux
    marge_ebitda: Taux
    amortissements: Taux  # en % de l'activité
    investissements: Taux  # en % de l'activité
    bfr_jours: Montant


class ParametresM4(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: dict[Scenario, list[Hypotheses]]
    cout_dette_avant_impot: Taux | None = None  # Kd ; prérempli depuis les comptes
    beta_desendette: Taux | None = None  # surcharge du bêta sectoriel (justification)
    dette_sur_fonds_propres_cible: Taux | None = None  # surcharge de la structure sectorielle
    justification_structure: str | None = None
    croissance_terminale: Taux | None = None  # None : hypothèse du dossier
    convention_mi_annee: bool = False
    notes_prefill: list[str] = Field(default_factory=list)


class Projection(BaseModel):
    """Résultat d'un scénario."""

    lignes: dict[str, list[Decimal]]
    flux_actualises: list[Decimal]
    valeur_terminale: Decimal
    valeur_terminale_actualisee: Decimal
    valeur_entreprise: Decimal
    fonds_propres: Decimal


class _Donnees(BaseModel):
    activite: Decimal
    bfr_normatif: Decimal
    pont_fonds_propres: Decimal  # − dette nette ajustée + hors exploitation + écart de BFR
    impot: Decimal
    secteur: Secteur | None


def _moyenne(valeurs: list[Decimal | None]) -> Decimal | None:
    connues = [v for v in valeurs if v is not None]
    return sum(connues, ZERO) / len(connues) if connues else None


def _historique(ctx: ContexteMethode) -> dict[str, list[Decimal | None]]:
    n = ctx.analyse.normatif
    if n is None:
        return {}
    activites = [ctx.agregat("base_activite", i) for i in range(len(ctx.comptes))]
    serie: dict[str, list[Decimal | None]] = {
        "marge": [],
        "amortissements": [],
        "investissements": [],
    }
    for act, p in zip(activites, n.ponts, strict=True):
        a = act if act is not None and act > 0 else None
        serie["marge"].append(diviser(p.ebitda_normatif.valeur, a))
        serie["amortissements"].append(diviser(p.amortissements_et_provisions.valeur, a))
        serie["investissements"].append(diviser(p.capex.valeur, a))
    return serie


def _donnees(ctx: ContexteMethode) -> _Donnees | None:
    n = ctx.analyse.normatif
    activite, _ = agregat_normatif(ctx, "activite")
    if n is None or activite is None or activite <= 0:
        return None
    if n.bfr_normatif is None or n.bfr_normatif.valeur is None or n.dette_nette_ajustee is None:
        return None
    dna = n.dette_nette_ajustee.valeur
    if dna is None:
        return None
    hors_expl = n.total_hors_exploitation.valeur if n.total_hors_exploitation else ZERO
    ecart = n.ecart_bfr.valeur if n.ecart_bfr and n.ecart_bfr.valeur is not None else ZERO
    return _Donnees(
        activite=activite,
        bfr_normatif=n.bfr_normatif.valeur,
        pont_fonds_propres=-dna + (hors_expl or ZERO) + ecart,
        impot=ctx.hypothese("isoc_taux_normal") or Decimal("0.25"),
        secteur=secteur(ctx.dossier.contexte.secteur_reference),
    )


def projeter(
    donnees: _Donnees,
    plan: list[Hypotheses],
    taux: Decimal,
    g: Decimal,
    *,
    mi_annee: bool,
) -> Projection:
    """Projection d'un scénario au taux `taux` (WACC) et à la croissance terminale `g`."""
    lignes: dict[str, list[Decimal]] = {
        k: []
        for k in (
            "activite",
            "ebitda",
            "amortissements",
            "ebit",
            "impot",
            "investissements",
            "variation_bfr",
            "fcff",
            "facteur",
        )
    }
    activite, bfr = donnees.activite, donnees.bfr_normatif
    flux: list[Decimal] = []
    for annee, h in enumerate(plan, start=1):
        activite = activite * (UN + h.croissance)
        ebitda = activite * h.marge_ebitda
        amort = activite * h.amortissements
        ebit = ebitda - amort
        impot = max(ebit, ZERO) * donnees.impot
        capex = activite * h.investissements
        nouveau_bfr = activite * h.bfr_jours / JOURS
        delta = nouveau_bfr - bfr
        bfr = nouveau_bfr
        fcff = ebit - impot + amort - capex - delta
        periode = Decimal(annee) - (DEMI if mi_annee else ZERO)
        facteur = UN / (UN + taux) ** periode
        for k, v in (
            ("activite", activite),
            ("ebitda", ebitda),
            ("amortissements", amort),
            ("ebit", ebit),
            ("impot", impot),
            ("investissements", capex),
            ("variation_bfr", delta),
            ("fcff", fcff),
            ("facteur", facteur),
        ):
            lignes[k].append(v)
        flux.append(fcff * facteur)
    vt = lignes["fcff"][-1] * (UN + g) / (taux - g)
    vt_actualisee = vt / (UN + taux) ** len(plan)
    ve = sum(flux, ZERO) + vt_actualisee
    return Projection(
        lignes=lignes,
        flux_actualises=flux,
        valeur_terminale=vt,
        valeur_terminale_actualisee=vt_actualisee,
        valeur_entreprise=ve,
        fonds_propres=ve + donnees.pont_fonds_propres,
    )


def _decaler(plan: list[Hypotheses], croissance: Decimal, marge: Decimal) -> list[Hypotheses]:
    return [
        h.model_copy(
            update={"croissance": h.croissance + croissance, "marge_ebitda": h.marge_ebitda + marge}
        )
        for h in plan
    ]


@register
class FluxActualises:
    id: ClassVar[str] = "M4"
    nom: ClassVar[str] = "Flux de trésorerie actualisés (DCF)"
    famille: ClassVar[Famille] = "flux"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = (
        "Plan à 5 ans (trois scénarios), FCFF actualisés au WACC, valeur terminale de Gordon, "
        "passage de la valeur d'entreprise aux fonds propres."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM4

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        manquants: list[str] = []
        lien = None
        n = ctx.analyse.normatif
        if ctx.agregat("base_activite") is None:
            manquants.append("comptes annuels avec activité (70 ou 9900)")
            lien = "import"
        if n is not None and n.bfr_saisie_requise:
            manquants.append("BFR normatif à saisir (écart à l'historique)")
            lien = lien or LIEN_RETRAITEMENTS
        if ctx.hypothese("rf_olo_10_ans") is None:
            manquants.append("taux sans risque (OLO 10 ans) à la date d'évaluation")
            lien = lien or LIEN_MARCHE
        if secteur(ctx.dossier.contexte.secteur_reference) is None:
            manquants.append("secteur de référence (bêta et structure financière cible)")
            lien = lien or LIEN_SECTEUR
        return PrerequisResult(
            disponible=not manquants, donnees_manquantes=manquants, lien_champ=lien
        )

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        profil = ctx.dossier.contexte.profil
        ebitda, _ = agregat_normatif(ctx, "ebitda")
        if profil is ProfilSociete.DIFFICULTE or (ebitda is not None and ebitda <= 0):
            return Pertinence(
                niveau=NiveauPertinence.DECONSEILLEE,
                raison="EBITDA normatif négatif ou société en difficulté : flux non "
                "représentatifs d'une continuité rentable.",
            )
        if profil in (ProfilSociete.HOLDING, ProfilSociete.IMMOBILIERE):
            return Pertinence(
                niveau=NiveauPertinence.POSSIBLE,
                raison="Holding ou immobilière : la valeur patrimoniale est souvent plus "
                "pertinente que les flux d'exploitation.",
            )
        return Pertinence(
            niveau=NiveauPertinence.RECOMMANDEE,
            raison="Société opérationnelle : la valeur dépend des flux futurs.",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        notes: list[str] = []
        hist = _historique(ctx)
        tcam = next((s for s in ctx.analyse.ratios if s.id == "tcam_activite"), None)
        croissance = tcam.valeurs[-1].calcul.valeur if tcam and tcam.valeurs else None
        if croissance is None:
            notes.append("croissance historique non calculable : 0 % prérempli")
        # taux normatifs de l'année 0 : agrégats retenus (moyenne pondérée des années de
        # référence ou dernier exercice, selon la base d'évaluation du dossier)
        activite, base_normative = agregat_normatif(ctx, "activite")
        act = activite if activite is not None and activite > 0 else None
        marge = diviser(agregat_normatif(ctx, "ebitda")[0], act)
        amort = diviser(agregat_normatif(ctx, "amortissements")[0], act)
        invest = diviser(agregat_normatif(ctx, "capex")[0], act)
        if act is None:
            marge = _moyenne(hist.get("marge", []))
            amort = _moyenne(hist.get("amortissements", []))
            invest = _moyenne(hist.get("investissements", []))
        else:
            notes.append(f"marge, amortissements et investissements préremplis : {base_normative}")
        for nom, v in (
            ("marge d'EBITDA", marge),
            ("amortissements", amort),
            ("investissements", invest),
        ):
            if v is None:
                notes.append(f"{nom} historique non calculable : 0 % prérempli")
        n = ctx.analyse.normatif
        bfr = n.bfr_normatif.valeur if n and n.bfr_normatif else None
        bfr_jours = diviser(bfr, activite)
        base = Hypotheses(
            croissance=croissance or ZERO,
            marge_ebitda=marge or ZERO,
            amortissements=amort or ZERO,
            investissements=invest or ZERO,
            bfr_jours=(bfr_jours * JOURS) if bfr_jours is not None else ZERO,
        )
        plan = {
            Scenario.BASE: [base] * ANNEES,
            Scenario.PRUDENT: _decaler([base] * ANNEES, -ECART_SCENARIO, -ECART_SCENARIO),
            Scenario.OPTIMISTE: _decaler([base] * ANNEES, ECART_SCENARIO, ECART_SCENARIO),
        }
        kd = None
        interets, dettes = ctx.agregat("charges_interets"), ctx.agregat("dettes_financieres")
        if interets is not None and dettes is not None and dettes > 0 and interets > 0:
            kd = interets / dettes
        else:
            notes.append("coût de la dette non déductible des comptes : Kd à saisir")
        return ParametresM4(plan=plan, cout_dette_avant_impot=kd, notes_prefill=notes)

    def calculer(  # noqa: PLR0914, PLR0915 — calcul séquentiel commenté étape par étape
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM4)
        donnees = _donnees(ctx)
        if donnees is None:
            resultat.alerter(
                "donnees_dcf",
                NiveauAlerte.CRITIQUE,
                "Activité, BFR normatif ou dette nette ajustée indisponible (étape Retraitements).",
            )
            return
        manquants = [s for s in Scenario if len(prm.plan.get(s, [])) != ANNEES]
        if manquants:
            resultat.alerter(
                "plan_incomplet",
                NiveauAlerte.CRITIQUE,
                f"Plan incomplet ({', '.join(manquants)}) : {ANNEES} années attendues.",
            )
            return
        t = donnees.impot
        s = donnees.secteur
        # Coût du capital : secteur de référence, éventuellement surchargé par l'analyste
        surcharges = {
            k: v
            for k, v in (
                ("beta_desendette_hors_tresorerie", prm.beta_desendette),
                ("dette_sur_fonds_propres", prm.dette_sur_fonds_propres_cible),
            )
            if v is not None
        }
        s_eff = (s or Secteur(secteur="saisi par l'analyste")).model_copy(update=surcharges)
        bl = beta_reendette(s_eff, t)
        if surcharges:
            bl.notes.append(
                f"surcharge de l'analyste : {prm.justification_structure or 'à justifier'}"
            )
            if not (prm.justification_structure or "").strip():
                resultat.alerter(
                    "surcharge_non_justifiee",
                    NiveauAlerte.ATTENTION,
                    "Bêta ou structure financière cible modifiés sans justification.",
                )
        resultat.etape(
            "beta",
            "Bêta réendetté βL",
            bl.valeur,
            bl.formule,
            bl.notes,
            unite=UniteRatio.MULTIPLE,
            codes=bl.entrees,
        )
        ke_c = cout_fonds_propres(ctx, bl.valeur)
        ke = resultat.etape(
            "ke",
            "Coût des fonds propres Ke",
            ke_c.valeur,
            ke_c.formule,
            None,
            unite=UniteRatio.POURCENTAGE,
            codes=ke_c.entrees,
        )
        kd = prm.cout_dette_avant_impot
        if kd is None and (defaut := ctx.hypothese("taux_credit_entreprises")):
            kd = defaut
            resultat.etape(
                "kd",
                "Coût de la dette (Kd)",
                defaut,
                "coût du crédit aux entreprises (paramètre taux_credit_entreprises, BCE)",
                unite=UniteRatio.POURCENTAGE,
            )
        if kd is None:
            resultat.alerter(
                "kd_manquant", NiveauAlerte.CRITIQUE, "Coût de la dette (Kd) à saisir."
            )
            return
        w_c = wacc(ke, kd, t, s_eff.dette_sur_fonds_propres)
        taux = resultat.etape(
            "wacc",
            "Coût moyen pondéré du capital (WACC)",
            w_c.valeur,
            w_c.formule,
            None,
            unite=UniteRatio.POURCENTAGE,
            codes=w_c.entrees,
        )
        g = prm.croissance_terminale
        if g is None:
            g = ctx.hypothese("croissance_terminale") or ZERO
        if taux is None:
            return
        if g >= taux:
            resultat.alerter(
                "g_superieur_wacc",
                NiveauAlerte.CRITIQUE,
                f"Croissance terminale ({g:.2%}) ≥ WACC ({taux:.2%}) : valeur terminale infinie.",
            )
            return

        proj = {
            sc: projeter(donnees, prm.plan[sc], taux, g, mi_annee=prm.convention_mi_annee)
            for sc in Scenario
        }
        base = proj[Scenario.BASE]
        resultat.basse = proj[Scenario.PRUDENT].fonds_propres
        resultat.centrale = base.fonds_propres
        resultat.haute = proj[Scenario.OPTIMISTE].fonds_propres
        resultat.etape(
            "valeur_terminale",
            "Valeur terminale (scénario base)",
            base.valeur_terminale,
            "FCFF₅ × (1 + g) ÷ (WACC − g)",
            ["actualisée en fin d'année 5"],
            FCFF_5=base.lignes["fcff"][-1],
            g=g,
            WACC=taux,
        )
        resultat.etape(
            "valeur_entreprise",
            "Valeur d'entreprise (scénario base)",
            base.valeur_entreprise,
            "Σ FCFF actualisés + VT actualisée",
            ["convention de mi-année"] if prm.convention_mi_annee else [],
            flux_actualises=sum(base.flux_actualises, ZERO),
            VT_actualisee=base.valeur_terminale_actualisee,
        )
        n = ctx.analyse.normatif
        resultat.etape(
            "fonds_propres",
            "Valeur des fonds propres (scénario base)",
            base.fonds_propres,
            "VE − dette nette ajustée + actifs hors exploitation + écart de BFR",
            None,
            VE=base.valeur_entreprise,
            dette_nette_ajustee=n.dette_nette_ajustee.valeur
            if n and n.dette_nette_ajustee
            else None,
            hors_exploitation=n.total_hors_exploitation.valeur
            if n and n.total_hors_exploitation
            else None,
            ecart_bfr=n.ecart_bfr.valeur if n and n.ecart_bfr else None,
        )
        part_vt = (
            base.valeur_terminale_actualisee / base.valeur_entreprise
            if base.valeur_entreprise > 0
            else None
        )
        seuil = ctx.hypothese("seuil_alerte_valeur_terminale") or Decimal("0.75")
        if part_vt is not None and part_vt > seuil:
            resultat.alerter(
                "valeur_terminale",
                NiveauAlerte.ATTENTION,
                f"La valeur terminale représente {part_vt:.0%} de la valeur d'entreprise "
                f"(seuil {seuil:.0%}) : la valeur repose sur l'au-delà du plan.",
            )
        if base.valeur_entreprise <= 0:
            resultat.alerter(
                "ve_negative", NiveauAlerte.CRITIQUE, "Valeur d'entreprise négative ou nulle."
            )

        self._tableaux(resultat, proj=proj, donnees=donnees, taux=taux, g=g, prm=prm)
        self._ratios(ctx, resultat, base=base, donnees=donnees, taux=taux, part_vt=part_vt, s=s)

    def _tableaux(
        self,
        r: MethodResult,
        *,
        proj: dict[Scenario, Projection],
        donnees: _Donnees,
        taux: Decimal,
        g: Decimal,
        prm: ParametresM4,
    ) -> None:
        base = proj[Scenario.BASE]
        libelles = {
            "activite": "Activité",
            "ebitda": "EBITDA",
            "amortissements": "Amortissements",
            "ebit": "EBIT",
            "impot": "Impôt sur l'EBIT",
            "investissements": "Investissements",
            "variation_bfr": "Variation du BFR",
            "fcff": "FCFF",
        }
        lignes = [
            LigneTableau(libelle=lib, valeurs=[*base.lignes[k], None], total=k == "fcff")
            for k, lib in libelles.items()
        ]
        lignes.append(
            LigneTableau(
                libelle="FCFF actualisés",
                valeurs=[*base.flux_actualises, base.valeur_terminale_actualisee],
            )
        )
        r.tableaux.append(
            Tableau(
                id="plan_base",
                titre="Plan d'affaires — scénario base",
                colonnes=[*(f"Année {i}" for i in range(1, ANNEES + 1)), "Valeur terminale"],
                lignes=lignes,
                note=f"WACC {taux:.2%}, g {g:.2%} ; année 0 : activité {donnees.activite:.0f} €, "
                f"BFR normatif {donnees.bfr_normatif:.0f} €.",
            )
        )
        r.tableaux.append(
            Tableau(
                id="scenarios",
                titre="Scénarios",
                colonnes=["Valeur d'entreprise", "Valeur terminale actualisée", "Fonds propres"],
                lignes=[
                    LigneTableau(
                        libelle=sc.value.capitalize(),
                        valeurs=[
                            p.valeur_entreprise,
                            p.valeur_terminale_actualisee,
                            p.fonds_propres,
                        ],
                        total=sc is Scenario.BASE,
                    )
                    for sc, p in proj.items()
                ],
            )
        )

        def table(
            id_: str,
            titre: str,
            *,
            lignes_pas: tuple[Decimal, ...],
            colonnes_pas: tuple[Decimal, ...],
            valeur: Callable[[Decimal, Decimal], Decimal | None],
            libelle_ligne: Callable[[Decimal], str],
            libelle_colonne: Callable[[Decimal], str],
        ) -> Tableau:
            return Tableau(
                id=id_,
                titre=titre,
                colonnes=[libelle_colonne(c) for c in colonnes_pas],
                lignes=[
                    LigneTableau(
                        libelle=libelle_ligne(lp),
                        valeurs=[valeur(lp, cp) for cp in colonnes_pas],
                        total=lp == 0,
                    )
                    for lp in lignes_pas
                ],
                note="Valeur des fonds propres, scénario base.",
            )

        def selon_taux(dw: Decimal, dg: Decimal) -> Decimal | None:
            w, gg = taux + dw, g + dg
            if gg >= w:
                return None
            return projeter(
                donnees, prm.plan[Scenario.BASE], w, gg, mi_annee=prm.convention_mi_annee
            ).fonds_propres

        def selon_plan(dc: Decimal, dm: Decimal) -> Decimal | None:
            # cellule centrale : plan base tel quel (identique au scénario base au dernier chiffre)
            plan = (
                prm.plan[Scenario.BASE]
                if dc == dm == 0
                else _decaler(prm.plan[Scenario.BASE], dc, dm)
            )
            return projeter(donnees, plan, taux, g, mi_annee=prm.convention_mi_annee).fonds_propres

        r.tableaux.append(
            table(
                "sensibilite_wacc_g",
                "Sensibilité WACC × croissance terminale",
                lignes_pas=PAS_WACC,
                colonnes_pas=PAS_G,
                valeur=selon_taux,
                libelle_ligne=lambda d: f"WACC {taux + d:.2%}",
                libelle_colonne=lambda d: f"g {g + d:.2%}",
            )
        )
        r.tableaux.append(
            table(
                "sensibilite_croissance_marge",
                "Sensibilité croissance × marge d'EBITDA (écarts au plan base)",
                lignes_pas=PAS_PLAN,
                colonnes_pas=PAS_PLAN,
                valeur=selon_plan,
                libelle_ligne=lambda d: f"croissance {d:+.0%}",
                libelle_colonne=lambda d: f"marge {d:+.0%}",
            )
        )

    def _ratios(
        self,
        ctx: ContexteMethode,
        r: MethodResult,
        *,
        base: Projection,
        donnees: _Donnees,
        taux: Decimal,
        part_vt: Decimal | None,
        s: Secteur | None,
    ) -> None:
        roce = next((x for x in ctx.analyse.ratios if x.id == "roce"), None)
        roce_v = roce.valeurs[-1].calcul.valeur if roce and roce.valeurs else None
        ebitda0, _ = agregat_normatif(ctx, "ebitda")
        sortie = diviser(base.valeur_terminale, base.lignes["ebitda"][-1])
        r.ratios_cles += [
            RatioCle(
                id="roce_wacc",
                libelle="ROCE du dernier exercice",
                valeur=roce_v,
                unite=UniteRatio.POURCENTAGE,
                interpretation=None
                if roce_v is None
                else f"{'Supérieur' if roce_v > taux else 'Inférieur'} au WACC ({taux:.2%}) : "
                f"{'création' if roce_v > taux else 'destruction'} de valeur.",
            ),
            ratio_cle(
                "fcf_ebitda",
                "FCFF ÷ EBITDA (année 1)",
                base.lignes["fcff"][0],
                base.lignes["ebitda"][0],
                UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "capex_amortissements",
                "Investissements ÷ amortissements (année 1)",
                base.lignes["investissements"][0],
                base.lignes["amortissements"][0],
            ),
            RatioCle(
                id="part_valeur_terminale",
                libelle="Part de la valeur terminale dans la VE",
                valeur=part_vt,
                unite=UniteRatio.POURCENTAGE,
            ),
            ratio_cle(
                "ev_ebitda",
                "VE ÷ EBITDA normatif du dernier exercice",
                base.valeur_entreprise,
                ebitda0,
            ),
            RatioCle(
                id="multiple_sortie",
                libelle="Multiple de sortie implicite (VT ÷ EBITDA₅)",
                valeur=sortie,
                unite=UniteRatio.MULTIPLE,
                interpretation=None
                if s is None or s.ev_ebitda is None
                else f"Multiple EV/EBITDA du secteur « {s.secteur} » (Damodaran Europe) : "
                f"{s.ev_ebitda:.1f}×.",
            ),
        ]
        r.ratios_cles.append(
            ratio_cle(
                "bfr_jours",
                "BFR normatif en jours d'activité (année 0)",
                donnees.bfr_normatif * JOURS,
                donnees.activite,
                UniteRatio.JOURS,
            )
        )

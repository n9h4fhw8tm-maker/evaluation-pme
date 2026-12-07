"""M11 — Valeur fiscale forfaitaire des actions non cotées (art. 102 CIR 92).

Formule (régime de taxation des plus-values sur actifs financiers, valeur d'acquisition fiscale
au 31/12/2025 des actions ou parts non cotées) :
    valeur forfaitaire = fonds propres + 4 × EBITDA du dernier exercice clôturé avant le
    01/01/2026 ; si l'EBITDA est négatif, valeur = fonds propres.
La loi retient la plus élevée de trois valeurs : (a) prix d'une cession à des tiers,
d'une constitution ou de la dernière augmentation de capital entre le 01/01/2025 et le
31/12/2025 ; (b) valeur résultant d'une formule contractuelle (convention, option de vente)
en vigueur au 01/01/2026 ; (c) la formule forfaitaire. Une évaluation par un expert
indépendant (réviseur d'entreprises ou expert-comptable certifié) peut s'y substituer, au
plus tard le 31/12/2027.

Codes BNB : 10/15 (fonds propres au bilan de clôture) ; EBITDA = 9901 + 630 + 631/4 + 635/8
(mêmes rubriques que l'agrégat de la phase 3, mais montants publiés **non annualisés** et
**non normalisés** : la loi vise les comptes de l'exercice tels quels).
Interprétation : valeur fiscale de référence, pas une valeur économique ; à ne pas pondérer
dans la synthèse. Avertissements calculés sur les comptes publiés : EBITDA négatif ou faible,
société déficitaire ou en croissance, holding / patrimoniale, exercice décalé ou de durée
irrégulière, fonds propres négatifs.
Seuils : `seuil_piste_ecart` (chute de l'EBITDA), `seuil_piste_croissance` (croissance de
l'activité), `seuil_art102_patrimonial` (part des actifs patrimoniaux 22 + 28 dans 20/58).
Sources : art. 102 CIR 92 ; circulaire 2026/C/74 du 22/07/2026 (§§ 158 à 162) ; IRE,
« Impôt des plus-values sur actifs financiers — méthodes de valorisation des actifs
financiers non cotés : enseignements issus des travaux préparatoires » ; OECCBB (critiques de
la formule) ; note technique IRE-ITAA. Hypothèses de l'outil : docs/PHASE11_DECISIONS.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from statistics import median
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from app.core.comptes import ComptesExercice
from app.core.decimal_utils import texte_entier, texte_pourcentage
from app.core.types import Montant, NiveauAlerte
from app.methodes.base import (
    ContexteMethode,
    Famille,
    MethodResult,
    NiveauPertinence,
    Pertinence,
    PrerequisResult,
    UniteRatio,
    parametres_types,
)
from app.methodes.communs import LIEN_IMPORT, ZERO, ratio_cle
from app.methodes.registry import register
from app.models.dossier import Exercice, ProfilSociete
from app.retraitements.hypotheses import valeur as valeur_hypothese

#: date de référence légale : dernier exercice clôturé avant le 01/01/2026
DATE_REFERENCE = date(2026, 1, 1)
MULTIPLE_EBITDA = Decimal(4)
CODES_EBITDA = ("9901", "630", "631/4", "635/8")
SEUIL_PATRIMONIAL_DEFAUT = Decimal("0.5")
SOURCE = "art. 102 CIR 92 ; circulaire 2026/C/74 (§§ 158-162)"
LIBELLES_MOIS = (
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
    "octobre", "novembre", "décembre",
)  # fmt: skip


class ParametresM11(BaseModel):
    """Montants pour 100 % des actions ; vides : non applicables (ou EBITDA comptable)."""

    model_config = ConfigDict(extra="forbid")

    #: EBITDA au sens de l'art. 275⁹, § 2, al. 3 CIR 92 s'il diffère de l'EBITDA comptable
    ebitda_fiscal: Montant | None = None
    #: fonds propres retenus s'ils diffèrent de la rubrique 10/15 du bilan publié
    fonds_propres: Montant | None = None
    #: (a) prix de cession à des tiers / constitution / augmentation de capital en 2025
    valeur_transaction_2025: Montant | None = None
    #: (b) valeur issue d'une formule contractuelle en vigueur au 01/01/2026
    valeur_formule_contractuelle: Montant | None = None


def exercice_reference(ctx: ContexteMethode) -> Exercice | None:
    """Dernier exercice du dossier clôturé avant le 01/01/2026 (toute date de clôture)."""
    candidats = [e for e in ctx.dossier.exercices if e.date_cloture < DATE_REFERENCE]
    return max(candidats, key=lambda e: e.date_cloture, default=None)


def comptes_publies(ex: Exercice) -> ComptesExercice:
    """Comptes de l'exercice sans annualisation (le texte légal vise l'exercice tel quel)."""
    return ComptesExercice(ex.model_copy(update={"duree_mois": 12}))


def ebitda_publie(ce: ComptesExercice) -> Decimal | None:
    """9901 + 630 + 631/4 + 635/8 de l'exercice (inconnu si une rubrique l'est)."""
    return ce.somme([(1, c) for c in CODES_EBITDA]).valeur


@dataclass
class Avertissement:
    code: str
    niveau: NiveauAlerte
    message: str


TITRES = {
    "art102_ebitda_negatif": "EBITDA négatif",
    "art102_ebitda_faible": "EBITDA faible par rapport aux exercices précédents",
    "art102_deficitaire": "exercice déficitaire",
    "art102_croissance": "entreprise en croissance",
    "art102_patrimoniale": "société patrimoniale ou holding",
    "art102_exercice_decale": "exercice décalé (clôture hors 31/12)",
    "art102_duree_irreguliere": "exercice de durée irrégulière",
    "art102_exercice_2025_absent": "aucun exercice clôturé en 2025 dans le dossier",
    "art102_fonds_propres_negatifs": "fonds propres négatifs",
}


@dataclass
class Diagnostic:
    """Limites de la formule constatées sur les comptes publiés (sélection et calcul)."""

    avertissements: list[Avertissement] = field(default_factory=list)

    def ajouter(self, code: str, niveau: NiveauAlerte, message: str) -> None:
        self.avertissements.append(Avertissement(code, niveau, message))

    @property
    def codes(self) -> list[str]:
        return [a.code for a in self.avertissements]


def _precedents(ctx: ContexteMethode, ex: Exercice) -> list[Exercice]:
    return sorted(
        (e for e in ctx.dossier.exercices if e.date_cloture < ex.date_cloture),
        key=lambda e: e.date_cloture,
    )


def diagnostiquer(  # noqa: PLR0912, PLR0915 — une règle par limite documentée
    ctx: ContexteMethode, ex: Exercice, ebitda: Decimal | None, fonds_propres: Decimal | None
) -> Diagnostic:
    """Avertissements « limites de la formule » à partir des comptes publiés."""
    diag = Diagnostic()
    ce = comptes_publies(ex)
    seuil_ecart = valeur_hypothese(ctx.hypotheses, "seuil_piste_ecart") or Decimal("0.5")
    seuil_croissance = valeur_hypothese(ctx.hypotheses, "seuil_piste_croissance") or Decimal("0.25")
    profil = ctx.dossier.contexte.profil
    cloture = ex.date_cloture

    # 1. Entreprises déficitaires ou en croissance : EBITDA négatif, faible ou en chute
    if ebitda is not None and ebitda < 0:
        diag.ajouter(
            "art102_ebitda_negatif",
            NiveauAlerte.ATTENTION,
            f"EBITDA négatif ({texte_entier(ebitda)} €) : la formule se réduit aux fonds "
            "propres et ignore toute valeur de rentabilité future (start-up, société en phase "
            "d'investissement). Une évaluation par un expert indépendant peut être plus "
            "représentative.",
        )
    elif ebitda is not None:
        anciens = [
            v for e in _precedents(ctx, ex) if (v := ebitda_publie(comptes_publies(e))) is not None
        ]
        if len(anciens) >= 2:  # noqa: PLR2004 — médiane d'au moins deux exercices
            ref = median(anciens)
            if ref > 0 and ebitda < ref * (1 - seuil_ecart):
                diag.ajouter(
                    "art102_ebitda_faible",
                    NiveauAlerte.ATTENTION,
                    f"EBITDA de l'exercice clôturé le {cloture:%d/%m/%Y} "
                    f"({texte_entier(ebitda)} €) inférieur de plus de "
                    f"{texte_pourcentage(seuil_ecart)} à la médiane des exercices précédents "
                    f"({texte_entier(ref)} €) : une année faible (investissement, élément "
                    "ponctuel) écrase la valeur forfaitaire.",
                )
    resultat = ce.valeur("9904")
    if resultat is not None and resultat < 0:
        diag.ajouter(
            "art102_deficitaire",
            NiveauAlerte.ATTENTION,
            f"Exercice déficitaire (résultat 9904 : {texte_entier(resultat)} €) : la formule "
            "est pénalisante pour une société déficitaire ou en démarrage.",
        )
    croissance = None
    precedents = _precedents(ctx, ex)
    if precedents:
        actuel = ce.valeur("9900")
        avant = comptes_publies(precedents[-1]).valeur("9900")
        if actuel is not None and avant is not None and avant > 0:
            croissance = actuel / avant - 1
    if profil is ProfilSociete.CROISSANCE or (
        croissance is not None and croissance > seuil_croissance
    ):
        motif = (
            f"marge brute (9900) en hausse de {texte_pourcentage(croissance)} sur l'exercice"
            if croissance is not None and croissance > seuil_croissance
            else "profil « croissance » du dossier"
        )
        diag.ajouter(
            "art102_croissance",
            NiveauAlerte.ATTENTION,
            f"Entreprise en croissance ({motif}) : la formule ne retient qu'un exercice "
            "historique et aucune perspective ; la valeur forfaitaire peut être très "
            "inférieure à la valeur économique.",
        )

    # 2. Sociétés patrimoniales ou holdings : peu d'EBITDA opérationnel
    seuil_patri = (
        valeur_hypothese(ctx.hypotheses, "seuil_art102_patrimonial") or SEUIL_PATRIMONIAL_DEFAUT
    )
    total = ce.valeur("20/58")
    patrimoine = [ce.valeur("22"), ce.valeur("28")]
    part = None
    if total and total > 0 and all(v is not None for v in patrimoine):
        part = sum((v for v in patrimoine if v is not None), ZERO) / total
    produits_financiers = ce.valeur("75")
    motifs: list[str] = []
    if profil in (ProfilSociete.HOLDING, ProfilSociete.IMMOBILIERE):
        nom = "holding" if profil is ProfilSociete.HOLDING else "société immobilière"
        motifs.append(f"profil « {nom} » du dossier")
    if part is not None and part > seuil_patri:
        motifs.append(
            f"terrains et constructions (22) et immobilisations financières (28) = "
            f"{texte_pourcentage(part)} du total de l'actif"
        )
    if (
        produits_financiers is not None
        and ebitda is not None
        and produits_financiers > 0
        and produits_financiers > abs(ebitda)
    ):
        motifs.append(
            f"produits financiers (75 : {texte_entier(produits_financiers)} €) supérieurs à "
            "l'EBITDA (dividendes et intérêts hors formule)"
        )
    if motifs:
        diag.ajouter(
            "art102_patrimoniale",
            NiveauAlerte.ATTENTION,
            "Société patrimoniale ou holding (" + " ; ".join(motifs) + ") : l'EBITDA "
            "opérationnel est faible et la formule ne réévalue ni les immeubles ni les "
            "participations ; elle peut être pénalisante par rapport à la valeur réelle des "
            "actifs.",
        )

    # 3. Exercice décalé ou de durée irrégulière
    if (cloture.month, cloture.day) != (12, 31):
        mois_suivant = cloture.month % 12 + 1
        if cloture.year == DATE_REFERENCE.year - 1:
            periode = (
                f"du 1er {LIBELLES_MOIS[mois_suivant - 1]} au 31 décembre {DATE_REFERENCE.year - 1}"
            )
        else:
            periode = f"postérieurs au {cloture:%d/%m/%Y}"
        diag.ajouter(
            "art102_exercice_decale",
            NiveauAlerte.ATTENTION,
            f"Exercice décalé (clôture au {cloture:%d/%m/%Y}) : les résultats {periode} ne "
            "sont pas pris en compte par la formule forfaitaire.",
        )
    if ex.duree_mois != 12:  # noqa: PLR2004 — exercice de 12 mois
        diag.ajouter(
            "art102_duree_irreguliere",
            NiveauAlerte.ATTENTION,
            f"Exercice de {ex.duree_mois} mois : la formule retient l'EBITDA de l'exercice "
            "tel quel, sans le ramener à 12 mois.",
        )
    if cloture.year < DATE_REFERENCE.year - 1:
        diag.ajouter(
            "art102_exercice_2025_absent",
            NiveauAlerte.ATTENTION,
            f"Le dernier exercice du dossier clôturé avant le 01/01/2026 date du "
            f"{cloture:%d/%m/%Y} : vérifier qu'aucun exercice n'a été clôturé en 2025 (dépôt à "
            "importer), sinon la valeur est calculée sur un exercice erroné.",
        )

    # 4. Fonds propres négatifs : cas non réglé par le texte
    if fonds_propres is not None and fonds_propres < 0:
        diag.ajouter(
            "art102_fonds_propres_negatifs",
            NiveauAlerte.CRITIQUE,
            "Fonds propres négatifs : le texte légal ne règle pas ce cas (valeur forfaitaire "
            "potentiellement négative) ; à examiner avec un conseiller fiscal.",
        )
    return diag


def _valeur_la_plus_elevee(
    prm: ParametresM11, forfait: Decimal | None, resultat: MethodResult
) -> Decimal | None:
    """La plus élevée de (a) transaction 2025, (b) formule contractuelle, (c) forfait."""
    candidats = {"formule forfaitaire": forfait}
    if prm.valeur_transaction_2025 is not None:
        candidats["transaction de 2025"] = prm.valeur_transaction_2025
    if prm.valeur_formule_contractuelle is not None:
        candidats["formule contractuelle"] = prm.valeur_formule_contractuelle
    if len(candidats) == 1:
        return forfait
    origine, retenue = max(candidats.items(), key=lambda kv: kv[1] or ZERO)
    return resultat.etape(
        "valeur_fiscale",
        f"Valeur d'acquisition fiscale (la plus élevée : {origine})",
        retenue,
        "max(transaction 2025, formule contractuelle, formule forfaitaire)",
        forfait=forfait,
        transaction_2025=prm.valeur_transaction_2025,
        formule_contractuelle=prm.valeur_formule_contractuelle,
    )


@register
class ValeurForfaitaireArt102:
    id: ClassVar[str] = "M11"
    nom: ClassVar[str] = "Valeur fiscale forfaitaire (art. 102 CIR 92)"
    famille: ClassVar[Famille] = "fiscale"
    dependances: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = (
        "Fonds propres + 4 × EBITDA du dernier exercice clôturé avant le 01/01/2026 (valeur "
        "d'acquisition fiscale au 31/12/2025, taxation des plus-values sur actions). Valeur "
        "fiscale de référence, pas une valeur économique."
    )
    Parametres: ClassVar[type[BaseModel]] = ParametresM11

    def prerequis(self, ctx: ContexteMethode) -> PrerequisResult:
        ex = exercice_reference(ctx)
        if ex is None:
            return PrerequisResult(
                disponible=False,
                donnees_manquantes=["comptes d'un exercice clôturé avant le 01/01/2026"],
                lien_champ=LIEN_IMPORT,
            )
        ce = comptes_publies(ex)
        manquants = [c for c in ("10/15", *CODES_EBITDA) if ce.valeur(c) is None]
        if manquants:
            return PrerequisResult(
                disponible=False,
                donnees_manquantes=[
                    f"rubrique {c} de l'exercice clôturé le {ex.date_cloture:%d/%m/%Y}"
                    for c in manquants
                ],
                lien_champ="validation",
            )
        return PrerequisResult(disponible=True)

    def pertinence(self, ctx: ContexteMethode) -> Pertinence:
        base = (
            "Valeur fiscale de référence (plus-values sur actions), pas une valeur économique : "
            "à afficher sans la pondérer."
        )
        ex = exercice_reference(ctx)
        if ex is None:
            return Pertinence(niveau=NiveauPertinence.POSSIBLE, raison=base)
        ce = comptes_publies(ex)
        diag = diagnostiquer(ctx, ex, ebitda_publie(ce), ce.valeur("10/15"))
        if not diag.avertissements:
            return Pertinence(niveau=NiveauPertinence.POSSIBLE, raison=base)
        limites = " ; ".join(TITRES.get(a.code, a.code) for a in diag.avertissements)
        return Pertinence(
            niveau=NiveauPertinence.DECONSEILLEE,
            raison=f"{base} Limites constatées sur le bilan publié : {limites}.",
        )

    def parametres_defaut(self, ctx: ContexteMethode, instance: str) -> BaseModel:
        return ParametresM11()

    def calculer(
        self,
        ctx: ContexteMethode,
        params: BaseModel,
        dependances: dict[str, MethodResult],
        resultat: MethodResult,
    ) -> None:
        prm = parametres_types(params, ParametresM11)
        ex = exercice_reference(ctx)
        if ex is None:  # prérequis vérifiés par le moteur
            return
        ce = comptes_publies(ex)
        cloture = f"{ex.date_cloture:%d/%m/%Y}"

        notes_fp: list[str] = []
        fp_publie = ce.valeur("10/15", notes_fp)
        saisis = prm.fonds_propres is not None
        fp = resultat.etape(
            "fonds_propres",
            f"Fonds propres retenus (saisis ; 10/15 publié au {cloture})"
            if saisis
            else f"Fonds propres au {cloture}",
            prm.fonds_propres if saisis else fp_publie,
            "saisie de l'analyste" if saisis else "10/15",
            notes_fp,
            codes={"10/15": fp_publie},
        )

        notes_e: list[str] = ["montants publiés, non annualisés et non normalisés"]
        valeurs = {c: ce.valeur(c, notes_e) for c in CODES_EBITDA}
        e_publie = (
            None
            if any(v is None for v in valeurs.values())
            else sum((v for v in valeurs.values() if v is not None), ZERO)
        )
        e_comptable = resultat.etape(
            "ebitda_publie",
            f"EBITDA de l'exercice clôturé le {cloture}",
            e_publie,
            "9901 + 630 + 631/4 + 635/8",
            notes_e,
            codes=valeurs,
        )
        if prm.ebitda_fiscal is not None:
            ebitda = resultat.etape(
                "ebitda",
                "EBITDA retenu (art. 275⁹, § 2, al. 3 CIR 92, saisi)",
                prm.ebitda_fiscal,
                "saisie de l'analyste",
                ebitda_comptable=e_comptable,
            )
        else:
            ebitda = e_comptable
        if fp is None or ebitda is None:
            return

        if ebitda < 0:
            forfait = resultat.etape(
                "forfait",
                "Valeur forfaitaire (EBITDA négatif : fonds propres)",
                fp,
                "fonds_propres",
                ["EBITDA négatif : la valeur est égale aux fonds propres (art. 102 CIR 92)"],
                fonds_propres=fp,
                ebitda=ebitda,
            )
        else:
            forfait = resultat.etape(
                "forfait",
                "Valeur forfaitaire (formule légale)",
                fp + MULTIPLE_EBITDA * ebitda,
                "fonds_propres + 4 × ebitda",
                fonds_propres=fp,
                ebitda=ebitda,
            )

        retenue = _valeur_la_plus_elevee(prm, forfait, resultat)
        resultat.basse = resultat.centrale = resultat.haute = retenue

        for a in diagnostiquer(ctx, ex, ebitda, fp).avertissements:
            resultat.alerter(a.code, a.niveau, a.message)
        if prm.ebitda_fiscal is None:
            resultat.alerter(
                "art102_ebitda_comptable",
                NiveauAlerte.INFO,
                "EBITDA comptable publié (9901 + 630 + 631/4 + 635/8) retenu comme "
                "approximation de l'EBITDA visé à l'art. 275⁹, § 2, al. 3 CIR 92 : à confirmer "
                "ou à saisir.",
            )
        resultat.alerter(
            "art102_valeur_fiscale",
            NiveauAlerte.INFO,
            "Valeur fiscale forfaitaire (valeur d'acquisition au 31/12/2025 pour l'impôt sur "
            "les plus-values), pas une valeur économique : elle ignore l'endettement net, les "
            "perspectives et toute décote d'illiquidité. Le contribuable peut lui préférer une "
            "évaluation par un réviseur d'entreprises ou un expert-comptable certifié "
            f"indépendants, au plus tard le 31/12/2027 ({SOURCE}).",
        )
        resultat.ratios_cles += [
            ratio_cle(
                "multiple_fonds_propres",
                "Valeur forfaitaire ÷ fonds propres",
                retenue,
                fp,
                UniteRatio.MULTIPLE,
                "Part de la valeur attribuée à l'EBITDA (1 = fonds propres seuls).",
            ),
        ]

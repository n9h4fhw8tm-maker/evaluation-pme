"""Outils partagés par les méthodes : libellés BNB, liens vers les champs, ratios clés."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from app.core.decimal_utils import diviser
from app.core.types import NiveauAlerte
from app.extraction.mapping_codes import referentiel
from app.methodes.base import (
    ContexteMethode,
    MethodResult,
    PrerequisResult,
    RatioCle,
    UniteRatio,
)

ZERO = Decimal(0)
UN = Decimal(1)

LIEN_IMPORT = "import"
LIEN_MARCHE = "methodes#parametres-marche"
LIEN_IDENTITE = "identite"
LIEN_SECTEUR = "methodes#parametres-marche"
LIEN_RETRAITEMENTS = "retraitements"


def libelle_code(code: str) -> str:
    info = referentiel().get(code)
    return info.libelle if info else code


def comptes_requis(ctx: ContexteMethode, codes: Iterable[str]) -> PrerequisResult:
    """Prérequis commun : un exercice importé dont les rubriques `codes` sont connues."""
    if ctx.dernier is None:
        return PrerequisResult(
            disponible=False,
            donnees_manquantes=["comptes annuels à importer"],
            lien_champ=LIEN_IMPORT,
        )
    manquants = [c for c in codes if ctx.dernier.valeur(c) is None]
    if manquants:
        return PrerequisResult(
            disponible=False,
            donnees_manquantes=[f"rubrique {c} du dernier exercice" for c in manquants],
            lien_champ="validation",
        )
    return PrerequisResult(disponible=True)


def ratio_cle(  # noqa: PLR0917 — (id, libellé, numérateur, dénominateur, unité, sens)
    id_: str,
    libelle: str,
    numerateur: Decimal | None,
    denominateur: Decimal | None,
    unite: UniteRatio = UniteRatio.MULTIPLE,
    interpretation: str | None = None,
) -> RatioCle:
    return RatioCle(
        id=id_,
        libelle=libelle,
        valeur=diviser(numerateur, denominateur),
        unite=unite,
        interpretation=interpretation,
    )


def moyenne_ponderee(paires: Iterable[tuple[Decimal | None, Decimal]]) -> Decimal | None:
    """Moyenne pondérée des valeurs connues (poids > 0) ; `None` si aucune."""
    retenues = [(v, p) for v, p in paires if v is not None and p > 0]
    total = sum((p for _, p in retenues), ZERO)
    if not retenues or total == 0:
        return None
    return sum((v * p for v, p in retenues), ZERO) / total


def agregat_normatif(
    ctx: ContexteMethode, cle: str, *, multiples: bool = False
) -> tuple[Decimal | None, str]:
    """Valeur de référence d'un agrégat normatif et sa description, selon la base du dossier
    (décisions utilisateur du 01/12/2026 et du 09/12/2026) :
        méthodes de rendement (défaut) : `base_evaluation` (moyenne pondérée par défaut) ;
        méthodes de multiples (`multiples=True` : comparables, transactions, capacité de
        reprise) : `base_multiples` (dernier exercice normalisé par défaut) ;
        moyenne pondérée → valeur retenue (moyenne des années de référence ou saisie) ;
        dernier exercice → valeur normative du dernier exercice.
    Clés : chiffre_affaires, activite, ebitda, amortissements, ebit, resultat_financier,
    resultat_avant_impot, impot, resultat_net, capex, variation_bfr, fcf.
    """
    n = ctx.analyse.normalisation
    if n is None:
        return None, "normalisation indisponible"
    ligne = n.ligne(cle)
    if ligne is None:
        return None, "agrégat inconnu"
    base = n.base_multiples if multiples else n.base_evaluation
    if base == "dernier_exercice":
        if not ligne.valeurs:
            return None, "aucun exercice"
        derniere = max(ligne.valeurs)
        return ligne.valeurs[derniere], f"exercice {derniere[:4]} normalisé"
    if ligne.manuelle is not None:
        return ligne.retenue.valeur, "valeur fixée par l'analyste"
    return ligne.retenue.valeur, n.description()


def poids_reference(ctx: ContexteMethode) -> dict[str, Decimal]:
    """Poids des années de référence du dossier (date ISO → poids, somme 1)."""
    n = ctx.analyse.normalisation
    return dict(n.poids) if n else {}


def resultats_normatifs(ctx: ContexteMethode) -> list[tuple[str, Decimal | None]]:
    """(date ISO, résultat net normatif) des exercices de la fenêtre (pont de la phase 3)."""
    n = ctx.analyse.normatif
    if n is None:
        return []
    return [(p.date_cloture.isoformat(), p.resultat_net_normatif.valeur) for p in n.ponts]


def combiner(*prerequis: PrerequisResult) -> PrerequisResult:
    """Prérequis d'une méthode composée : réunion des données manquantes de ses composantes."""
    manquants = list(dict.fromkeys(d for p in prerequis for d in p.donnees_manquantes))
    lien = next((p.lien_champ for p in prerequis if p.lien_champ), None)
    return PrerequisResult(disponible=not manquants, donnees_manquantes=manquants, lien_champ=lien)


def dependance(
    dependances: dict[str, MethodResult], ident: str, resultat: MethodResult
) -> MethodResult | None:
    """Résultat d'une méthode dont on dépend ; alerte si absent ou non chiffré."""
    dep = dependances.get(ident)
    if dep is None or dep.centrale is None:
        resultat.alerter(
            "dependance_non_chiffree",
            NiveauAlerte.CRITIQUE,
            f"{ident} non chiffrée : "
            + ("; ".join(a.message for a in dep.alertes) if dep else "dépendance absente"),
        )
        return None
    return dep

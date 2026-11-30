"""Contrôles de cohérence et alertes légales (SPEC §6), fonctions pures.

Références (Code des sociétés et des associations — CSA) ; libellés vérifiés sur des sources
secondaires (IRE, CNC, voir docs/PHASE3_DECISIONS.md), texte officiel à confirmer au Moniteur :
- art. 5:142 (SRL) : actif net = total de l'actif − provisions − dettes − frais d'établissement
  (et frais de R&D non amortis, non identifiables dans les comptes publiés) ; aucune distribution
  si l'actif net est ou deviendrait négatif ou inférieur aux capitaux propres indisponibles ;
- art. 5:143 (SRL) : test de liquidité (prospectif, 12 mois) — non calculable à partir des
  comptes, seulement rappelé ;
- art. 5:153 (SRL) : sonnette d'alarme si l'actif net est ou risque de devenir négatif ;
- art. 7:212 (SA) : aucune distribution si l'actif net est ou deviendrait inférieur au capital
  libéré augmenté des réserves indisponibles ;
- art. 7:228 (SA) : sonnette d'alarme si l'actif net est inférieur à la moitié du capital.
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import Field

from app.controles.identites import ResultatIdentite, verifier_exercice
from app.core.comptes import Calcul, ComptesExercice
from app.core.types import Alerte, Modele, NiveauAlerte
from app.extraction.mapping_codes import schema_depuis_code_modele
from app.models.dossier import Schema

TOLERANCE_ARRONDI = Decimal(1)
DEMI = Decimal("0.5")


class ControlesExercice(Modele):
    date_cloture: str
    identites: list[ResultatIdentite] = Field(default_factory=list)
    actif_net: Calcul | None = None
    marge_distribuable: Calcul | None = None
    variation_capitaux_propres: Calcul | None = None
    alertes: list[Alerte] = Field(default_factory=list)


def _alerte(code: str, niveau: NiveauAlerte, message: str) -> Alerte:
    return Alerte(code=code, niveau=niveau, message=message)


def avec_capital(ce: ComptesExercice) -> bool | None:
    """Forme avec capital (SA…) ou sans capital (SRL, SC), d'après le modèle de dépôt."""
    if ce.exercice.code_modele:
        s = schema_depuis_code_modele(ce.exercice.code_modele)
        if s is not None:
            return s[1]
    if ce.publie("110") or ce.publie("111"):
        return False
    if ce.publie("100") or ce.publie("10"):
        return True
    return None


def actif_net(ce: ComptesExercice) -> Calcul:
    """Actif net au sens de l'art. 5:142 CSA : 20/58 − 16 − 17/49 − 20.

    Les frais de recherche et développement non amortis ne sont pas isolés dans les comptes
    publiés : ils ne sont pas déduits (note).
    """
    c = ce.somme([(1, "20/58"), (-1, "16"), (-1, "17/49"), (-1, "20")])
    c.notes.append("frais de R&D non amortis non déduits (non identifiables)")
    return c


def controler_exercice(ce: ComptesExercice, precedent: ComptesExercice | None) -> ControlesExercice:
    r = ControlesExercice(date_cloture=ce.date.isoformat())
    valeurs = {c: v.valeur for c, v in ce.exercice.lignes.items()}
    arrondi = any((v.source.precision or 0) >= 1 for v in ce.exercice.lignes.values())
    r.identites = verifier_exercice(valeurs, ce.schema, arrondi)
    for i in r.identites:
        if not i.conforme:
            r.alertes.append(
                _alerte(
                    "identite",
                    NiveauAlerte.CRITIQUE,
                    f"{i.description} : {i.total} publié {i.valeur_publiee}, "
                    f"somme des rubriques {i.valeur_calculee}.",
                )
            )
    cp = ce.valeur("10/15")
    if cp is not None and cp < 0:
        r.alertes.append(
            _alerte(
                "capitaux_propres_negatifs",
                NiveauAlerte.CRITIQUE,
                f"Capitaux propres négatifs ({cp} €).",
            )
        )
    an = actif_net(ce)
    r.actif_net = an
    forme = avec_capital(ce)
    if an.valeur is not None:
        if forme is False:
            _controles_srl(ce, an, r)
        elif forme is True:
            _controles_sa(ce, an, r)
    if ce.schema in (Schema.ABREGE, Schema.MICRO) and ce.valeur("70") is None:
        r.alertes.append(
            _alerte(
                "ca_non_publie",
                NiveauAlerte.INFO,
                "Chiffre d'affaires non publié (mention facultative) : les ratios "
                "d'activité utilisent la marge brute (9900). Le CA peut être saisi "
                "à l'étape Validation (code 70).",
            )
        )
    if ce.exercice.duree_mois != 12:
        r.alertes.append(
            _alerte(
                "annualisation",
                NiveauAlerte.ATTENTION,
                f"Exercice de {ce.exercice.duree_mois} mois : compte de résultats "
                "annualisé dans les ratios.",
            )
        )
    if precedent is not None:
        r.variation_capitaux_propres = _variation_cp(ce, precedent, r)
    return r


def _controles_srl(ce: ComptesExercice, an: Calcul, r: ControlesExercice) -> None:
    assert an.valeur is not None  # noqa: S101
    if an.valeur < 0:
        r.alertes.append(
            _alerte(
                "sonnette_alarme_srl",
                NiveauAlerte.CRITIQUE,
                f"Actif net négatif ({an.valeur} €) : procédure de sonnette d'alarme "
                "(art. 5:153 CSA) "
                "et aucune distribution possible (art. 5:142).",
            )
        )
    indispo = ce.somme([(1, "111"), (1, "130/1")])
    marge = an.valeur - (indispo.valeur or Decimal(0))
    r.marge_distribuable = Calcul(
        valeur=marge,
        formule="actif net − (111 + 130/1)",
        entrees={"actif_net": an.valeur, **indispo.entrees},
        notes=[
            "estimation du test d'actif net (art. 5:142) ; le test de liquidité (art. 5:143) "
            "reste à établir par l'organe d'administration",
            *indispo.notes,
        ],
    )
    if marge < 0 and an.valeur >= 0:
        r.alertes.append(
            _alerte(
                "distribution_srl",
                NiveauAlerte.ATTENTION,
                "Actif net inférieur aux capitaux propres indisponibles : aucune "
                "distribution possible (art. 5:142 CSA).",
            )
        )


def _controles_sa(ce: ComptesExercice, an: Calcul, r: ControlesExercice) -> None:
    assert an.valeur is not None  # noqa: S101
    capital = ce.valeur("100") if ce.publie("100") else ce.valeur("10")
    if capital is not None and capital > 0 and an.valeur < capital * DEMI:
        r.alertes.append(
            _alerte(
                "sonnette_alarme_sa",
                NiveauAlerte.CRITIQUE,
                f"Actif net ({an.valeur} €) inférieur à la moitié du capital ({capital} €) : "
                "procédure "
                "de sonnette d'alarme (art. 7:228 CSA).",
            )
        )
    libere = ce.somme([(1, "100"), (-1, "101")]) if ce.publie("100") else ce.somme([(1, "10")])
    indispo = ce.somme([(1, "130/1")])
    seuil = (libere.valeur or Decimal(0)) + (indispo.valeur or Decimal(0))
    r.marge_distribuable = Calcul(
        valeur=an.valeur - seuil,
        formule="actif net − (capital libéré + 130/1)",
        entrees={"actif_net": an.valeur, **libere.entrees, **indispo.entrees},
        notes=[
            "estimation du test de l'art. 7:212 CSA (primes d'émission et plus-values de "
            "réévaluation non déduites)",
            *libere.notes,
            *indispo.notes,
        ],
    )
    if an.valeur < seuil:
        r.alertes.append(
            _alerte(
                "distribution_sa",
                NiveauAlerte.ATTENTION,
                "Actif net inférieur au capital libéré augmenté des réserves "
                "indisponibles : aucune distribution possible (art. 7:212 CSA).",
            )
        )


def _variation_cp(ce: ComptesExercice, prec: ComptesExercice, r: ControlesExercice) -> Calcul:
    """ΔCP attendu = 9904 − 694/7 + 794 + Δ(10/11) + Δ12 + Δ15 − Δ19 ; écart = ΔCP publié − attendu.

    Les transferts aux / prélèvements sur réserves immunisées (689 / 789) restent dans les CP.
    """
    notes: list[str] = []
    cp, cp_prec = ce.valeur("10/15", notes), prec.valeur("10/15", notes)
    flux = ce.somme([(1, "9904"), (-1, "694/7"), (1, "794")])
    deltas = Decimal(0)
    entrees = dict(flux.entrees)
    for signe, code in ((1, "10/11"), (1, "12"), (1, "15"), (-1, "19")):
        a, b = ce.valeur(code, notes), prec.valeur(code, notes)
        if a is None or b is None:
            return Calcul(valeur=None, formule="ΔCP − attendu", notes=[f"{code} inconnu"])
        deltas += signe * (a - b)
        entrees[f"Δ{code}"] = a - b
    if cp is None or cp_prec is None or flux.valeur is None:
        return Calcul(valeur=None, formule="ΔCP − attendu", notes=["données manquantes"])
    attendu = flux.valeur + deltas
    ecart = (cp - cp_prec) - attendu
    if ce.exercice.duree_mois != 12:
        notes.append("9904 annualisé : contrôle approximatif pour un exercice non annuel")
    calc = Calcul(
        valeur=ecart,
        formule="(10/15 N − 10/15 N-1) − (9904 − 694/7 + 794 + Δ10/11 + Δ12 + Δ15 − Δ19)",
        entrees={"ΔCP": cp - cp_prec, **entrees},
        notes=[*notes, *flux.notes],
    )
    if abs(ecart) > TOLERANCE_ARRONDI and ce.exercice.duree_mois == 12:
        r.alertes.append(
            _alerte(
                "variation_cp",
                NiveauAlerte.ATTENTION,
                "Variation des capitaux propres non expliquée par le résultat, les distributions "
                f"et les opérations sur l'apport : écart de {ecart} €.",
            )
        )
    return calc

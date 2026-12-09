"""Valeur de l'immeuble du dirigeant et valeur de l'ensemble cédé, fonction pure.

Formules :
    Loyer de marché annuel   = loyer saisi pour l'immeuble, sinon loyer de marché par m²
                               (`benchmark_loyer_m2`) × surface exploitée (immeuble, puis
                               questionnaire client, puis paramètre `surface_exploitee_m2`)
    Valeur par capitalisation = loyer de marché annuel ÷ taux de rendement locatif brut
    Valeur retenue           = valeur d'expertise si saisie (centrale), sinon capitalisation ;
                               fourchette = min / max des deux quand les deux existent
    Ensemble cédé            = valeur des titres évalués (synthèse) + valeur de l'immeuble,
                               borne par borne, si l'immeuble est cédé avec la société
Valeurs vénales hors frais d'acquisition (droits d'enregistrement à charge de l'acquéreur) et
hors fiscalité du vendeur. Cohérence (principe P6 du processus OPTIVY, aucun double comptage) :
l'EBITDA de la société doit supporter un loyer de marché (famille C) ; sinon une alerte le dit.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.comptes import Calcul
from app.core.types import Alerte, Modele, NiveauAlerte
from app.models.immeuble import ImmeubleDirigeant
from app.models.questionnaire import Questionnaire
from app.retraitements.hypotheses import HypotheseEffective, valeur
from app.retraitements.qoe_modele import PisteNormalisation
from app.synthese.calcul import Fourchette

PISTE_LOYER = "loyers_parties_liees"


class ValeurImmeuble(Modele):
    methode: Literal["expertise", "capitalisation", "expertise_et_capitalisation"] | None = None
    valeur: Fourchette = Field(default_factory=Fourchette)
    loyer_marche: Calcul | None = None
    etapes: list[Calcul] = Field(default_factory=list)
    cede: bool = True
    description: str | None = None
    alertes: list[Alerte] = Field(default_factory=list)


class EnsembleCede(Modele):
    """Valeur des titres évalués + valeur de l'immeuble du dirigeant cédé avec la société."""

    titres: Fourchette
    immeuble: Fourchette
    total: Fourchette


def _loyer(
    im: ImmeubleDirigeant, q: Questionnaire, hyp: dict[str, HypotheseEffective]
) -> Calcul | None:
    if im.loyer_marche_annuel is not None:
        return Calcul(
            valeur=im.loyer_marche_annuel,
            formule="loyer annuel de marché saisi pour l'immeuble",
            notes=[im.source_loyer or "source non précisée"],
        )
    par_m2 = valeur(hyp, "benchmark_loyer_m2")
    surface: Decimal | None
    if im.surface_m2 is not None:
        surface, origine = im.surface_m2, "surface saisie pour l'immeuble"
    elif q.surface_m2 is not None:
        surface, origine = q.surface_m2, "surface du questionnaire client"
    else:
        surface, origine = valeur(hyp, "surface_exploitee_m2"), "paramètre surface_exploitee_m2"
    if par_m2 is None or surface is None:
        return None
    h = hyp.get("benchmark_loyer_m2")
    return Calcul(
        valeur=par_m2 * surface,
        formule="loyer de marché par m² × surface exploitée",
        entrees={"loyer_m2": par_m2, "surface_m2": surface},
        notes=[f"loyer par m² : {h.source if h else 'paramètre'} ; {origine}"],
    )


def valoriser_immeuble(
    im: ImmeubleDirigeant,
    questionnaire: Questionnaire,
    hypotheses: dict[str, HypotheseEffective],
    pistes: list[PisteNormalisation],
) -> ValeurImmeuble | None:
    """Valeur de l'immeuble du dirigeant (None si aucun immeuble n'est déclaré)."""
    if not im.present:
        return None
    r = ValeurImmeuble(cede=im.cede_avec_la_societe, description=im.description)
    r.loyer_marche = _loyer(im, questionnaire, hypotheses)
    capitalisation: Decimal | None = None
    if r.loyer_marche is not None and r.loyer_marche.valeur is not None and im.taux_rendement:
        capitalisation = r.loyer_marche.valeur / im.taux_rendement
        r.etapes.append(
            Calcul(
                valeur=capitalisation,
                formule="loyer de marché annuel ÷ taux de rendement locatif brut",
                entrees={"loyer_marche": r.loyer_marche.valeur, "taux": im.taux_rendement},
                notes=[f"taux : {im.source_taux or 'source non précisée'}"],
            )
        )
    if im.valeur_expertise is not None:
        date_txt = f" du {im.date_expertise:%d/%m/%Y}" if im.date_expertise else ""
        r.etapes.append(
            Calcul(
                valeur=im.valeur_expertise,
                formule="valeur vénale d'expertise (hors frais d'acquisition)",
                notes=[f"{im.source_expertise or 'source non précisée'}{date_txt}"],
            )
        )
    if im.valeur_expertise is not None and capitalisation is not None:
        r.methode = "expertise_et_capitalisation"
        r.valeur = Fourchette(
            basse=min(im.valeur_expertise, capitalisation),
            centrale=im.valeur_expertise,
            haute=max(im.valeur_expertise, capitalisation),
        )
    elif im.valeur_expertise is not None or capitalisation is not None:
        v = im.valeur_expertise if im.valeur_expertise is not None else capitalisation
        r.methode = "expertise" if im.valeur_expertise is not None else "capitalisation"
        r.valeur = Fourchette(basse=v, centrale=v, haute=v)
    else:
        r.alertes.append(
            Alerte(
                code="immeuble_non_valorise",
                niveau=NiveauAlerte.ATTENTION,
                message="Immeuble du dirigeant non valorisé : saisissez une valeur d'expertise, "
                "ou le taux de rendement locatif et le loyer de marché (ou le loyer par m² et la "
                "surface).",
            )
        )
    # Cohérence : l'EBITDA de la société doit supporter un loyer de marché (P6)
    if questionnaire.locaux != "location_partie_liee":
        r.alertes.append(
            Alerte(
                code="immeuble_loyer_absent",
                niveau=NiveauAlerte.ATTENTION,
                message="L'immeuble appartient au dirigeant : la société doit supporter un loyer "
                "de marché. Indiquez au questionnaire client « locaux loués à un actionnaire, un "
                "dirigeant ou une société liée » et le loyer payé (0 s'il est mis à disposition "
                "gratuitement), puis validez le retraitement du loyer (famille C).",
            )
        )
    else:
        piste = next((p for p in pistes if p.id == PISTE_LOYER), None)
        if piste is not None and piste.statut == "a_traiter":
            r.alertes.append(
                Alerte(
                    code="immeuble_loyer_a_valider",
                    niveau=NiveauAlerte.INFO,
                    message="Retraitement du loyer payé au dirigeant (famille C) encore à "
                    "valider à l'écran Retraitements : tant qu'il ne l'est pas, l'EBITDA garde "
                    "le loyer réellement payé.",
                )
            )
    if r.loyer_marche is not None and r.loyer_marche.valeur is not None:
        r.etapes.insert(0, r.loyer_marche)
    return r


def ensemble_cede(titres: Fourchette, immeuble: ValeurImmeuble | None) -> EnsembleCede | None:
    """Titres + immeuble, borne par borne (None si l'immeuble n'est pas cédé ou pas valorisé)."""
    if immeuble is None or not immeuble.cede or immeuble.valeur.centrale is None:
        return None

    def somme(a: Decimal | None, b: Decimal | None) -> Decimal | None:
        return None if a is None or b is None else a + b

    return EnsembleCede(
        titres=titres,
        immeuble=immeuble.valeur,
        total=Fourchette(
            basse=somme(titres.basse, immeuble.valeur.basse),
            centrale=somme(titres.centrale, immeuble.valeur.centrale),
            haute=somme(titres.haute, immeuble.valeur.haute),
        ),
    )

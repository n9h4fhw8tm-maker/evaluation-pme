"""Valeur de marché des immobilisations corporelles pour la méthode patrimoniale (fonction pure).

Quand l'actif net corrigé (M2) est retenu, l'immobilier (22) et le matériel et le mobilier (23 à
27) doivent y figurer à leur valeur de marché et non à leur valeur comptable : une expertise ou
une estimation sourcée est saisie ici, ou demandée au client (questionnaire et brouillon
d'e-mail). La saisie met à jour la valeur corrigée des postes de toutes les instances de M2
(continuité et liquidation) ; la fiscalité latente sur la plus-value reste calculée par M2.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.comptes import ComptesExercice
from app.core.types import Modele, Montant, MontantOpt, TauxOpt
from app.methodes.base import ContexteMethode, parametres_types
from app.methodes.communs import libelle_code
from app.methodes.m2_ancc import LIBELLES_PREUVE, ParametresM2, PosteActif, Preuve
from app.methodes.moteur import instancier, parametres_instance
from app.models.dossier import MethodeConfig

ZERO = Decimal(0)
#: immobilier, matériel et mobilier ; « 22/27 » quand le bilan ne les détaille pas
CODES = ("22/27", "22", "23", "24", "25", "26", "27")
CATEGORIE: dict[str, Literal["immobilier", "mobilier", "mixte"]] = {
    "22/27": "mixte",
    "22": "immobilier",
}
DEMANDE = {
    "immobilier": "comptes_expertise_immobiliere",
    "mobilier": "comptes_expertise_mobilier",
    "mixte": "comptes_expertise_immobiliere",
}
PREFIXE_JUSTIFICATION = "Valeur de marché"


class LigneValeurMarche(Modele):
    code: str
    libelle: str
    categorie: Literal["immobilier", "mobilier", "mixte"]
    valeur_comptable: Montant
    #: part amortie des immobilisations corporelles (8329 ÷ 8199), même valeur pour chaque ligne
    taux_amortissement: TauxOpt = None
    valeur_marche: MontantOpt = None
    source: str | None = None
    preuve: Preuve | None = None
    #: identifiant de la demande au client (écran Import, questionnaire, brouillon d'e-mail)
    demande: str


class ValeursMarche(Modele):
    methode_patrimoniale_retenue: bool
    instances: list[str] = Field(default_factory=list)
    lignes: list[LigneValeurMarche] = Field(default_factory=list)
    plus_value: Montant = ZERO
    manquantes: int = 0


class SaisieValeurMarche(Modele):
    code: str
    valeur_marche: MontantOpt = Field(default=None, ge=0)
    source: str | None = Field(default=None, max_length=300)
    preuve: Preuve | None = None


def _m2(configs: list[MethodeConfig]) -> list[MethodeConfig]:
    return [c for c in configs if c.methode_id == "M2"]


def _source(poste: PosteActif) -> str | None:
    j = (poste.justification or "").strip()
    prefixe = f"{PREFIXE_JUSTIFICATION} : "
    return j[len(prefixe) :] if j.startswith(prefixe) else (j or None)


def valeurs_marche(
    ctx: ContexteMethode, configs: list[MethodeConfig], retenue: bool
) -> ValeursMarche:
    m2 = _m2(configs)
    d: ComptesExercice | None = ctx.dernier
    res = ValeursMarche(methode_patrimoniale_retenue=retenue, instances=[c.instance for c in m2])
    if not m2 or d is None:
        return res
    reference = next((c for c in m2 if c.instance.endswith("continuite")), m2[0])
    params = parametres_types(parametres_instance(instancier("M2"), ctx, reference), ParametresM2)
    acquisition, amorti = d.valeur("8199"), d.valeur("8329")
    taux = amorti / acquisition if acquisition and amorti is not None else None
    postes = {p.code: p for p in params.postes}
    for code in CODES:
        p = postes.get(code)
        vc = d.valeur(code) or ZERO
        if p is None and (code == "22/27" or not d.publie(code)):
            continue
        categorie = CATEGORIE.get(code, "mobilier")
        res.lignes.append(
            LigneValeurMarche(
                code=code,
                libelle=libelle_code(code),
                categorie=categorie,
                valeur_comptable=vc,
                taux_amortissement=taux,
                valeur_marche=p.valeur_corrigee if p else None,
                source=_source(p) if p and p.valeur_corrigee is not None else None,
                preuve=p.preuve if p else None,
                demande=DEMANDE[categorie],
            )
        )
    for lg in res.lignes:
        if lg.valeur_marche is None:
            res.manquantes += 1
        else:
            res.plus_value += lg.valeur_marche - lg.valeur_comptable
    return res


def appliquer(
    ctx: ContexteMethode, configs: list[MethodeConfig], saisies: list[SaisieValeurMarche]
) -> list[MethodeConfig]:
    """Configurations mises à jour : valeur corrigée, preuve et justification des postes."""
    par_code = {s.code: s for s in saisies if s.code in CODES}
    sortie: list[MethodeConfig] = []
    for c in configs:
        if c.methode_id != "M2" or not par_code:
            sortie.append(c)
            continue
        params = parametres_types(parametres_instance(instancier("M2"), ctx, c), ParametresM2)
        postes = list(params.postes)
        presents = {p.code for p in postes}
        for code in par_code:
            if code not in presents:
                postes.append(PosteActif(code=code, libelle=libelle_code(code)))
        maj: list[PosteActif] = []
        for p in postes:
            s = par_code.get(p.code)
            if s is None:
                maj.append(p)
            elif s.valeur_marche is None:
                maj.append(
                    p.model_copy(
                        update={
                            "valeur_corrigee": None,
                            "valeur_basse": None,
                            "valeur_haute": None,
                            "preuve": None,
                            "justification": None,
                        }
                    )
                )
            else:
                preuve = LIBELLES_PREUVE[s.preuve] if s.preuve else "origine non précisée"
                source = (s.source or "").strip() or preuve
                maj.append(
                    p.model_copy(
                        update={
                            "valeur_corrigee": s.valeur_marche,
                            "preuve": s.preuve,
                            "justification": f"{PREFIXE_JUSTIFICATION} : {source}",
                        }
                    )
                )
        params = params.model_copy(update={"postes": maj})
        sortie.append(c.model_copy(update={"parametres": params.model_dump(mode="json")}))
    return sortie


__all__ = [
    "LigneValeurMarche",
    "SaisieValeurMarche",
    "ValeursMarche",
    "appliquer",
    "valeurs_marche",
]

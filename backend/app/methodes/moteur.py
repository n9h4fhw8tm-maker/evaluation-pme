"""Moteur d'évaluation : calcule les instances de méthodes configurées pour un dossier.

Règles (SPEC §9.2) :
- seules les instances actives entrent dans la pondération ; leurs dépendances non actives sont
  calculées et marquées « calcul intermédiaire » (exclues de la synthèse) ;
- une instance active dont les prérequis manquent, ou dont la valeur centrale n'est pas
  calculable, est signalée et sortie de la pondération ;
- les poids sont renormalisés sur les instances actives retenues ;
- garde-fous : au moins une méthode active ; avertissement si toutes les méthodes actives
  appartiennent à la même famille ; avertissement de double pondération (M7 / M8 avec M2 / M3).
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field, ValidationError

from app.core.types import Alerte, Modele, NiveauAlerte
from app.methodes import registry
from app.methodes.base import (
    ContexteMethode,
    MethodResult,
    Pertinence,
    PrerequisResult,
    RatioCle,
    UniteRatio,
    ValuationMethod,
)
from app.methodes.presets import (
    METHODES_A_VENIR,
    Prereglage,
    configs_prereglage,
    prereglage_propose,
)
from app.models.dossier import Dossier, MethodeConfig
from app.ratios.analyse import Analyse, fenetre

ZERO = Decimal(0)
DOUBLE_PONDERATION = {"M7": ("M2", "M3"), "M8": ("M2",)}


class EntreeCatalogue(Modele):
    methode_id: str
    nom: str
    famille: str
    description: str
    dependances: list[str] = Field(default_factory=list)
    implementee: bool = True
    phase: int | None = None  # phase de livraison pour une méthode à venir
    prerequis: PrerequisResult | None = None
    pertinence: Pertinence | None = None
    parametres_defaut: dict[str, object] = Field(default_factory=dict)


class Evaluation(Modele):
    catalogue: list[EntreeCatalogue]
    configs: list[MethodeConfig]
    configs_enregistrees: bool  # False : proposition du préréglage, non encore sauvegardée
    prereglage: Prereglage | None
    prereglage_propose: Prereglage
    resultats: list[MethodResult]
    alertes: list[Alerte] = Field(default_factory=list)


def contexte(dossier: Dossier, analyse: Analyse) -> ContexteMethode:
    return ContexteMethode(dossier=dossier, analyse=analyse, comptes=tuple(fenetre(dossier)))


def instancier(identifiant: str) -> ValuationMethod:
    return registry.obtenir(identifiant)()


def parametres_instance(
    methode: ValuationMethod, ctx: ContexteMethode, config: MethodeConfig
) -> BaseModel:
    """Paramètres enregistrés, complétés par les valeurs par défaut (champs ajoutés depuis)."""
    defaut = methode.parametres_defaut(ctx, config.instance)
    if not config.parametres:
        return defaut
    return methode.Parametres.model_validate(
        {**defaut.model_dump(mode="json"), **config.parametres}
    )


def message_validation(e: ValidationError) -> str:
    """Erreurs de validation des paramètres, lisibles (« postes.0 : justification… »)."""
    return "; ".join(f"{'.'.join(map(str, x['loc']))} : {x['msg']}" for x in e.errors())


def parametres_manquants(methode: ValuationMethod, params: BaseModel) -> list[str]:
    """Prérequis portant sur les paramètres (ex. « aucun comparable saisi » pour M5)."""
    verifier = getattr(methode, "verifier_parametres", None)
    return list(verifier(params)) if verifier is not None else []


def _resultat_vide(methode: ValuationMethod, config: MethodeConfig) -> MethodResult:
    return MethodResult(
        instance=config.instance,
        methode_id=methode.id,
        nom=methode.nom,
        famille=methode.famille,
        active=config.active,
        poids=config.poids,
    )


def calculer_instance(
    ctx: ContexteMethode,
    config: MethodeConfig,
    dependances: dict[str, MethodResult],
) -> MethodResult:
    methode = instancier(config.methode_id)
    resultat = _resultat_vide(methode, config)
    prerequis = methode.prerequis(ctx)
    if not prerequis.disponible:
        resultat.alerter(
            "prerequis_manquants",
            NiveauAlerte.CRITIQUE,
            "Données manquantes : " + " ; ".join(prerequis.donnees_manquantes),
        )
        return resultat
    try:
        params = parametres_instance(methode, ctx, config)
    except ValidationError as e:
        resultat.alerter("parametres_invalides", NiveauAlerte.CRITIQUE, message_validation(e))
        return resultat
    manquants = parametres_manquants(methode, params)
    if manquants:
        resultat.alerter(
            "prerequis_manquants",
            NiveauAlerte.CRITIQUE,
            "Données manquantes : " + " ; ".join(manquants),
        )
        return resultat
    methode.calculer(ctx, params, dependances, resultat)
    _ordonner_fourchette(resultat)
    return resultat


def _ordonner_fourchette(r: MethodResult) -> None:
    """Basse = minimum, haute = maximum : une sensibilité peut jouer en sens inverse (ex. M8
    avec un superprofit négatif, où un taux plus élevé réduit le badwill)."""
    if r.basse is not None and r.haute is not None and r.basse > r.haute:
        r.basse, r.haute = r.haute, r.basse


def _instance_dependance(dep: str, configs: list[MethodeConfig]) -> MethodeConfig:
    """Instance servant de dépendance : l'active de cette méthode (continuité de préférence)."""
    candidates = [c for c in configs if c.methode_id == dep]
    actives = [c for c in candidates if c.active]
    for groupe in (actives, candidates):
        prefere = [c for c in groupe if c.instance in (dep, f"{dep}-continuite")]
        if prefere or groupe:
            return (prefere or groupe)[0]
    # même nom d'instance que les préréglages (M2 : variante de continuité)
    return MethodeConfig(instance=f"{dep}-continuite" if dep == "M2" else dep, methode_id=dep)


def _ratios_croises(resultats: list[MethodResult]) -> None:
    """P/B implicite des autres méthodes actives par rapport à l'ANC (M1) et à l'ANCC (M2)."""
    autres = [r for r in resultats if r.active and not r.intermediaire and r.centrale]
    for base in resultats:
        if base.methode_id not in {"M1", "M2"} or not base.centrale or base.centrale <= 0:
            continue
        for r in autres:
            if r.instance == base.instance or r.centrale is None:
                continue
            base.ratios_cles.append(
                RatioCle(
                    id=f"pb_{r.instance}",
                    libelle=f"P/B implicite — {r.nom} ({r.instance})",
                    valeur=r.centrale / base.centrale,
                    unite=UniteRatio.MULTIPLE,
                    interpretation="> 1 : la méthode valorise un goodwill au-delà de "
                    + ("l'actif net comptable" if base.methode_id == "M1" else "l'ANCC"),
                )
            )


def evaluer(
    ctx: ContexteMethode, configs: list[MethodeConfig]
) -> tuple[list[MethodResult], list[Alerte]]:
    alertes: list[Alerte] = []
    connues = registry.methodes()
    actives = [c for c in configs if c.active and c.methode_id in connues]
    for c in configs:
        if c.active and c.methode_id not in connues:
            alertes.append(
                Alerte(
                    code="methode_indisponible",
                    niveau=NiveauAlerte.INFO,
                    message=f"{c.instance} : méthode livrée dans une phase ultérieure, ignorée.",
                )
            )
    if not actives:
        alertes.append(
            Alerte(
                code="aucune_methode",
                niveau=NiveauAlerte.CRITIQUE,
                message="Au moins une méthode doit être active.",
            )
        )
        return [], alertes

    ordre = registry.ordre_de_calcul({c.methode_id for c in actives})
    calcules: dict[str, MethodResult] = {}  # par instance
    par_methode: dict[str, MethodResult] = {}  # résultat servant de dépendance
    for mid in ordre:
        instances = [c for c in actives if c.methode_id == mid]
        if not instances:  # dépendance seulement
            instances = [_instance_dependance(mid, configs)]
        for config in instances:
            deps = {d: par_methode[d] for d in connues[mid].dependances if d in par_methode}
            r = calculer_instance(ctx, config, deps)
            r.intermediaire = not config.active
            calcules[config.instance] = r
        par_methode[mid] = calcules[_instance_dependance(mid, configs).instance]

    resultats = [calcules[c.instance] for c in actives] + [
        r for r in calcules.values() if r.intermediaire
    ]
    _ponderer(resultats, alertes)
    _garde_fous(resultats, alertes)
    _ratios_croises(resultats)
    return resultats, alertes


def _ponderer(resultats: list[MethodResult], alertes: list[Alerte]) -> None:
    retenus = [r for r in resultats if r.active and not r.intermediaire]
    for r in retenus:
        if r.centrale is None:
            r.alerter(
                "hors_ponderation",
                NiveauAlerte.ATTENTION,
                "Valeur non calculable : méthode sortie de la pondération.",
            )
    ponderes = [r for r in retenus if r.centrale is not None and (r.poids or ZERO) > 0]
    total = sum((r.poids or ZERO for r in ponderes), ZERO)
    if not ponderes and retenus:
        alertes.append(
            Alerte(
                code="aucun_poids",
                niveau=NiveauAlerte.ATTENTION,
                message="Aucune méthode active chiffrée n'a de poids : attribuez des poids.",
            )
        )
    for r in ponderes:
        r.poids_normalise = (r.poids or ZERO) / total


def _garde_fous(resultats: list[MethodResult], alertes: list[Alerte]) -> None:
    tous = [r for r in resultats if r.active and not r.intermediaire]
    # la valeur fiscale forfaitaire (M11) n'est pas une approche économique
    actives = [r for r in tous if r.famille != "fiscale"]
    familles = {r.famille for r in actives}
    if len(actives) > 1 and len(familles) == 1:
        alertes.append(
            Alerte(
                code="famille_unique",
                niveau=NiveauAlerte.ATTENTION,
                message=f"Toutes les méthodes actives sont de la famille « {familles.pop()} » : "
                "retenez au moins deux familles.",
            )
        )
    fiscales = [r.instance for r in tous if r.famille == "fiscale" and (r.poids or ZERO) > 0]
    if fiscales:
        alertes.append(
            Alerte(
                code="valeur_fiscale_ponderee",
                niveau=NiveauAlerte.ATTENTION,
                message=f"{', '.join(fiscales)} : valeur fiscale forfaitaire (art. 102 CIR 92) "
                "pondérée dans la synthèse ; c'est une valeur de référence fiscale, pas une "
                "valeur économique. Poids nul recommandé.",
            )
        )
    ids = {r.methode_id for r in actives if (r.poids or ZERO) > 0}
    for composee, bases in DOUBLE_PONDERATION.items():
        doublons = [b for b in bases if b in ids]
        if composee in ids and doublons:
            alertes.append(
                Alerte(
                    code="double_ponderation",
                    niveau=NiveauAlerte.ATTENTION,
                    message=f"{composee} intègre déjà {', '.join(doublons)} : double pondération.",
                )
            )


def _prerequis_catalogue(
    m: ValuationMethod, ctx: ContexteMethode, configs: list[MethodeConfig]
) -> PrerequisResult:
    pr = m.prerequis(ctx)
    config = next((c for c in configs if c.methode_id == m.id), None) or MethodeConfig(
        instance=m.id, methode_id=m.id
    )
    try:
        manquants = parametres_manquants(m, parametres_instance(m, ctx, config))
    except ValidationError:
        manquants = []
    if not manquants:
        return pr
    return PrerequisResult(
        disponible=False,
        donnees_manquantes=[*pr.donnees_manquantes, *manquants],
        lien_champ=pr.lien_champ or f"methodes#{config.instance}",
    )


def catalogue(
    ctx: ContexteMethode, configs: list[MethodeConfig] | None = None
) -> list[EntreeCatalogue]:
    entrees = []
    for mid, cls in sorted(registry.methodes().items(), key=lambda x: int(x[0][1:])):
        m = cls()
        entrees.append(
            EntreeCatalogue(
                methode_id=mid,
                nom=m.nom,
                famille=m.famille,
                description=m.description,
                dependances=list(m.dependances),
                prerequis=_prerequis_catalogue(m, ctx, configs or []),
                pertinence=m.pertinence(ctx),
                parametres_defaut=m.parametres_defaut(ctx, mid).model_dump(mode="json"),
            )
        )
    connues = {e.methode_id for e in entrees}
    entrees += [
        EntreeCatalogue(
            methode_id=mid, nom=nom, famille=famille, description=desc, implementee=False, phase=5
        )
        for mid, (nom, famille, desc) in METHODES_A_VENIR.items()
        if mid not in connues
    ]
    return sorted(entrees, key=lambda e: int(e.methode_id[1:]))


def completer_configs(configs: list[MethodeConfig], ctx: ContexteMethode) -> list[MethodeConfig]:
    """Ajoute, inactives et à leurs paramètres par défaut, les méthodes livrées depuis
    l'enregistrement de la sélection (ex. M5 à M10 pour un dossier créé en phase 4)."""
    presentes = {c.methode_id for c in configs}
    ajouts = []
    for mid, cls in sorted(registry.methodes().items(), key=lambda x: int(x[0][1:])):
        if mid in presentes:
            continue
        instance = f"{mid}-continuite" if mid == "M2" else mid
        ajouts.append(
            MethodeConfig(
                instance=instance,
                methode_id=mid,
                parametres=cls().parametres_defaut(ctx, instance).model_dump(mode="json"),
            )
        )
    return [*configs, *ajouts]


def evaluation_dossier(dossier: Dossier, analyse: Analyse) -> Evaluation:
    """Catalogue, configuration (enregistrée ou proposée) et résultats d'un dossier."""
    ctx = contexte(dossier, analyse)
    propose = prereglage_propose(
        dossier.contexte.profil, dossier.contexte.objet, analyse.patrimoine.detecte
    )
    enregistrees = bool(dossier.methodes)
    if enregistrees:
        configs = completer_configs(dossier.methodes, ctx)
        choisi = Prereglage(dossier.contexte.prereglage) if dossier.contexte.prereglage else None
    else:
        configs = configs_prereglage(propose, ctx)
        choisi = propose
    resultats, alertes = evaluer(ctx, configs)
    if not enregistrees:
        alertes.insert(
            0,
            Alerte(
                code="selection_proposee",
                niveau=NiveauAlerte.INFO,
                message="Sélection proposée par le préréglage, non encore enregistrée.",
            ),
        )
    return Evaluation(
        catalogue=catalogue(ctx, configs),
        configs=configs,
        configs_enregistrees=enregistrees,
        prereglage=choisi,
        prereglage_propose=propose,
        resultats=resultats,
        alertes=alertes,
    )

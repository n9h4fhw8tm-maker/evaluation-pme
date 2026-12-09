"""Cahiers de mission d'expertise préremplis (phase 17) : immobilier et matériel / mobilier.

But : obtenir d'un expert indépendant une valeur utilisable dans l'actif net comptable corrigé
(M2) et la méthode patrimoniale, c'est-à-dire datée à la date d'évaluation, sur une base de
valeur définie, par au moins deux méthodes réconciliées et avec une note de calcul vérifiable.

Le contenu (`construire_mission`, fonction pure) est indépendant du format ; `generer_docx` le
rend en Word modifiable (l'analyste complète et envoie à l'expert). Les exigences s'appuient sur
des normes publiques, citées dans le document :
- European Valuation Standards (TEGoVA, « Blue Book ») : EVS 1 valeur de marché, EVS 5 rapport ;
- International Valuation Standards (IVSC, en vigueur le 31/01/2025) : IVS 104 bases de valeur,
  IVS 105 approches, IVS 400 biens immobiliers, IVS 300 installations, équipements et
  infrastructures ;
- RICS Valuation – Global Standards (« Red Book ») ;
- pratique belge des géomètres-experts (Conseil fédéral des géomètres-experts, loi du
  11/05/2003) ; extrait conforme de la BDES (Wallonie), inventaire de l'état du sol (Bruxelles),
  bodemattest (OVAM, Flandre) ; inventaire amiante de l'employeur (Code du bien-être au travail,
  livre VI, titre 3).

Aucune valeur n'est proposée à l'expert : seules les données publiées (valeurs comptables nettes,
valeurs d'acquisition, amortissements) sont reprises, avec leur source.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO
from typing import TYPE_CHECKING, Literal

from pydantic import Field

from app.core.comptes import ComptesExercice
from app.core.types import Modele
from app.methodes.communs import libelle_code
from app.models.dossier import Dossier
from app.rapport.format import date_be, montant, nombre, taux

if TYPE_CHECKING:
    from docx.document import Document as DocumentWord

TypeMission = Literal["immobilier", "mobilier"]

OBJETS = {
    "cession_100": "cession de 100 % des titres",
    "minoritaire": "cession d'une participation minoritaire",
    "succession_donation": "succession ou donation",
    "apport": "apport",
    "litige": "litige",
    "levee_de_fonds": "levée de fonds",
    "restructuration": "restructuration",
}

#: rubriques par mission : (code de la valeur nette, code d'acquisition, code d'amortissements
#: du schéma complet, section de l'annexe)
RUBRIQUES: dict[TypeMission, list[tuple[str, str, str]]] = {
    "immobilier": [("22", "8191", "8321")],
    "mobilier": [
        ("23", "8192", "8322"),
        ("24", "8193", "8323"),
        ("25", "8194", "8324"),
        ("26", "8195", "8325"),
        ("27", "8196", "8326"),
    ],
}


class Donnee(Modele):
    libelle: str
    valeur: str
    source: str | None = None


class LigneComptes(Modele):
    code: str
    libelle: str
    valeurs: list[str]


class Exigence(Modele):
    libelle: str
    detail: str
    reference: str | None = None


class Section(Modele):
    titre: str
    paragraphes: list[str] = Field(default_factory=list)
    exigences: list[Exigence] = Field(default_factory=list)


class Mission(Modele):
    type: TypeMission
    titre: str
    introduction: str
    donnees: list[Donnee]
    exercices: list[str]
    comptes: list[LigneComptes]
    note_comptes: str
    sections: list[Section]
    controle: list[str]
    references: list[str]


def _comptes(dossier: Dossier) -> list[ComptesExercice]:
    tous = sorted((e for e in dossier.exercices if not e.comparatif), key=lambda e: e.date_cloture)
    return [ComptesExercice(e) for e in tous[-3:]]


def _date_valeur(dossier: Dossier, comptes: list[ComptesExercice]) -> tuple[str, str]:
    d = dossier.contexte.date_evaluation
    if d is not None:
        return date_be(d), "date d'évaluation du dossier"
    if comptes:
        return date_be(comptes[-1].date), "à défaut : clôture du dernier exercice importé"
    return "à compléter", "date d'évaluation non encore fixée"


def _lignes_comptes(
    type_: TypeMission, comptes: list[ComptesExercice]
) -> tuple[list[LigneComptes], str]:
    def ligne(code: str, libelle: str, *, annexe: bool = True) -> LigneComptes | None:
        # annexe : seule une rubrique effectivement publiée est reprise (absente ≠ 0 ici)
        valeurs = [c.valeur(code) if c.publie(code) or not annexe else None for c in comptes]
        if all(v is None for v in valeurs):
            return None
        return LigneComptes(
            code=code,
            libelle=libelle,
            valeurs=["non publié" if v is None else montant(v) for v in valeurs],
        )

    lignes: list[LigneComptes] = []
    complet = False
    for net, acq, amort in RUBRIQUES[type_]:
        lignes.append(
            ligne(net, f"{libelle_code(net)} — valeur comptable nette", annexe=False)
            or LigneComptes(code=net, libelle=libelle_code(net), valeurs=["—"] * len(comptes))
        )
        for code, quoi in ((acq, "valeur d'acquisition"), (amort, "amortissements cumulés")):
            lg = ligne(code, f"{libelle_code(net)} — {quoi} (annexe)")
            if lg is not None:
                complet = True
                lignes.append(lg)
    note = (
        "Valeurs d'acquisition et amortissements par rubrique : annexe du schéma complet "
        "(6.3.1 à 6.3.6)."
    )
    if not complet:
        for code, quoi in (
            ("8199", "valeur d'acquisition"),
            ("8329", "amortissements cumulés"),
        ):
            lg = ligne(code, f"Immobilisations corporelles (total) — {quoi} (annexe)")
            if lg is not None:
                lignes.append(lg)
        note = (
            "Schéma abrégé ou comptes du logiciel comptable : l'annexe ne détaille pas les "
            "valeurs d'acquisition par rubrique ; seul le total des immobilisations "
            "corporelles est disponible (8199 / 8329)."
        )
    dernier = comptes[-1] if comptes else None
    if dernier is not None:
        acq_tot, amort_tot = dernier.valeur("8199"), dernier.valeur("8329")
        if acq_tot and amort_tot is not None and acq_tot > 0:
            note += (
                f" Au {date_be(dernier.date)}, les immobilisations corporelles sont amorties à "
                f"{taux(amort_tot / acq_tot, 0)} : la valeur comptable ne renseigne pas la "
                "valeur de marché."
            )
    return lignes, note


def _donnees(dossier: Dossier, type_: TypeMission, comptes: list[ComptesExercice]) -> list[Donnee]:
    s, ctx = dossier.societe, dossier.contexte
    dv, source_dv = _date_valeur(dossier, comptes)
    d = [
        Donnee(libelle="Société", valeur=s.denomination),
        Donnee(libelle="Forme juridique", valeur=s.forme_juridique or "à compléter"),
        Donnee(libelle="Numéro d'entreprise (BCE)", valeur=s.bce or "à compléter"),
        Donnee(libelle="Siège", valeur=s.siege or "à compléter"),
        Donnee(
            libelle="Objet de l'évaluation des titres",
            valeur=OBJETS.get(ctx.objet.value, ctx.objet.value) if ctx.objet else "à compléter",
        ),
        Donnee(libelle="Date de valeur demandée", valeur=dv, source=source_dv),
    ]
    q, imm = dossier.questionnaire, dossier.immeuble_dirigeant
    if type_ == "immobilier":
        locaux = {
            "proprietaire": "la société est propriétaire de ses locaux",
            "location_tiers": "locaux loués à un tiers",
            "location_partie_liee": "locaux loués à un actionnaire, un dirigeant ou une "
            "société liée",
        }
        if q.locaux:
            d.append(
                Donnee(
                    libelle="Occupation des locaux",
                    valeur=locaux[q.locaux],
                    source="questionnaire client",
                )
            )
        if q.surface_m2 is not None:
            d.append(
                Donnee(
                    libelle="Surface exploitée déclarée",
                    valeur=f"{nombre(q.surface_m2, 0)} m²",
                    source="questionnaire client (à mesurer par l'expert)",
                )
            )
        if imm.present:
            proprio = "le dirigeant" if imm.proprietaire == "dirigeant" else "une société liée"
            d.append(
                Donnee(
                    libelle="Immeuble hors société",
                    valeur=f"un immeuble utilisé par la société appartient à {proprio}"
                    + (f" ({imm.description})" if imm.description else ""),
                    source="écran Synthèse — immeuble du dirigeant",
                )
            )
    return d


QUALIFICATION: dict[TypeMission, str] = {
    "immobilier": "Géomètre-expert inscrit au tableau du Conseil fédéral des géomètres-experts, "
    "ou évaluateur certifié (REV TEGoVA, MRICS), avec une expérience des biens d'entreprise "
    "(entrepôts, ateliers, bureaux).",
    "mobilier": "Expert spécialisé en matériel industriel (p. ex. RICS Machinery & Business "
    "Assets) ; commissaire-priseur pour les valeurs de réalisation. Une liste établie par la "
    "direction n'est pas une expertise.",
}


def _exigences_communes(type_: TypeMission, dv: str) -> list[Section]:
    return [
        Section(
            titre="Qualification et indépendance de l'expert",
            exigences=[
                Exigence(
                    libelle="Qualification",
                    detail=QUALIFICATION[type_],
                    reference="EVS 2 ; IVS 100",
                ),
                Exigence(
                    libelle="Indépendance",
                    detail="Déclaration d'absence de lien avec la société, ses dirigeants et "
                    "ses actionnaires, et d'absence de rémunération liée à la valeur. Une "
                    "estimation établie par la société elle-même n'est pas une expertise "
                    "(niveau de preuve « estimation de la société »).",
                    reference="EVS 3 ; IVS 100 ; RICS PS 2",
                ),
                Exigence(
                    libelle="Visite et étendue des vérifications",
                    detail="Date de la visite, parties visitées, documents consultés, limites "
                    "des investigations (pas d'étude technique, de sol, etc.) clairement "
                    "énoncées.",
                    reference="IVS 102 ; EVS 5",
                ),
            ],
        ),
        Section(
            titre="Date de valeur",
            exigences=[
                Exigence(
                    libelle=f"Valeur au {dv}",
                    detail="La valeur doit être exprimée à la date d'évaluation des titres, et "
                    "non à la date de la visite ou du rapport. Si la visite est postérieure, "
                    "l'expert confirme que l'état constaté est représentatif de la date de "
                    "valeur ou chiffre les différences (travaux, sinistres, évolution du "
                    "marché entre les deux dates).",
                    reference="EVS 5 ; IVS 104 (date de valeur)",
                ),
            ],
        ),
    ]


def _sections_immobilier(dv: str) -> list[Section]:
    return [
        *_exigences_communes("immobilier", dv),
        Section(
            titre="Base de valeur",
            exigences=[
                Exigence(
                    libelle="Valeur vénale (valeur de marché)",
                    detail="Montant estimé auquel le bien devrait s'échanger à la date de valeur "
                    "entre un acheteur et un vendeur consentants, dans une transaction "
                    "équilibrée, après une commercialisation adéquate, les parties agissant en "
                    "connaissance de cause, prudemment et sans contrainte. Hors frais "
                    "d'acquisition (droits d'enregistrement, frais de notaire) et hors TVA.",
                    reference="EVS 1 ; IVS 104",
                ),
                Exigence(
                    libelle="Deux hypothèses d'occupation",
                    detail="(1) libre d'occupation ; (2) occupé par la société aux conditions "
                    "d'un bail de marché. Préciser laquelle est retenue et pourquoi.",
                    reference="EVS 1 ; IVS 400",
                ),
                Exigence(
                    libelle="Valeur de réalisation (facultative)",
                    detail="Si une variante de liquidation est envisagée : valeur en vente "
                    "accélérée, avec le délai de commercialisation supposé.",
                    reference="IVS 104 (liquidation, vente forcée)",
                ),
            ],
        ),
        Section(
            titre="Identification et situation juridique",
            exigences=[
                Exigence(
                    libelle="Désignation cadastrale et titre",
                    detail="Adresse, division, section et numéros de parcelles, revenu "
                    "cadastral, contenance ; titre de propriété (acte), droits réels "
                    "(emphytéose, superficie), servitudes, hypothèques connues.",
                ),
                Exigence(
                    libelle="Urbanisme",
                    detail="Affectation au plan de secteur / plan régional, permis d'urbanisme "
                    "et d'environnement, conformité des constructions, infractions connues.",
                ),
                Exigence(
                    libelle="Occupation",
                    detail="Baux en cours (loyer, durée, indexation, charges), occupation par "
                    "la société ou par des tiers.",
                ),
            ],
        ),
        Section(
            titre="Surfaces et description",
            exigences=[
                Exigence(
                    libelle="Surfaces par affectation",
                    detail="Surfaces mesurées par type (bureaux, entrepôt, atelier, "
                    "auvent, terrain), méthode de mesurage indiquée. Les surfaces de la "
                    "description, des plans et de la note de calcul doivent être identiques.",
                    reference="IPMS ; EVS 5",
                ),
                Exigence(
                    libelle="Description technique et état",
                    detail="Année de construction et de rénovation, structure, toiture, "
                    "installations techniques, état d'entretien, vétusté retenue, travaux "
                    "nécessaires chiffrés, certificat PEB s'il existe.",
                ),
                Exigence(
                    libelle="Éléments inclus et exclus",
                    detail="Liste des installations incorporées à l'immeuble (chauffage, "
                    "chaudière, ponts roulants, rayonnages ancrés, électricité industrielle) "
                    "comprises dans la valeur. Elles ne doivent pas être valorisées une "
                    "seconde fois dans l'expertise du matériel.",
                ),
            ],
        ),
        Section(
            titre="Environnement et risques",
            exigences=[
                Exigence(
                    libelle="État du sol",
                    detail="Extrait conforme de la Banque de données de l'état des sols (BDES, "
                    "Wallonie), attestation de l'inventaire de l'état du sol (Bruxelles "
                    "Environnement) ou bodemattest (OVAM, Flandre). Une valeur « hors "
                    "pollution » doit être signalée comme hypothèse, avec le coût estimé des "
                    "études ou de l'assainissement si des démarches sont prévues.",
                ),
                Exigence(
                    libelle="Amiante",
                    detail="Inventaire amiante de l'employeur (Code du bien-être au travail, "
                    "livre VI, titre 3) ; matériaux suspects (toitures en fibrociment, "
                    "isolations) et coût de retrait estimé, ou hypothèse explicite.",
                ),
                Exigence(
                    libelle="Inondation et autres risques",
                    detail="Zone d'aléa d'inondation, risques naturels ou techniques connus.",
                ),
            ],
        ),
        Section(
            titre="Méthodes d'évaluation",
            paragraphes=[
                "Au moins deux méthodes indépendantes, réconciliées de façon motivée. "
                "Pour un immeuble d'exploitation, la comparaison et la capitalisation du "
                "revenu sont attendues ; le coût de remplacement déprécié ne sert qu'aux "
                "biens spécialisés sans marché.",
            ],
            exigences=[
                Exigence(
                    libelle="Comparaison",
                    detail="Au moins trois transactions effectivement conclues (et non des "
                    "prix demandés), récentes et comparables : date, adresse, surface, prix, "
                    "prix au m², ajustements chiffrés (situation, état, taille, date).",
                    reference="IVS 105 (approche par le marché)",
                ),
                Exigence(
                    libelle="Capitalisation du revenu",
                    detail="Valeur locative de marché par type de surface (€/m²/an) appuyée "
                    "sur des références de location, charges non récupérables, vide locatif, "
                    "taux de capitalisation sourcé (transactions ou études de marché).",
                    reference="IVS 105 (approche par le revenu)",
                ),
                Exigence(
                    libelle="Coût de remplacement déprécié (biens spécialisés)",
                    detail="Coût de reconstruction à neuf, vétusté physique, obsolescence "
                    "fonctionnelle et économique, valeur du terrain.",
                    reference="IVS 105 (approche par les coûts)",
                ),
                Exigence(
                    libelle="Réconciliation",
                    detail="Écart entre méthodes expliqué ; valeur retenue et sensibilité "
                    "(par exemple ± 0,5 point de taux de capitalisation).",
                ),
            ],
        ),
        Section(
            titre="Résultats attendus",
            exigences=[
                Exigence(
                    libelle="Note de calcul vérifiable",
                    detail="Quantités, prix unitaires, coefficients et formules permettant de "
                    "recalculer chaque montant ; totaux cohérents avec la description.",
                ),
                Exigence(
                    libelle="Valeur locative annuelle de marché",
                    detail="Indispensable pour normaliser l'EBITDA (loyer de marché si "
                    "l'immeuble est loué à une partie liée ou valorisé hors exploitation).",
                ),
                Exigence(
                    libelle="Ventilation terrain / constructions",
                    detail="Pour le calcul de la fiscalité latente sur la plus-value et des "
                    "amortissements futurs.",
                ),
                Exigence(
                    libelle="Hypothèses et réserves",
                    detail="Hypothèses spéciales et réserves listées en tête du rapport, "
                    "signature, qualification et assurance de responsabilité "
                    "professionnelle de l'expert.",
                    reference="EVS 5 ; IVS 106",
                ),
            ],
        ),
    ]


def _sections_mobilier(dv: str) -> list[Section]:
    return [
        *_exigences_communes("mobilier", dv),
        Section(
            titre="Bases de valeur",
            exigences=[
                Exigence(
                    libelle="Valeur de marché en continuité d'exploitation",
                    detail="Valeur des biens installés et en état de fonctionner, en supposant "
                    "la poursuite de l'activité (base de l'actif net corrigé en continuité).",
                    reference="IVS 300 ; IVS 104",
                ),
                Exigence(
                    libelle="Valeur de réalisation",
                    detail="Valeur en vente ordonnée (délai de commercialisation précisé), "
                    "nette des frais de démontage, de transport et de vente ; le cas échéant "
                    "valeur en vente forcée. Base de la variante liquidative.",
                    reference="IVS 104 (liquidation, vente forcée)",
                ),
            ],
        ),
        Section(
            titre="Périmètre et inventaire",
            exigences=[
                Exigence(
                    libelle="Rapprochement avec le registre des immobilisations",
                    detail="Chaque ligne du tableau des amortissements est retrouvée, déclarée "
                    "absente ou mise au rebut. Les biens totalement amortis encore utilisés "
                    "sont inventoriés.",
                ),
                Exigence(
                    libelle="Propriété",
                    detail="Biens en propriété, en location-financement (rubrique 25 : option "
                    "d'achat, dette restante), en renting ou appartenant à des tiers : les "
                    "biens de tiers sont exclus.",
                ),
                Exigence(
                    libelle="Exclusions et double comptage",
                    detail="Installations incorporées à l'immeuble (chaudière, ponts roulants, "
                    "rayonnages ancrés) : indiquer si elles sont comprises dans l'expertise "
                    "immobilière ; ne les valoriser qu'une fois. Logiciels et incorporels hors "
                    "mission.",
                ),
            ],
        ),
        Section(
            titre="Fiche par bien (ou par lot homogène)",
            exigences=[
                Exigence(
                    libelle="Identification",
                    detail="Désignation, marque, modèle, numéro de série, année de "
                    "fabrication, date d'acquisition, quantité, localisation.",
                ),
                Exigence(
                    libelle="État et usage",
                    detail="État (grille de cotation), heures de fonctionnement ou "
                    "kilométrage, contrôles périodiques obligatoires (engins de levage, "
                    "chariots élévateurs, rayonnages), conformité CE.",
                ),
                Exigence(
                    libelle="Valeurs",
                    detail="Valeur comptable nette, valeur à neuf de remplacement (source : "
                    "devis, catalogue), dépréciation physique, obsolescence fonctionnelle et "
                    "économique, valeur en continuité, valeur de réalisation.",
                ),
            ],
        ),
        Section(
            titre="Méthodes d'évaluation",
            exigences=[
                Exigence(
                    libelle="Comparaison (marché de l'occasion)",
                    detail="Prix de ventes réalisées (adjudications, transactions) de biens "
                    "comparables, datés et sourcés ; les prix d'annonce sont à corriger.",
                    reference="IVS 300 ; IVS 105",
                ),
                Exigence(
                    libelle="Coût de remplacement déprécié",
                    detail="Coût à neuf d'un bien équivalent × (1 − dépréciation physique, "
                    "fonctionnelle et économique), dépréciation justifiée par l'âge, l'usage "
                    "et l'état.",
                    reference="IVS 300 ; IVS 105",
                ),
                Exigence(
                    libelle="Véhicules",
                    detail="Cote de référence du marché de l'occasion, datée et sourcée, "
                    "ajustée du kilométrage et de l'état.",
                ),
            ],
        ),
        Section(
            titre="Résultats attendus",
            exigences=[
                Exigence(
                    libelle="Totaux par rubrique comptable",
                    detail="Totaux par rubrique (23 installations et machines, 24 mobilier et "
                    "matériel roulant, 25 location-financement, 26 autres, 27 en cours) "
                    "comparés à la valeur comptable nette.",
                ),
                Exigence(
                    libelle="Note de calcul et réserves",
                    detail="Calcul recalculable bien par bien, hypothèses et réserves, "
                    "signature, qualification et assurance de l'expert.",
                    reference="EVS 5 ; IVS 106",
                ),
            ],
        ),
    ]


CONTROLE_COMMUN = [
    "L'expert est indépendant et qualifié (déclaration jointe) ; ce n'est pas une estimation de "
    "la société.",
    "La date de valeur est la date d'évaluation des titres (sinon : écart justifié et chiffré).",
    "La base de valeur est définie (valeur de marché, hypothèse d'occupation ou de continuité).",
    "Au moins deux méthodes sont appliquées et réconciliées.",
    "La note de calcul se recalcule : quantités et surfaces identiques à la description.",
    "Les éléments inclus et exclus sont listés ; aucun bien n'est valorisé dans les deux "
    "expertises.",
]
CONTROLE: dict[TypeMission, list[str]] = {
    "immobilier": [
        *CONTROLE_COMMUN,
        "Au moins trois transactions conclues (pas des prix demandés) servent de comparaison.",
        "L'état du sol, l'amiante et le risque d'inondation sont traités ou explicitement exclus "
        "avec leur effet estimé.",
        "La valeur locative de marché et la ventilation terrain / constructions sont données.",
    ],
    "mobilier": [
        *CONTROLE_COMMUN,
        "L'inventaire est rapproché du registre des immobilisations.",
        "Les biens en location-financement, en renting ou appartenant à des tiers sont identifiés.",
        "Les valeurs en continuité et de réalisation sont données séparément.",
    ],
}

REFERENCES = [
    "TEGoVA — European Valuation Standards (EVS), « Blue Book » : EVS 1 (valeur de marché), "
    "EVS 2 (évaluateur), EVS 3 (déontologie), EVS 5 (rapport).",
    "IVSC — International Valuation Standards, en vigueur le 31/01/2025 : IVS 104 (bases de "
    "valeur), IVS 105 (approches et méthodes), IVS 106 (documentation et rapport), IVS 300 "
    "(installations, équipements et infrastructures), IVS 400 (biens immobiliers).",
    "RICS — Valuation – Global Standards (« Red Book »).",
    "Loi du 11/05/2003 protégeant le titre et la profession de géomètre-expert ; Conseil fédéral "
    "des géomètres-experts.",
    "Wallonie : extrait conforme de la BDES ; Bruxelles : inventaire de l'état du sol ; "
    "Flandre : bodemattest (OVAM).",
    "Code du bien-être au travail, livre VI, titre 3 (amiante : inventaire de l'employeur).",
]


def construire_mission(dossier: Dossier, type_: TypeMission) -> Mission:
    comptes = _comptes(dossier)
    dv, _ = _date_valeur(dossier, comptes)
    lignes, note = _lignes_comptes(type_, comptes)
    if type_ == "immobilier":
        titre = "Mission d'expertise immobilière — cahier des charges"
        intro = (
            "La valeur des terrains et constructions est demandée pour l'évaluation des titres "
            "de la société (actif net comptable corrigé et méthode patrimoniale). Le rapport "
            "doit permettre à un tiers (acquéreur, réviseur, administration) de vérifier la "
            "valeur : les éléments ci-dessous sont attendus."
        )
        sections = _sections_immobilier(dv)
    else:
        titre = (
            "Mission d'expertise du matériel, des installations et du mobilier — cahier des charges"
        )
        intro = (
            "La valeur des installations, machines, outillage, mobilier et matériel roulant est "
            "demandée pour l'évaluation des titres de la société (actif net comptable corrigé, "
            "en continuité et en liquidation). Le rapport doit permettre à un tiers de vérifier "
            "chaque valeur : les éléments ci-dessous sont attendus."
        )
        sections = _sections_mobilier(dv)
    return Mission(
        type=type_,
        titre=titre,
        introduction=intro,
        donnees=_donnees(dossier, type_, comptes),
        exercices=[date_be(c.date) for c in comptes],
        comptes=lignes,
        note_comptes=note,
        sections=sections,
        controle=CONTROLE[type_],
        references=REFERENCES,
    )


# --- rendu Word --------------------------------------------------------------------------------

PRIMAIRE = (0x14, 0x52, 0x6C)


def _tableau(doc: DocumentWord, entetes: list[str], lignes: list[list[str]]) -> None:
    from docx.shared import Pt  # noqa: PLC0415

    t = doc.add_table(rows=1, cols=len(entetes))
    t.style = "Table Grid"
    for i, e in enumerate(entetes):
        cell = t.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(e)
        run.bold = True
        run.font.size = Pt(9)
    for ligne in lignes:
        cells = t.add_row().cells
        for i, v in enumerate(ligne):
            cells[i].text = ""
            cells[i].paragraphs[0].add_run(v).font.size = Pt(9)


def generer_docx(
    m: Mission, *, emetteur: str | None = None, aujourd_hui: date | None = None
) -> bytes:
    from docx import Document  # noqa: PLC0415
    from docx.shared import Pt, RGBColor  # noqa: PLC0415

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)
    for niveau in (0, 1, 2):
        doc.styles[f"Heading {niveau}" if niveau else "Title"].font.color.rgb = RGBColor(*PRIMAIRE)

    doc.add_heading(m.titre, level=0)
    jour = aujourd_hui or date.today()
    doc.add_paragraph().add_run(
        f"Document préparé le {date_be(jour)}"
        + (f" par {emetteur}" if emetteur else "")
        + ". À compléter par l'analyste puis à transmettre à l'expert."
    ).italic = True
    doc.add_paragraph(m.introduction)

    doc.add_heading("1. Données du dossier", level=1)
    _tableau(
        doc,
        ["Donnée", "Valeur", "Source"],
        [[d.libelle, d.valeur, d.source or ""] for d in m.donnees],
    )
    doc.add_paragraph()
    doc.add_paragraph("Bien(s) à évaluer (adresse, parcelles, description) : à compléter.")

    doc.add_heading("2. Valeurs comptables publiées (pour information)", level=1)
    if m.comptes and m.exercices:
        _tableau(
            doc,
            ["Rubrique", *m.exercices],
            [[f"{lg.code} {lg.libelle}", *lg.valeurs] for lg in m.comptes],
        )
    else:
        doc.add_paragraph("Aucun exercice importé.")
    doc.add_paragraph(m.note_comptes)

    doc.add_heading("3. Contenu attendu du rapport d'expertise", level=1)
    for i, s in enumerate(m.sections, start=1):
        doc.add_heading(f"3.{i} {s.titre}", level=2)
        for p in s.paragraphes:
            doc.add_paragraph(p)
        for e in s.exigences:
            par = doc.add_paragraph(style="List Bullet")
            par.add_run(f"{e.libelle}. ").bold = True
            par.add_run(e.detail)
            if e.reference:
                par.add_run(f" ({e.reference})").italic = True

    doc.add_heading("4. Grille de contrôle à la réception du rapport", level=1)
    doc.add_paragraph(
        "À remplir par l'analyste. Un point non satisfait est demandé à l'expert ou signalé "
        "comme réserve dans l'évaluation des titres."
    )
    _tableau(doc, ["Contrôle", "Oui / Non", "Commentaire"], [[c, "☐ / ☐", ""] for c in m.controle])

    doc.add_heading("5. Références", level=1)
    for r in m.references:
        doc.add_paragraph(r, style="List Bullet")

    flux = BytesIO()
    doc.save(flux)
    return flux.getvalue()


__all__ = ["Mission", "TypeMission", "construire_mission", "generer_docx"]

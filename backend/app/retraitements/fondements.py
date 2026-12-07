"""Pourquoi chaque retraitement est suggéré, et sur quel fondement (normalisation de l'EBITDA).

Principe commun (processus OPTIVY §1, P1 ; note technique IRE-ITAA) : l'EBITDA retenu pour
l'évaluation doit représenter la rentabilité d'exploitation récurrente, normative et
transférable à un acquéreur ; un montant ponctuel ou hors marché serait multiplié par le
multiple d'évaluation. Les références citées sont celles du processus et des documents publics
déjà retenus par l'outil (aucune référence inventée).
"""

from __future__ import annotations

PRINCIPE = (
    "L'EBITDA retenu doit représenter la rentabilité d'exploitation récurrente, normative et "
    "transférable à un acquéreur : un élément ponctuel ou hors marché serait multiplié par le "
    "multiple d'évaluation."
)
P_PROCESSUS = "Processus de retraitement de l'EBITDA OPTIVY v1.0"
P_IRE = "IRE-ITAA, note technique sur la mission de valorisation (EBITDA récurrent)"
P_QOE = "Analyse de la qualité des résultats (quality of earnings), BDO USA"
P_AR2015 = (
    "AR du 18/12/2015 (transposition de la directive 2013/34/UE) : produits et charges "
    "non récurrents d'exploitation classés en 76A / 66A"
)
P_CNC_NR = "Avis CNC 2016/24 (produits et charges non récurrents)"
P_CNC_DIR = "Avis CNC 2016/15 (rémunération des administrateurs et gérants)"
P_ISOC = "Art. 215, al. 3, 4° CIR 92 (rémunération minimale, plancher de cohérence)"
P_OCDE = "Principe de pleine concurrence (lignes directrices de l'OCDE sur les prix de transfert)"
P_COMPTA = "Droit comptable belge (Code des sociétés et des associations et son AR d'exécution)"

#: détecteur → (pourquoi le retraitement est suggéré, fondements)
FONDEMENTS: dict[str, tuple[str, list[str]]] = {
    "remuneration_dirigeant": (
        "Un repreneur devra rémunérer la direction au prix du marché : le coût effectif du "
        "dirigeant (sous- ou sur-rémunéré, payé hors frais de personnel ou en affectation du "
        "résultat) est remplacé par le coût de remplacement de marché, dans les deux sens "
        "(un dirigeant sous-payé fait baisser l'EBITDA).",
        [f"{P_PROCESSUS} §5.A, P1 et P2", P_CNC_DIR, P_ISOC, P_QOE],
    ),
    "non_recurrents_76A": (
        "Les produits d'exploitation déclarés non récurrents par la société ne font pas partie "
        "de la rentabilité normale ; s'ils se répètent (test de récurrence), ils ne sont plus "
        "exceptionnels et restent dans l'EBITDA.",
        [P_AR2015, P_CNC_NR, f"{P_PROCESSUS} §5.B, P3", P_IRE],
    ),
    "non_recurrents_66A": (
        "Les charges d'exploitation déclarées non récurrentes par la société ne pèsent pas sur "
        "la rentabilité normale ; si elles se répètent (test de récurrence), elles sont un coût "
        "ordinaire et restent dans l'EBITDA.",
        [P_AR2015, P_CNC_NR, f"{P_PROCESSUS} §5.B, P3", P_IRE],
    ),
    "autres_charges_exploitation": (
        "Les autres charges d'exploitation s'écartent nettement de leur niveau habituel : une "
        "charge ponctuelle (litige, amende, sinistre) n'est pas récurrente et ne doit pas réduire "
        "l'EBITDA normatif ; un niveau anormalement bas est relevé (symétrie).",
        [f"{P_PROCESSUS} §5.B, P2, P3, P5", P_CNC_NR, P_QOE],
    ),
    "activite_exceptionnelle": (
        "L'activité varie hors de la tendance de la société : la marge d'une commande ou d'un "
        "événement unique ne se reproduira pas et ne doit pas être valorisée comme récurrente.",
        [f"{P_PROCESSUS} §5.B et §5.L", P_QOE],
    ),
    "immeuble": (
        "Un immeuble valorisé à part (actif hors exploitation) ne peut pas en même temps "
        "produire une exploitation sans loyer : un loyer de marché est déduit de l'EBITDA pour "
        "éviter de compter sa valeur deux fois.",
        [
            f"{P_PROCESSUS} §5.C et P6",
            "IRE-ITAA : immeuble utilisé traité hors exploitation si "
            "un loyer de marché est budgété",
        ],
    ),  # fmt: skip
    "loyers_parties_liees": (
        "Un loyer payé à un actionnaire, un dirigeant ou une société liée peut s'écarter du "
        "marché ; le repreneur paiera un loyer de marché : l'écart est corrigé dans les deux "
        "sens.",
        [f"{P_PROCESSUS} §5.C, P2", P_OCDE, P_QOE],
    ),
    "convention_ifrs16": (
        "L'EBITDA doit être établi dans la même convention que les multiples de référence : "
        "en normes belges, la location-financement est déjà hors EBITDA ; en convention "
        "post-IFRS 16, les loyers sont rajoutés et les engagements de location entrent dans la "
        "dette nette.",
        [f"{P_PROCESSUS} §5.D et P6", P_COMPTA],
    ),
    "parties_liees": (
        "Les flux avec le groupe ou l'actionnaire (frais de gestion, refacturations, services "
        "gratuits) doivent être ramenés aux conditions de marché : un acquéreur ne paiera pas "
        "des frais sans service et devra remplacer les services gratuits.",
        [f"{P_PROCESSUS} §5.E", P_OCDE, P_QOE],
    ),
    "frais_prives": (
        "Les dépenses privées supportées par la société disparaîtront après la cession : "
        "elles ne font pas partie de la rentabilité transférable et sont rajoutées, sur pièces.",
        [f"{P_PROCESSUS} §5.F, P4", P_QOE],
    ),
    "frais_personnel": (
        "Les frais de personnel d'une année de référence s'écartent de l'organisation actuelle "
        "(embauches, départs) : l'EBITDA normatif doit refléter l'effectif qui sera repris.",
        [f"{P_PROCESSUS} §5.G", P_QOE],
    ),
    "run_rate_personnel": (
        "L'effectif a changé en cours d'exercice : le coût en année pleine des embauches ou "
        "départs déjà intervenus donne le coût réel de l'organisation (pro forma présenté à "
        "part).",
        [f"{P_PROCESSUS} §5.G et P7"],
    ),
    "subsides_exploitation": (
        "Les subsides d'exploitation récurrents restent dans l'EBITDA ; une aide ponctuelle "
        "(crise, sinistre, énergie) ne se reproduira pas et est retirée.",
        [f"{P_PROCESSUS} §5.H, P3", P_QOE],
    ),
    "pertes_structurelles": (
        "Les réductions de valeur sur créances et stocks sont exclues de l'EBITDA par "
        "définition ; si elles reviennent chaque année, elles sont un coût économique réel de "
        "l'activité et un coût normatif moyen est réintégré.",
        [f"{P_PROCESSUS} §3.1 et §5.I, P3"],
    ),
    "reductions_valeur": (
        "Une dotation ou une reprise inhabituelle de réductions de valeur n'est pas récurrente : "
        "elle fausse l'EBIT et le résultat retenus pour les méthodes de rendement.",
        [f"{P_PROCESSUS} §5.I", P_QOE],
    ),
    "provisions": (
        "Une dotation ou une reprise inhabituelle de provisions n'est pas récurrente ; une "
        "provision manquante pour un risque connu est traitée comme une dette, pas dans "
        "l'EBITDA.",
        [f"{P_PROCESSUS} §5.I et P6", P_QOE],
    ),
    "production_immobilisee": (
        "La production immobilisée augmente le résultat d'exploitation sans encaissement : "
        "non soutenue par des projets identifiables, elle surévalue l'EBITDA.",
        [f"{P_PROCESSUS} §5.J"],
    ),
    "charges_activees_649": (
        "Les charges de restructuration portées à l'actif (649) réduisent les charges de "
        "l'exercice de façon ponctuelle : elles sont non récurrentes par nature.",
        [f"{P_PROCESSUS} §5.J", P_COMPTA],
    ),
    "cut_off_490/1": (
        "Une variation anormale des comptes de régularisation peut signaler un produit ou une "
        "charge rattaché au mauvais exercice : chaque élément doit être reclassé dans son "
        "exercice économique.",
        [f"{P_PROCESSUS} §5.K", P_COMPTA + " : rattachement des charges et produits à l'exercice"],
    ),  # fmt: skip
    "cut_off_492/3": (
        "Une variation anormale des comptes de régularisation peut signaler un produit ou une "
        "charge rattaché au mauvais exercice : chaque élément doit être reclassé dans son "
        "exercice économique.",
        [f"{P_PROCESSUS} §5.K", P_COMPTA + " : rattachement des charges et produits à l'exercice"],
    ),  # fmt: skip
    "exercice_irregulier": (
        "Un exercice de durée différente de 12 mois est annualisé pour l'analyse de tendance "
        "seulement ; un multiple appliqué à un EBITDA annualisé doit être signalé.",
        [f"{P_PROCESSUS} §5.K"],
    ),
    "ajustements_audit": (
        "Un changement de règles d'évaluation ou un ajustement d'audit non comptabilisé rend les "
        "exercices non comparables : ils sont retraités sur pièces.",
        [f"{P_PROCESSUS} §5.K", P_QOE],
    ),
    "reclassements": (
        "Les éléments d'exploitation comptabilisés en financier (ou l'inverse) faussent "
        "l'EBITDA : ils sont ramenés au bon niveau du compte de résultats.",
        [f"{P_PROCESSUS} §5.K", P_QOE],
    ),
    "variation_perimetre": (
        "Une acquisition ou une cession modifie le périmètre : les exercices de référence "
        "doivent correspondre au périmètre actuel (retrait de l'activité arrêtée, pro forma "
        "contractualisé).",
        [f"{P_PROCESSUS} §5.L et P7", P_QOE],
    ),
    "perimetre_clients": (
        "Une activité arrêtée ou un client majeur perdu ne contribuera plus à l'EBITDA ; une "
        "forte concentration des clients est un risque à refléter dans le taux, pas dans "
        "l'EBITDA.",
        [f"{P_PROCESSUS} §5.L et P7"],
    ),
    "autres_produits_exploitation": (
        "Les autres produits d'exploitation s'écartent de leur niveau habituel : indemnités "
        "d'assurance, plus-values courantes ou revenus d'actifs non opérationnels ne sont pas "
        "récurrents ; les refacturations à l'identique sont neutres.",
        [f"{P_PROCESSUS} §5.M, P3", P_QOE],
    ),
    "produits_financiers": (
        "Les produits financiers sont hors EBITDA et ne sont jamais retraités dans son pont ; "
        "un niveau inhabituel affecte seulement le résultat net retenu par les méthodes de "
        "rendement.",
        [f"{P_PROCESSUS} §3.1", P_QOE],
    ),
    "engagements_hors_bilan": (
        "Un engagement susceptible d'être exécuté (garantie, sûreté) est assimilé à une dette : "
        "il réduit la valeur des fonds propres, sans retraitement de l'EBITDA.",
        [f"{P_PROCESSUS} P6", "IRE-ITAA : engagements hors bilan assimilés à de la dette"],
    ),
    "bfr_anormal": (
        "Un besoin en fonds de roulement anormal en fin d'exercice corrige la valeur des fonds "
        "propres (écart au BFR normatif), pas l'EBITDA.",
        [f"{P_PROCESSUS} P6", "IRE-ITAA : fonds de roulement anormal"],
    ),
}


def fondement(detecteur: str) -> tuple[str, list[str]]:
    pourquoi, refs = FONDEMENTS.get(
        detecteur, ("Élément susceptible de fausser l'EBITDA récurrent.", [P_PROCESSUS])
    )
    return f"{pourquoi} {PRINCIPE}", refs

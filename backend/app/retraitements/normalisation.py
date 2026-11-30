"""Pont comptable → normatif (SPEC §7), fonction pure.

Par exercice :
    EBITDA normatif = EBITDA comptable (9901 + 630 + 631/4 + 635/8)
                      − 76A + 66A               (non récurrent d'exploitation, automatique)
                      + Σ retraitements « exploitation »
    EBIT normatif   = EBITDA normatif − (630 + 631/4 + 635/8) + Σ retraitements « amortissements »
    Résultat financier normatif = 75 − 65 + Σ retraitements « financier »
                      (76B et 66B, non récurrents financiers, exclus automatiquement)
    Impôt normatif  = ISOC sur (EBIT normatif + résultat financier normatif
                      − retraitements sans impact fiscal), nul si la base est négative ;
                      taux normal, ou taux réduit PME sur la première tranche si l'hypothèse
                      `isoc_regime_pme` = 1 (conditions de l'art. 215 CIR 92 à vérifier)
    Résultat net normatif = EBIT normatif + résultat financier normatif − impôt normatif
    FCF normatif    = EBITDA normatif − ISOC sur EBIT normatif − investissements (capex) − ΔBFR

Bilan (dernier exercice) :
    Dette financière nette ajustée = dettes financières (170/4 + 42 + 43) − trésorerie
                      (50/53 + 54/58) + dettes assimilées
    Dettes assimilées (proposées automatiquement, corrigeables par un retraitement « bilan »
    de signe opposé) : dettes fiscales et sociales échues (9072, 9076), dividendes de l'exercice
    à payer (694), provisions pour pensions, charges fiscales, environnement et autres risques
    (160, 161, 163, 164/5) ; plus les retraitements « dette assimilée ».
    Actifs hors exploitation : retraitements « hors exploitation » (pistes affichées : 28, 41,
    50/53, 9500).
    BFR normatif = référence historique du BFR en % de l'activité × activité du dernier
    exercice, sauf retraitement « BFR normatif » saisi.

Contrôle du BFR (décision utilisateur du 30/11/2026) :
    Référence = médiane des ratios BFR / activité de la fenêtre (robuste à une année atypique).
    Anomalie annuelle : |ratio de l'exercice − référence| / |référence| > seuil (paramètre
    `seuil_anomalie_bfr`), testée à partir de 3 exercices. Si le dernier exercice est anormal,
    le BFR normatif n'est pas calculé : la saisie de l'analyste est exigée (la valeur
    mécanique n'est donnée qu'à titre de proposition).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from pydantic import Field

from app.core.comptes import Calcul, ComptesExercice
from app.core.decimal_utils import ZERO, diviser, mediane, texte_entier, texte_pourcentage
from app.core.types import Alerte, Modele, MontantOpt, NiveauAlerte
from app.models.dossier import (
    CategorieRetraitement,
    NiveauRetraitement,
    Retraitement,
)
from app.ratios.agregats import calculer_agregats

DETTES_ASSIMILEES_AUTO = (
    ("9072", "Dettes fiscales échues"),
    ("9076", "Dettes échues envers l'ONSS"),
    ("694", "Dividendes de l'exercice à payer"),
    ("160", "Provisions pour pensions et obligations similaires"),
    ("161", "Provisions pour charges fiscales"),
    ("163", "Provisions pour obligations environnementales"),
    ("164/5", "Provisions pour autres risques et charges"),
)
PISTES_HORS_EXPLOITATION = (
    ("28", "Immobilisations financières (participations, créances)"),
    ("41", "Autres créances (dont comptes courants d'associés débiteurs)"),
    ("50/53", "Placements de trésorerie"),
    ("9500", "Créances sur les administrateurs et gérants (annexe)"),
)


class TauxImpot(Modele):
    normal: Decimal
    reduit: Decimal
    tranche: Decimal
    regime_pme: bool


class LignePont(Modele):
    libelle: str
    montant: MontantOpt
    niveau: NiveauRetraitement
    automatique: bool
    code_bnb: str | None = None
    retraitement_id: str | None = None
    justification: str | None = None
    impact_fiscal: bool = True


class PontExercice(Modele):
    date_cloture: date
    ebitda_comptable: Calcul
    lignes: list[LignePont] = Field(default_factory=list)
    ebitda_normatif: Calcul
    amortissements_et_provisions: Calcul
    ebit_normatif: Calcul
    resultat_financier_normatif: Calcul
    resultat_avant_impot_normatif: Calcul
    impot_normatif: Calcul
    resultat_net_normatif: Calcul
    capex: Calcul
    variation_bfr: Calcul
    fcf_normatif: Calcul


class ElementBilan(Modele):
    libelle: str
    montant: MontantOpt
    code_bnb: str | None = None
    automatique: bool
    retraitement_id: str | None = None
    justification: str | None = None


JOURS = Decimal(365)
MIN_EXERCICES_ANOMALIE = 3


class PointBfr(Modele):
    """BFR d'un exercice comparé à la référence historique."""

    date_cloture: date
    bfr: MontantOpt = None
    activite: MontantOpt = None
    jours: MontantOpt = None  # BFR / activité × 365
    ecart_relatif: MontantOpt = None  # |ratio − référence| / |référence|
    anomalie: bool = False


class SyntheseNormative(Modele):
    taux_impot: TauxImpot
    ponts: list[PontExercice]
    date_reference: date | None = None
    dette_financiere_nette: Calcul | None = None
    dettes_assimilees: list[ElementBilan] = Field(default_factory=list)
    dette_nette_ajustee: Calcul | None = None
    actifs_hors_exploitation: list[ElementBilan] = Field(default_factory=list)
    pistes_hors_exploitation: list[ElementBilan] = Field(default_factory=list)
    total_hors_exploitation: Calcul | None = None
    bfr: Calcul | None = None
    bfr_normatif: Calcul | None = None
    ecart_bfr: Calcul | None = None
    bfr_historique: list[PointBfr] = Field(default_factory=list)
    bfr_reference_jours: Calcul | None = None
    seuil_anomalie_bfr: MontantOpt = None
    bfr_saisie_requise: bool = False
    bfr_proposition: MontantOpt = None
    alertes: list[Alerte] = Field(default_factory=list)


def impot(base: Decimal | None, t: TauxImpot) -> Decimal | None:
    """ISOC normatif sur une base ; nul si la base est négative (pas d'actif d'impôt différé)."""
    if base is None:
        return None
    if base <= 0:
        return ZERO
    if not t.regime_pme:
        return base * t.normal
    tranche = min(base, t.tranche)
    return tranche * t.reduit + (base - tranche) * t.normal


def _calc(
    valeur: Decimal | None, formule: str, notes: list[str] | None = None, **entrees: Decimal | None
) -> Calcul:
    return Calcul(valeur=valeur, formule=formule, entrees=dict(entrees), notes=notes or [])


def _somme(*valeurs: Decimal | None) -> Decimal | None:
    return (
        None
        if any(v is None for v in valeurs)
        else sum((v for v in valeurs if v is not None), ZERO)
    )


def pont_exercice(
    ce: ComptesExercice,
    precedent: ComptesExercice | None,
    retraitements: Sequence[Retraitement],
    taux: TauxImpot,
) -> PontExercice:
    a = calculer_agregats(ce)
    ebitda = a["ebitda"]
    lignes: list[LignePont] = []
    for code, signe, libelle, niveau in (
        ("76A", -1, "Produits d'exploitation non récurrents", NiveauRetraitement.EXPLOITATION),
        ("66A", 1, "Charges d'exploitation non récurrentes", NiveauRetraitement.EXPLOITATION),
        ("76B", -1, "Produits financiers non récurrents", NiveauRetraitement.FINANCIER),
        ("66B", 1, "Charges financières non récurrentes", NiveauRetraitement.FINANCIER),
    ):
        v = ce.valeur(code)
        if v:
            lignes.append(
                LignePont(
                    libelle=libelle,
                    montant=signe * v,
                    niveau=niveau,
                    automatique=True,
                    code_bnb=code,
                    justification="Élément non récurrent publié (exclu du normatif)",
                )
            )
    for r in retraitements:
        if r.exercice != ce.date or r.niveau_effectif is NiveauRetraitement.BILAN:
            continue
        lignes.append(
            LignePont(
                libelle=r.libelle,
                montant=r.montant,
                niveau=r.niveau_effectif,
                automatique=False,
                code_bnb=r.code_bnb,
                retraitement_id=r.id,
                justification=r.justification,
                impact_fiscal=r.impact_fiscal,
            )
        )

    def total(niveau: NiveauRetraitement, auto: bool | None = None) -> Decimal:
        return sum(
            (
                lg.montant or ZERO
                for lg in lignes
                if lg.niveau is niveau and (auto is None or lg.automatique is auto)
            ),
            ZERO,
        )

    expl = total(NiveauRetraitement.EXPLOITATION)
    ebitda_n = _calc(
        _somme(ebitda.valeur, expl),
        "EBITDA comptable + ajustements d'exploitation",
        ebitda.notes,
        ebitda_comptable=ebitda.valeur,
        ajustements=expl,
    )
    da = ce.somme([(1, "630"), (1, "631/4"), (1, "635/8")])
    amort_adj = total(NiveauRetraitement.AMORTISSEMENTS)
    ebit_n = _calc(
        None
        if ebitda_n.valeur is None or da.valeur is None
        else ebitda_n.valeur - da.valeur + amort_adj,
        "EBITDA normatif − (630 + 631/4 + 635/8) + ajustements d'amortissements",
        da.notes,
        ebitda_normatif=ebitda_n.valeur,
        amortissements=da.valeur,
        ajustements=amort_adj,
    )
    fin_rec = a["resultat_financier_recurrent"]
    fin_adj = total(NiveauRetraitement.FINANCIER, auto=False)
    fin_n = _calc(
        _somme(fin_rec.valeur, fin_adj),
        "75 − 65 + ajustements financiers",
        fin_rec.notes,
        resultat_financier_recurrent=fin_rec.valeur,
        ajustements=fin_adj,
    )
    rai = _calc(
        _somme(ebit_n.valeur, fin_n.valeur),
        "EBIT normatif + résultat financier normatif",
        ebit_normatif=ebit_n.valeur,
        resultat_financier=fin_n.valeur,
    )
    non_fiscal = sum(
        (lg.montant or ZERO for lg in lignes if not lg.automatique and not lg.impact_fiscal), ZERO
    )
    base = None if rai.valeur is None else rai.valeur - non_fiscal
    imp = _calc(
        impot(base, taux),
        _formule_impot(taux),
        ["base négative : impôt nul"] if base is not None and base <= 0 else [],
        base_imposable=base,
    )
    rn = _calc(
        None if rai.valeur is None or imp.valeur is None else rai.valeur - imp.valeur,
        "résultat avant impôt normatif − impôt normatif",
        resultat_avant_impot=rai.valeur,
        impot=imp.valeur,
    )
    capex = a["capex"]
    bfr = a["bfr_exploitation"]
    bfr_prec = calculer_agregats(precedent)["bfr_exploitation"] if precedent else None
    dbfr = _calc(
        None
        if bfr_prec is None or bfr.valeur is None or bfr_prec.valeur is None
        else bfr.valeur - bfr_prec.valeur,
        "BFR N − BFR N-1",
        [] if bfr_prec else ["exercice précédent absent : ΔBFR inconnue"],
        bfr=bfr.valeur,
        bfr_precedent=bfr_prec.valeur if bfr_prec else None,
    )
    impot_ebit = impot(ebit_n.valeur, taux)
    fcf = _calc(
        None
        if None in (ebitda_n.valeur, impot_ebit, capex.valeur, dbfr.valeur)
        else ebitda_n.valeur - impot_ebit - capex.valeur - dbfr.valeur,  # type: ignore[operator]
        "EBITDA normatif − ISOC sur EBIT normatif − capex − ΔBFR",
        capex.notes,
        ebitda_normatif=ebitda_n.valeur,
        impot_sur_ebit=impot_ebit,
        capex=capex.valeur,
        variation_bfr=dbfr.valeur,
    )
    return PontExercice(
        date_cloture=ce.date,
        ebitda_comptable=ebitda,
        lignes=lignes,
        ebitda_normatif=ebitda_n,
        amortissements_et_provisions=da,
        ebit_normatif=ebit_n,
        resultat_financier_normatif=fin_n,
        resultat_avant_impot_normatif=rai,
        impot_normatif=imp,
        resultat_net_normatif=rn,
        capex=capex,
        variation_bfr=dbfr,
        fcf_normatif=fcf,
    )


def _pct(t: Decimal) -> str:
    texte = format(t * 100, "f")
    return (texte.rstrip("0").rstrip(".") if "." in texte else texte) + " %"


def _formule_impot(t: TauxImpot) -> str:
    if t.regime_pme:
        return (
            f"ISOC : {_pct(t.reduit)} jusqu'à {t.tranche} €, {_pct(t.normal)} au-delà "
            "(taux réduit PME, conditions à vérifier)"
        )
    return f"ISOC au taux normal ({_pct(t.normal)})"


def synthese_normative(
    exercices: Sequence[ComptesExercice],
    retraitements: Sequence[Retraitement],
    taux: TauxImpot,
    *,
    seuil_bfr: Decimal,
) -> SyntheseNormative:
    """`exercices` triés du plus ancien au plus récent ; `seuil_bfr` : écart relatif au-delà
    duquel le BFR d'un exercice est jugé anormal par rapport à l'historique."""
    ponts = [
        pont_exercice(ce, exercices[i - 1] if i else None, retraitements, taux)
        for i, ce in enumerate(exercices)
    ]
    s = SyntheseNormative(taux_impot=taux, ponts=ponts)
    if not exercices:
        return s
    dernier = exercices[-1]
    s.date_reference = dernier.date
    a = calculer_agregats(dernier)
    s.dette_financiere_nette = a["dette_financiere_nette"]
    for code, libelle in DETTES_ASSIMILEES_AUTO:
        v = dernier.valeur(code)
        if v:
            s.dettes_assimilees.append(
                ElementBilan(libelle=libelle, montant=v, code_bnb=code, automatique=True)
            )
    bilan = [
        r
        for r in retraitements
        if r.exercice == dernier.date and r.niveau_effectif is NiveauRetraitement.BILAN
    ]
    for r in bilan:
        el = ElementBilan(
            libelle=r.libelle,
            montant=r.montant,
            code_bnb=r.code_bnb,
            automatique=False,
            retraitement_id=r.id,
            justification=r.justification,
        )
        if r.categorie is CategorieRetraitement.DETTE_ASSIMILEE:
            s.dettes_assimilees.append(el)
        elif r.categorie is CategorieRetraitement.HORS_EXPLOITATION:
            s.actifs_hors_exploitation.append(el)
    total_da = sum((d.montant or ZERO for d in s.dettes_assimilees), ZERO)
    s.dette_nette_ajustee = _calc(
        None
        if s.dette_financiere_nette.valeur is None
        else s.dette_financiere_nette.valeur + total_da,
        "dette financière nette + dettes assimilées",
        s.dette_financiere_nette.notes,
        dette_financiere_nette=s.dette_financiere_nette.valeur,
        dettes_assimilees=total_da,
    )
    s.total_hors_exploitation = _calc(
        sum((x.montant or ZERO for x in s.actifs_hors_exploitation), ZERO),
        "Σ actifs hors exploitation retenus",
    )
    for code, libelle in PISTES_HORS_EXPLOITATION:
        v = dernier.valeur(code)
        if v:
            s.pistes_hors_exploitation.append(
                ElementBilan(libelle=libelle, montant=v, code_bnb=code, automatique=True)
            )
    _bfr_normatif(s, exercices, retraitements, seuil_bfr)
    return s


def _controle_bfr(
    s: SyntheseNormative, agr: list[dict[str, Calcul]], dates: list[date], seuil: Decimal
) -> Decimal | None:
    """Historique du BFR en jours d'activité, référence (médiane) et anomalies annuelles.

    Renvoie la référence (ratio BFR / activité) ou `None` si elle n'est pas calculable."""
    s.seuil_anomalie_bfr = seuil
    ratios: list[Decimal | None] = []
    for a, d in zip(agr, dates, strict=True):
        bfr, act = a["bfr_exploitation"].valeur, a["base_activite"].valeur
        ratio = diviser(bfr, act) if act is not None and act > 0 else None
        ratios.append(ratio)
        s.bfr_historique.append(
            PointBfr(
                date_cloture=d,
                bfr=bfr,
                activite=act,
                jours=None if ratio is None else ratio * JOURS,
            )
        )
    reference = mediane(ratios)
    disponibles = [r for r in ratios if r is not None]
    if reference is None:
        return None
    s.bfr_reference_jours = _calc(
        reference * JOURS,
        "médiane des (BFR / activité × 365) des exercices analysés",
        [f"{len(disponibles)} exercice(s) avec BFR et activité connus"],
        mediane_ratio=reference,
    )
    if len(disponibles) < MIN_EXERCICES_ANOMALIE or reference == 0:
        s.bfr_reference_jours.notes.append(
            "anomalies non testées : moins de 3 exercices ou référence nulle"
        )
        return reference
    for point, ratio in zip(s.bfr_historique, ratios, strict=True):
        if ratio is None:
            continue
        point.ecart_relatif = abs(ratio - reference) / abs(reference)
        point.anomalie = point.ecart_relatif > seuil
        if point.anomalie:
            s.alertes.append(
                Alerte(
                    code="bfr_anomalie",
                    niveau=NiveauAlerte.ATTENTION,
                    message=(
                        f"BFR {point.date_cloture:%d/%m/%Y} : "
                        f"{texte_entier(point.jours or ZERO)} jours d'activité pour une "
                        f"référence historique de {texte_entier(reference * JOURS)} jours (écart "
                        f"{texte_pourcentage(point.ecart_relatif)} > seuil "
                        f"{texte_pourcentage(seuil)})."
                    ),
                )
            )
    return reference


def _bfr_normatif(
    s: SyntheseNormative,
    exercices: Sequence[ComptesExercice],
    retraitements: Sequence[Retraitement],
    seuil: Decimal,
) -> None:
    dernier = exercices[-1]
    agr = [calculer_agregats(ce) for ce in exercices]
    s.bfr = agr[-1]["bfr_exploitation"]
    reference = _controle_bfr(s, agr, [ce.date for ce in exercices], seuil)
    saisi = next(
        (
            r
            for r in retraitements
            if r.exercice == dernier.date and r.categorie is CategorieRetraitement.BFR_NORMATIF
        ),
        None,
    )
    base_n = agr[-1]["base_activite"].valeur
    if reference is not None and base_n is not None:
        s.bfr_proposition = reference * base_n
    if saisi is not None:
        s.bfr_normatif = _calc(
            saisi.montant, "BFR normatif retenu par l'analyste", [saisi.justification]
        )
    elif s.bfr_historique and s.bfr_historique[-1].anomalie:
        point = s.bfr_historique[-1]
        s.bfr_saisie_requise = True
        s.bfr_normatif = _calc(
            None,
            "saisie de l'analyste requise",
            [
                f"BFR du dernier exercice anormal (écart "
                f"{texte_pourcentage(point.ecart_relatif or ZERO)} à la référence historique, "
                f"seuil {texte_pourcentage(seuil)}) : l'historique n'est pas représentatif",
                "proposition mécanique, à titre indicatif : "
                f"{texte_entier(s.bfr_proposition or ZERO)} €",
            ],
            reference_ratio=reference,
            activite=base_n,
        )
        s.alertes.append(
            Alerte(
                code="bfr_normatif_requis",
                niveau=NiveauAlerte.CRITIQUE,
                message=(
                    "BFR normatif à saisir (étape Retraitements, catégorie « BFR normatif ») : "
                    "le BFR du dernier exercice s'écarte trop de son historique."
                ),
            )
        )
    elif s.bfr_proposition is not None:
        s.bfr_normatif = _calc(
            s.bfr_proposition,
            "médiane(BFR / activité) × activité du dernier exercice",
            agr[-1]["base_activite"].notes,
            reference_ratio=reference,
            activite=base_n,
        )
    else:
        montants = [a["bfr_exploitation"].valeur for a in agr]
        s.bfr_normatif = _calc(
            mediane(montants),
            "médiane des BFR historiques",
            ["activité inconnue : médiane des montants, sans contrôle d'anomalie"],
        )
    if s.bfr is not None and s.bfr.valeur is not None and s.bfr_normatif.valeur is not None:
        s.ecart_bfr = _calc(
            s.bfr.valeur - s.bfr_normatif.valeur,
            "BFR du dernier exercice − BFR normatif",
            [
                "écart positif : BFR excédentaire (à ajouter à la valeur des fonds "
                "propres) ; négatif : à déduire"
            ],
            bfr=s.bfr.valeur,
            bfr_normatif=s.bfr_normatif.valeur,
        )


__all__ = [
    "MontantOpt",
    "PointBfr",
    "SyntheseNormative",
    "TauxImpot",
    "impot",
    "synthese_normative",
]

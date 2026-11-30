"""Ratios d'analyse financière (SPEC §8). Une fonction documentée par ratio.

Conventions :
- les pourcentages sont des fractions (0.10 = 10 %) ; « activité » = chiffre d'affaires (70) ou, à
  défaut (schéma abrégé / micro sans CA), la marge brute (9900) — la bascule est notée ;
- les montants du compte de résultats sont annualisés si l'exercice ne dure pas 12 mois ;
- les ratios de bilan utilisent la moyenne des soldes N et N-1 quand N-1 est disponible ;
- un ratio non calculable vaut `None` avec la raison en note (jamais 0).
Seuils : repères usuels d'analyse financière d'entreprise, à adapter au secteur (source indiquée
« repère usuel » ; aucun seuil n'est une norme légale).
"""

from __future__ import annotations

from decimal import Decimal, localcontext

from app.core.comptes import Calcul, moyenne, ratio
from app.core.decimal_utils import CONTEXTE, ZERO
from app.ratios.base import ContexteRatio, FamilleRatio
from app.ratios.base import ratio as enregistrer

JOURS = Decimal(365)
UN = Decimal(1)
REPERE = "Repère usuel d'analyse financière (à adapter au secteur)"
F = FamilleRatio


def _c(
    valeur: Decimal | None, formule: str, notes: list[str] | None = None, **entrees: Decimal | None
) -> Calcul:
    return Calcul(valeur=valeur, formule=formule, entrees=dict(entrees), notes=notes or [])


def _ca_requis(x: ContexteRatio, formule: str) -> Calcul | None:
    if x.a["chiffre_affaires"].valeur is None:
        return _c(
            None,
            formule,
            [
                "chiffre d'affaires non publié : ratio non calculable "
                "(saisissable à l'étape Validation, code 70)"
            ],
        )
    return None


def _prec(x: ContexteRatio, cle: str) -> Calcul | None:
    return x.a_prec[cle] if x.a_prec else None


# --- Rentabilité ----------------------------------------------------------------------------------
@enregistrer(
    id="marge_brute",
    libelle="Marge brute",
    famille=F.RENTABILITE,
    formule="marge brute ÷ 70",
    codes=("70", "9900", "60", "61"),
    interpretation="Part du chiffre d'affaires restant après achats et services.",
    source=REPERE,
)
def marge_brute(x: ContexteRatio) -> Calcul:
    """Marge brute ÷ chiffre d'affaires.

    Formule : complet (70 + 71 + 72 + 74 + 76A − 60 − 61) ÷ 70 ; abrégé 9900 ÷ 70.
    Non calculable sans CA. Source : définition usuelle.
    """
    return _ca_requis(x, "marge brute ÷ 70") or ratio(
        x.a["marge_brute"], x.a["chiffre_affaires"], "marge brute ÷ 70"
    )


@enregistrer(
    id="marge_ebitda",
    libelle="Marge d'EBITDA",
    famille=F.RENTABILITE,
    formule="(9901 + 630 + 631/4 + 635/8) ÷ activité",
    codes=("9901", "630", "631/4", "635/8", "70", "9900"),
    interpretation="Rentabilité opérationnelle avant amortissements.",
    source=REPERE,
    sens="haut",
    bon="0.10",
    alerte="0.05",
    seuil="≥ 10 % sain, < 5 % faible",
)
def marge_ebitda(x: ContexteRatio) -> Calcul:
    """EBITDA comptable ÷ activité (CA, ou marge brute 9900 à défaut).

    EBITDA = 9901 + 630 + 631/4 + 635/8. Source : définition usuelle.
    """
    return ratio(x.a["ebitda"], x.a["base_activite"], "EBITDA ÷ activité")


@enregistrer(
    id="marge_ebit",
    libelle="Marge d'exploitation (EBIT)",
    famille=F.RENTABILITE,
    formule="9901 ÷ activité",
    codes=("9901", "70", "9900"),
    interpretation="Résultat d'exploitation par euro d'activité.",
    source=REPERE,
    sens="haut",
    bon="0.05",
    alerte="0",
)
def marge_ebit(x: ContexteRatio) -> Calcul:
    """Résultat d'exploitation (9901) ÷ activité. Source : définition usuelle."""
    return ratio(x.a["ebit"], x.a["base_activite"], "9901 ÷ activité")


@enregistrer(
    id="marge_nette",
    libelle="Marge nette",
    famille=F.RENTABILITE,
    formule="9904 ÷ activité",
    codes=("9904", "70", "9900"),
    interpretation="Résultat de l'exercice par euro d'activité.",
    source=REPERE,
    sens="haut",
    bon="0.05",
    alerte="0",
)
def marge_nette(x: ContexteRatio) -> Calcul:
    """Résultat de l'exercice (9904) ÷ activité. Source : définition usuelle."""
    return ratio(x.a["resultat_net"], x.a["base_activite"], "9904 ÷ activité")


@enregistrer(
    id="roe",
    libelle="Rentabilité des fonds propres (ROE)",
    famille=F.RENTABILITE,
    formule="9904 ÷ moyenne(10/15)",
    codes=("9904", "10/15"),
    interpretation="Rendement comptable des capitaux propres, à comparer au coût des "
    "fonds propres.",
    source=REPERE,
    sens="haut",
    bon="0.10",
    alerte="0",
)
def roe(x: ContexteRatio) -> Calcul:
    """9904 ÷ capitaux propres moyens (10/15 N et N-1). Source : définition usuelle."""
    return ratio(
        x.a["resultat_net"],
        moyenne(x.a["capitaux_propres"], _prec(x, "capitaux_propres")),
        "9904 ÷ moyenne(10/15)",
    )


@enregistrer(
    id="roa",
    libelle="Rentabilité de l'actif (ROA)",
    famille=F.RENTABILITE,
    formule="9901 ÷ moyenne(20/58)",
    codes=("9901", "20/58"),
    interpretation="Résultat d'exploitation généré par euro d'actif.",
    source=REPERE,
    sens="haut",
    bon="0.05",
    alerte="0",
)
def roa(x: ContexteRatio) -> Calcul:
    """Résultat d'exploitation (9901) ÷ total du bilan moyen. Source : définition usuelle."""
    return ratio(
        x.a["ebit"], moyenne(x.a["total_bilan"], _prec(x, "total_bilan")), "9901 ÷ moyenne(20/58)"
    )


@enregistrer(
    id="roce",
    libelle="Rentabilité des capitaux employés (ROCE)",
    famille=F.RENTABILITE,
    formule="9901 × (1 − ISOC) ÷ moyenne(10/15 + dette fin. nette)",
    codes=("9901", "10/15", "170/4", "42", "43", "50/53", "54/58"),
    interpretation="Rendement après impôt des capitaux employés, à comparer au WACC.",
    source=REPERE,
    sens="haut",
    bon="0.08",
    alerte="0",
)
def roce(x: ContexteRatio) -> Calcul:
    """EBIT × (1 − taux ISOC) ÷ capitaux employés moyens.

    Capitaux employés = 10/15 + (170/4 + 42 + 43 − 50/53 − 54/58). Source : définition usuelle.
    """

    def employes(a: dict[str, Calcul] | None) -> Calcul | None:
        if a is None:
            return None
        cp, dfn = a["capitaux_propres"].valeur, a["dette_financiere_nette"].valeur
        return _c(None if cp is None or dfn is None else cp + dfn, "10/15 + dette fin. nette")

    ce_n = employes(x.a)
    assert ce_n is not None  # noqa: S101
    ebit = x.a["ebit"]
    nopat = _c(
        None if ebit.valeur is None else ebit.valeur * (UN - x.isoc),
        "9901 × (1 − ISOC)",
        ebit.notes,
    )
    return ratio(
        nopat, moyenne(ce_n, employes(x.a_prec)), "9901 × (1 − ISOC) ÷ moyenne(capitaux employés)"
    )


@enregistrer(
    id="va_par_etp",
    libelle="Valeur ajoutée par ETP",
    famille=F.RENTABILITE,
    formule="(marge brute − 76A) ÷ ETP (9087 ou 1003)",
    codes=("9900", "76A", "9087"),
    interpretation="Productivité apparente du personnel.",
    source=REPERE,
    unite="euros_etp",
)
def va_par_etp(x: ContexteRatio) -> Calcul:
    """Valeur ajoutée (marge brute hors non récurrent) ÷ effectif moyen en ETP (non nul).

    ETP : 9087 (annexe), à défaut 1003 (bilan social). Non calculable en micro sans bilan
    social. Source : définition usuelle.
    """
    return ratio(x.a["valeur_ajoutee"], x.a["etp"], "valeur ajoutée ÷ ETP")


@enregistrer(
    id="frais_personnel_va",
    libelle="Frais de personnel / valeur ajoutée",
    famille=F.RENTABILITE,
    formule="62 ÷ (marge brute − 76A)",
    codes=("62", "9900", "76A"),
    interpretation="Part de la valeur ajoutée absorbée par le personnel.",
    source=REPERE,
    sens="bas",
    bon="0.70",
    alerte="0.90",
)
def frais_personnel_va(x: ContexteRatio) -> Calcul:
    """Rémunérations et charges sociales (62) ÷ valeur ajoutée ; non significatif si VA ≤ 0."""
    va = x.a["valeur_ajoutee"]
    if va.valeur is not None and va.valeur <= 0:
        return _c(None, "62 ÷ valeur ajoutée", ["valeur ajoutée négative ou nulle"])
    return ratio(x.ce.somme([(1, "62")], "62"), va, "62 ÷ valeur ajoutée")


# --- Croissance et stabilité ----------------------------------------------------------------------
def _tcam(x: ContexteRatio, cle: str, libelle: str) -> Calcul:
    serie = [(a[cle].valeur, ce.date) for a, ce in zip(x.agregats, x.serie, strict=True)]
    connus = [(v, d) for v, d in serie if v is not None]
    formule = f"({libelle} N ÷ {libelle} initial)^(1/n) − 1"
    if len(connus) < 2:
        return _c(None, formule, ["moins de deux exercices disponibles"])
    (debut, d0), (fin, d1) = connus[0], connus[-1]
    annees = Decimal((d1 - d0).days) / JOURS
    if debut <= 0 or fin <= 0 or annees <= 0:
        return _c(
            None,
            formule,
            ["valeur initiale ou finale négative ou nulle : TCAM non défini"],
            initial=debut,
            final=fin,
        )
    with localcontext(CONTEXTE):
        valeur = (fin / debut) ** (UN / annees) - UN
    return _c(
        valeur, formule, [f"sur {annees.quantize(Decimal('0.1'))} an(s)"], initial=debut, final=fin
    )


@enregistrer(
    id="tcam_activite",
    libelle="Croissance annuelle moyenne de l'activité",
    famille=F.CROISSANCE,
    formule="(activité N ÷ activité initiale)^(1/n) − 1",
    codes=("70", "9900"),
    interpretation="Rythme de croissance du CA (ou de la marge brute en schéma abrégé sans CA).",
    source=REPERE,
    sens="haut",
    bon="0.03",
    alerte="0",
)
def tcam_activite(x: ContexteRatio) -> Calcul:
    """Taux de croissance annuel moyen de l'activité depuis le premier exercice disponible.

    Utilise le CA si tous les exercices le publient, sinon la marge brute. Source : usuelle.
    """
    cle = (
        "chiffre_affaires"
        if all(a["chiffre_affaires"].valeur is not None for a in x.agregats)
        else "marge_brute"
    )
    c = _tcam(x, cle, "70" if cle == "chiffre_affaires" else "marge brute")
    if cle == "marge_brute":
        c.notes.append("CA non publié sur toute la période : croissance de la marge brute")
    return c


@enregistrer(
    id="tcam_marge_brute",
    libelle="Croissance annuelle moyenne de la marge brute",
    famille=F.CROISSANCE,
    formule="(marge brute N ÷ initiale)^(1/n) − 1",
    codes=("9900",),
    interpretation="Évolution de la marge brute.",
    source=REPERE,
)
def tcam_marge_brute(x: ContexteRatio) -> Calcul:
    """TCAM de la marge brute (9900 ou équivalent complet). Source : usuelle."""
    return _tcam(x, "marge_brute", "marge brute")


@enregistrer(
    id="tcam_ebitda",
    libelle="Croissance annuelle moyenne de l'EBITDA",
    famille=F.CROISSANCE,
    formule="(EBITDA N ÷ initial)^(1/n) − 1",
    codes=("9901", "630", "631/4", "635/8"),
    interpretation="Évolution de l'EBITDA.",
    source=REPERE,
)
def tcam_ebitda(x: ContexteRatio) -> Calcul:
    """TCAM de l'EBITDA comptable. Source : usuelle."""
    return _tcam(x, "ebitda", "EBITDA")


@enregistrer(
    id="cv_resultats",
    libelle="Coefficient de variation du résultat",
    famille=F.CROISSANCE,
    formule="écart-type(9904) ÷ |moyenne(9904)|",
    codes=("9904",),
    interpretation="Instabilité des résultats (plus il est élevé, moins le bénéfice "
    "historique est représentatif).",
    source=REPERE,
    unite="multiple",
    sens="bas",
    bon="0.25",
    alerte="0.75",
)
def cv_resultats(x: ContexteRatio) -> Calcul:
    """Écart-type (population) ÷ |moyenne| des résultats 9904 jusqu'à l'exercice. Usuel."""
    valeurs = [a["resultat_net"].valeur for a in x.agregats if a["resultat_net"].valeur is not None]
    formule = "écart-type(9904) ÷ |moyenne(9904)|"
    if len(valeurs) < 3:
        return _c(None, formule, ["au moins trois exercices nécessaires"])
    with localcontext(CONTEXTE):
        m = sum(valeurs, ZERO) / len(valeurs)
        variance = sum(((v - m) ** 2 for v in valeurs), ZERO) / len(valeurs)
        if m == 0:
            return _c(None, formule, ["moyenne nulle"])
        return _c(variance.sqrt() / abs(m), formule, [f"{len(valeurs)} exercices"], moyenne=m)


# --- Liquidité ------------------------------------------------------------------------------------
@enregistrer(
    id="liquidite_generale",
    libelle="Liquidité générale",
    famille=F.LIQUIDITE,
    formule="29/58 ÷ 42/48",
    codes=("29/58", "42/48"),
    interpretation="Couverture des dettes à un an par les actifs circulants.",
    source="SPEC §8 ; " + REPERE,
    unite="multiple",
    sens="haut",
    bon="1.5",
    alerte="1",
    seuil="> 1,5 confortable ; < 1 tension",
)
def liquidite_generale(x: ContexteRatio) -> Calcul:
    """Actifs circulants (29/58) ÷ dettes à un an au plus (42/48).

    Variante BNB : sans 29 et avec 492/3 au dénominateur (non retenue, conforme à la SPEC).
    """
    return ratio(
        x.ce.somme([(1, "29/58")], "29/58"), x.ce.somme([(1, "42/48")], "42/48"), "29/58 ÷ 42/48"
    )


@enregistrer(
    id="liquidite_reduite",
    libelle="Liquidité réduite",
    famille=F.LIQUIDITE,
    formule="(29/58 − 3) ÷ 42/48",
    codes=("29/58", "3", "42/48"),
    interpretation="Liquidité hors stocks.",
    source=REPERE,
    unite="multiple",
    sens="haut",
    bon="1",
    alerte="0.7",
)
def liquidite_reduite(x: ContexteRatio) -> Calcul:
    """(Actifs circulants − stocks) ÷ dettes à un an. Source : usuelle."""
    return ratio(
        x.ce.somme([(1, "29/58"), (-1, "3")]),
        x.ce.somme([(1, "42/48")], "42/48"),
        "(29/58 − 3) ÷ 42/48",
    )


@enregistrer(
    id="tresorerie_nette",
    libelle="Trésorerie nette",
    famille=F.LIQUIDITE,
    formule="50/53 + 54/58 − 43",
    codes=("50/53", "54/58", "43"),
    interpretation="Disponibilités nettes des dettes financières à court terme.",
    source=REPERE,
    unite="euros",
    sens="haut",
    bon="0",
    alerte="0",
)
def tresorerie_nette(x: ContexteRatio) -> Calcul:
    """Placements + disponibilités − dettes financières à un an (43). Source : usuelle."""
    return x.ce.somme([(1, "50/53"), (1, "54/58"), (-1, "43")])


@enregistrer(
    id="bfr_jours",
    libelle="BFR d'exploitation en jours d'activité",
    famille=F.LIQUIDITE,
    formule="(3 + 40 − 44 − 46 − 45) ÷ activité × 365",
    codes=("3", "40", "44", "46", "45"),
    interpretation="Besoin de financement du cycle d'exploitation.",
    source=REPERE,
    unite="jours",
)
def bfr_jours(x: ContexteRatio) -> Calcul:
    """BFR d'exploitation ÷ activité × 365. Source : usuelle."""
    return ratio(x.a["bfr_exploitation"], x.a["base_activite"], "BFR ÷ activité × 365", JOURS)


# --- Activité -------------------------------------------------------------------------------------
@enregistrer(
    id="dso",
    libelle="Délai de recouvrement clients (DSO)",
    famille=F.ACTIVITE,
    formule="40 ÷ (70 × (1 + TVA)) × 365",
    codes=("40", "70"),
    interpretation="Nombre de jours de crédit accordé aux clients.",
    source="SPEC §8 ; " + REPERE,
    unite="jours",
    sens="bas",
    bon="45",
    alerte="90",
)
def dso(x: ContexteRatio) -> Calcul:
    """Créances commerciales (40) ÷ CA TVAC × 365 (taux de TVA : hypothèse du dossier)."""
    ca = x.a["chiffre_affaires"]
    tvac = _c(None if ca.valeur is None else ca.valeur * (UN + x.tva), "70 × (1 + TVA)")
    return _ca_requis(x, "40 ÷ (70 × (1 + TVA)) × 365") or ratio(
        x.ce.somme([(1, "40")], "40"), tvac, "40 ÷ (70 × (1 + TVA)) × 365", JOURS
    )


@enregistrer(
    id="dpo",
    libelle="Délai de paiement fournisseurs (DPO)",
    famille=F.ACTIVITE,
    formule="44 ÷ ((60 + 61) × (1 + TVA)) × 365",
    codes=("44", "60", "61", "60/61"),
    interpretation="Nombre de jours de crédit obtenu des fournisseurs.",
    source="SPEC §8",
    unite="jours",
)
def dpo(x: ContexteRatio) -> Calcul:
    """Dettes commerciales (44) ÷ achats et services TVAC × 365.

    Achats et services : 60 + 61 (complet) ou 60/61 (abrégé, mention facultative).
    """
    achats = (
        x.ce.somme([(1, "60"), (1, "61")])
        if x.ce.schema and x.ce.schema.value == "complet"
        else x.ce.somme([(1, "60/61")], "60/61")
    )
    if achats.valeur is None:
        return _c(
            None,
            "44 ÷ ((60 + 61) × (1 + TVA)) × 365",
            ["achats et services non publiés (mention facultative)"],
        )
    tvac = _c(achats.valeur * (UN + x.tva), "(60 + 61) × (1 + TVA)")
    return ratio(x.ce.somme([(1, "44")], "44"), tvac, "44 ÷ ((60 + 61) × (1 + TVA)) × 365", JOURS)


@enregistrer(
    id="dio",
    libelle="Rotation des stocks (DIO)",
    famille=F.ACTIVITE,
    formule="3 ÷ 60 × 365",
    codes=("3", "60"),
    interpretation="Nombre de jours de stock.",
    source="SPEC §8",
    unite="jours",
)
def dio(x: ContexteRatio) -> Calcul:
    """Stocks (3) ÷ approvisionnements et marchandises (60) × 365 — schéma complet seulement."""
    if not (x.ce.schema and x.ce.schema.value == "complet"):
        return _c(None, "3 ÷ 60 × 365", ["60 non publié séparément en abrégé / micro"])
    return ratio(x.ce.somme([(1, "3")], "3"), x.ce.somme([(1, "60")], "60"), "3 ÷ 60 × 365", JOURS)


@enregistrer(
    id="rotation_actif",
    libelle="Rotation de l'actif",
    famille=F.ACTIVITE,
    formule="activité ÷ moyenne(20/58)",
    codes=("70", "9900", "20/58"),
    interpretation="Activité générée par euro d'actif.",
    source=REPERE,
    unite="multiple",
)
def rotation_actif(x: ContexteRatio) -> Calcul:
    """Activité ÷ total du bilan moyen. Source : usuelle."""
    return ratio(
        x.a["base_activite"],
        moyenne(x.a["total_bilan"], _prec(x, "total_bilan")),
        "activité ÷ moyenne(20/58)",
    )


# --- Solvabilité ----------------------------------------------------------------------------------
@enregistrer(
    id="solvabilite",
    libelle="Solvabilité (fonds propres / total)",
    famille=F.SOLVABILITE,
    formule="10/15 ÷ 10/49",
    codes=("10/15", "10/49"),
    interpretation="Part du bilan financée par les capitaux propres.",
    source=REPERE,
    sens="haut",
    bon="0.30",
    alerte="0.15",
    seuil="> 30 % solide ; < 15 % fragile",
)
def solvabilite(x: ContexteRatio) -> Calcul:
    """Capitaux propres (10/15) ÷ total du passif (10/49). Source : usuelle."""
    return ratio(
        x.ce.somme([(1, "10/15")], "10/15"), x.ce.somme([(1, "10/49")], "10/49"), "10/15 ÷ 10/49"
    )


@enregistrer(
    id="gearing",
    libelle="Endettement net / fonds propres (gearing)",
    famille=F.SOLVABILITE,
    formule="(170/4 + 42 + 43 − 50/53 − 54/58) ÷ 10/15",
    codes=("170/4", "42", "43", "50/53", "54/58", "10/15"),
    interpretation="Levier financier ; négatif = trésorerie nette positive.",
    source=REPERE,
    unite="multiple",
    sens="bas",
    bon="0.5",
    alerte="1.5",
)
def gearing(x: ContexteRatio) -> Calcul:
    """Dette financière nette ÷ capitaux propres. Source : usuelle."""
    return ratio(
        x.a["dette_financiere_nette"], x.a["capitaux_propres"], "dette financière nette ÷ 10/15"
    )


@enregistrer(
    id="dette_nette_ebitda",
    libelle="Dette financière nette / EBITDA",
    famille=F.SOLVABILITE,
    formule="dette financière nette ÷ EBITDA",
    codes=("170/4", "42", "43", "50/53", "54/58", "9901", "630"),
    interpretation="Années d'EBITDA nécessaires pour rembourser la dette nette.",
    source=REPERE,
    unite="multiple",
    sens="bas",
    bon="2",
    alerte="4",
)
def dette_nette_ebitda(x: ContexteRatio) -> Calcul:
    """Dette financière nette ÷ EBITDA comptable ; non significatif si l'EBITDA est ≤ 0."""
    e = x.a["ebitda"]
    if e.valeur is not None and e.valeur <= 0:
        return _c(None, "dette nette ÷ EBITDA", ["EBITDA négatif ou nul : non significatif"])
    return ratio(x.a["dette_financiere_nette"], e, "dette financière nette ÷ EBITDA")


@enregistrer(
    id="couverture_interets",
    libelle="Couverture des charges d'intérêts",
    famille=F.SOLVABILITE,
    formule="9901 ÷ 650 (65 en abrégé / micro)",
    codes=("9901", "650", "65"),
    interpretation="Nombre de fois que le résultat d'exploitation couvre les intérêts.",
    source=REPERE,
    unite="multiple",
    sens="haut",
    bon="5",
    alerte="2",
)
def couverture_interets(x: ContexteRatio) -> Calcul:
    """Résultat d'exploitation ÷ charges d'intérêts (650 ; 65 en abrégé, approximation)."""
    return ratio(x.a["ebit"], x.a["charges_interets"], "9901 ÷ charges d'intérêts")


@enregistrer(
    id="capacite_remboursement",
    libelle="Capacité de remboursement",
    famille=F.SOLVABILITE,
    formule="(170/4 + 42 + 43) ÷ CAF",
    codes=("170/4", "42", "43", "9904", "630"),
    interpretation="Années de CAF nécessaires pour rembourser les dettes financières.",
    source=REPERE,
    unite="annees",
    sens="bas",
    bon="3",
    alerte="7",
)
def capacite_remboursement(x: ContexteRatio) -> Calcul:
    """Dettes financières ÷ capacité d'autofinancement ; non significatif si CAF ≤ 0.

    CAF = 9904 + 630 + 631/4 + 635/8 + 680 − 780.
    """
    caf = x.a["caf"]
    if caf.valeur is not None and caf.valeur <= 0:
        return _c(None, "dettes financières ÷ CAF", ["CAF négative ou nulle : non significatif"])
    return ratio(x.a["dettes_financieres"], caf, "dettes financières ÷ CAF")


@enregistrer(
    id="autofinancement",
    libelle="Autofinancement des investissements",
    famille=F.SOLVABILITE,
    formule="(CAF − 694/7) ÷ investissements",
    codes=("9904", "630", "694/7", "8169", "8029"),
    interpretation="Part des investissements financée par la CAF après distributions.",
    source=REPERE,
    sens="haut",
    bon="1",
    alerte="0.5",
)
def autofinancement(x: ContexteRatio) -> Calcul:
    """(CAF − bénéfice distribué 694/7) ÷ acquisitions d'immobilisations (annexe)."""
    caf, dist = x.a["caf"], x.a["benefice_distribue"]
    net = _c(
        None if caf.valeur is None or dist.valeur is None else caf.valeur - dist.valeur,
        "CAF − 694/7",
    )
    if x.a["capex"].valeur == ZERO:
        return _c(None, "(CAF − 694/7) ÷ investissements", ["aucun investissement"])
    return ratio(net, x.a["capex"], "(CAF − 694/7) ÷ investissements")


# --- Investissement -------------------------------------------------------------------------------
@enregistrer(
    id="capex_activite",
    libelle="Investissements / activité",
    famille=F.INVESTISSEMENT,
    formule="acquisitions d'immobilisations ÷ activité",
    codes=("8169", "8029", "70"),
    interpretation="Intensité capitalistique.",
    source=REPERE,
)
def capex_activite(x: ContexteRatio) -> Calcul:
    """Acquisitions (8029 + 8169 ; complet : 8021…8025 + 8161…8166) ÷ activité."""
    return ratio(x.a["capex"], x.a["base_activite"], "investissements ÷ activité")


@enregistrer(
    id="capex_amortissements",
    libelle="Investissements / amortissements",
    famille=F.INVESTISSEMENT,
    formule="acquisitions ÷ 630",
    codes=("8169", "8029", "630"),
    interpretation="> 1 : l'outil se renouvelle ; < 1 durablement : désinvestissement.",
    source=REPERE,
    unite="multiple",
    sens="haut",
    bon="1",
    alerte="0.5",
)
def capex_amortissements(x: ContexteRatio) -> Calcul:
    """Acquisitions d'immobilisations ÷ amortissements (630). Source : usuelle."""
    return ratio(x.a["capex"], x.a["amortissements"], "investissements ÷ 630")


@enregistrer(
    id="vetuste",
    libelle="Vétusté des immobilisations corporelles",
    famille=F.INVESTISSEMENT,
    formule="amortissements cumulés ÷ valeur d'acquisition",
    codes=("8329", "8199"),
    interpretation="Degré d'usure de l'outil de production.",
    source=REPERE,
    sens="bas",
    bon="0.5",
    alerte="0.8",
)
def vetuste(x: ContexteRatio) -> Calcul:
    """8329 ÷ 8199 (abrégé / micro) ; Σ 8321…8326 ÷ Σ 8191…8196 (complet)."""
    return ratio(
        x.a["amortissements_cumules_corporels"],
        x.a["valeur_brute_corporelle"],
        "amortissements cumulés ÷ valeur d'acquisition",
    )

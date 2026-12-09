"""Accès aux comptes d'un exercice pour l'analyse : valeurs tracées, absences, annualisation.

Règle « rubrique non publiée » (conforme à la pratique des dépôts BNB, où une rubrique vide n'est
pas publiée) :
- une rubrique des états principaux (bilan, compte de résultats, affectations) absente d'un
  exercice extrait d'un dépôt vaut **0**, sauf les mentions facultatives (70, 60/61, 60, 61 en
  schéma abrégé / micro), qui restent **inconnues** (`None`) ;
- une rubrique d'annexe absente vaut 0 si l'exercice provient d'un dépôt complet, et reste
  inconnue s'il a été reconstitué depuis une colonne « exercice précédent » ou depuis un
  document comptable ou une balance (pas d'annexe) ;
- toute valeur supposée nulle est signalée dans les notes du calcul ;
- **état absent** : un exercice qui n'a aucune rubrique du bilan (par exemple reconstitué depuis
  un compte de résultats de logiciel comptable, sans dépôt BNB) a ses rubriques du bilan, de
  l'affectation et de l'annexe **inconnues** ; de même, sans aucune rubrique du compte de
  résultats, celles du compte de résultats sont inconnues. Un état non fourni n'est jamais lu
  comme « tout à zéro ».

Annualisation : les montants du compte de résultats (section 4) et les flux d'annexe
(acquisitions…) d'un exercice qui ne dure pas 12 mois sont ramenés à 12 mois (× 12 / durée) ;
le bilan ne l'est jamais. Le calcul l'indique dans ses notes.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal

from pydantic import Field

from app.core.decimal_utils import ZERO, diviser
from app.core.types import Modele, MontantOpt, TypeSource
from app.extraction.mapping_codes import code_exercice_precedent, referentiel
from app.models.dossier import Exercice, Schema

FACULTATIFS_ABREGE = frozenset({"70", "60/61", "60", "61"})
SECTIONS_PRINCIPALES = frozenset({"3.1", "3.2", "4", "5"})
SECTIONS_BILAN = frozenset({"3.1", "3.2"})
#: sources issues d'un dépôt de la Centrale des bilans (annexe publiée)
SOURCES_DEPOT = frozenset(
    {
        TypeSource.XBRL,
        TypeSource.CSV,
        TypeSource.EXCEL,
        TypeSource.PDF,
        TypeSource.OCR,
        TypeSource.LLM,
    }
)
#: Codes d'annexe qui sont des flux de l'exercice (annualisés comme le compte de résultats)
FLUX_ANNEXE = frozenset(
    {
        "8021",
        "8022",
        "8023",
        "8024",
        "8025",
        "8029",
        "8161",
        "8162",
        "8163",
        "8164",
        "8165",
        "8166",
        "8169",
        "8079",
        "8279",
    }
)


class Calcul(Modele):
    """Valeur calculée tracée : formule lisible, entrées utilisées, notes (hypothèses prises)."""

    valeur: MontantOpt
    formule: str
    entrees: dict[str, MontantOpt] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class ComptesExercice:
    """Lecture des rubriques d'un exercice selon la règle documentée en tête du module."""

    def __init__(self, exercice: Exercice) -> None:
        self.exercice = exercice
        self.schema = exercice.schema_comptes
        self.facteur = (
            Decimal(12) / Decimal(exercice.duree_mois) if exercice.duree_mois != 12 else Decimal(1)
        )
        # section propre de chaque rubrique présente (« 14P » = affectation, pas le bilan)
        ref = referentiel()
        sections = {
            info.section if (info := ref.get(code)) else self._section(code)
            for code, ligne in exercice.lignes.items()
            if ligne.valeur is not None
        }
        self.a_bilan = bool(sections & SECTIONS_BILAN)
        self.a_resultats = "4" in sections
        # annexe : publiée seulement dans un dépôt de la Centrale des bilans ; un exercice issu
        # d'un document comptable ou d'une balance n'en a pas (rubriques d'annexe inconnues)
        types = {ligne.source.type for ligne in exercice.lignes.values()}
        # exercice entièrement saisi à la main : traité comme un dépôt (saisi depuis les comptes)
        self.depot_publie = bool(types & SOURCES_DEPOT) or types <= {TypeSource.SAISIE}

    def etat_absent(self, section: str | None) -> bool:
        """Vrai si l'état auquel appartient la section n'a pas été fourni pour cet exercice."""
        if section is None:
            return False
        if section == "4":
            return not self.a_resultats
        return not self.a_bilan

    @property
    def date(self) -> date:
        return self.exercice.date_cloture

    def _section(self, code: str) -> str | None:
        info = referentiel().get(code_exercice_precedent(code) or code)
        return info.section if info else None

    def publie(self, code: str) -> bool:
        ligne = self.exercice.lignes.get(code)
        return ligne is not None and ligne.valeur is not None

    def valeur(self, code: str, notes: list[str] | None = None) -> Decimal | None:  # noqa: PLR0911
        """Montant (annualisé si flux), 0 si non publié selon la règle, sinon None."""
        ligne = self.exercice.lignes.get(code)
        section = self._section(code)
        if ligne is not None and ligne.valeur is not None:
            v = ligne.valeur
        elif ligne is not None:
            return None  # présente mais illisible : inconnue
        elif self.schema in (Schema.ABREGE, Schema.MICRO) and code in FACULTATIFS_ABREGE:
            return None
        elif self.etat_absent(section):
            if notes is not None:
                notes.append(f"{code} inconnu : état non fourni pour cet exercice")
            return None
        elif section in SECTIONS_PRINCIPALES or (
            section is not None and not self.exercice.comparatif and self.depot_publie
        ):
            if notes is not None:
                notes.append(f"{code} non publié : 0")
            return ZERO
        else:
            return None
        if self.facteur != 1 and (section == "4" or code in FLUX_ANNEXE):
            if notes is not None:
                notes.append(f"{code} annualisé (× 12 / {self.exercice.duree_mois})")
            return v * self.facteur
        return v

    def somme(self, termes: Sequence[tuple[int, str]], formule: str | None = None) -> Calcul:
        """Σ signe × rubrique ; inconnue si l'une des rubriques est inconnue."""
        notes: list[str] = []
        entrees: dict[str, Decimal | None] = {}
        total = ZERO
        connu = True
        for signe, code in termes:
            v = self.valeur(code, notes)
            entrees[code] = v
            if v is None:
                connu = False
            else:
                total += signe * v
        texte = (
            formule
            or " ".join(f"{'+' if s > 0 else '−'} {c}" for s, c in termes).lstrip("+ ").strip()
        )
        return Calcul(valeur=total if connu else None, formule=texte, entrees=entrees, notes=notes)

    def premier_publie(self, codes: Iterable[str]) -> str | None:
        return next((c for c in codes if self.publie(c)), None)


def ratio(
    numerateur: Calcul, denominateur: Calcul, formule: str, facteur: Decimal = Decimal(1)
) -> Calcul:
    """numérateur / dénominateur × facteur ; inconnu si une donnée manque ou dénominateur nul."""
    q = diviser(numerateur.valeur, denominateur.valeur)
    notes = [*numerateur.notes, *denominateur.notes]
    if denominateur.valeur == ZERO:
        notes.append("dénominateur nul : ratio non calculable")
    return Calcul(
        valeur=None if q is None else q * facteur,
        formule=formule,
        entrees={**numerateur.entrees, **denominateur.entrees},
        notes=list(dict.fromkeys(notes)),
    )


def moyenne(a: Calcul, b: Calcul | None) -> Calcul:
    """Moyenne de deux soldes de bilan (début et fin d'exercice) ; à défaut, le solde de fin."""
    if b is None or b.valeur is None or a.valeur is None:
        return a.model_copy(
            update={"notes": [*a.notes, "solde de fin d'exercice (pas de moyenne)"]}
        )
    return Calcul(
        valeur=(a.valeur + b.valeur) / 2,
        formule=f"moyenne({a.formule})",
        entrees=a.entrees,
        notes=[*a.notes, "moyenne des soldes N et N-1"],
    )

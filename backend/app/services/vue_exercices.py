"""Vue « validation » des exercices d'un dossier : lignes enrichies, contrôles, codes manquants."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import Field
from sqlmodel import Session, select

from app.controles.identites import CODES_ESSENTIELS, ResultatIdentite, verifier_exercice
from app.core.types import Modele, MontantOpt, Source, Taux
from app.extraction.mapping_codes import code_exercice_precedent, referentiel
from app.models.db import ExerciceDB, FichierImportDB
from app.models.dossier import Schema
from app.services import depot_dossiers

SEUIL_DOUTEUX = Decimal("0.9")


class LigneVue(Modele):
    code: str
    libelle: str | None
    section: str | None
    valeur: MontantOpt
    valeur_origine: MontantOpt
    statut: str
    confiance: Taux
    douteuse: bool
    source: Source
    commentaire: str | None


class ExerciceVue(Modele):
    date_debut: date | None
    date_cloture: date
    duree_mois: int
    schema_comptes: Schema | None
    code_modele: str | None
    verrouille: bool
    comparatif: bool
    reference_depot: str | None
    fichier_id: int | None
    fichier_nom: str | None
    fichier_format: str | None
    lignes: list[LigneVue] = Field(default_factory=list)
    controles: list[ResultatIdentite] = Field(default_factory=list)
    codes_manquants: list[str] = Field(default_factory=list)


def _ordre(code: str) -> tuple[int, str]:
    info = referentiel().get(code_exercice_precedent(code) or code)
    sections = {"3.1": 1, "3.2": 2, "4": 3, "5": 4}
    return (sections.get(info.section, 5) if info else 6, info.section if info else "")


def exercices_du_dossier(session: Session, dossier_id: int) -> list[ExerciceVue]:
    dossier = depot_dossiers.lire(session, dossier_id)
    meta = {
        e.date_cloture: e
        for e in session.exec(select(ExerciceDB).where(ExerciceDB.dossier_id == dossier_id))
    }
    fichiers = {
        f.id: f
        for f in session.exec(
            select(FichierImportDB).where(FichierImportDB.dossier_id == dossier_id)
        )
    }
    ordre_ref = {c: i for i, c in enumerate(referentiel())}
    vues = []
    for ex in dossier.exercices:
        m = meta[ex.date_cloture]
        fichier = fichiers.get(m.fichier_id) if m.fichier_id else None
        lignes = []
        for code, v in ex.lignes.items():
            info = referentiel().get(code_exercice_precedent(code) or code)
            lignes.append(
                LigneVue(
                    code=code,
                    libelle=info.libelle if info else None,
                    section=info.section if info else None,
                    valeur=v.valeur,
                    valeur_origine=v.valeur_origine,
                    statut=v.statut.value,
                    confiance=v.confiance,
                    douteuse=v.confiance < SEUIL_DOUTEUX or v.valeur is None,
                    source=v.source,
                    commentaire=v.commentaire,
                )
            )
        lignes.sort(key=lambda lg: (_ordre(lg.code), ordre_ref.get(lg.code, 10_000), lg.code))
        valeurs = {c: v.valeur for c, v in ex.lignes.items()}
        arrondi = any((v.source.precision or 0) >= 1 for v in ex.lignes.values())
        schema = ex.schema_comptes
        manquants = (
            [c for c in CODES_ESSENTIELS[schema] if valeurs.get(c) is None] if schema else []
        )
        vues.append(
            ExerciceVue(
                date_debut=ex.date_debut,
                date_cloture=ex.date_cloture,
                duree_mois=ex.duree_mois,
                schema_comptes=schema,
                code_modele=ex.code_modele,
                verrouille=ex.verrouille,
                comparatif=m.comparatif,
                reference_depot=m.reference_depot,
                fichier_id=m.fichier_id,
                fichier_nom=fichier.nom if fichier else None,
                fichier_format=fichier.format if fichier else None,
                lignes=lignes,
                controles=verifier_exercice(valeurs, schema, arrondi),
                codes_manquants=[
                    c for c in manquants if not (c == "70" and schema != Schema.COMPLET)
                ],
            )
        )
    return vues

"""Persistance : un dossier complet survit à l'aller-retour en base et à la duplication."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlmodel import Session

from app.core.types import Source, StatutLigne, TypeSource, ValeurTracee
from app.models.db import creer_moteur, initialiser_base
from app.models.dossier import (
    CategorieRetraitement,
    Contexte,
    Dossier,
    Exercice,
    Hypothese,
    Langue,
    MethodeConfig,
    Retraitement,
    Schema,
    Societe,
)
from app.services import depot_dossiers


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    moteur = creer_moteur(f"sqlite:///{tmp_path / 'd.db'}")
    initialiser_base(moteur)
    with Session(moteur) as s:
        yield s


def _contenu() -> Dossier:
    source = Source(
        type=TypeSource.CSV, fichier="depot.csv", code_bnb="9904", exercice=date(2024, 12, 31)
    )
    return Dossier(
        societe=Societe(denomination="Gamma SRL"),
        exercices=[
            Exercice(
                date_debut=date(2024, 1, 1),
                date_cloture=date(2024, 12, 31),
                duree_mois=12,
                schema_comptes=Schema.MICRO,
                code_modele="m87-f",
                langue=Langue.FR,
                lignes={
                    "9904": ValeurTracee(valeur="20333.96", source=source),
                    "70": ValeurTracee(
                        valeur=None, source=source.model_copy(update={"code_bnb": "70"})
                    ),
                    "62": ValeurTracee(
                        valeur="1000",
                        source=source,
                        statut=StatutLigne.CORRIGE,
                        valeur_origine="900",
                        confiance="0.8",
                    ),
                },
            )
        ],
        retraitements=[
            Retraitement(
                exercice=date(2024, 12, 31),
                categorie=CategorieRetraitement.NON_RECURRENT,
                libelle="Plus-value de cession",
                code_bnb="76A",
                montant="-5000",
                justification="Cession d'un véhicule",
            )
        ],
        hypotheses={
            "prime_taille": Hypothese(
                cle="prime_taille", valeur="0.04", source="Analyste", surchargee=True
            )
        },
        methodes=[
            MethodeConfig(
                instance="M2-liquidation",
                methode_id="M2",
                active=True,
                poids="0.7",
                parametres={"variante": "liquidation"},
            )
        ],
    )


def test_aller_retour_et_duplication(session: Session) -> None:
    cree = depot_dossiers.creer(session, Societe(denomination="Gamma SRL"), Contexte())
    assert cree.id is not None
    depot_dossiers.enregistrer_contenu(session, cree.id, _contenu())

    relu = depot_dossiers.lire(session, cree.id)
    ex = relu.exercices[0]
    assert ex.schema_comptes is Schema.MICRO
    assert ex.lignes["9904"].valeur == Decimal("20333.96")  # exact, stocké en texte
    assert ex.lignes["70"].valeur is None  # donnée absente conservée comme absente
    assert ex.lignes["62"].valeur_origine == Decimal(900)
    assert ex.lignes["62"].statut is StatutLigne.CORRIGE
    assert ex.lignes["9904"].source.fichier == "depot.csv"
    assert relu.retraitements[0].montant == Decimal(-5000)
    assert relu.hypotheses["prime_taille"].valeur == Decimal("0.04")
    assert relu.methodes[0].poids == Decimal("0.7")

    copie = depot_dossiers.dupliquer(session, cree.id)
    assert copie.id != cree.id
    assert copie.exercices[0].lignes == ex.lignes
    assert copie.retraitements[0].libelle == "Plus-value de cession"

    depot_dossiers.supprimer(session, cree.id)
    with pytest.raises(depot_dossiers.DossierIntrouvableError):
        depot_dossiers.lire(session, cree.id)
    assert depot_dossiers.lire(session, copie.id or 0).exercices  # la copie est indépendante

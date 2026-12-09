"""Questionnaire client (phase 13), non contraignant : chaque réponse est facultative.

Les réponses alimentent le moteur de retraitement (familles A, C, E, F, H, L) ; une question sans
réponse reste « information requise » et figure dans le brouillon d'e-mail au client.

Hiérarchie des preuves (processus OPTIVY, P4) : une réponse du client est une déclaration du
dirigeant ; un retraitement qui ne repose que sur elle est au mieux de défendabilité C et n'est
jamais « recommandé ». La case « pièce reçue » (contrat, fiche de rémunération, bail, grand livre)
relève la preuve au niveau des pièces.

Confidentialité : aucun nom de personne n'est demandé (fonction seulement).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.core.types import Modele, Montant, MontantOpt, Taux, TauxOpt


class Dirigeant(Modele):
    fonction: str = Field(min_length=1, max_length=120)
    statut: Literal["salarie", "mandataire", "societe_management"] = "mandataire"
    #: part du temps consacré à la société (fraction) ; vide = temps plein
    temps_consacre: TauxOpt = Field(default=None, ge=0, le=1)
    #: actionnaire sans fonction opérationnelle : aucun coût de remplacement
    actionnaire_passif: bool = False
    #: coût total supporté par la société par exercice (rémunération, charges, avantages,
    #: assurance groupe / EIP, véhicule)
    cout_total: dict[date, Montant] = Field(default_factory=dict)
    #: rémunération brute annuelle de marché propre à cette fonction (sinon repère général)
    remuneration_marche_brute: MontantOpt = None
    source_marche: str | None = Field(default=None, max_length=300)
    compte: str | None = Field(default=None, max_length=40)  # 618, 6201, 613…


class ReponseQuestion(Modele):
    texte: str = Field(default="", max_length=4000)
    document_recu: bool = False


class Questionnaire(Modele):
    dirigeants: list[Dirigeant] = Field(default_factory=list)
    dirigeants_piece: bool = False  # fiches de rémunération, convention de management reçues
    locaux: Literal["proprietaire", "location_tiers", "location_partie_liee"] | None = None
    surface_m2: MontantOpt = Field(default=None, ge=0)
    loyer_partie_liee: dict[date, Montant] = Field(default_factory=dict)
    loyer_piece: bool = False  # bail reçu
    frais_groupe: dict[date, Montant] = Field(default_factory=dict)
    frais_groupe_service_reel: bool | None = None
    frais_groupe_piece: bool = False
    depenses_privees: dict[date, Montant] = Field(default_factory=dict)
    depenses_privees_piece: bool = False  # grand livre, pièces
    depenses_non_admises: dict[date, Montant] = Field(default_factory=dict)
    subsides: Literal["recurrents", "ponctuels", "mixtes"] | None = None
    part_cinq_clients: TauxOpt = Field(default=None, ge=0, le=1)
    #: réponses libres, clé = identifiant de base de la question (« autres_charges_exploitation »)
    reponses: dict[str, ReponseQuestion] = Field(default_factory=dict)
    #: informations comptables manquantes (phase 14) ajoutées aux questions au client depuis
    #: l'écran Import (identifiants « comptes_… » de `retraitements/donnees_manquantes.py`)
    demandes_comptables: list[str] = Field(default_factory=list, max_length=100)
    contact_email: str | None = Field(default=None, max_length=200)
    mis_a_jour_le: datetime | None = None


#: questions dont la réponse est donnée par les champs structurés (clé de question → test)
def repondue_structuree(q: Questionnaire, cle: str) -> bool:  # noqa: PLR0911
    if cle == "remuneration_dirigeant":
        return bool(q.dirigeants)
    if cle == "loyers_parties_liees":
        return q.locaux is not None
    if cle == "immeuble":
        return q.surface_m2 is not None
    if cle == "parties_liees":
        return bool(q.frais_groupe) or q.frais_groupe_service_reel is not None
    if cle == "frais_prives":
        return bool(q.depenses_privees) or bool(q.depenses_non_admises)
    if cle in ("subsides_exploitation", "revue_H"):
        return q.subsides is not None
    if cle == "perimetre_clients":
        return q.part_cinq_clients is not None
    return False


#: pièce reçue pour les questions structurées
def piece_structuree(q: Questionnaire, cle: str) -> bool:
    return {
        "remuneration_dirigeant": q.dirigeants_piece,
        "loyers_parties_liees": q.loyer_piece,
        "parties_liees": q.frais_groupe_piece,
        "frais_prives": q.depenses_privees_piece,
    }.get(cle, False)


__all__ = ["Dirigeant", "Questionnaire", "ReponseQuestion", "Taux"]

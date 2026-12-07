"""Brouillon d'e-mail au client pour les informations manquantes (phase 13), fonction pure.

Liste les questions du moteur de retraitement restées sans réponse (par priorité, avec les
documents demandés) puis les documents encore attendus pour les réponses déjà données. Le
questionnaire est non contraignant : le courriel le rappelle. Chaque question reprend les
chiffres des comptes annuels du client qui la motivent, avec leur rubrique et leur section
(demande de l'utilisateur du 07/12/2026). Aucun envoi : l'utilisateur copie le texte ou l'ouvre
dans sa messagerie. Les recherches en ligne suggérées sont destinées à l'analyste et n'y
figurent pas.
"""

from __future__ import annotations

from app.core.decimal_utils import texte_entier
from app.core.types import Modele
from app.models.dossier import Dossier
from app.presentation.modele import Emetteur
from app.retraitements.qoe_modele import QuestionClient


class BrouillonCourriel(Modele):
    destinataire: str | None
    objet: str
    corps: str
    questions: int  # questions sans réponse
    documents: int  # documents attendus pour des réponses déjà données


def _signature(e: Emetteur) -> str:
    lignes = [x for x in (e.nom, e.fonction, e.societe) if x]
    contact = " — ".join(x for x in (e.telephone, e.email) if x)
    if contact:
        lignes.append(contact)
    return "\n".join(lignes)


def brouillon(
    dossier: Dossier, questions: list[QuestionClient], emetteur: Emetteur
) -> BrouillonCourriel:
    nom = dossier.societe.denomination
    ouvertes = [q for q in questions if not q.repondue]
    attendus = [q for q in questions if q.repondue and not q.document_recu]
    objet = f"{nom} — informations complémentaires pour l'évaluation"
    parties = [
        "Madame, Monsieur,",
        "",
        f"Dans le cadre de l'évaluation de {nom}, nous avons analysé les comptes annuels "
        "déposés à la Banque nationale de Belgique.",
    ]
    if ouvertes:
        parties += [
            "Pour finaliser la normalisation des résultats, nous vous remercions de bien "
            "vouloir nous communiquer les informations suivantes :",
            "",
        ]
        for i, q in enumerate(ouvertes, start=1):
            parties.append(f"{i}. {q.question}")
            if q.localisations:
                parties.append("   Ce que montrent vos comptes annuels déposés à la BNB :")
                parties += [
                    f"   - {lo.exercice[:4]} : {lo.emplacement}, rubrique {lo.code} "
                    f"« {lo.libelle} » : "
                    + (f"{texte_entier(lo.montant)} €" if lo.montant is not None else "non publié")
                    for lo in q.localisations
                ]
            parties.append(f"   Document(s) utile(s) : {q.document}")
        parties.append("")
    if attendus:
        parties.append("Merci également de nous transmettre les documents suivants, qui "
                       "étayeront les réponses déjà fournies :")  # fmt: skip
        parties += [f"- {q.document}" for q in attendus]
        parties.append("")
    if not ouvertes and not attendus:
        parties += [
            "Nous avons bien reçu l'ensemble des informations et documents demandés ; "
            "nous vous en remercions.",
            "",
        ]
    else:
        parties += [
            "Ces informations sont facultatives : à défaut, l'évaluation se poursuit sur la "
            "base des seuls comptes publiés, avec des hypothèses prudentes qui vous seront "
            "communiquées.",
            "",
        ]
    parties += [
        "Nous restons à votre disposition pour toute question.",
        "",
        "Bien à vous,",
        "",
        _signature(emetteur),
    ]
    return BrouillonCourriel(
        destinataire=dossier.questionnaire.contact_email,
        objet=objet,
        corps="\n".join(parties).rstrip() + "\n",
        questions=len(ouvertes),
        documents=len(attendus),
    )

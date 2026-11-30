"""Extraction de secours par LLM (Claude), uniquement pour des codes BNB explicitement manquants.

Garde-fous (règles du projet : l'IA ne calcule rien et n'invente rien) :
- appelée seulement si une clé ANTHROPIC_API_KEY est configurée (sinon désactivée proprement) ;
- on n'envoie que le texte des pages du document et la liste des codes manquants ;
- sortie JSON contrainte par un schéma Pydantic (structured outputs du SDK) ;
- chaque valeur proposée est **revérifiée** : la citation doit figurer telle quelle dans le texte
  de la page indiquée et contenir le code et le montant ; sinon elle est rejetée ;
- les valeurs retenues ont la source « llm », une confiance plafonnée et restent à valider.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from app.core.types import NiveauAlerte, TypeSource
from app.extraction.commun import ajouter_ligne, source
from app.extraction.mapping_codes import referentiel
from app.extraction.nombres import lire_montant_belge
from app.extraction.resultat import ExerciceExtrait, ResultatExtraction

CONFIANCE_LLM = Decimal("0.5")
MAX_TOKENS = 16000


class ValeurProposee(BaseModel):
    code: str = Field(description="Code de rubrique BNB demandé, tel qu'imprimé (ex. 20/58)")
    colonne: Literal["exercice", "exercice_precedent"]
    montant_texte: str = Field(description="Montant exactement comme imprimé (ex. 1.234.567)")
    page: int = Field(description="Numéro de page (1 = première page)")
    citation: str = Field(description="La ligne du document, recopiée mot pour mot")


class ReponseExtraction(BaseModel):
    valeurs: list[ValeurProposee]


class ClientMessages(Protocol):
    """Sous-ensemble du client Anthropic utilisé (permet l'injection d'un client de test)."""

    @property
    def messages(self) -> object: ...


CONSIGNE = (
    "Tu lis des comptes annuels belges (format de la Centrale des Bilans de la BNB). "
    "Pour chaque code de rubrique demandé, trouve sur la ligne portant ce code le montant de la "
    "colonne « Exercice » et, s'il existe, celui de la colonne « Exercice précédent ». "
    "Recopie le montant exactement comme imprimé et la ligne complète en citation. "
    "Si un code n'apparaît pas ou n'a pas de montant, ne renvoie rien pour lui : n'estime jamais "
    "une valeur."
)


def _normaliser(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def completer_par_llm(
    resultat: ResultatExtraction,
    pages: Sequence[str],
    codes_manquants: Sequence[str],
    client: ClientMessages,
    modele: str,
) -> int:
    """Complète l'exercice principal (et le comparatif) avec les valeurs vérifiées. Renvoie le
    nombre de valeurs ajoutées."""
    exercice = resultat.exercice_principal()
    if exercice is None or not codes_manquants:
        return 0
    comparatif: ExerciceExtrait | None = next((e for e in resultat.exercices if e.comparatif), None)
    demandes = [c for c in codes_manquants if c in referentiel()]
    liste = "\n".join(f"- {c} : {referentiel()[c].libelle}" for c in demandes)
    document = "\n\n".join(f"=== PAGE {i} ===\n{t}" for i, t in enumerate(pages, start=1))
    reponse = client.messages.parse(  # type: ignore[attr-defined]
        model=modele,
        max_tokens=MAX_TOKENS,
        system=CONSIGNE,
        messages=[{"role": "user", "content": f"Codes demandés :\n{liste}\n\n{document}"}],
        output_format=ReponseExtraction,
    )
    if getattr(reponse, "stop_reason", None) == "refusal" or reponse.parsed_output is None:
        resultat.alerter(
            "llm_sans_reponse",
            NiveauAlerte.ATTENTION,
            "L'extraction de secours n'a pas produit de réponse exploitable.",
        )
        return 0
    ajoutees = 0
    rejetees: list[str] = []
    for v in reponse.parsed_output.valeurs:
        montant = lire_montant_belge(v.montant_texte)
        page_ok = 1 <= v.page <= len(pages)
        citation = _normaliser(v.citation)
        verifiee = (
            v.code in demandes
            and montant is not None
            and page_ok
            and citation in _normaliser(pages[v.page - 1])
            and v.code in citation
            and v.montant_texte.strip() in citation
        )
        if not verifiee:
            rejetees.append(v.code)
            continue
        cible = exercice if v.colonne == "exercice" else comparatif
        if cible is None or v.code in cible.lignes:
            continue
        src = source(
            TypeSource.LLM,
            resultat.fichier,
            page=v.page,
            texte_brut=v.montant_texte,
            precision=Decimal(1),
            detail=f"proposé par {modele} : « {citation} »",
        )
        ajouter_ligne(resultat, cible, v.code, montant, src, CONFIANCE_LLM)
        ajoutees += 1
    if rejetees:
        resultat.alerter(
            "llm_valeurs_rejetees",
            NiveauAlerte.INFO,
            f"Valeurs proposées par l'IA rejetées (citation introuvable dans le "
            f"document) : {', '.join(sorted(set(rejetees)))}.",
        )
    if ajoutees:
        resultat.alerter(
            "llm_valeurs_ajoutees",
            NiveauAlerte.ATTENTION,
            f"{ajoutees} valeur(s) lue(s) par l'IA de secours : à valider une à une.",
        )
    return ajoutees

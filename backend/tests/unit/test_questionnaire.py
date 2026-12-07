"""Questionnaire client (phase 13) : réponses dans les règles, preuves (P4), brouillon d'e-mail.

Base : quatre exercices fictifs (tests/unit/test_detection_pistes.py), années de référence
2022 à 2024.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.core.comptes import ComptesExercice
from app.models.dossier import Dossier, Societe
from app.models.questionnaire import Dirigeant, Questionnaire, ReponseQuestion
from app.presentation.modele import Emetteur
from app.retraitements.detection import Seuils, detecter_pistes
from app.retraitements.qoe_modele import PisteNormalisation, QuestionClient
from app.services.courriel import brouillon
from tests.unit.test_detection_pistes import (
    ANNEES,
    _comptes,
    _hyp,
    _par_detecteur,
    _poids,
    _rec,
)

D = Decimal
REFS = ("2022-12-31", "2023-12-31", "2024-12-31")
HYP = _hyp(benchmark_remuneration_dirigeant_brute="80", onss_taux_patronal_marchand="0.25",
           benchmark_loyer_m2="100")  # fmt: skip


def _annees(montant: int) -> dict[date, Decimal]:
    return {date(a, 12, 31): D(montant) for a in ANNEES}


def _pistes(
    q: Questionnaire, comptes: list[ComptesExercice] | None = None
) -> list[PisteNormalisation]:
    return detecter_pistes(
        comptes or _comptes(), _poids(), Seuils(), hypotheses=HYP, questionnaire=q
    )


def test_famille_a_couts_declares_et_preuve() -> None:
    # gérant à mi-temps (coût 100) + actionnaire passif (coût 50)
    # marché = 80 × 0,5 × 1,25 = 50 (passif : aucun coût de remplacement) → effet = 150 − 50
    q = Questionnaire(
        dirigeants=[
            Dirigeant(fonction="Gérant", temps_consacre=D("0.5"), cout_total=_annees(100)),
            Dirigeant(fonction="Associé", actionnaire_passif=True, cout_total=_annees(50)),
        ]
    )
    p = _par_detecteur(_pistes(q), "remuneration_dirigeant")
    assert p is not None
    marche = p.options[0]
    assert marche.montants == dict.fromkeys(REFS, D(100)) and marche.defendabilite == "C"
    # déclaration seule (P4) : hausse de l'EBITDA non recommandée, l'option la plus prudente
    # l'emporte à défendabilité égale
    assert _rec(p).ne_pas_retraiter and p.statut_suggestion == "a_valider"
    assert p.preuves == ["declaration_dirigeant"]
    assert "2 dirigeant(s) déclaré(s)" in p.constat
    # pièces reçues : défendabilité B, recommandée
    q.dirigeants_piece = True
    p = _par_detecteur(_pistes(q), "remuneration_dirigeant")
    assert p is not None and _rec(p).id == p.options[0].id
    assert p.statut_suggestion == "recommande" and "contrat" in p.preuves
    # dirigeant sous-payé (coût 10 → effet −40) : la baisse est retenue même sans pièce
    q = Questionnaire(
        dirigeants=[Dirigeant(fonction="Gérant", temps_consacre=D("0.5"), cout_total=_annees(10))]
    )
    p = _par_detecteur(_pistes(q), "remuneration_dirigeant")
    assert p is not None and _rec(p).montants == dict.fromkeys(REFS, D(-40))


def test_famille_c_loyer_partie_liee() -> None:
    # loyer payé 300, marché 100 €/m² × 2 m² (surface du questionnaire) = 200 → effet +100
    q = Questionnaire(
        locaux="location_partie_liee", surface_m2=D(2), loyer_partie_liee=_annees(300)
    )
    p = _par_detecteur(_pistes(q), "loyers_parties_liees")
    assert p is not None and p.type == "anomalie"
    assert _rec(p).montants == dict.fromkeys(REFS, D(100))
    assert _rec(p).defendabilite == "C" and p.statut_suggestion == "a_valider"
    assert any("questionnaire client" in h for h in _rec(p).hypotheses)
    # locaux loués à un tiers : ne pas retraiter, à confirmer
    p = _par_detecteur(_pistes(Questionnaire(locaux="location_tiers")), "loyers_parties_liees")
    assert p is not None and _rec(p).ne_pas_retraiter and p.statut_suggestion == "a_valider"


def test_famille_e_frais_sans_service_reel() -> None:
    q = Questionnaire(frais_groupe=_annees(40), frais_groupe_service_reel=False)
    p = _par_detecteur(_pistes(q), "parties_liees")
    assert p is not None and p.type == "anomalie"
    assert _rec(p).montants == dict.fromkeys(REFS, D(40)) and _rec(p).defendabilite == "C"
    assert p.options[-1].defendabilite == "D"  # « ne pas retraiter » contredit la déclaration
    q.frais_groupe_piece = True
    p = _par_detecteur(_pistes(q), "parties_liees")
    assert p is not None and p.statut_suggestion == "recommande"


def test_famille_f_depenses_privees_et_dna() -> None:
    q = Questionnaire(depenses_privees=_annees(20), depenses_non_admises=_annees(35))
    p = _par_detecteur(_pistes(q), "frais_prives")
    assert p is not None and "Dépenses non admises déclarées" in p.constat
    # sans pièce : estimation (C) chiffrée, mais le montant prouvé (A) reste à obtenir
    assert p.options[1].montants == dict.fromkeys(REFS, D(20))
    assert not p.options[0].chiffree and p.statut_suggestion == "information_requise"
    q.depenses_privees_piece = True
    p = _par_detecteur(_pistes(q), "frais_prives")
    assert p is not None and _rec(p).montants == dict.fromkeys(REFS, D(20))
    assert _rec(p).defendabilite == "A" and p.statut_suggestion == "recommande"


def test_famille_h_et_l() -> None:
    comptes = _comptes({a: {"740": 30} for a in ANNEES})
    p = _par_detecteur(
        _pistes(Questionnaire(subsides="ponctuels"), comptes), "subsides_exploitation"
    )
    assert p is not None and _rec(p).libelle == "Retirer les aides ponctuelles"
    p = _par_detecteur(
        _pistes(Questionnaire(subsides="recurrents"), comptes), "subsides_exploitation"
    )
    assert p is not None and _rec(p).ne_pas_retraiter
    p = _par_detecteur(_pistes(Questionnaire(part_cinq_clients=D("0.6"))), "perimetre_clients")
    assert p is not None and "60" in p.constat and "concentration élevée" in p.constat
    assert _rec(p).ne_pas_retraiter and p.statut_suggestion == "a_valider"


def test_questions_repondues_et_documents() -> None:
    q = Questionnaire(
        dirigeants=[Dirigeant(fonction="Gérant", cout_total=_annees(100))],
        reponses={
            "ajustements_audit": ReponseQuestion(texte="Aucun changement", document_recu=True)
        },
    )
    pistes = _pistes(q)
    a = _par_detecteur(pistes, "remuneration_dirigeant")
    k = _par_detecteur(pistes, "ajustements_audit")
    f = _par_detecteur(pistes, "frais_prives")
    assert a is not None and k is not None and f is not None
    assert a.questions[0].repondue and not a.questions[0].document_recu
    assert k.questions[0].repondue and k.questions[0].reponse == "Aucun changement"
    assert k.questions[0].document_recu and not f.questions[0].repondue


def test_brouillon_courriel() -> None:
    dossier = Dossier(
        societe=Societe(denomination="Société fictive"),
        questionnaire=Questionnaire(contact_email="contact@exemple.be"),
    )
    questions = [
        QuestionClient(piste="a", question="Question ouverte ?", document="Bail", priorite=1),
        QuestionClient(piste="b", question="Déjà répondue", document="Contrat", repondue=True),
        QuestionClient(
            piste="c", question="Tout reçu", document="Facture", repondue=True, document_recu=True
        ),
    ]
    b = brouillon(dossier, questions, Emetteur(nom="Analyste", societe="Cabinet"))
    assert b.destinataire == "contact@exemple.be" and (b.questions, b.documents) == (1, 1)
    assert b.objet == "Société fictive — informations complémentaires pour l'évaluation"
    assert "1. Question ouverte ?" in b.corps and "Document(s) utile(s) : Bail" in b.corps
    assert "- Contrat" in b.corps and "Facture" not in b.corps and "Tout reçu" not in b.corps
    assert "facultatives" in b.corps and b.corps.rstrip().endswith("Analyste\nCabinet")
    vide = brouillon(dossier, [], Emetteur())
    assert "bien reçu l'ensemble" in vide.corps and vide.questions == 0


def test_report_des_montants_du_questionnaire() -> None:
    q = Questionnaire(locaux="location_partie_liee", loyer_partie_liee=_annees(300))
    p = _par_detecteur(_pistes(q), "loyers_parties_liees")
    assert p is not None and p.serie_publiee is not None
    assert p.serie_publiee.source == "questionnaire"
    assert set(p.serie_publiee.valeurs.values()) == {D(300)}
    # repère de marché absent : comptable reporté, normatif à saisir
    assert {x.valeur_comptable for x in p.proposition.values()} == {D(300)}
    assert all(x.valeur_normative is None for x in p.proposition.values())


def test_pourquoi_fondements_et_chiffres_des_questions() -> None:
    from tests.unit.test_detection_pistes import _pistes as pistes_base  # noqa: PLC0415

    p = _par_detecteur(pistes_base({2023: {"640/8": 60}}), "autres_charges_exploitation")
    assert p is not None and "multiple d'évaluation" in p.pourquoi
    assert any("Avis CNC 2016/24" in f for f in p.fondements)
    q = p.questions[0]
    assert q.constat == p.constat
    assert [(lo.code, lo.montant) for lo in q.localisations] == [("640/8", D(60))]
    # le brouillon d'e-mail reprend les chiffres et leur provenance
    dossier = Dossier(societe=Societe(denomination="Société fictive"))
    b = brouillon(dossier, [q], Emetteur())
    assert "Ce que montrent vos comptes annuels déposés à la BNB" in b.corps
    assert "2023 : Compte de résultats, rubrique 640/8" in b.corps and "60 €" in b.corps

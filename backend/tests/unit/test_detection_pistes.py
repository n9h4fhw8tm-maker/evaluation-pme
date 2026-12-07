"""Moteur de retraitement de l'EBITDA (phase 12) : familles A à N, options, P3, P5, statuts.

Données fictives : quatre exercices identiques (base COMPTES_2024, schéma abrégé), modifiés année
par année. EBITDA publié = 9901 + 630 = 100 + 45 = 145 ; chiffre d'affaires non publié ;
matérialité P5 = min(5.000 €, 3 % × 145 = 4,35) = 4,35 €.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.core.comptes import ComptesExercice
from app.core.types import NiveauAlerte, Source, TypeSource, ValeurTracee
from app.models.dossier import (
    CategorieRetraitement,
    Contexte,
    DecisionPiste,
    Dossier,
    Exercice,
    ProfilSociete,
    Retraitement,
    Schema,
    Societe,
)
from app.ratios.analyse import analyser
from app.retraitements.bibliotheque import bibliotheque
from app.retraitements.detection import PisteNormalisation, Seuils, detecter, detecter_pistes
from app.retraitements.hypotheses import HypotheseEffective
from app.retraitements.qoe_modele import OptionRetraitement
from tests.unit.test_analyse import COMPTES_2024, exercice
from tests.unit.test_methodes import PARAMETRES

D = Decimal
ANNEES = (2021, 2022, 2023, 2024)


def _comptes(
    modifs: dict[int, dict[str, int]] | None = None, schema: Schema = Schema.ABREGE
) -> list[ComptesExercice]:
    """Quatre exercices identiques (base COMPTES_2024), modifiés année par année."""
    resultat = []
    for a in ANNEES:
        lignes = dict(COMPTES_2024) | (modifs or {}).get(a, {})
        ex = exercice(lignes, date(a, 12, 31))
        resultat.append(ComptesExercice(ex.model_copy(update={"schema_comptes": schema})))
    return resultat


def _poids() -> dict[str, Decimal]:
    return {"2021-12-31": D(0), "2022-12-31": D("0.2"), "2023-12-31": D("0.3"),
            "2024-12-31": D("0.5")}  # fmt: skip


def _hyp(**valeurs: str) -> dict[str, HypotheseEffective]:
    return {
        cle: HypotheseEffective(
            cle=cle, valeur=D(v), source="saisie test", surchargee=True, a_verifier=False
        )
        for cle, v in valeurs.items()
    }


def _pistes(
    modifs: dict[int, dict[str, int]] | None = None, **kw: object
) -> list[PisteNormalisation]:
    schema = kw.pop("schema", Schema.ABREGE)
    return detecter_pistes(_comptes(modifs, schema), _poids(), Seuils(), **kw)  # type: ignore[arg-type]


def _par_detecteur(pistes: list[PisteNormalisation], detecteur: str) -> PisteNormalisation | None:
    return next((p for p in pistes if p.detecteur == detecteur), None)


def _rec(p: PisteNormalisation) -> OptionRetraitement:
    o = p.option(p.option_recommandee)
    assert o is not None
    return o


def test_comptes_reguliers_sans_anomalie() -> None:
    pistes = _pistes()
    assert [p for p in pistes if p.type == "anomalie"] == []
    # points de contrôle toujours présents, à confirmer avec le client
    for d in ("remuneration_dirigeant", "parties_liees", "frais_prives", "ajustements_audit",
              "loyers_parties_liees", "perimetre_clients"):  # fmt: skip
        p = _par_detecteur(pistes, d)
        assert p is not None and p.type == "controle" and p.statut == "a_traiter", d
        assert len(p.options) >= 2 and any(o.ne_pas_retraiter for o in p.options)
    # codes d'affichage dans l'ordre des familles
    codes = [p.code for p in pistes]
    assert codes[0] == "A-01" and codes == sorted(codes, key=lambda c: c[0])


def test_autres_charges_options_et_localisation() -> None:
    # 640/8 = 15 chaque année, 60 en 2023 : écart 45 ≥ 4,35 et 45 / 15 > 30 %
    p = _par_detecteur(_pistes({2023: {"640/8": 60}}), "autres_charges_exploitation")
    assert p is not None and p.famille == "B" and p.id == "autres_charges_exploitation:2023"
    rec = _rec(p)
    assert rec.defendabilite == "B" and rec.montants == {"2023-12-31": D(45)}
    assert rec.sens == "hausse_ebitda" and rec.modele == "autres_charges_inhabituelles"
    assert p.statut_suggestion == "a_valider"  # nature non vérifiée sur pièce (P4)
    assert [o.ne_pas_retraiter for o in p.options] == [False, True]
    loc = p.localisations[0]
    assert (loc.exercice, loc.code, loc.emplacement, loc.montant) == (
        "2023-12-31", "640/8", "Compte de résultats", D(60))  # fmt: skip
    assert "Autres charges d'exploitation" in loc.libelle
    # préremplissage de l'éditeur : charge, effet = comptable − normatif = 60 − 15
    prop = p.proposition["2023-12-31"]
    assert (prop.valeur_comptable, prop.valeur_normative, prop.effet) == (D(60), D(15), D(45))
    assert p.questions and p.questions[0].code == p.code


def test_non_recurrents_signales_par_exercice_et_test_p3() -> None:
    # une seule occurrence : exclusion automatique conservée, aucun choix requis
    p = _par_detecteur(_pistes({2024: {"66A": 20}}), "non_recurrents_66A")
    assert p is not None and p.statut == "automatique" and p.statut_suggestion == "automatique"
    assert _rec(p).montants == {"2024-12-31": D(20)} and _rec(p).defendabilite == "A"
    loc = p.localisations[0]
    assert (loc.code, loc.emplacement, loc.montant) == ("66A", "Compte de résultats", D(20))
    assert loc.libelle.endswith("exploitation non récurrentes")
    # présent dans 2 des 3 derniers exercices : présumé récurrent (P3) → réintégration
    p = _par_detecteur(_pistes({2023: {"76A": 10}, 2024: {"76A": 10}}), "non_recurrents_76A")
    assert p is not None and p.id == "non_recurrents_76A:recurrent" and p.statut == "a_traiter"
    assert p.recurrence is not None and "2 des 3" in p.recurrence
    rec = _rec(p)
    assert rec.libelle.startswith("Réintégrer") and rec.defendabilite == "A"
    assert rec.montants == {"2023-12-31": D(10), "2024-12-31": D(10)}
    assert p.option(f"{p.id}#1").defendabilite == "D"  # type: ignore[union-attr]
    assert p.statut_suggestion == "recommande"


def test_point_mineur_sous_le_seuil_de_materialite() -> None:
    # 649 = −3 en 2024 : |−3| < 4,35 → point mineur, pas d'anomalie
    pistes, mineurs = detecter(_comptes({2024: {"649": -3}}), _poids(), Seuils())
    assert _par_detecteur(pistes, "charges_activees_649") is None
    assert [(m.famille, m.montant, m.exercice) for m in mineurs] == [("J", D(-3), "2024-12-31")]
    # −30 : neutralisation recommandée (défendabilité A, baisse de l'EBITDA)
    p = _par_detecteur(_pistes({2024: {"649": -30}}), "charges_activees_649")
    assert p is not None and _rec(p).montants == {"2024-12-31": D(-30)}
    assert _rec(p).sens == "baisse_ebitda" and p.statut_suggestion == "recommande"


def test_famille_a_remuneration_en_affectation_et_repere_absent() -> None:
    p = _par_detecteur(_pistes({2024: {"695": 30}}), "remuneration_dirigeant")
    assert p is not None and p.type == "anomalie" and p.famille == "A"
    # rémunération en affectation : portée en charge (B, chiffrée, la plus prudente) mais « à
    # valider » (ces montants rémunèrent-ils un travail ?)
    assert _rec(p).modele == "tantiemes_remuneration"
    assert _rec(p).montants == {"2024-12-31": D(-30)} and _rec(p).defendabilite == "B"
    assert p.statut_suggestion == "a_valider"
    # l'option de marché reste proposée, non chiffrable (abrégé, repère absent)
    marche = next(o for o in p.options if o.modele == "remuneration_dirigeant")
    assert not marche.chiffree
    recherche = p.questions[0].recherche
    assert recherche is not None and any("statbel" in s for s in recherche.sites)
    assert "pas connecté à internet" in recherche.consigne


def test_famille_a_cout_de_marche_schema_complet() -> None:
    # 9503 = 120 ; repère brut 80 × (1 + 25 % ONSS) = 100 → effet = 120 − 100 = +20 par année
    hyp = _hyp(benchmark_remuneration_dirigeant_brute="80", onss_taux_patronal_marchand="0.25",
               isoc_remuneration_minimale_dirigeant="45000")  # fmt: skip
    p = _par_detecteur(
        _pistes({a: {"9503": 120} for a in ANNEES}, schema=Schema.COMPLET, hypotheses=hyp),
        "remuneration_dirigeant",
    )
    assert p is not None
    rec = _rec(p)
    assert rec.montants == {"2022-12-31": D(20), "2023-12-31": D(20), "2024-12-31": D(20)}
    assert p.statut_suggestion == "recommande" and p.questions[0].recherche is None
    assert any("benchmark_remuneration_dirigeant_brute : saisie test" in h for h in rec.hypotheses)
    # 9503 sous le plancher fiscal de 45.000 € : déclencheur (cohérence, pas un repère)
    assert p.type == "anomalie" and "plancher de cohérence fiscal" in p.constat


def test_famille_c_immeuble_selon_le_traitement_retenu() -> None:
    modifs = {2024: {"22": 400}}  # 400 / 900 = 44 % du bilan
    # dans l'exploitation (défaut) : ne pas retraiter, aucun loyer notionnel (A)
    p = _par_detecteur(_pistes(modifs), "immeuble")
    assert p is not None and _rec(p).ne_pas_retraiter and _rec(p).defendabilite == "A"
    # hors exploitation : loyer normatif à déduire ; sans repère → information requise
    hors = Contexte(traitement_immobilier="hors_exploitation")
    p = _par_detecteur(_pistes(modifs, contexte=hors), "immeuble")
    assert p is not None and p.statut_suggestion == "information_requise"
    assert p.questions[0].recherche is not None
    assert "hors exploitation" in (_rec(p).contrepartie or "")
    # repères saisis : loyer 100 €/m² × 2 m² = 200 → −200 chaque année de référence
    hyp = _hyp(benchmark_loyer_m2="100", surface_exploitee_m2="2")
    p = _par_detecteur(_pistes(modifs, contexte=hors, hypotheses=hyp), "immeuble")
    assert p is not None and set(_rec(p).montants.values()) == {D(-200)}
    assert p.statut_suggestion == "recommande"
    # société immobilière dans l'exploitation : l'immeuble est l'activité
    pistes = _pistes(modifs, profil=ProfilSociete.IMMOBILIERE)
    assert _par_detecteur(pistes, "immeuble") is None


def test_famille_d_convention_ifrs16() -> None:
    assert _par_detecteur(_pistes(), "convention_ifrs16") is None
    p = _par_detecteur(_pistes({2024: {"25": 50}}), "convention_ifrs16")
    assert p is not None and _rec(p).ne_pas_retraiter and p.type == "controle"
    post = Contexte(convention_multiples="post_ifrs16")
    p = _par_detecteur(_pistes(contexte=post), "convention_ifrs16")
    assert p is not None and p.type == "anomalie" and not _rec(p).ne_pas_retraiter
    assert "dette nette" in (_rec(p).contrepartie or "")


def test_famille_i_pertes_structurelles() -> None:
    # 631/4 = 10 chaque année : structurel (P3) → coût normatif −10 par année de référence
    p = _par_detecteur(_pistes({a: {"631/4": 10} for a in ANNEES}), "pertes_structurelles")
    assert p is not None and p.famille == "I"
    assert set(_rec(p).montants.values()) == {D(-10)} and p.statut_suggestion == "recommande"


def test_familles_g_et_k() -> None:
    # effectif 4 → 6 ETP : pro forma en année pleine, jamais recommandé (P7)
    p = _par_detecteur(_pistes({2024: {"9087": 6}}), "run_rate_personnel")
    assert p is not None and any(o.pro_forma for o in p.options) and _rec(p).ne_pas_retraiter
    # comptes de régularisation 10 → 60 : cut-off
    p = _par_detecteur(_pistes({2023: {"490/1": 10}, 2024: {"490/1": 60}}), "cut_off_490/1")
    # 2022 non publié (= 0) → 10 en 2023 → 60 en 2024 : deux variations anormales
    assert p is not None and p.famille == "K" and p.exercices == ["2023-12-31", "2024-12-31"]
    # frais de personnel 2022 éloignés du niveau actuel : alignement proposé (C)
    p = _par_detecteur(_pistes({2022: {"62": 240}}), "frais_personnel")
    assert p is not None and p.proposition["2022-12-31"].effet == D(-50)


def test_statut_retraitee_ecartee_verifiee() -> None:
    r = Retraitement(
        id="7",
        exercice=date(2023, 12, 31),
        categorie=CategorieRetraitement.NON_RECURRENT,
        libelle="Amende ponctuelle",
        montant=D(45),
        justification="Pièce : avis de l'administration",
        piste="autres_charges_exploitation:2023",
    )
    legacy = r.model_copy(update={"id": "8", "piste": None, "modele": "remuneration_dirigeant"})
    decisions = {"frais_prives": DecisionPiste(statut="verifiee", justification="Grand livre revu")}
    pistes = _pistes({2023: {"640/8": 60}}, retraitements=[r, legacy], decisions=decisions)
    charges = _par_detecteur(pistes, "autres_charges_exploitation")
    assert charges is not None and charges.statut == "retraitee" and charges.retraitements == ["7"]
    dirigeant = _par_detecteur(pistes, "remuneration_dirigeant")
    assert dirigeant is not None and dirigeant.statut == "retraitee"
    prives = _par_detecteur(pistes, "frais_prives")
    assert prives is not None and prives.statut == "verifiee" and prives.decision is not None


def test_modeles_references_existent() -> None:
    ids = {m.id for m in bibliotheque()}
    pistes = _pistes(
        {2023: {"640/8": 60, "631/4": 40, "75": 30, "9900": 650, "490/1": 10, "695": 9},
         2024: {"22": 400, "9149": 75, "649": -30, "490/1": 60, "25": 5}},
        contexte=Contexte(traitement_immobilier="hors_exploitation",
                          convention_multiples="post_ifrs16"),
    )  # fmt: skip
    for p in pistes:
        for o in p.options:
            assert o.modele is None or o.modele in ids, (p.detecteur, o.modele)
            assert o.id.startswith(p.id + "#")
        assert len(p.options) >= 2 or p.detecteur == "bfr_anormal", p.detecteur


def _dossier(modifs: dict[int, dict[str, int]], **contexte: object) -> Dossier:
    return Dossier(
        societe=Societe(denomination="Société fictive"),
        contexte=Contexte.model_validate(contexte),
        exercices=[c.exercice for c in _comptes(modifs)],
    )


def test_analyse_revue_pont_questions() -> None:
    # 640/8 = 60 en 2023, 9901 ajusté (100 − 45 = 55) : identité du 9901 respectée
    analyse = analyser(_dossier({2023: {"640/8": 60, "9901": 55}}), PARAMETRES)
    q = analyse.qoe
    assert q is not None
    assert [r.famille for r in q.revue] == list("ABCDEFGHIJKLMN")
    revue = {r.famille: r for r in q.revue}
    assert revue["B"].resultat == "anomalie_detectee"
    assert revue["H"].resultat == "non_verifiable"  # 740 : annexe du schéma complet
    assert revue["N"].resultat == "aucune_anomalie"  # 9901 = 9900 − 62 − 630 − 640/8
    assert {c.statut for c in q.controles if c.controle == "recalcul_9901"} == {"ok"}
    # pont : rien d'accepté → EBITDA normalisé = publié ; la suggestion (+45) est « à valider »
    pont = next(p for p in q.pont if p.exercice == "2023-12-31")
    assert pont.ebitda_normalise == pont.ebitda_publie
    assert [(lg.famille, lg.montant) for lg in pont.a_valider] == [("B", D(45))]
    assert pont.ebitda_publie == D(100) and pont.ebitda_avec_a_valider == D(145)
    # questions numérotées par priorité, impact élevé d'abord
    assert [x.priorite for x in q.questions] == list(range(1, len(q.questions) + 1))
    assert q.questions[0].impact == "eleve"
    assert q.niveau_confiance == "moyen"  # schéma abrégé
    alerte = next(a for a in analyse.alertes if a.code == "pistes_normalisation")
    assert alerte.niveau is NiveauAlerte.ATTENTION


def test_pont_retraitement_accepte_et_alertes_globales() -> None:
    dossier = _dossier({2023: {"640/8": 60, "9901": 55}})
    dossier.retraitements = [
        Retraitement(
            id="1",
            exercice=date(2023, 12, 31),
            categorie=CategorieRetraitement.NON_RECURRENT,
            libelle="Amende",
            montant=D(45),
            justification="Option acceptée",
            piste="autres_charges_exploitation:2023",
            option="autres_charges_exploitation:2023#1",
        )
    ]
    q = analyser(dossier, PARAMETRES).qoe
    assert q is not None
    pont = next(p for p in q.pont if p.exercice == "2023-12-31")
    # EBITDA publié 2023 = 9901 (100 − 45 de charges en plus) + 630 = 55 + 45 = 100
    assert pont.ebitda_publie == D(100)
    assert [(lg.famille, lg.montant) for lg in pont.lignes] == [("B", D(45))]
    assert pont.ebitda_normalise == D(145) and pont.a_valider == []
    # 45 / 100 = 45 % > 25 % : alerte d'ajustements excessifs (P10)
    assert any(a.type == "ajustements_excessifs" and "2023" in a.message for a in q.alertes)


def test_controle_9901_incoherent() -> None:
    q = analyser(_dossier({2024: {"9901": 130}}), PARAMETRES).qoe
    assert q is not None
    ecart = next(c for c in q.controles if c.controle == "recalcul_9901" and c.statut == "ecart")
    assert ecart.exercice == "2024-12-31" and "écart de 30 €" in ecart.detail
    assert q.niveau_confiance == "faible"
    assert any(a.type == "incoherence" for a in q.alertes)


def test_seuils_lus_dans_les_hypotheses() -> None:
    analyse = analyser(Dossier(societe=Societe(denomination="Société fictive")), PARAMETRES)
    s = Seuils.depuis(analyse.hypotheses)
    assert (s.variation, s.materialite_ebitda, s.materialite_ca, s.materialite_absolue,
            s.annees_recurrence, s.alerte_ajustements) == (
        D("0.3"), D("0.03"), D("0.005"), D(5000), 3, D("0.25"))  # fmt: skip


def test_exercice_complet_annexe_non_recurrents() -> None:
    src = Source(type=TypeSource.SAISIE)
    lignes = dict(COMPTES_2024) | {"66A": 20, "6630": 20, "70/76A": 0}
    ex = Exercice(
        date_cloture=date(2024, 12, 31),
        duree_mois=12,
        schema_comptes=Schema.COMPLET,
        lignes={c: ValeurTracee(valeur=D(v), source=src) for c, v in lignes.items()},
    )
    pistes = detecter_pistes([ComptesExercice(ex)], {"2024-12-31": D(1)}, Seuils())
    p = _par_detecteur(pistes, "non_recurrents_66A")
    assert p is not None
    codes = [(loc.code, loc.emplacement) for loc in p.localisations]
    assert ("6630", "Annexe, section 6.12") in codes and codes[0][0] == "66A"


def test_famille_a_9503_non_publie_jamais_suppose_nul() -> None:
    # schéma abrégé : 9503 n'existe pas ; plancher fiscal connu → aucun déclencheur « sous-payé »
    hyp = _hyp(isoc_remuneration_minimale_dirigeant="45000")
    p = _par_detecteur(_pistes(hypotheses=hyp), "remuneration_dirigeant")
    assert p is not None and p.type == "controle" and "plancher" not in p.constat
    assert "jamais supposée nulle" in p.constat


def test_p3_non_concluant_avec_deux_exercices() -> None:
    # 76A publié dans les deux seuls exercices disponibles : pas de présomption de récurrence,
    # l'exclusion reste proposée mais « à valider », avec les exercices antérieurs demandés
    comptes = _comptes({2023: {"76A": 10}, 2024: {"76A": 10}})[-2:]
    poids = {"2023-12-31": D("0.4"), "2024-12-31": D("0.6")}
    p = _par_detecteur(detecter_pistes(comptes, poids, Seuils()), "non_recurrents_76A")
    assert p is not None and p.id == "non_recurrents_76A" and p.statut == "a_traiter"
    assert p.statut_suggestion == "a_valider" and _rec(p).libelle.startswith("Exclure")
    assert p.recurrence is not None and "non concluant" in p.recurrence
    assert "exercices antérieurs" in p.questions[0].question


def test_report_des_montants_publies_sur_tous_les_exercices() -> None:
    # 640/8 = 15 chaque année, 60 en 2023 : chaque exercice est prérempli (rien de vide)
    p = _par_detecteur(_pistes({2023: {"640/8": 60}}), "autres_charges_exploitation")
    assert p is not None and p.serie_publiee is not None
    assert p.serie_publiee.code == "640/8" and p.serie_publiee.source == "comptes"
    assert p.serie_publiee.valeurs == {
        "2021-12-31": D(15),
        "2022-12-31": D(15),
        "2023-12-31": D(60),
        "2024-12-31": D(15),
    }
    prop = p.proposition
    assert set(prop) == {"2021-12-31", "2022-12-31", "2023-12-31", "2024-12-31"}
    # exercice non anormal : publié en comptable et en normatif, effet nul (non enregistré)
    assert (prop["2022-12-31"].valeur_comptable, prop["2022-12-31"].effet) == (D(15), D(0))
    assert prop["2023-12-31"].effet == D(45)
    # seul l'exercice anormal est retraité à l'acceptation
    assert _rec(p).montants == {"2023-12-31": D(45)}
    # loyer à une partie liée : non publié, pas de montant à reporter sans questionnaire
    c = _par_detecteur(_pistes(), "loyers_parties_liees")
    assert c is not None and c.serie_publiee is None


def test_chaque_regle_a_son_explication_et_ses_fondements() -> None:
    from app.retraitements.fondements import FONDEMENTS  # noqa: PLC0415

    pistes = _pistes(
        {2023: {"640/8": 60, "631/4": 40, "635/8": 30, "75": 30, "9900": 650, "490/1": 10,
                "695": 9, "74": 80, "72": 60},
         2024: {"22": 400, "9149": 75, "649": -30, "490/1": 60, "25": 5, "62": 360,
                "9087": 6, "76A": 20, "28": 300}},
        contexte=Contexte(traitement_immobilier="hors_exploitation",
                          convention_multiples="post_ifrs16"),
    )  # fmt: skip
    for p in pistes:
        assert p.detecteur in FONDEMENTS, p.detecteur
        assert p.pourquoi and p.fondements, p.detecteur

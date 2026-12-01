"""Synthèse (SPEC §10) : pondération, contexte, écarts, commentaire (calculs à la main)."""

from __future__ import annotations

from decimal import Decimal

from app.methodes.base import MethodResult
from app.models.dossier import Contexte, ObjetEvaluation
from app.synthese.calcul import synthetiser

D = Decimal


def resultat(
    instance: str, famille: str, valeurs: tuple[int | None, int, int | None], poids: str
) -> MethodResult:
    b, c, h = valeurs
    return MethodResult(
        instance=instance,
        methode_id=instance.split("-", maxsplit=1)[0],
        nom=instance,
        famille=famille,
        basse=None if b is None else D(b),
        centrale=D(c),
        haute=None if h is None else D(h),
        active=True,
        poids=D(poids),
        poids_normalise=D(poids),
    )


RESULTATS = [
    resultat("M2-continuite", "patrimoniale", (900, 1000, 1100), "0.5"),
    resultat("M6", "marche", (1100, 1200, 1300), "0.3"),
    resultat("M10", "rendement", (None, 600, None), "0.2"),
]


def test_controle_prime_sauf_m6_et_m10() -> None:
    s = synthetiser(
        RESULTATS,
        Contexte(quote_part_evaluee=D("0.6"), nombre_actions=100),
        decote_minoritaire=D("0.2"),
        prime_controle=D("0.1"),
        seuil_ecart=D("0.3"),
    )
    assert s.contexte == "controle"
    assert [lg.facteur_contexte for lg in s.lignes] == [D("1.1"), D(1), D(1)]
    # centrale : 0,5 × 1,1 × 1000 + 0,3 × 1200 + 0,2 × 600 = 550 + 360 + 120 = 1.030
    # basse : 0,5 × 1,1 × 900 + 0,3 × 1100 + 0,2 × 600 (borne absente → centrale) = 945
    assert (s.valeur_100.basse, s.valeur_100.centrale, s.valeur_100.haute) == (
        D(945),
        D(1030),
        D(1115),
    )
    assert s.valeur_quote_part.centrale == D(618)  # × 60 %
    assert s.valeur_par_action.centrale == D("10.3")  # ÷ 100 actions
    assert "borne_absente" in {a.code for a in s.alertes}
    # écarts : M6/M10 = 100 %, M2/M10 = 66,7 % > 30 % ; M2/M6 = 20 %
    assert {(e.instance_a, e.instance_b) for e in s.ecarts} == {
        ("M2-continuite", "M10"),
        ("M6", "M10"),
    }
    m2_m10 = next(e for e in s.ecarts if e.instance_a == "M2-continuite")
    assert "goodwill" in m2_m10.causes  # patrimoniale × rendement


def test_minoritaire_decote_sauf_m10() -> None:
    s = synthetiser(
        RESULTATS,
        Contexte(objet=ObjetEvaluation.MINORITAIRE, quote_part_evaluee=D("0.25")),
        decote_minoritaire=D("0.2"),
        prime_controle=D("0.1"),
        seuil_ecart=D("0.3"),
    )
    assert s.contexte == "minoritaire" and "minoritaire" in s.motif_contexte
    assert [lg.facteur_contexte for lg in s.lignes] == [D("0.8"), D("0.8"), D(1)]
    # 0,5 × 0,8 × 1000 + 0,3 × 0,8 × 1200 + 0,2 × 600 = 400 + 288 + 120 = 808
    assert s.valeur_100.centrale == D(808)
    assert s.valeur_quote_part.centrale == D(202)
    assert s.valeur_par_action.centrale is None  # nombre d'actions non renseigné


def test_contexte_et_facteurs_saisis_par_l_analyste() -> None:
    """Décision utilisateur (phase 6) : contexte et application de la prime / décote saisis."""
    base = synthetiser(
        RESULTATS,
        Contexte(quote_part_evaluee=D("0.6")),
        decote_minoritaire=D("0.2"),
        prime_controle=D("0.1"),
        seuil_ecart=D("0.3"),
    )
    # sans choix : proposition de l'outil, signalée à confirmer
    assert not base.contexte_saisi and base.contexte_propose == "controle"
    assert base.motif_contexte.startswith("proposé")
    codes = {a.code for a in base.alertes}
    assert {"contexte_a_confirmer", "facteurs_a_confirmer"} <= codes
    assert [lg.facteur_propose for lg in base.lignes] == [True, False, False]
    s = synthetiser(
        RESULTATS,
        Contexte(quote_part_evaluee=D("0.6")),
        decote_minoritaire=D("0.2"),
        prime_controle=D("0.1"),
        seuil_ecart=D("0.3"),
        contexte_retenu="minoritaire",
        facteurs_appliques={"M2-continuite": True, "M6": False, "M10": True},
    )
    assert s.contexte == "minoritaire" and s.contexte_saisi
    assert s.motif_contexte == "choisi par l'analyste"
    assert [lg.facteur_contexte for lg in s.lignes] == [D("0.8"), D(1), D("0.8")]
    assert all(lg.facteur_saisi for lg in s.lignes)
    # 0,5 × 0,8 × 1000 + 0,3 × 1200 + 0,2 × 0,8 × 600 = 400 + 360 + 96 = 856
    assert s.valeur_100.centrale == D(856)
    codes = {a.code for a in s.alertes}
    assert not {"contexte_a_confirmer", "facteurs_a_confirmer"} & codes


def test_renvoi_transmis_a_la_synthese() -> None:
    m10 = RESULTATS[2].model_copy(update={"renvoi": "Dividendes nets de précompte."})
    s = synthetiser(
        [RESULTATS[0], m10],
        Contexte(),
        decote_minoritaire=D(0),
        prime_controle=D(0),
        seuil_ecart=D("0.3"),
    )
    assert [lg.renvoi for lg in s.lignes] == [None, "Dividendes nets de précompte."]


def test_synthese_sans_methode_ponderee() -> None:
    inactive = resultat("M1", "patrimoniale", (1, 1, 1), "0")
    s = synthetiser(
        [inactive],
        Contexte(),
        decote_minoritaire=D(0),
        prime_controle=D(0),
        seuil_ecart=D("0.3"),
    )
    assert s.valeur_100.centrale is None and s.alertes[0].code == "synthese_vide"


def test_evaluation_complete_et_trame() -> None:
    from app.methodes import registry
    from app.models.dossier import Dossier, ProfilSociete, Societe
    from app.synthese.dossier import evaluer_dossier
    from tests.unit.test_analyse import COMPTES_2024, COMPTES_2025, N1, N, exercice
    from tests.unit.test_methodes import PARAMETRES, RF

    registry.decouvrir()
    dossier = Dossier(
        id=1,
        societe=Societe(denomination="Fictive"),
        contexte=Contexte(profil=ProfilSociete.HOLDING),
        exercices=[exercice(COMPTES_2024, N1), exercice(COMPTES_2025, N)],
        hypotheses={"rf_olo_10_ans": RF},
    )
    complete = evaluer_dossier(dossier, PARAMETRES)
    s = complete.synthese
    assert s.valeur_100.centrale is not None
    # préréglage holding : M2 70 %, M3 30 % (M1 en référence, poids nul)
    assert {lg.instance: lg.poids for lg in s.lignes} == {"M2-continuite": D("0.7"), "M3": D("0.3")}
    t = complete.trame_commentaire
    assert t.startswith("Facteurs de valeur\n- Valeur de 100 % des fonds propres")
    assert "Points de due diligence" in t and "contrôle." in t
    assert "prime_risque_marche" in t and "rf_olo_10_ans" not in t  # OLO saisie avec sa source


def test_gardes_ire_itaa_combinaison_et_valeur_liquidative() -> None:
    liquidation = resultat("M2-liquidation", "patrimoniale", (1200, 1200, 1200), "0")
    liquidation = liquidation.model_copy(update={"active": False, "poids_normalise": D(0)})
    s = synthetiser(
        [*RESULTATS, liquidation],
        Contexte(),
        decote_minoritaire=D("0.2"),
        prime_controle=D("0.1"),
        seuil_ecart=D("0.3"),
        contexte_retenu="controle",
        facteurs_appliques={"M2-continuite": False, "M6": False, "M10": False},
    )
    codes = {a.code for a in s.alertes}
    # M2 (patrimoniale) pondérée avec M6 (marché) et M10 (rendement) : déconseillé
    assert "combinaison_patrimoniale_rendement" in codes
    # centrale 0,5 × 1000 + 0,3 × 1200 + 0,2 × 600 = 980 < valeur liquidative 1.200
    assert s.valeur_100.centrale == D(980)
    assert "sous_valeur_liquidative" in codes
    seule = synthetiser(
        RESULTATS[1:],
        Contexte(),
        decote_minoritaire=D("0.2"),
        prime_controle=D("0.1"),
        seuil_ecart=D("0.3"),
    )
    assert "combinaison_patrimoniale_rendement" not in {a.code for a in seule.alertes}

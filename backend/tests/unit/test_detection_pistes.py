"""Alertes de normalisation : détecteurs chiffrés, points de contrôle, statut et décisions."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.core.comptes import ComptesExercice
from app.core.types import NiveauAlerte
from app.models.dossier import (
    CategorieRetraitement,
    DecisionPiste,
    Dossier,
    ProfilSociete,
    Retraitement,
    Societe,
)
from app.ratios.analyse import analyser
from app.retraitements import detection
from app.retraitements.bibliotheque import bibliotheque
from app.retraitements.detection import PisteNormalisation, Seuils, detecter_pistes
from tests.unit.test_analyse import COMPTES_2024, exercice
from tests.unit.test_methodes import PARAMETRES

D = Decimal
ANNEES = (2021, 2022, 2023, 2024)


def _comptes(modifs: dict[int, dict[str, int]] | None = None) -> list[ComptesExercice]:
    """Quatre exercices identiques (base COMPTES_2024), modifiés année par année."""
    resultat = []
    for a in ANNEES:
        lignes = dict(COMPTES_2024) | (modifs or {}).get(a, {})
        resultat.append(ComptesExercice(exercice(lignes, date(a, 12, 31))))
    return resultat


def _poids() -> dict[str, Decimal]:
    return {"2021-12-31": D(0), "2022-12-31": D("0.2"), "2023-12-31": D("0.3"),
            "2024-12-31": D("0.5")}  # fmt: skip


def _par_detecteur(pistes: list[PisteNormalisation], detecteur: str) -> PisteNormalisation | None:
    return next((p for p in pistes if p.detecteur == detecteur), None)


def test_comptes_reguliers_sans_anomalie() -> None:
    pistes = detecter_pistes(_comptes(), _poids(), Seuils())
    assert [p for p in pistes if p.type == "anomalie"] == []
    # points de contrôle toujours présents, à confirmer
    for d in ("remuneration_dirigeant", "parties_liees", "frais_prives", "ajustements_audit"):
        p = _par_detecteur(pistes, d)
        assert p is not None and p.type == "controle" and p.statut == "a_traiter"


def test_autres_charges_inhabituelles_proposition_mediane() -> None:
    # 640/8 = 15 chaque année, 60 en 2023 (activité 450 : matérialité 4,5)
    pistes = detecter_pistes(_comptes({2023: {"640/8": 60}}), _poids(), Seuils())
    p = _par_detecteur(pistes, "autres_charges_exploitation")
    assert p is not None
    assert p.id == "autres_charges_exploitation:2023"
    assert p.niveau is NiveauAlerte.ATTENTION and p.modele == "autres_charges_inhabituelles"
    prop = p.proposition["2023-12-31"]
    # charge : effet = comptable − normatif = 60 − médiane(15, 15, 15)
    assert (prop.valeur_comptable, prop.valeur_normative, prop.effet) == (D(60), D(15), D(45))
    assert pistes[0].type == "anomalie"  # anomalies d'abord


def test_annee_non_ponderee_et_ecart_non_significatif_ignores() -> None:
    # anomalie en 2021 (poids 0) : ignorée
    assert _par_detecteur(
        detecter_pistes(_comptes({2021: {"640/8": 60}}), _poids(), Seuils()),
        "autres_charges_exploitation",
    ) is None  # fmt: skip
    # écart de 3 (< matérialité 1 % × 450 = 4,5) : ignoré malgré +20 %
    assert _par_detecteur(
        detecter_pistes(_comptes({2024: {"640/8": 18}}), _poids(), Seuils()),
        "autres_charges_exploitation",
    ) is None  # fmt: skip


def test_reprise_de_provision_dans_les_deux_sens() -> None:
    pistes = detecter_pistes(_comptes({2024: {"635/8": -30}}), _poids(), Seuils())
    p = _par_detecteur(pistes, "provisions")
    assert p is not None and p.modele == "provisions_inhabituelles"
    # reprise (−30) contre une médiane de 0 : effet = −30 − 0 = −30 (le résultat baisse)
    assert p.proposition["2024-12-31"].effet == D(-30)


def test_frais_personnel_alignes_sur_le_dernier_exercice() -> None:
    pistes = detecter_pistes(_comptes({2022: {"62": 240}}), _poids(), Seuils())
    p = _par_detecteur(pistes, "frais_personnel")
    assert p is not None and p.exercices == ["2022-12-31"]
    prop = p.proposition["2022-12-31"]
    assert (prop.valeur_normative, prop.effet) == (D(290), D(-50))


def test_non_recurrents_repetes_a_reintegrer() -> None:
    pistes = detecter_pistes(
        _comptes({a: {"76A": 10} for a in (2022, 2023, 2024)}), _poids(), Seuils()
    )
    p = _par_detecteur(pistes, "non_recurrents_76A")
    assert p is not None and p.type == "anomalie" and p.id == "non_recurrents_76A:recurrent"
    assert p.proposition["2024-12-31"].effet == D(10)  # réintégration du produit
    # une seule occurrence : simple contrôle d'information, sans proposition
    pistes = detecter_pistes(_comptes({2024: {"76A": 10}}), _poids(), Seuils())
    p = _par_detecteur(pistes, "non_recurrents_76A")
    assert p is not None and p.type == "controle" and not p.proposition


def test_activite_exceptionnelle() -> None:
    pistes = detecter_pistes(_comptes({2023: {"9900": 650}}), _poids(), Seuils())
    p = _par_detecteur(pistes, "activite_exceptionnelle")
    assert p is not None and "2023-12-31" in p.exercices  # +44 % puis −31 %
    assert p.modele == "chiffre_affaires_exceptionnel"


def test_immeuble_et_engagements_hors_bilan() -> None:
    comptes = _comptes({2024: {"22": 400, "9149": 75}})
    pistes = detecter_pistes(comptes, _poids(), Seuils())
    immeuble = _par_detecteur(pistes, "immeuble")
    assert immeuble is not None and immeuble.modele == "immeuble_hors_exploitation"
    assert immeuble.source == detection.SRC_IRE
    hors_bilan = _par_detecteur(pistes, "engagements_hors_bilan")
    assert hors_bilan is not None and hors_bilan.codes_bnb == ["9149"]
    # société immobilière : l'immeuble est l'activité, pas d'alerte
    pistes = detecter_pistes(comptes, _poids(), Seuils(), profil=ProfilSociete.IMMOBILIERE)
    assert _par_detecteur(pistes, "immeuble") is None


def test_dirigeant_sans_personnel_attention() -> None:
    pistes = detecter_pistes(_comptes({2024: {"62": 0, "9087": 0}}), _poids(), Seuils())
    p = _par_detecteur(pistes, "remuneration_dirigeant")
    assert p is not None and p.niveau is NiveauAlerte.ATTENTION
    assert "société de management" in p.constat


def test_statut_retraitee_ecartee_verifiee() -> None:
    comptes = _comptes({2023: {"640/8": 60}})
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
    pistes = detecter_pistes(
        comptes, _poids(), Seuils(), retraitements=[r, legacy], decisions=decisions
    )
    charges = _par_detecteur(pistes, "autres_charges_exploitation")
    assert charges is not None and charges.statut == "retraitee" and charges.retraitements == ["7"]
    # retraitement saisi avant les alertes, rattaché par son modèle
    dirigeant = _par_detecteur(pistes, "remuneration_dirigeant")
    assert dirigeant is not None and dirigeant.statut == "retraitee"
    prives = _par_detecteur(pistes, "frais_prives")
    assert prives is not None and prives.statut == "verifiee" and prives.decision is not None


def test_modeles_references_existent() -> None:
    ids = {m.id for m in bibliotheque()}
    pistes = detecter_pistes(
        _comptes({2023: {"640/8": 60, "74": 80, "631/4": 40, "75": 30, "9900": 650},
                  2024: {"22": 400, "9149": 75}}),
        _poids(),
        Seuils(),
    )  # fmt: skip
    for p in pistes:
        for m in (p.modele, *p.modeles_alternatifs):
            assert m is None or m in ids, (p.detecteur, m)


def test_analyse_expose_les_pistes_et_alerte_globale() -> None:
    dossier = Dossier(
        societe=Societe(denomination="Société fictive"),
        exercices=[c.exercice for c in _comptes({2023: {"640/8": 60}})],
        decisions_pistes={},
    )
    analyse = analyser(dossier, PARAMETRES)
    assert _par_detecteur(analyse.pistes, "autres_charges_exploitation") is not None
    alerte = next(a for a in analyse.alertes if a.code == "pistes_normalisation")
    assert alerte.niveau is NiveauAlerte.ATTENTION


def test_seuils_lus_dans_les_hypotheses() -> None:
    dossier = Dossier(societe=Societe(denomination="Société fictive"))
    analyse = analyser(dossier, PARAMETRES)
    s = Seuils.depuis(analyse.hypotheses)
    assert (s.ecart, s.materialite, s.personnel, s.croissance, s.immeuble) == (
        D("0.5"), D("0.01"), D("0.1"), D("0.25"), D("0.3"))  # fmt: skip

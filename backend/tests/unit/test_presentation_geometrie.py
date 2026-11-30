"""Présentation client : géométrie des graphiques (Decimal) et mise en forme des libellés."""

from __future__ import annotations

from decimal import Decimal

from app.presentation import charte as ch
from app.presentation.contenu import _belge, _motif, _puces_commentaire
from app.presentation.modele import EtapeCascade
from app.presentation.svg import _couper

D = Decimal


def test_echelle() -> None:
    assert ch.echelle([D(1_500_000), None]) == (D(1_000_000), "M€")
    assert ch.echelle([D(-25_000)]) == (D(1_000), "k€")
    assert ch.echelle([D(500), None]) == (D(1), "€")


def test_segment_positif_negatif_et_a_cheval() -> None:
    s = ch.Segment(D(100), D(40))  # barre 40 → 100 au-dessus de zéro
    assert (s.base_positive, s.visible_positive, s.base_negative, s.visible_negative) == (
        D(40),
        D(60),
        D(0),
        D(0),
    )
    s = ch.Segment(D(-10), D(-50))  # entièrement sous zéro
    assert (s.base_negative, s.visible_negative, s.visible_positive) == (D(-10), D(-40), D(0))
    s = ch.Segment(D(-20), D(30))  # à cheval sur zéro : deux parties visibles
    assert (s.visible_positive, s.visible_negative, s.base_positive) == (D(30), D(-20), D(0))


def test_segments_cascade() -> None:
    # EBITDA comptable 100, ajustement −150, EBITDA normatif −50 (passage sous zéro)
    etapes = [
        EtapeCascade(libelle="départ", montant=D(100), total=True),
        EtapeCascade(libelle="ajustement", montant=D(-150)),
        EtapeCascade(libelle="arrivée", montant=D(-50), total=True),
    ]
    assert [(b, h) for _, b, h in ch.segments_cascade(etapes)] == [
        (D(0), D(100)),
        (D(-50), D(100)),
        (D(-50), D(0)),
    ]


def test_libelles() -> None:
    assert _belge("WACC 7.60%") == "WACC 7,60 %"
    assert _motif(None) == "Non retenue."
    assert _motif("Non retenue par le préréglage « PME » — pertinente surtout…") == (
        "Pertinente surtout…"
    )
    assert _motif("x " * 200).endswith("…")
    texte = "Facteurs de valeur\n- Valeur : 10 €.\n\nForces\n- Marge élevée.\nLibre"
    assert _puces_commentaire(texte) == {
        "Facteurs de valeur": ["Valeur : 10 €."],
        "Forces": ["Marge élevée.", "Libre"],
    }
    assert _couper("Produits d'exploitation non récurrents du dernier exercice publié") == [
        "Produits d'exploitation",
        "non récurrents du derni…",
    ]

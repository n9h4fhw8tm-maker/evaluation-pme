"""Graphique « football field » en SVG pour le rapport PDF (même rendu que l'écran Synthèse).

Coordonnées calculées en Decimal (aucun float) ; une barre basse–haute par méthode pondérée,
pastille à la valeur centrale, bande de la fourchette finale, trait de la valeur centrale.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from html import escape

from app.rapport.format import montant, taux
from app.synthese.calcul import ResultatSynthese

LARGEUR = Decimal(760)
GAUCHE = Decimal(220)
DROITE = Decimal(20)
HAUT = Decimal(14)
LIGNE = Decimal(34)
BAS = Decimal(30)
PRIMAIRE = "#14526C"
MARQUE = "#3EB8EB"
BORDURE = "#D8E2E8"
ATTENUE = "#566673"
TEXTE = "#16232C"


def _pas(etendue: Decimal) -> Decimal:
    brut = etendue / 5 if etendue > 0 else Decimal(1)
    puissance = Decimal(10) ** int(brut.log10().to_integral_value(rounding=ROUND_FLOOR))
    for m in (Decimal(1), Decimal(2), Decimal("2.5"), Decimal(5), Decimal(10)):
        if m * puissance >= brut:
            return m * puissance
    return brut


def _axe(v: Decimal) -> str:
    if abs(v) >= 1_000_000:
        return f"{(v / 1_000_000).normalize():f}".replace(".", ",") + " M€"
    if abs(v) >= 1_000:
        k = (v / 1_000).quantize(Decimal("0.1"))
        return (
            f"{(k if k != k.to_integral_value() else k.quantize(Decimal(1))):f}".replace(".", ",")
            + " k€"
        )
    return f"{v.normalize():f} €"


def _c(v: Decimal) -> str:
    return f"{v.quantize(Decimal('0.1')):f}"


def football_field(s: ResultatSynthese) -> str:
    valeurs: list[Decimal] = []
    for lg in s.lignes:
        c = lg.centrale or Decimal(0)
        valeurs += [
            lg.basse if lg.basse is not None else c,
            lg.haute if lg.haute is not None else c,
        ]
    valeurs += [v for v in (s.valeur_100.basse, s.valeur_100.haute) if v is not None]
    if not valeurs:
        return ""
    etendue = max(valeurs) - min(valeurs) or abs(valeurs[0]) or Decimal(1)
    p = _pas(etendue)
    vmin = (min(*valeurs, Decimal(0)) / p).to_integral_value(rounding=ROUND_FLOOR) * p
    vmax = (max(valeurs) / p).to_integral_value(rounding=ROUND_CEILING) * p
    if vmax == vmin:
        vmax = vmin + p
    n = len(s.lignes)
    hauteur = HAUT + n * LIGNE + BAS

    def x(v: Decimal) -> Decimal:
        return GAUCHE + (v - vmin) / (vmax - vmin) * (LARGEUR - GAUCHE - DROITE)

    morceaux = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LARGEUR} {_c(hauteur)}" '
        f'width="100%" font-family="Inter, sans-serif">'
    ]
    g = vmin
    while g <= vmax + p / 2:
        morceaux.append(
            f'<line x1="{_c(x(g))}" x2="{_c(x(g))}" y1="{_c(HAUT - 6)}" y2="{_c(hauteur - BAS)}" '
            f'stroke="{BORDURE}" stroke-width="1"/>'
            f'<text x="{_c(x(g))}" y="{_c(hauteur - BAS + 15)}" text-anchor="middle" '
            f'font-size="10" fill="{ATTENUE}">{_axe(g)}</text>'
        )
        g += p
    fb, fc, fh = s.valeur_100.basse, s.valeur_100.centrale, s.valeur_100.haute
    if fb is not None and fh is not None:
        morceaux.append(
            f'<rect x="{_c(x(fb))}" y="{_c(HAUT - 6)}" '
            f'width="{_c(max(x(fh) - x(fb), Decimal(2)))}" '
            f'height="{_c(n * LIGNE + 6)}" fill="{MARQUE}" fill-opacity="0.16" stroke="{MARQUE}" '
            f'stroke-dasharray="4 3"/>'
        )
    if fc is not None:
        morceaux.append(
            f'<line x1="{_c(x(fc))}" x2="{_c(x(fc))}" y1="{_c(HAUT - 6)}" '
            f'y2="{_c(HAUT + n * LIGNE)}" stroke="{PRIMAIRE}" stroke-width="2"/>'
        )
    for i, lg in enumerate(s.lignes):
        y = HAUT + i * LIGNE + LIGNE / 2
        c = lg.centrale or Decimal(0)
        b = lg.basse if lg.basse is not None else c
        h = lg.haute if lg.haute is not None else c
        nom = (lg.nom if len(lg.nom) <= 28 else lg.nom[:27] + "…") + ("*" if lg.renvoi else "")
        morceaux.append(
            f'<text x="{_c(GAUCHE - 8)}" y="{_c(y - 2)}" text-anchor="end" font-size="11" '
            f'fill="{TEXTE}">{escape(lg.methode_id)} — {escape(nom)}</text>'
            f'<text x="{_c(GAUCHE - 8)}" y="{_c(y + 11)}" text-anchor="end" font-size="9.5" '
            f'fill="{ATTENUE}">poids {taux(lg.poids, 0)} · {montant(lg.centrale)}</text>'
            f'<rect x="{_c(x(b))}" y="{_c(y - 6)}" width="{_c(max(x(h) - x(b), Decimal(3)))}" '
            f'height="12" rx="3" fill="{PRIMAIRE}" fill-opacity="0.85"/>'
            f'<circle cx="{_c(x(c))}" cy="{_c(y)}" r="5" fill="#FFFFFF" stroke="{PRIMAIRE}" '
            f'stroke-width="2"/>'
        )
    morceaux.append("</svg>")
    return "".join(morceaux)

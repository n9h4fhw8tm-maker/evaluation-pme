"""Graphiques SVG de la présentation PDF (géométrie en Decimal, mêmes données que PowerPoint).

Règles de lisibilité : un seul axe des valeurs, grille discrète, couleurs de la palette dans un
ordre fixe, légende dès deux séries, texte dans les encres de texte (jamais la couleur des séries).
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from html import escape

from app.presentation import charte as ch
from app.presentation.modele import GraphiqueBarres, GraphiqueCascade, GraphiqueFourchettes
from app.rapport.format import nombre

L = Decimal(760)
H = Decimal(360)
G = Decimal(64)  # marge gauche (axe des valeurs)
D = Decimal(30)
HT = Decimal(12)
BAS = Decimal(58)  # étiquettes des catégories + légende
POLICE = 'font-family="Inter, Arial, sans-serif"'
PAS = (Decimal(1), Decimal(2), Decimal("2.5"), Decimal(5), Decimal(10))


LIGNE_LIBELLE = 24


def _couper(texte: str) -> list[str]:
    """Libellé de catégorie sur deux lignes au plus (coupure aux espaces)."""
    lignes: list[str] = [""]
    for mot in texte.split():
        if len(lignes[-1]) + len(mot) + 1 > LIGNE_LIBELLE and lignes[-1]:
            lignes.append(mot)
        else:
            lignes[-1] = f"{lignes[-1]} {mot}".strip()
    if len(lignes) > 2:  # noqa: PLR2004
        lignes = [lignes[0], " ".join(lignes[1:])[: LIGNE_LIBELLE - 1] + "…"]
    return lignes


def _c(v: Decimal) -> str:
    return f"{v.quantize(Decimal('0.1')):f}"


def _pas(etendue: Decimal) -> Decimal:
    brut = etendue / 5 if etendue > 0 else Decimal(1)
    puissance = Decimal(10) ** int(brut.log10().to_integral_value(rounding=ROUND_FLOOR))
    return next((m * puissance for m in PAS if m * puissance >= brut), brut)


def _bornes(valeurs: list[Decimal]) -> tuple[Decimal, Decimal, Decimal]:
    bas = min([*valeurs, Decimal(0)])
    haut = max([*valeurs, Decimal(0)])
    p = _pas(haut - bas)
    vmin = (bas / p).to_integral_value(rounding=ROUND_FLOOR) * p
    vmax = (haut / p).to_integral_value(rounding=ROUND_CEILING) * p
    return vmin, (vmax if vmax > vmin else vmin + p), p


def _etiquette(v: Decimal, diviseur: Decimal, unite: str) -> str:
    return f"{nombre(v / diviseur, 1 if diviseur > 1 else 0)} {unite}"


def _texte(  # noqa: PLR0913 — position, contenu et style d'un libellé
    x: Decimal,
    y: Decimal,
    contenu: str,
    *,
    taille: str = "11",
    ancre: str = "middle",
    couleur: str = ch.ATTENUE,
    gras: bool = False,
) -> str:
    poids = ' font-weight="600"' if gras else ""
    return (
        f'<text x="{_c(x)}" y="{_c(y)}" text-anchor="{ancre}" font-size="{taille}" '
        f'fill="#{couleur}"{poids}>{escape(contenu)}</text>'
    )


def _rect(x: Decimal, y: Decimal, w: Decimal, h: Decimal, couleur: str) -> str:
    return (
        f'<rect x="{_c(x)}" y="{_c(y)}" width="{_c(max(w, Decimal("0.8")))}" '
        f'height="{_c(max(h, Decimal("0.8")))}" rx="2" fill="#{couleur}"/>'
    )


def _cadre(contenu: list[str], hauteur: Decimal = H) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {L} {_c(hauteur)}" width="100%" '
        f"{POLICE}>" + "".join(contenu) + "</svg>"
    )


def _axe_vertical(
    vmin: Decimal, vmax: Decimal, p: Decimal, diviseur: Decimal, unite: str
) -> tuple[list[str], Callable[[Decimal], Decimal]]:
    hauteur_utile = H - HT - BAS

    def y(v: Decimal) -> Decimal:
        return HT + (vmax - v) / (vmax - vmin) * hauteur_utile

    morceaux = []
    g = vmin
    while g <= vmax + p / 2:
        morceaux.append(
            f'<line x1="{_c(G)}" x2="{_c(L - D)}" y1="{_c(y(g))}" y2="{_c(y(g))}" '
            f'stroke="#{ch.BORDURE if g != 0 else ch.ATTENUE}" '
            f'stroke-width="{"1" if g != 0 else "1.2"}"/>'
            + _texte(G - 6, y(g) + 4, _etiquette(g, diviseur, unite), ancre="end", taille="10")
        )
        g += p
    return morceaux, y


def _legende(noms: list[str], couleurs: list[str]) -> list[str]:
    morceaux = []
    x = G
    for nom, couleur in zip(noms, couleurs, strict=True):
        morceaux.append(_rect(x, H - 16, Decimal(10), Decimal(10), couleur))
        morceaux.append(_texte(x + 15, H - 7, nom, ancre="start", taille="11", couleur=ch.TEXTE))
        x += Decimal(len(nom) * 7 + 40)
    return morceaux


def barres(g: GraphiqueBarres) -> str:
    connues = [v for s in g.series for v in s.valeurs if v is not None]
    diviseur, unite = ch.echelle(list(connues))
    vmin, vmax, p = _bornes(connues)
    morceaux, y = _axe_vertical(vmin, vmax, p, diviseur, unite)
    n = len(g.categories)
    largeur_groupe = (L - G - D) / max(n, 1)
    k = len(g.series)
    largeur = largeur_groupe * Decimal("0.72") / max(k, 1)
    couleurs = [ch.couleur_serie(i, k) for i in range(k)]
    for i, cat in enumerate(g.categories):
        x0 = G + i * largeur_groupe + largeur_groupe * Decimal("0.14")
        for j, serie in enumerate(g.series):
            v = serie.valeurs[i]
            if v is None:
                continue
            haut, bas = y(max(v, Decimal(0))), y(min(v, Decimal(0)))
            morceaux.append(_rect(x0 + j * largeur, haut, largeur - 2, bas - haut, couleurs[j]))
            etiquette = nombre(v / diviseur, 1 if diviseur > 1 else 0)
            y_texte = haut - 4 if v >= 0 else bas + 11
            morceaux.append(
                _texte(
                    x0 + j * largeur + largeur / 2 - 1,
                    y_texte,
                    etiquette,
                    taille="9",
                    couleur=ch.TEXTE,
                )
            )
        morceaux.append(_texte(G + i * largeur_groupe + largeur_groupe / 2, H - BAS + 18, cat))
    if k > 1:
        morceaux += _legende([s.nom for s in g.series], couleurs)
    return _cadre(morceaux)


def cascade(g: GraphiqueCascade) -> str:
    barres_ = ch.segments_cascade(g.etapes)
    valeurs = [v for _, bas, haut in barres_ for v in (bas, haut)]
    diviseur, unite = ch.echelle(valeurs)
    vmin, vmax, p = _bornes(valeurs)
    morceaux, y = _axe_vertical(vmin, vmax, p, diviseur, unite)
    n = len(barres_)
    pas_x = (L - G - D) / max(n, 1)
    precedent: Decimal | None = None
    for i, (e, bas, haut) in enumerate(barres_):
        couleur = ch.PRIMAIRE if e.total else ch.HAUSSE if e.montant >= 0 else ch.BAISSE
        x = G + i * pas_x + pas_x * Decimal("0.18")
        w = pas_x * Decimal("0.64")
        morceaux.append(_rect(x, y(haut), w, y(bas) - y(haut), couleur))
        valeur = _etiquette(e.montant, diviseur, unite)
        morceaux.append(
            _texte(x + w / 2, y(haut) - 5, valeur, taille="10", couleur=ch.TEXTE, gras=e.total)
        )
        if precedent is not None:
            niveau = y(precedent)
            morceaux.append(
                f'<line x1="{_c(x - pas_x * Decimal("0.36"))}" x2="{_c(x)}" y1="{_c(niveau)}" '
                f'y2="{_c(niveau)}" stroke="#{ch.ATTENUE}" stroke-dasharray="3 3" '
                'stroke-width="0.8"/>'
            )
        precedent = e.montant if e.total else (precedent or Decimal(0)) + e.montant
        for k, morceau in enumerate(_couper(e.libelle)):
            morceaux.append(_texte(x + w / 2, H - BAS + 16 + 12 * k, morceau, taille="10"))
    return _cadre(morceaux)


def fourchettes(g: GraphiqueFourchettes) -> str:
    valeurs = [v for b in g.barres for v in (b.basse, b.haute)]
    diviseur, unite = ch.echelle(valeurs)
    vmin, vmax, p = _bornes(valeurs)
    gauche = Decimal(300)
    ligne = Decimal(46)
    hauteur = HT + ligne * len(g.barres) + Decimal(34)

    def x(v: Decimal) -> Decimal:
        return gauche + (v - vmin) / (vmax - vmin) * (L - gauche - D)

    morceaux = []
    t = vmin
    while t <= vmax + p / 2:
        morceaux.append(
            f'<line x1="{_c(x(t))}" x2="{_c(x(t))}" y1="{_c(HT)}" y2="{_c(hauteur - 28)}" '
            f'stroke="#{ch.BORDURE}"/>'
            + _texte(x(t), hauteur - 12, _etiquette(t, diviseur, unite), taille="10")
        )
        t += p
    finale = next((b for b in g.barres if b.finale), None)
    if finale is not None:
        morceaux.append(
            f'<rect x="{_c(x(finale.basse))}" y="{_c(HT)}" '
            f'width="{_c(max(x(finale.haute) - x(finale.basse), Decimal(2)))}" '
            f'height="{_c(hauteur - 28 - HT)}" fill="#{ch.MARQUE}" fill-opacity="0.14"/>'
            f'<line x1="{_c(x(finale.centrale))}" x2="{_c(x(finale.centrale))}" y1="{_c(HT)}" '
            f'y2="{_c(hauteur - 28)}" stroke="#{ch.PRIMAIRE}" stroke-width="1.6" '
            'stroke-dasharray="4 3"/>'
        )
    for i, b in enumerate(g.barres):
        yc = HT + i * ligne + ligne / 2
        couleur = ch.MARQUE if b.finale else ch.PRIMAIRE
        libelle = b.libelle if len(b.libelle) <= 40 else b.libelle[:39] + "…"  # noqa: PLR2004
        morceaux.append(
            _texte(
                gauche - 12,
                yc - 2,
                libelle,
                ancre="end",
                taille="11",
                couleur=ch.TEXTE,
                gras=b.finale,
            )
        )
        if b.detail:
            morceaux.append(_texte(gauche - 12, yc + 12, b.detail, ancre="end", taille="10"))
        morceaux.append(
            _rect(
                x(b.basse), yc - 8, max(x(b.haute) - x(b.basse), Decimal(3)), Decimal(16), couleur
            )
        )
        morceaux.append(
            f'<circle cx="{_c(x(b.centrale))}" cy="{_c(yc)}" r="5" fill="#FFFFFF" '
            f'stroke="#{couleur}" stroke-width="2"/>'
        )
    return _cadre(morceaux, hauteur)

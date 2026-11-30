"""Rendu PowerPoint (16:9) de la présentation client, graphiques natifs modifiables.

Mise en page de type banque d'affaires : phrase-message en tête de chaque page, rubrique en
capitales, source et mention de confidentialité en pied de page, pages intercalaires numérotées.

Les graphiques sont de vrais graphiques PowerPoint (données modifiables dans PowerPoint) ; c'est le
seul endroit du backend où des montants sont convertis en nombres binaires, au dernier moment, car
l'API de python-pptx l'exige pour les données de graphique (même tolérance que le tracé côté
interface). Les valeurs affichées dans les textes et tableaux restent issues du `Decimal`.
"""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from decimal import Decimal
from importlib import resources
from typing import Any

from pptx import Presentation as FichierPptx
from pptx.chart.chart import Chart
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (
    XL_CHART_TYPE,
    XL_LABEL_POSITION,
    XL_LEGEND_POSITION,
    XL_TICK_LABEL_POSITION,
)
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.slide import Slide
from pptx.util import Emu, Pt

from app.presentation import charte as ch
from app.presentation.modele import (
    Bloc,
    BlocGraphique,
    BlocKpis,
    BlocPuces,
    BlocTableau,
    Diapositive,
    GraphiqueBarres,
    GraphiqueCascade,
    GraphiqueFourchettes,
    Presentation,
    TableauDiapo,
)

POLICE = "Arial"
LARGEUR = Decimal("13.333")
HAUTEUR = Decimal("7.5")
MARGE = Decimal("0.6")
HAUT_CORPS = Decimal("1.85")
BAS_CORPS = Decimal("6.6")
ECART = Decimal("0.25")
LIGNE_TABLEAU = Decimal("0.27")
HAUTEUR_KPI = Decimal("0.95")
LARGEUR_KPI_MIN = Decimal("2.6")
CARACTERES_PAR_POUCE = Decimal(13)
HAUTEUR_LIGNE_TEXTE = Decimal("0.21")
GRAPHIQUE_MIN = Decimal("2.4")
MAX_KPIS_LIGNE = 4
RATIO_LOGO = Decimal(132) / Decimal(175)  # largeur / hauteur du logo
CARACTERES_PAR_POUCE_TABLEAU = Decimal(17)
LIGNE_TEXTE_TABLEAU = Decimal("0.15")
NUMERIQUE = re.compile(r"^[-−–—+×]?\s?[\d.,]+\s?(€|%|×|j|ans)?$|^—$|^× ")


def _p(v: Decimal) -> Emu:
    """Pouces (Decimal) → unités PowerPoint (entier, sans passer par un nombre binaire)."""
    return Emu(int((v * 914400).to_integral_value()))


def _rgb(hexa: str) -> RGBColor:
    return RGBColor.from_string(hexa)


def _logo() -> io.BytesIO:
    contenu = resources.files("app.rapport").joinpath("templates/logo-optivy.png").read_bytes()
    return io.BytesIO(contenu)


class _Rendu:
    def __init__(self, p: Presentation) -> None:
        self.p = p
        self.fichier = FichierPptx()
        self.fichier.slide_width = _p(LARGEUR)
        self.fichier.slide_height = _p(HAUTEUR)
        self.vierge = self.fichier.slide_layouts[6]
        self.numero = 0

    # --- primitives ---------------------------------------------------------------------------

    def page(self, fond: str = ch.BLANC) -> Slide:
        s = self.fichier.slides.add_slide(self.vierge)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = _rgb(fond)
        self.numero += 1
        return s

    def rectangle(  # noqa: PLR0913, PLR0917 — géométrie (x, y, largeur, hauteur) + couleur
        self,
        s: Slide,
        x: Decimal,
        y: Decimal,
        w: Decimal,
        h: Decimal,
        couleur: str,
    ) -> None:
        forme = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, _p(x), _p(y), _p(w), _p(h))
        forme.fill.solid()
        forme.fill.fore_color.rgb = _rgb(couleur)
        forme.line.fill.background()
        forme.shadow.inherit = False

    def texte(  # noqa: PLR0913
        self,
        s: Slide,
        boite: tuple[Decimal, Decimal, Decimal, Decimal],
        paragraphes: Sequence[str],
        *,
        taille: int = 11,
        couleur: str = ch.TEXTE,
        gras: bool = False,
        aligne: PP_ALIGN = PP_ALIGN.LEFT,
        ancre: MSO_ANCHOR = MSO_ANCHOR.TOP,
        espace: int = 4,
        puce: str | None = None,
    ) -> None:
        x, y, w, h = boite
        zone = s.shapes.add_textbox(_p(x), _p(y), _p(w), _p(h)).text_frame
        zone.word_wrap = True
        zone.vertical_anchor = ancre
        zone.margin_left = zone.margin_right = zone.margin_top = zone.margin_bottom = 0
        for i, contenu in enumerate(paragraphes):
            para = zone.paragraphs[0] if i == 0 else zone.add_paragraph()
            para.alignment = aligne
            para.space_after = Pt(espace)
            if puce:
                marque = para.add_run()
                marque.text = f"{puce}  "
                marque.font.size = Pt(taille)
                marque.font.name = POLICE
                marque.font.color.rgb = _rgb(ch.MARQUE)
                marque.font.bold = True
            run = para.add_run()
            run.text = contenu
            run.font.size = Pt(taille)
            run.font.name = POLICE
            run.font.bold = gras
            run.font.color.rgb = _rgb(couleur)

    def logo(self, s: Slide, x: Decimal, y: Decimal, hauteur: Decimal) -> None:
        s.shapes.add_picture(_logo(), _p(x), _p(y), height=_p(hauteur))

    def carte_logo(self, s: Slide) -> None:
        """Logo sur fond blanc (pages sombres : couverture, contact)."""
        self.rectangle(s, Decimal("0.9"), Decimal("0.6"), Decimal("1.3"), Decimal("1.55"), ch.BLANC)
        self.logo(s, Decimal("1.06"), Decimal("0.7"), Decimal("1.35"))

    def pied(self, s: Slide, source: str | None, *, sombre: bool = False) -> None:
        couleur = ch.BLANC if sombre else ch.ATTENUE
        if source:
            self.texte(
                s,
                (MARGE, Decimal("6.72"), Decimal("12.1"), Decimal("0.3")),
                [source],
                taille=8,
                couleur=couleur,
            )
        if not sombre:
            self.rectangle(
                s, MARGE, Decimal("7.02"), LARGEUR - 2 * MARGE, Decimal("0.01"), ch.BORDURE
            )
        self.texte(
            s,
            (MARGE, Decimal("7.08"), Decimal("8"), Decimal("0.25")),
            [f"{self.p.projet}  |  Strictement confidentiel"],
            taille=8,
            couleur=couleur,
        )
        self.texte(
            s,
            (LARGEUR - MARGE - Decimal(2), Decimal("7.08"), Decimal(2), Decimal("0.25")),
            [str(self.numero)],
            taille=8,
            couleur=couleur,
            aligne=PP_ALIGN.RIGHT,
        )

    def entete(self, s: Slide, d: Diapositive) -> None:
        rubrique = (d.section or d.titre).upper()
        if d.section and d.titre != d.section:
            rubrique = f"{d.section.upper()}  —  {d.titre}"
        self.texte(
            s,
            (MARGE, Decimal("0.32"), Decimal("10.8"), Decimal("0.3")),
            [rubrique],
            taille=9,
            couleur=ch.MARQUE,
            gras=True,
        )
        self.texte(
            s,
            (MARGE, Decimal("0.62"), Decimal("10.8"), Decimal("0.95")),
            [d.message or d.titre],
            taille=20,
            couleur=ch.PRIMAIRE,
            gras=True,
            ancre=MSO_ANCHOR.TOP,
        )
        self.rectangle(s, MARGE, Decimal("1.6"), LARGEUR - 2 * MARGE, Decimal("0.01"), ch.BORDURE)
        self.rectangle(s, MARGE, Decimal("1.58"), Decimal("0.8"), Decimal("0.05"), ch.MARQUE)
        self.logo(s, LARGEUR - MARGE - RATIO_LOGO * Decimal("0.9"), Decimal("0.4"), Decimal("0.9"))

    # --- blocs --------------------------------------------------------------------------------

    def hauteur_naturelle(self, b: Bloc, largeur: Decimal) -> Decimal | None:
        """Hauteur nécessaire d'un bloc ; None pour un graphique (prend la place disponible)."""
        if isinstance(b, BlocKpis):
            par_ligne = self._kpis_par_ligne(len(b.kpis), largeur)
            lignes = -(-len(b.kpis) // par_ligne)
            return lignes * HAUTEUR_KPI + (lignes - 1) * Decimal("0.15")
        if isinstance(b, BlocTableau):
            t = b.tableau
            titre = Decimal("0.32") if t.titre else Decimal(0)
            note = Decimal("0.3") if t.note else Decimal(0)
            return titre + sum(self._hauteurs(t, largeur), Decimal(0)) + note
        if isinstance(b, BlocPuces):
            car = largeur * CARACTERES_PAR_POUCE * Decimal("0.85")
            lignes = sum(1 + int(Decimal(len(p)) / car) for p in b.puces)
            titre = Decimal("0.32") if b.titre else Decimal(0)
            return titre + lignes * HAUTEUR_LIGNE_TEXTE + len(b.puces) * Decimal("0.06")
        return None

    @staticmethod
    def _largeurs(t: TableauDiapo, largeur: Decimal) -> list[Decimal]:
        n = len(t.colonnes)
        defaut = Decimal("0.42") if n > 2 else Decimal("0.55")  # noqa: PLR2004
        premiere = largeur * (t.largeur_premiere or defaut) if n > 1 else largeur
        return [premiere] + [(largeur - premiere) / (n - 1)] * (n - 1)

    def _hauteurs(self, t: TableauDiapo, largeur: Decimal) -> list[Decimal]:
        """Hauteur de chaque ligne (en-tête compris) selon le texte le plus long de la ligne."""
        largeurs = self._largeurs(t, largeur)
        lignes = ([t.colonnes] if t.entete else []) + t.lignes
        hauteurs = []
        for ligne in lignes:
            nb = max(
                (
                    1
                    + int(
                        Decimal(len(texte))
                        / max(Decimal(1), (lg - Decimal("0.12")) * CARACTERES_PAR_POUCE_TABLEAU)
                    )
                    for texte, lg in zip(ligne, largeurs, strict=False)
                ),
                default=1,
            )
            hauteurs.append(max(LIGNE_TABLEAU, nb * LIGNE_TEXTE_TABLEAU + Decimal("0.1")))
        return hauteurs

    @staticmethod
    def _kpis_par_ligne(n: int, largeur: Decimal) -> int:
        possible = max(1, int(largeur / LARGEUR_KPI_MIN))
        return max(1, min(n, possible, MAX_KPIS_LIGNE))

    def colonne(self, s: Slide, blocs: list[Bloc], x: Decimal, largeur: Decimal) -> None:
        if not blocs:
            return
        hauteurs = [self.hauteur_naturelle(b, largeur) for b in blocs]
        fixe = sum((h for h in hauteurs if h is not None), Decimal(0))
        souples = sum(1 for h in hauteurs if h is None)
        dispo = BAS_CORPS - HAUT_CORPS - ECART * (len(blocs) - 1) - fixe
        part = max(GRAPHIQUE_MIN, dispo / souples) if souples else Decimal(0)
        y = HAUT_CORPS
        for b, h in zip(blocs, hauteurs, strict=True):
            hauteur = h if h is not None else part
            self.bloc(s, b, (x, y, largeur, hauteur))
            y += hauteur + ECART

    def bloc(self, s: Slide, b: Bloc, boite: tuple[Decimal, Decimal, Decimal, Decimal]) -> None:
        if isinstance(b, BlocKpis):
            self.kpis(s, b, boite)
        elif isinstance(b, BlocTableau):
            self.tableau(s, b.tableau, boite)
        elif isinstance(b, BlocPuces):
            self.puces(s, b, boite)
        elif isinstance(b, BlocGraphique):
            self.graphique(s, b, boite)

    def kpis(self, s: Slide, b: BlocKpis, boite: tuple[Decimal, Decimal, Decimal, Decimal]) -> None:
        x, y, w, _ = boite
        par_ligne = self._kpis_par_ligne(len(b.kpis), w)
        largeur = (w - Decimal("0.15") * (par_ligne - 1)) / par_ligne
        for i, k in enumerate(b.kpis):
            cx = x + (i % par_ligne) * (largeur + Decimal("0.15"))
            cy = y + (i // par_ligne) * (HAUTEUR_KPI + Decimal("0.15"))
            self.rectangle(
                s, cx, cy, largeur, HAUTEUR_KPI, ch.PRIMAIRE_CLAIR if k.accent else ch.FOND
            )
            self.rectangle(
                s, cx, cy, Decimal("0.06"), HAUTEUR_KPI, ch.PRIMAIRE if k.accent else ch.MARQUE
            )
            interieur = (
                cx + Decimal("0.2"),
                cy + Decimal("0.1"),
                largeur - Decimal("0.3"),
                Decimal("0.25"),
            )
            self.texte(s, interieur, [k.libelle], taille=9, couleur=ch.ATTENUE)
            self.texte(
                s,
                (
                    cx + Decimal("0.2"),
                    cy + Decimal("0.32"),
                    largeur - Decimal("0.3"),
                    Decimal("0.38"),
                ),
                [k.valeur],
                taille=18 if k.accent else 16,
                couleur=ch.PRIMAIRE,
                gras=True,
            )
            if k.detail:
                self.texte(
                    s,
                    (
                        cx + Decimal("0.2"),
                        cy + Decimal("0.68"),
                        largeur - Decimal("0.3"),
                        Decimal("0.22"),
                    ),
                    [k.detail],
                    taille=8,
                    couleur=ch.ATTENUE,
                )

    def puces(
        self, s: Slide, b: BlocPuces, boite: tuple[Decimal, Decimal, Decimal, Decimal]
    ) -> None:
        x, y, w, h = boite
        if b.titre:
            self.texte(
                s, (x, y, w, Decimal("0.3")), [b.titre], taille=11, couleur=ch.PRIMAIRE, gras=True
            )
            y += Decimal("0.32")
            h -= Decimal("0.32")
        self.texte(s, (x, y, w, h), b.puces, taille=11, espace=6, puce="▪")

    def tableau(
        self, s: Slide, t: TableauDiapo, boite: tuple[Decimal, Decimal, Decimal, Decimal]
    ) -> None:
        x, y, w, _ = boite
        if t.titre:
            self.texte(
                s, (x, y, w, Decimal("0.3")), [t.titre], taille=11, couleur=ch.PRIMAIRE, gras=True
            )
            y += Decimal("0.32")
        contenu = ([t.colonnes] if t.entete else []) + t.lignes
        decalage = 1 if t.entete else 0
        colonnes = len(t.colonnes)
        largeurs = self._largeurs(t, w)
        hauteurs = self._hauteurs(t, w)
        total_h = sum(hauteurs, Decimal(0))
        cadre = s.shapes.add_table(len(contenu), colonnes, _p(x), _p(y), _p(w), _p(total_h))
        tab = cadre.table
        tab.first_row = tab.horz_banding = False
        for j, lg in enumerate(largeurs):
            tab.columns[j].width = _p(lg)
        for i, ligne in enumerate(contenu):
            tab.rows[i].height = _p(hauteurs[i])
            entete = t.entete and i == 0
            k = i - decalage  # indice dans t.lignes
            total = not entete and k in t.totaux
            for j in range(colonnes):
                cellule = tab.cell(i, j)
                valeur = ligne[j] if j < len(ligne) else ""
                intensite = (
                    t.intensites[k][j]
                    if t.intensites and not entete and j < len(t.intensites[k])
                    else 0
                )
                fond = (
                    ch.PRIMAIRE
                    if entete
                    else ch.PRIMAIRE_CLAIR
                    if total
                    else ch.INTENSITES[intensite]
                )
                cellule.fill.solid()
                cellule.fill.fore_color.rgb = _rgb(fond)
                cellule.margin_left = cellule.margin_right = _p(Decimal("0.06"))
                cellule.margin_top = cellule.margin_bottom = _p(Decimal("0.02"))
                cellule.vertical_anchor = MSO_ANCHOR.MIDDLE
                para = cellule.text_frame.paragraphs[0]
                numerique = t.entete and j > 0 and bool(NUMERIQUE.match(valeur.strip()))
                para.alignment = (
                    PP_ALIGN.RIGHT if numerique or (entete and j > 0) else PP_ALIGN.LEFT
                )
                run = para.add_run()
                run.text = valeur
                run.font.size = Pt(8 if colonnes > 5 else 9)  # noqa: PLR2004
                run.font.name = POLICE
                run.font.bold = entete or total or intensite == 3  # noqa: PLR2004
                run.font.color.rgb = _rgb(ch.BLANC if entete else ch.TEXTE)
        if t.note:
            self.texte(
                s,
                (x, y + total_h + Decimal("0.05"), w, Decimal("0.28")),
                [t.note],
                taille=8,
                couleur=ch.ATTENUE,
            )

    # --- graphiques ---------------------------------------------------------------------------

    def graphique(
        self, s: Slide, b: BlocGraphique, boite: tuple[Decimal, Decimal, Decimal, Decimal]
    ) -> None:
        x, y, w, h = boite
        g = b.graphique
        self.texte(
            s, (x, y, w, Decimal("0.3")), [g.titre], taille=11, couleur=ch.PRIMAIRE, gras=True
        )
        zone = (x, y + Decimal("0.32"), w, h - Decimal("0.32"))
        if isinstance(g, GraphiqueBarres):
            self.barres(s, g, zone)
        elif isinstance(g, GraphiqueCascade):
            self.cascade(s, g, zone)
        elif isinstance(g, GraphiqueFourchettes):
            self.fourchettes(s, g, zone)

    def _graphique(
        self,
        s: Slide,
        genre: XL_CHART_TYPE,
        donnees: CategoryChartData,
        zone: tuple[Decimal, Decimal, Decimal, Decimal],
    ) -> Chart:
        x, y, w, h = zone
        formes: Any = s.shapes  # annotations de python-pptx incomplètes pour add_chart
        g: Chart = formes.add_chart(genre, _p(x), _p(y), _p(w), _p(h), donnees).chart
        g.font.size = Pt(9)
        g.font.name = POLICE
        g.font.color.rgb = _rgb(ch.ATTENUE)
        g.has_title = False
        axe = g.value_axis
        axe.has_major_gridlines = True
        axe.major_gridlines.format.line.color.rgb = _rgb(ch.BORDURE)
        axe.format.line.fill.background()
        axe.tick_labels.number_format = "#,##0.0;-#,##0.0"
        axe.tick_labels.number_format_is_linked = False
        cat = g.category_axis
        cat.format.line.color.rgb = _rgb(ch.BORDURE)
        cat.tick_label_position = XL_TICK_LABEL_POSITION.LOW
        cat.has_major_gridlines = False
        return g

    @staticmethod
    def _nombres(valeurs: Sequence[Decimal | None], diviseur: Decimal) -> list[float | None]:
        # seule conversion vers des nombres binaires : données du graphique PowerPoint
        return [None if v is None else float(v / diviseur) for v in valeurs]

    def barres(
        self, s: Slide, g: GraphiqueBarres, zone: tuple[Decimal, Decimal, Decimal, Decimal]
    ) -> None:
        diviseur, unite = ch.echelle([v for serie in g.series for v in serie.valeurs])
        donnees = CategoryChartData()
        donnees.categories = g.categories
        for serie in g.series:
            donnees.add_series(f"{serie.nom} ({unite})", self._nombres(serie.valeurs, diviseur))
        graphique = self._graphique(s, XL_CHART_TYPE.COLUMN_CLUSTERED, donnees, zone)
        plot = graphique.plots[0]
        plot.gap_width = 70
        plot.overlap = -8
        for i, serie in enumerate(plot.series):
            serie.invert_if_negative = False
            serie.format.fill.solid()
            serie.format.fill.fore_color.rgb = _rgb(ch.couleur_serie(i, len(g.series)))
        plot.has_data_labels = True
        etiquettes = plot.data_labels
        etiquettes.number_format = "#,##0.0"
        etiquettes.number_format_is_linked = False
        etiquettes.font.size = Pt(7 if len(g.series) * len(g.categories) > 10 else 8)  # noqa: PLR2004
        etiquettes.font.color.rgb = _rgb(ch.TEXTE)
        etiquettes.position = XL_LABEL_POSITION.OUTSIDE_END
        graphique.has_legend = len(g.series) > 1
        if graphique.has_legend:
            graphique.legend.position = XL_LEGEND_POSITION.BOTTOM
            graphique.legend.include_in_layout = False
            graphique.legend.font.size = Pt(9)

    def _empile(
        self,
        s: Slide,
        genre: XL_CHART_TYPE,
        categories: list[str],
        series: list[tuple[str, list[Decimal], list[str] | None]],
        zone: tuple[Decimal, Decimal, Decimal, Decimal],
    ) -> Chart:
        """Histogramme empilé : série à couleurs None = invisible (base des barres flottantes)."""
        diviseur, _ = ch.echelle([v for _, valeurs, _ in series for v in valeurs])
        donnees = CategoryChartData()
        donnees.categories = categories
        for nom, valeurs, _ in series:
            donnees.add_series(nom, self._nombres(valeurs, diviseur))
        graphique = self._graphique(s, genre, donnees, zone)
        plot = graphique.plots[0]
        plot.gap_width = 55
        plot.overlap = 100
        for serie, (_, _, couleurs) in zip(plot.series, series, strict=True):
            serie.invert_if_negative = False
            if couleurs is None:
                serie.format.fill.background()
                serie.format.line.fill.background()
                continue
            for i, couleur in enumerate(couleurs):
                point = serie.points[i]
                point.format.fill.solid()
                point.format.fill.fore_color.rgb = _rgb(couleur)
        graphique.has_legend = False
        return graphique

    def cascade(
        self, s: Slide, g: GraphiqueCascade, zone: tuple[Decimal, Decimal, Decimal, Decimal]
    ) -> None:
        barres = ch.segments_cascade(g.etapes)
        segs = [ch.Segment(bas, haut) for _, bas, haut in barres]
        couleurs = [
            ch.PRIMAIRE if e.total else ch.HAUSSE if e.montant >= 0 else ch.BAISSE
            for e, _, _ in barres
        ]
        _, unite = ch.echelle([v for _, bas, haut in barres for v in (bas, haut)])
        x, y, w, h = zone
        self._empile(
            s,
            XL_CHART_TYPE.COLUMN_STACKED,
            [e.libelle for e, _, _ in barres],
            [
                ("base", [sg.base_positive for sg in segs], None),
                ("base négative", [sg.base_negative for sg in segs], None),
                ("positif", [sg.visible_positive for sg in segs], couleurs),
                ("négatif", [sg.visible_negative for sg in segs], couleurs),
            ],
            (x, y, w, h - Decimal("0.25")),
        )
        self.texte(
            s,
            (x, y + h - Decimal("0.22"), w, Decimal("0.22")),
            [
                f"En {unite}. Bleu foncé : totaux ; bleu clair : ajustements positifs ; orange : "
                "ajustements négatifs."
            ],
            taille=8,
            couleur=ch.ATTENUE,
        )

    def fourchettes(
        self, s: Slide, g: GraphiqueFourchettes, zone: tuple[Decimal, Decimal, Decimal, Decimal]
    ) -> None:
        etendue = max((abs(v) for b in g.barres for v in (b.basse, b.haute)), default=Decimal(1))
        minimum = etendue * Decimal("0.006")  # barre visible même si basse = haute
        segs = [
            ch.Segment(b.basse, b.haute if b.haute - b.basse >= minimum else b.basse + minimum)
            for b in g.barres
        ]
        couleurs = [ch.MARQUE if b.finale else ch.PRIMAIRE for b in g.barres]
        _, unite = ch.echelle([v for b in g.barres for v in (b.basse, b.haute)])
        x, y, w, h = zone
        graphique = self._empile(
            s,
            XL_CHART_TYPE.BAR_STACKED,
            [f"{b.libelle} ({b.detail})" if b.detail else b.libelle for b in g.barres],
            [
                ("base", [sg.base_positive for sg in segs], None),
                ("base négative", [sg.base_negative for sg in segs], None),
                ("fourchette", [sg.visible_positive for sg in segs], couleurs),
                ("fourchette négative", [sg.visible_negative for sg in segs], couleurs),
            ],
            (x, y, w, h - Decimal("0.25")),
        )
        graphique.category_axis.reverse_order = True
        graphique.plots[0].gap_width = 35
        self.texte(
            s,
            (x, y + h - Decimal("0.22"), w, Decimal("0.22")),
            [
                f"En {unite}. Bleu foncé : fourchette de chaque méthode ; "
                "bleu clair : fourchette retenue."
            ],
            taille=8,
            couleur=ch.ATTENUE,
        )

    # --- pages --------------------------------------------------------------------------------

    def couverture(self, d: Diapositive) -> None:
        s = self.page(ch.PRIMAIRE)
        self.rectangle(s, Decimal(0), Decimal(0), Decimal("0.18"), HAUTEUR, ch.MARQUE)
        self.carte_logo(s)
        self.texte(
            s,
            (Decimal("0.9"), Decimal("2.55"), Decimal("11"), Decimal("0.4")),
            ["STRICTEMENT CONFIDENTIEL"],
            taille=11,
            couleur=ch.MARQUE,
            gras=True,
        )
        self.texte(
            s,
            (Decimal("0.9"), Decimal("3.0"), Decimal("11.5"), Decimal("1.4")),
            [d.titre],
            taille=40,
            couleur=ch.BLANC,
            gras=True,
        )
        self.texte(
            s,
            (Decimal("0.9"), Decimal("4.35"), Decimal("11.5"), Decimal("0.5")),
            [d.message or ""],
            taille=20,
            couleur=ch.MARQUE,
        )
        self.rectangle(
            s, Decimal("0.9"), Decimal("5.1"), Decimal("1.2"), Decimal("0.04"), ch.MARQUE
        )
        e = self.p.emetteur
        lignes = [f"{d.source or ''}", f"Document émis le {self.p.date}"]
        self.texte(
            s,
            (Decimal("0.9"), Decimal("5.3"), Decimal("6"), Decimal("0.7")),
            lignes,
            taille=12,
            couleur=ch.BLANC,
        )
        signature = [e.societe, *(v for v in (e.nom, e.fonction) if v)]
        self.texte(
            s,
            (Decimal("7.5"), Decimal("6.3"), Decimal("5.2"), Decimal("0.7")),
            [" — ".join(signature)],
            taille=12,
            couleur=ch.BLANC,
            aligne=PP_ALIGN.RIGHT,
        )

    def intercalaire(self, d: Diapositive) -> None:
        s = self.page(ch.PRIMAIRE)
        self.rectangle(s, Decimal(0), Decimal(0), Decimal("0.18"), HAUTEUR, ch.MARQUE)
        self.texte(
            s,
            (Decimal("0.9"), Decimal("2.3"), Decimal(4), Decimal("1.6")),
            [f"{d.numero_section or 0:02d}"],
            taille=96,
            couleur=ch.MARQUE,
            gras=True,
        )
        self.rectangle(
            s, Decimal("0.95"), Decimal("4.05"), Decimal("1.2"), Decimal("0.04"), ch.MARQUE
        )
        self.texte(
            s,
            (Decimal("0.9"), Decimal("4.3"), Decimal(11), Decimal("0.9")),
            [d.titre],
            taille=36,
            couleur=ch.BLANC,
            gras=True,
        )
        self.pied(s, None, sombre=True)

    def sommaire(self, d: Diapositive) -> None:
        s = self.page()
        self.entete(s, d.model_copy(update={"message": "Sommaire"}))
        rubriques = d.gauche[0].puces if d.gauche and isinstance(d.gauche[0], BlocPuces) else []
        for i, titre in enumerate(rubriques):
            y = Decimal("2.1") + i * Decimal("0.82")
            self.texte(
                s,
                (Decimal("1.2"), y, Decimal(1), Decimal("0.6")),
                [f"{i + 1:02d}"],
                taille=28,
                couleur=ch.MARQUE,
                gras=True,
            )
            self.texte(
                s,
                (Decimal("2.3"), y + Decimal("0.1"), Decimal(9), Decimal("0.5")),
                [titre],
                taille=20,
                couleur=ch.PRIMAIRE,
                gras=True,
            )
            self.rectangle(
                s, Decimal("2.3"), y + Decimal("0.68"), Decimal(9), Decimal("0.01"), ch.BORDURE
            )
        self.pied(s, None)

    def avertissement(self, d: Diapositive) -> None:
        s = self.page()
        self.entete(s, d.model_copy(update={"message": "Avertissement"}))
        paragraphes = d.gauche[0].puces if d.gauche and isinstance(d.gauche[0], BlocPuces) else []
        self.texte(
            s,
            (Decimal("1.2"), Decimal("2.1"), Decimal("10.9"), Decimal("4.4")),
            paragraphes,
            taille=12,
            couleur=ch.TEXTE,
            espace=12,
        )
        self.pied(s, None)

    def contenu(self, d: Diapositive) -> None:
        s = self.page()
        self.entete(s, d)
        utile = LARGEUR - 2 * MARGE
        if d.droite:
            gauche = utile * d.proportion - ECART
            self.colonne(s, d.gauche, MARGE, gauche)
            self.colonne(s, d.droite, MARGE + gauche + 2 * ECART, utile - gauche - 2 * ECART)
        else:
            self.colonne(s, d.gauche, MARGE, utile)
        self.pied(s, d.source)

    def contact(self, _: Diapositive) -> None:
        s = self.page(ch.PRIMAIRE)
        self.rectangle(s, Decimal(0), Decimal(0), Decimal("0.18"), HAUTEUR, ch.MARQUE)
        self.carte_logo(s)
        self.texte(
            s,
            (Decimal("0.9"), Decimal("2.6"), Decimal(10), Decimal("0.8")),
            ["Contact"],
            taille=36,
            couleur=ch.BLANC,
            gras=True,
        )
        self.rectangle(
            s, Decimal("0.95"), Decimal("3.45"), Decimal("1.2"), Decimal("0.04"), ch.MARQUE
        )
        e = self.p.emetteur
        if e.nom:
            self.texte(
                s,
                (Decimal("0.9"), Decimal("3.75"), Decimal(10), Decimal("0.5")),
                [e.nom],
                taille=22,
                couleur=ch.BLANC,
                gras=True,
            )
        details = [v for v in (e.fonction, e.societe) if v]
        self.texte(
            s,
            (Decimal("0.9"), Decimal("4.3"), Decimal(10), Decimal("0.4")),
            [" — ".join(details)],
            taille=14,
            couleur=ch.MARQUE,
        )
        coordonnees = [v for v in (e.email, e.telephone) if v]
        self.texte(
            s,
            (Decimal("0.9"), Decimal("4.85"), Decimal(10), Decimal("0.9")),
            coordonnees,
            taille=14,
            couleur=ch.BLANC,
            espace=6,
        )
        self.pied(s, None, sombre=True)

    def rendre(self) -> bytes:
        for d in self.p.diapositives:
            getattr(self, d.genre)(d)
        tampon = io.BytesIO()
        self.fichier.save(tampon)
        return tampon.getvalue()


def generer_pptx(p: Presentation) -> bytes:
    """Fichier PowerPoint de la présentation (16:9, graphiques natifs)."""
    return _Rendu(p).rendre()

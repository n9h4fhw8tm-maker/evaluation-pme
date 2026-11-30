"""Rendu PDF (pages paysage 16:9) de la présentation client : gabarit Jinja2 + WeasyPrint.

Même contenu que le PowerPoint (`presentation.contenu`) ; graphiques en SVG calculés en Decimal
(`presentation.svg`).
"""

from __future__ import annotations

import base64
import itertools
import re
from importlib import resources

import jinja2

from app.presentation import svg
from app.presentation.modele import (
    Graphique,
    GraphiqueBarres,
    GraphiqueCascade,
    Presentation,
)

NUMERIQUE = re.compile(r"^[-−–—+×]?\s?[\d.,]+\s?(€|%|×|j|ans)?$|^—$|^× ")


def _svg(g: Graphique) -> str:
    if isinstance(g, GraphiqueBarres):
        return svg.barres(g)
    if isinstance(g, GraphiqueCascade):
        return svg.cascade(g)
    return svg.fourchettes(g)


def rendre_html(p: Presentation) -> str:
    gabarits = resources.files("app.presentation").joinpath("templates")
    env = jinja2.Environment(
        loader=jinja2.PackageLoader("app.presentation", "templates"),
        autoescape=jinja2.select_autoescape(["html"]),
        undefined=jinja2.StrictUndefined,
    )
    compteur = itertools.count(1)
    logo = resources.files("app.rapport").joinpath("templates/logo-optivy.png").read_bytes()
    return env.get_template("presentation.html").render(
        p=p,
        css=gabarits.joinpath("presentation.css").read_text("utf-8"),
        logo="data:image/png;base64," + base64.b64encode(logo).decode(),
        svg=_svg,
        numero=lambda: next(compteur),
        numerique=lambda v: bool(NUMERIQUE.match(str(v).strip())),
    )


def generer_pdf_presentation(p: Presentation) -> bytes:
    import weasyprint  # noqa: PLC0415 — dépendance lourde, chargée à la demande

    return bytes(weasyprint.HTML(string=rendre_html(p)).write_pdf())

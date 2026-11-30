"""Générateurs de dépôts synthétiques (données fictives) pour les tests unitaires d'extraction.

Ils reproduisent la structure constatée sur les dépôts réels (CSV CBSO, XBRL CBSO, export Excel,
PDF BNB) sans aucune donnée confidentielle, afin que les tests tournent sans fixtures.
"""

from __future__ import annotations

import io

import openpyxl
import pymupdf

from app.extraction.xbrl import correspondances

BCE = "0123456749"  # numéro fictif valide (clé modulo 97)


def csv_cbso(lignes: dict[str, str], modele: str = "m01-f", devise: str = "EUR") -> bytes:
    entete = {
        "Reference number": "2026-00000001",
        "Entity number": BCE,
        "Accounting period start date": "2025-01-01",
        "Accounting period end date": "2025-12-31",
        "Model code": modele,
        "Deposit type": "Correction",
        "Language": "fr",
        "Currency": devise,
        "Entity name": "SOCIETE FICTIVE",
        "Entity address street": "Rue de l'Exemple",
        "Entity address number": "1",
        "Entity postal code": "1000",
        "Entity city": "Bruxelles",
        "General assembly date": "2026-05-15",
        "Correction flag": "TRUE",
        "Legal form": "Société anonyme",
    }
    texte = "\n" + "".join(f'"{k}","{v}"\n' for k, v in {**entete, **lignes}.items())
    return texte.encode("utf-8")


def _cle(version: str, code: str, periode: str) -> tuple[str, str]:
    for (concept, dims, per), codes in correspondances()[version].items():
        if code in codes and per == periode and len(codes) == 1:
            return concept, dims
    raise KeyError(code)


def xbrl_cbso(
    montants: dict[tuple[str, str], str],
    version: str = "23.0",
    modele: str = "m01-f",
    schema_ref: str | None = None,
) -> bytes:
    """`montants` : {(code, "N" | "N-1"): valeur}. Utilise la vraie correspondance de taxonomie."""
    contextes: list[str] = []
    faits: list[str] = []

    def contexte(dims: dict[str, str], instant: str = "2025-12-31") -> str:
        ident = f"c{len(contextes)}"
        membres = "".join(
            f'<xbrldi:explicitMember dimension="{d}">{m}</xbrldi:explicitMember>'
            for d, m in sorted(dims.items())
        )
        contextes.append(
            f'<context id="{ident}"><entity><identifier scheme="http://www.fgov.be">{BCE}'
            f"</identifier></entity><period><instant>{instant}</instant></period>"
            f"<scenario>{membres}</scenario></context>"
        )
        return ident

    identite = {
        ("met:str2", "SOCIETE FICTIVE"): {
            "dim:bas": "bas:m29",
            "dim:part": "part:m2",
            "dim:psn": "psn:m1",
        },
        ("met:str2", BCE): {
            "dim:bas": "bas:m26",
            "dim:part": "part:m2",
            "dim:psn": "psn:m1",
            "dim:qlt": "qlt:m1",
        },
        ("lgf-enum:list2", "lgf:m014"): {
            "dim:bas": "bas:m30",
            "dim:part": "part:m2",
            "dim:psn": "psn:m1",
        },
        ("met:dte1", "2026-05-15"): {
            "dim:bas": "bas:m27",
            "dim:evt": "evt:m1",
            "dim:part": "part:m2",
        },
        ("met:dte1", "2025-01-01"): {
            "dim:bas": "bas:m27",
            "dim:mmt": "mmt:m1",
            "dim:part": "part:m2",
            "dim:prd": "prd:m1",
        },
        ("met:dte1", "2025-12-31"): {
            "dim:bas": "bas:m27",
            "dim:mmt": "mmt:m2",
            "dim:part": "part:m2",
            "dim:prd": "prd:m1",
        },
        ("met:dte1", "2024-01-01"): {
            "dim:bas": "bas:m27",
            "dim:mmt": "mmt:m1",
            "dim:part": "part:m2",
            "dim:prd": "prd:m2",
        },
        ("met:dte1", "2024-12-31"): {
            "dim:bas": "bas:m27",
            "dim:mmt": "mmt:m2",
            "dim:part": "part:m2",
            "dim:prd": "prd:m2",
        },
    }
    for (element, valeur), dims in identite.items():
        faits.append(f'<{element} contextRef="{contexte(dims)}">{valeur}</{element}>')
    for (code, periode), valeur in montants.items():
        concept, dims_txt = _cle(version, code, periode)
        dims = dict(d.split("=") for d in dims_txt.split(";") if d)
        if periode in ("N", "N-1"):
            dims["dim:prd"] = "prd:m1" if periode == "N" else "prd:m2"
        faits.append(
            f'<{concept} contextRef="{contexte(dims)}" unitRef="EUR" decimals="INF">'
            f"{valeur}</{concept}>"
        )
    href = schema_ref or f"http://www.nbb.be/be/fr/cbso/fws/{version}/mod/{modele[:3]}/{modele}.xsd"
    espaces = " ".join(
        f'xmlns:{p}="http://www.nbb.be/be/fr/cbso/dict/dom/{p}"'
        for p in (
            "bas",
            "part",
            "psn",
            "qlt",
            "evt",
            "mmt",
            "prd",
            "ntr",
            "spu",
            "rst",
            "spec",
            "typ",
            "bkd",
            "aln",
            "rut",
            "sts",
            "gdr",
            "wkr",
            "wrg",
            "hrs",
            "mdp",
        )
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<xbrl xml:lang="fr" xmlns="http://www.xbrl.org/2003/instance" '
        'xmlns:link="http://www.xbrl.org/2003/linkbase" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'xmlns:xbrldi="http://xbrl.org/2006/xbrldi" '
        'xmlns:met="http://www.nbb.be/be/fr/cbso/dict/met" '
        'xmlns:dim="http://www.nbb.be/be/fr/cbso/dict/dim" '
        'xmlns:lgf-enum="http://www.nbb.be/be/fr/cbso/23.0/enum/lgf-enum" '
        f"{espaces}>"
        f'<link:schemaRef xlink:type="simple" xlink:href="{href}"/>'
        + "".join(contextes)
        + '<unit id="EUR"><measure>iso4217:EUR</measure></unit>'
        + "".join(faits)
        + "</xbrl>"
    ).encode("utf-8")


def export_excel(annees: dict[int, dict[str, object]], modele: str = "Abrégé") -> bytes:
    """Classeur au format « annualaccounts » : métadonnées décalées d'une colonne, Marge brute
    sans code. `annees` : {année: {code ou "MARGE": valeur}}."""
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "annual accounts"
    liste = sorted(annees, reverse=True)
    ws.append([None, "SOCIETE FICTIVE SA"])
    ws.append([None, f"BE{BCE}"])
    ws.append([None, "Rue de l'Exemple 1, 1000 Bruxelles"])
    ws.append([None, None, None, *[str(a) for a in liste]])
    ws.append([None, "Date de début", None, None, *[f"{a}-01-01" for a in liste]])
    ws.append([None, "Date de fin", None, None, *[f"{a}-12-31" for a in liste]])
    ws.append([None, "Modèle", None, None, *[modele for _ in liste]])
    ws.append([None, "Actif", "Code", *[str(a) for a in liste]])
    codes: list[str] = []
    for valeurs in annees.values():
        codes.extend(c for c in valeurs if c not in codes)
    for code in codes:
        libelle = "Marge brute" if code == "MARGE" else f"Rubrique {code}"
        ws.append(
            [
                None,
                libelle,
                None if code == "MARGE" else code,
                *[annees[a].get(code) for a in liste],
            ]
        )
    tampon = io.BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


def pdf_bnb(
    lignes: list[tuple[str, str | None, str | None]],
    scanne: bool = False,
    entete_tableau: bool = True,
    dpi: int = 72,
) -> bytes:
    """PDF au format BNB : page 1 d'identification, page 2 « A-cap 3.1 » avec un tableau
    Codes | Exercice | Exercice précédent. `lignes` : (code, montant N, montant N-1)."""
    doc = pymupdf.open()
    p1 = doc.new_page(width=595, height=842)
    texte1 = [
        f"2026-00000001 {BCE} 2025 EUR 23.0.10 m01-f 31/08/2026 2 A-cap 1",
        "Dénomination : SOCIETE FICTIVE",
        "Forme juridique : Société anonyme",
        f"Numéro d'entreprise {BCE[:4]}.{BCE[4:7]}.{BCE[7:]}",
        "les COMPTES ANNUELS en EURO approuvés par l'assemblée générale du 15-05-2026",
        "l'exercice couvrant la période du 01-01-2025 au 31-12-2025",
        "l'exercice précédent des comptes annuels du 01-01-2024 au 31-12-2024",
    ] + ["Ligne de texte d'identification pour atteindre la longueur minimale."] * 4
    for i, t in enumerate(texte1):
        p1.insert_text((25, 40 + 16 * i), t, fontsize=8)
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((25, 35), f"N° {BCE}", fontsize=8)
    p2.insert_text((528, 35), "A-cap 3.1", fontsize=8)
    if entete_tableau:
        for x, mot in (
            (314, "Ann."),
            (345, "Codes"),
            (409, "Exercice"),
            (496, "Exercice"),
            (538, "précédent"),
        ):
            p2.insert_text((x, 130), mot, fontsize=8)
    for i, (code, n, n1) in enumerate(lignes):
        y = 160 + 16 * i
        p2.insert_text((31, y), f"Rubrique {code}", fontsize=8)
        p2.insert_text((342, y), code, fontsize=8)
        if n is not None:
            p2.insert_text((466 - 4.5 * len(n), y), n, fontsize=8)
        if n1 is not None:
            p2.insert_text((567 - 4.5 * len(n1), y), n1, fontsize=8)
    if scanne:
        image = pymupdf.open()
        for i in range(doc.page_count):
            page = doc[i]
            pix = page.get_pixmap(dpi=dpi)
            nouvelle = image.new_page(width=page.rect.width, height=page.rect.height)
            nouvelle.insert_image(nouvelle.rect, pixmap=pix)
        doc = image
    return bytes(doc.tobytes())

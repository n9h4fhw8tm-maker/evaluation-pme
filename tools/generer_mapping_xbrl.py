"""Génère la correspondance XBRL (concept + dimensions) → code de rubrique BNB.

La taxonomie CBSO est dimensionnelle : un fait XBRL est un « métrique » (ex. met:am1) dont le
contexte porte des dimensions (dim:bas, dim:ntr, dim:part, dim:prd…). Le code de rubrique (ex.
« 20/58 ») n'apparaît que dans les tables de rendu : chaque ligne (ruleNode) porte un libellé de rôle
« rub » contenant le code. Ce script parcourt toutes les tables (*-rend.xml + *-lab.xml) et, pour
chaque cellule ligne × colonne, combine les contraintes héritées pour produire :

    version, code, periode (N | N-1 | autre), concept, dimensions

Source : taxonomie officielle reference/bnb/nbb-cbso-26.0.15.zip (non versionnée, ~60 Mo).
Sortie : backend/app/extraction/data/xbrl_mapping.csv

Usage : python -I tools/generer_mapping_xbrl.py [chemin_du_zip]
"""

from __future__ import annotations

import csv
import io
import re
import sys
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

RACINE = Path(__file__).resolve().parent.parent
ZIP_DEFAUT = RACINE / "reference/bnb/nbb-cbso-26.0.15.zip"
SORTIE = RACINE / "backend/app/extraction/data/xbrl_mapping.csv"

XL = "http://www.w3.org/1999/xlink"
TABLE = "http://xbrl.org/2014/table"
FORMULA = "http://xbrl.org/2008/formula"
ROLE_RUB = "http://www.nbb.be/fr/xbrl/rub"
MOTIF_REND = re.compile(r"/fws/(?P<version>[\d.]+)/sect/(?P<section>[^/]+)-rend\.xml$")
PERIODES = {"prd:m1": "N", "prd:m2": "N-1"}


@dataclass
class Noeud:
    id: str
    abstrait: bool
    concept: str | None = None
    dimensions: dict[str, str] = field(default_factory=dict)
    enfants: list[tuple[float, str]] = field(default_factory=list)


def _aspects(noeud: etree._Element) -> tuple[str | None, dict[str, str]]:
    concept = None
    dims: dict[str, str] = {}
    for c in noeud.iter(f"{{{FORMULA}}}concept"):
        q = c.find(f"{{{FORMULA}}}qname")
        if q is not None and q.text:
            concept = q.text.strip()
    for d in noeud.iter(f"{{{FORMULA}}}explicitDimension"):
        q = d.find(f"{{{FORMULA}}}member/{{{FORMULA}}}qname")
        if q is not None and q.text:
            dims[d.get("dimension", "")] = q.text.strip()
    return concept, dims


def _codes_rub(lab: bytes, fichier_rend: str) -> dict[str, list[str]]:
    """id de ruleNode → codes de rubrique (rôle « rub »)."""
    racine = etree.fromstring(lab)
    loc_vers_noeud: dict[str, str] = {}
    labels: dict[str, str] = {}
    arcs: list[tuple[str, str]] = []
    for e in racine.iter():
        if not isinstance(e.tag, str):
            continue
        nom = etree.QName(e).localname
        if nom == "loc":
            href = e.get(f"{{{XL}}}href", "")
            if href.startswith(fichier_rend + "#"):
                loc_vers_noeud[e.get(f"{{{XL}}}label", "")] = href.split("#", 1)[1]
        elif nom == "label" and e.get(f"{{{XL}}}role") == ROLE_RUB and e.text:
            code = e.text.strip()
            # « (20) » : renvoi, dans une annexe, vers la rubrique 20 du bilan (même donnée)
            if code.startswith("(") and code.endswith(")"):
                code = code[1:-1].strip()
            labels[e.get(f"{{{XL}}}label", "")] = code
        elif nom == "arc" and e.get(f"{{{XL}}}from") and e.get(f"{{{XL}}}to"):
            arcs.append((e.get(f"{{{XL}}}from", ""), e.get(f"{{{XL}}}to", "")))
    codes: dict[str, list[str]] = defaultdict(list)
    for de, vers in arcs:
        if de in loc_vers_noeud and vers in labels:
            codes[loc_vers_noeud[de]].append(labels[vers])
    return codes


def _tables(rend: bytes) -> list[tuple[str, dict[str, list[str]], dict[str, Noeud]]]:
    """Pour chaque table : (rôle, {axe: [racines]}, noeuds)."""
    racine = etree.fromstring(rend)
    resultat = []
    for lien in racine:
        if not isinstance(lien.tag, str) or etree.QName(lien).localname != "link":
            continue
        noeuds: dict[str, Noeud] = {}
        par_label: dict[str, str] = {}
        axes: dict[str, list[str]] = defaultdict(list)
        breakdown_axe: dict[str, str] = {}
        racines_breakdown: dict[str, list[tuple[float, str]]] = defaultdict(list)
        for e in lien:
            if not isinstance(e.tag, str):
                continue
            nom = etree.QName(e).localname
            label = e.get(f"{{{XL}}}label", "")
            if nom == "ruleNode":
                concept, dims = _aspects(e)
                n = Noeud(
                    e.get("id", label), e.get("abstract") == "true", concept, dims
                )
                noeuds[label] = n
                par_label[label] = n.id
        for e in lien:
            if not isinstance(e.tag, str):
                continue
            nom = etree.QName(e).localname
            de, vers = e.get(f"{{{XL}}}from", ""), e.get(f"{{{XL}}}to", "")
            ordre = float(e.get("order", "0"))
            if nom == "tableBreakdownArc":
                breakdown_axe[vers] = e.get("axis", "")
            elif nom == "breakdownTreeArc":
                racines_breakdown[de].append((ordre, vers))
            elif nom == "definitionNodeSubtreeArc" and de in noeuds:
                noeuds[de].enfants.append((ordre, vers))
        for bd, axe in breakdown_axe.items():
            axes[axe].extend(v for _, v in sorted(racines_breakdown.get(bd, [])))
        resultat.append((lien.get(f"{{{XL}}}role", ""), dict(axes), noeuds))
    return resultat


def _feuilles(
    racines: list[str],
    noeuds: dict[str, Noeud],
    heritage: tuple[str | None, dict[str, str]],
) -> list[tuple[Noeud, str | None, dict[str, str]]]:
    """Noeuds non abstraits avec aspects hérités (concept, dimensions) le long de l'arbre."""
    sortie = []
    for label in racines:
        n = noeuds.get(label)
        if n is None:
            continue
        concept = n.concept or heritage[0]
        dims = {**heritage[1], **n.dimensions}
        if not n.abstrait:
            sortie.append((n, concept, dims))
        enfants = [v for _, v in sorted(n.enfants)]
        sortie.extend(_feuilles(enfants, noeuds, (concept, dims)))
    return sortie


def main(zip_taxo: Path) -> None:
    lignes: set[tuple[str, str, str, str, str]] = set()
    ignores: list[tuple[str, str]] = []
    with zipfile.ZipFile(zip_taxo) as z:
        noms = set(z.namelist())
        for nom in sorted(noms):
            m = MOTIF_REND.search(nom)
            if not m:
                continue
            lab = nom.replace("-rend.xml", "-lab.xml")
            if lab not in noms:
                continue
            fichier_rend = nom.rsplit("/", 1)[1]
            codes = _codes_rub(z.read(lab), fichier_rend)
            if not codes:
                continue
            for _role, axes, noeuds in _tables(z.read(nom)):
                # axe portant les codes de rubrique (en principe l'axe des lignes « y »)
                axes_codes = [
                    a
                    for a, racines in axes.items()
                    if any(
                        f.id in codes
                        for f, _, _ in _feuilles(racines, noeuds, (None, {}))
                    )
                ]
                for axe_code in axes_codes:
                    lignes_code = _feuilles(axes[axe_code], noeuds, (None, {}))
                    autres = [a for a in axes if a != axe_code]
                    combinaisons: list[tuple[str | None, dict[str, str]]] = [(None, {})]
                    for a in autres:
                        cellules = _feuilles(axes[a], noeuds, (None, {}))
                        if cellules:
                            combinaisons = [
                                (c2 or c1, {**d1, **d2})
                                for c1, d1 in combinaisons
                                for _, c2, d2 in cellules
                            ]
                    for n, concept_l, dims_l in lignes_code:
                        for code_brut in codes.get(n.id, []):
                            # Tableaux à plusieurs colonnes (bilan social) : « 1001-1002-1003-1003P »
                            # = un code par colonne, dans l'ordre des colonnes.
                            parties = code_brut.split("-")
                            if len(parties) > 1:
                                if len(parties) != len(combinaisons):
                                    ignores.append((m["version"], code_brut))
                                    continue
                                paires = list(zip(parties, combinaisons, strict=True))
                            else:
                                paires = [(code_brut, c) for c in combinaisons]
                            for code, (concept_c, dims_c) in paires:
                                concept = concept_l or concept_c
                                dims = {**dims_c, **dims_l}
                                if not concept or not code.strip():
                                    continue
                                periode = PERIODES.get(dims.pop("dim:prd", ""), "autre")
                                lignes.add(
                                    (
                                        m["version"],
                                        code.strip(),
                                        periode,
                                        concept,
                                        ";".join(
                                            f"{k}={v}" for k, v in sorted(dims.items())
                                        ),
                                    )
                                )
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    tampon = io.StringIO()
    w = csv.writer(tampon, lineterminator="\n")
    w.writerow(["version", "code", "periode", "concept", "dimensions"])
    w.writerows(sorted(lignes))
    SORTIE.write_text(tampon.getvalue(), encoding="utf-8")
    print(f"{len(lignes)} correspondances écrites dans {SORTIE.relative_to(RACINE)}")
    if ignores:
        print(
            f"{len(ignores)} lignes multi-colonnes ignorées (nombre de colonnes incohérent) :"
        )
        for version, code in sorted(set(ignores))[:20]:
            print(f"  {version} {code}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ZIP_DEFAUT)

"""Lecture des dépôts XBRL de la Centrale des Bilans (taxonomie dimensionnelle CBSO).

Un fait XBRL est un métrique (ex. met:am1) dont le contexte porte des dimensions. Le code de
rubrique est retrouvé par la table data/xbrl_mapping.csv, générée depuis les tables de rendu de la
taxonomie officielle (tools/generer_mapping_xbrl.py) et validée sur les fixtures contre les CSV
publiés par la BNB pour les mêmes dépôts (0 écart).

Période d'un fait : dimension dim:prd (m1 = exercice, m2 = exercice précédent) ; à défaut, date de
fin du contexte comparée aux dates de l'exercice.

Identification de la société : combinaisons de dimensions constatées sur les fixtures (voir
CHAMPS_IDENTITE) ; documentées dans docs/CODES_BNB_A_VERIFIER.md.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from datetime import date
from functools import cache
from importlib import resources

from lxml import etree

from app.core.types import NiveauAlerte, TypeSource
from app.extraction.commun import (
    ajouter_ligne,
    code_dans_schema,
    empreinte,
    formes_juridiques,
    source,
)
from app.extraction.mapping_codes import referentiel, schema_depuis_code_modele
from app.extraction.nombres import lire_date, lire_montant_point
from app.extraction.resultat import (
    ExerciceExtrait,
    ExtractionError,
    FormatDepot,
    MetadonneesDepot,
    ResultatExtraction,
    duree_en_mois,
)
from app.models.dossier import Langue

XBRLI = "http://www.xbrl.org/2003/instance"
LINK = "http://www.xbrl.org/2003/linkbase"
XLINK = "http://www.w3.org/1999/xlink"
MOTIF_SCHEMA = re.compile(
    r"/fws/(?P<version>[\d.]+)/mod/(?P<modele>m\d+)/(?P<variante>[\w-]+)\.xsd"
)
METRIQUES_NUMERIQUES = ("am", "dec", "int", "pct")

Cle = tuple[str, str, str]  # (concept, dimensions triées hors période, période N | N-1 | autre)

#: Identification de la société : (préfixe du métrique, dimensions exactes du contexte)
CHAMPS_IDENTITE: dict[str, tuple[str, frozenset[str]]] = {
    "denomination": (
        "met:str",
        frozenset({"dim:bas=bas:m29", "dim:part=part:m2", "dim:psn=psn:m1"}),
    ),
    "bce": (
        "met:str",
        frozenset({"dim:bas=bas:m26", "dim:part=part:m2", "dim:psn=psn:m1", "dim:qlt=qlt:m1"}),
    ),
    "forme_juridique": (
        "list",
        frozenset({"dim:bas=bas:m30", "dim:part=part:m2", "dim:psn=psn:m1"}),
    ),
    "date_assemblee": (
        "met:dte",
        frozenset({"dim:bas=bas:m27", "dim:evt=evt:m1", "dim:part=part:m2"}),
    ),
    "debut_n": (
        "met:dte",
        frozenset({"dim:bas=bas:m27", "dim:mmt=mmt:m1", "dim:part=part:m2", "dim:prd=prd:m1"}),
    ),
    "fin_n": (
        "met:dte",
        frozenset({"dim:bas=bas:m27", "dim:mmt=mmt:m2", "dim:part=part:m2", "dim:prd=prd:m1"}),
    ),
    "debut_n1": (
        "met:dte",
        frozenset({"dim:bas=bas:m27", "dim:mmt=mmt:m1", "dim:part=part:m2", "dim:prd=prd:m2"}),
    ),
    "fin_n1": (
        "met:dte",
        frozenset({"dim:bas=bas:m27", "dim:mmt=mmt:m2", "dim:part=part:m2", "dim:prd=prd:m2"}),
    ),
}


SECTIONS_PRINCIPALES = {"3.1", "3.2", "4", "5"}


def _section(code: str) -> str | None:
    info = referentiel().get(code)
    return info.section if info else None


@cache
def correspondances() -> dict[str, dict[Cle, tuple[str, ...]]]:
    """version de taxonomie → (concept, dimensions, période) → codes de rubrique."""
    fichier = resources.files("app.extraction").joinpath("data/xbrl_mapping.csv")
    table: dict[str, dict[Cle, list[str]]] = defaultdict(lambda: defaultdict(list))
    with fichier.open(encoding="utf-8") as f:
        for ligne in csv.DictReader(f):
            cle = (ligne["concept"], ligne["dimensions"], ligne["periode"])
            table[ligne["version"]][cle].append(ligne["code"])
    return {v: {k: tuple(c) for k, c in m.items()} for v, m in table.items()}


def _cle_version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split(".") if x.isdigit())


def choisir_version(demandee: str) -> str:
    """Version exacte si disponible ; sinon la plus proche supérieure ; sinon la plus récente."""
    dispo = sorted(correspondances(), key=_cle_version)
    if demandee in dispo:
        return demandee
    superieures = [v for v in dispo if _cle_version(v) > _cle_version(demandee)]
    return superieures[0] if superieures else dispo[-1]


def est_xbrl(contenu: bytes) -> bool:
    debut = contenu[:2000]
    return b"<xbrl" in debut or b":xbrl" in debut


def _qname(element: etree._Element, prefixes: dict[str, str]) -> str:
    q = etree.QName(element)
    return f"{prefixes.get(q.namespace or '', '?')}:{q.localname}"


def extraire_xbrl(contenu: bytes, nom_fichier: str) -> ResultatExtraction:
    try:
        racine = etree.fromstring(
            contenu, parser=etree.XMLParser(resolve_entities=False, no_network=True)
        )
    except etree.XMLSyntaxError as exc:
        raise ExtractionError(f"XBRL illisible : {exc}") from exc
    if etree.QName(racine).localname != "xbrl":
        raise ExtractionError("Le fichier n'est pas une instance XBRL.")
    prefixes = {uri: p for p, uri in racine.nsmap.items() if p}
    resultat = ResultatExtraction(
        format=FormatDepot.XBRL, fichier=nom_fichier, sha256=empreinte(contenu)
    )
    # Modèle et version de taxonomie (schemaRef)
    ref = racine.find(f"{{{LINK}}}schemaRef")
    m = MOTIF_SCHEMA.search(ref.get(f"{{{XLINK}}}href", "") if ref is not None else "")
    if m is None:
        href = ref.get(f"{{{XLINK}}}href", "") if ref is not None else ""
        if "/pfs/" in href:
            raise ExtractionError(
                "XBRL établi selon l'ancienne taxonomie « pfs » (dépôts antérieurs à 2022) : "
                "non pris en charge. Importez le PDF ou le CSV de ce dépôt."
            )
        raise ExtractionError("schemaRef CBSO introuvable : taxonomie non reconnue.")
    code_modele = m["variante"]
    schema = schema_depuis_code_modele(code_modele)
    version = choisir_version(m["version"])
    if version != m["version"]:
        resultat.alerter(
            "taxonomie_approchee",
            NiveauAlerte.INFO,
            f"Taxonomie {m['version']} non embarquée : correspondance {version} "
            "utilisée (validée sur les fixtures 22.x, à contrôler).",
        )
    if schema is None:
        resultat.alerter(
            "modele_hors_perimetre",
            NiveauAlerte.CRITIQUE,
            f"Modèle {code_modele} hors du périmètre V1 (sociétés, schémas 2020+).",
        )
    table = correspondances()[version]

    # Contextes : dimensions explicites (hors période), date de fin, présence de dimension typée
    contextes: dict[str, tuple[dict[str, str], frozenset[date], bool]] = {}
    for ctx in racine.findall(f"{{{XBRLI}}}context"):
        dims: dict[str, str] = {}
        type_ = False
        scenario = ctx.find(f"{{{XBRLI}}}scenario")
        for d in scenario if scenario is not None else []:
            if not isinstance(d.tag, str):
                continue
            if etree.QName(d).localname == "explicitMember" and d.text:
                dims[d.get("dimension", "")] = d.text.strip()
            elif etree.QName(d).localname == "typedMember":
                type_ = True
        periode = ctx.find(f"{{{XBRLI}}}period")
        dates_ctx = frozenset(
            d
            for p in (periode if periode is not None else [])
            if isinstance(p.tag, str) and (d := lire_date(p.text)) is not None
        )
        contextes[ctx.get("id", "")] = (dims, dates_ctx, type_)

    # Identification
    ident: dict[str, str] = {}
    for fait in racine:
        if not isinstance(fait.tag, str) or fait.get("contextRef") is None:
            continue
        nom = _qname(fait, prefixes)
        dims, _, _ = contextes.get(fait.get("contextRef", ""), ({}, frozenset(), False))
        cle_dims = frozenset(f"{k}={v}" for k, v in dims.items())
        for champ, (prefixe, attendues) in CHAMPS_IDENTITE.items():
            local = nom.split(":", 1)[1]  # les listes sont dans un espace « *-enum »
            if (
                (nom.startswith(prefixe) or local.startswith(prefixe))
                and cle_dims == attendues
                and fait.text
            ):
                ident.setdefault(champ, fait.text.strip())
    fin = lire_date(ident.get("fin_n"))
    if fin is None:
        raise ExtractionError("Date de clôture introuvable dans le XBRL.")
    debut = lire_date(ident.get("debut_n"))
    fin_n1 = lire_date(ident.get("fin_n1"))
    debut_n1 = lire_date(ident.get("debut_n1"))
    forme = ident.get("forme_juridique", "")
    langue = (racine.get("{http://www.w3.org/XML/1998/namespace}lang") or "").lower()
    resultat.metadonnees = MetadonneesDepot(
        bce=ident.get("bce"),
        denomination=ident.get("denomination"),
        forme_juridique=formes_juridiques().get(forme.split(":m")[-1]) if forme else None,
        code_modele=code_modele,
        schema_comptes=schema[0] if schema else None,
        avec_capital=schema[1] if schema else None,
        langue=Langue(langue) if langue in Langue._value2member_map_ else None,
        date_assemblee=lire_date(ident.get("date_assemblee")),
        version_taxonomie=m["version"],
    )

    exercice = ExerciceExtrait(
        date_debut=debut, date_cloture=fin, duree_mois=duree_en_mois(debut, fin)
    )
    comparatif = (
        ExerciceExtrait(
            date_debut=debut_n1,
            date_cloture=fin_n1,
            comparatif=True,
            duree_mois=duree_en_mois(debut_n1, fin_n1),
        )
        if fin_n1
        else None
    )
    non_reconnus = 0
    for fait in racine:
        if not isinstance(fait.tag, str) or fait.get("contextRef") is None:
            continue
        nom = _qname(fait, prefixes)
        if not nom.startswith("met:") or not nom[4:].startswith(METRIQUES_NUMERIQUES):
            continue
        dims_ctx, dates_ctx, _ = contextes.get(fait.get("contextRef", ""), ({}, frozenset(), False))
        dims = dict(dims_ctx)
        prd = dims.pop("dim:prd", None)
        periode_map = {"prd:m1": "N", "prd:m2": "N-1"}.get(prd or "", "autre")
        cle = (nom, ";".join(f"{k}={v}" for k, v in sorted(dims.items())), periode_map)
        codes = table.get(cle, ())
        if not codes:
            non_reconnus += 1
            continue
        periode = periode_map
        if periode == "autre":
            # mouvements de l'exercice (bilan social…) : période déduite des dates du contexte
            # (constaté : instant au premier jour de l'exercice, ou au dernier)
            if dates_ctx & {fin, debut}:
                periode = "N"
            elif dates_ctx & {fin_n1, debut_n1} - {None}:
                periode = "N-1"
        valeur = lire_montant_point(fait.text or "")
        candidats = [c for c in codes if code_dans_schema(c, schema[0] if schema else None)]
        if len(candidats) > 1:
            # même donnée publiée sous deux codes (ex. 47/48 au bilan et 48 en annexe) :
            # on retient le code des états principaux (bilan, résultats, affectations)
            principaux = [c for c in candidats if _section(c) in SECTIONS_PRINCIPALES]
            candidats = principaux or candidats
        for code in candidats or list(codes):
            src = source(
                TypeSource.XBRL,
                nom_fichier,
                texte_brut=fait.text,
                detail=f"{nom} [{cle[1]}] taxonomie {version}",
            )
            p_annexe = code.endswith("P") and code not in referentiel()
            if periode == "N" or (periode == "N-1" and p_annexe):
                # « 8199P » : montant de l'exercice précédent publié dans le dépôt de l'exercice.
                # « 14P » est une rubrique à part entière (affectations), avec ses deux colonnes.
                ajouter_ligne(resultat, exercice, code, valeur, src)
            elif periode == "N-1" and comparatif is not None:
                ajouter_ligne(resultat, comparatif, code, valeur, src)
    if non_reconnus:
        resultat.alerter(
            "faits_non_reconnus",
            NiveauAlerte.INFO,
            f"{non_reconnus} fait(s) numérique(s) sans code de rubrique (listes "
            "détaillées de l'annexe : participations, dirigeants…) — ignorés.",
        )
    resultat.exercices.append(exercice)
    if comparatif is not None and comparatif.lignes:
        resultat.exercices.append(comparatif)
    return resultat

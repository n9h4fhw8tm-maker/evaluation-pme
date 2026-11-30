"""Télécharge des dépôts publics de comptes annuels depuis consult.cbso.nbb.be (fixtures de test).

Pour un numéro BCE : liste des dépôts publiés, filtre (exercices clôturés à partir de --depuis,
modèles du périmètre V1), puis téléchargement des formats disponibles (PDF, XBRL, CSV) dans
fixtures/cbso/<bce>/<reference>.<ext> avec un fichier <reference>.json de métadonnées.

Les dépôts sont publics, mais les fixtures restent hors Git (règle du projet).

Usage : python -I tools/telecharger_depots_cbso.py 0442663260 [--depuis 2021] [--max 5]
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
BASE = "https://consult.cbso.nbb.be/api"
LISTE = (
    BASE + "/rs-consult/published-deposits?page={page}&size=50&enterpriseNumber={bce}"
    "&sort=periodEndDate,desc"
)
FORMATS = {
    "pdf": BASE + "/external/broker/public/deposits/pdf/{id}",
    "xbrl": BASE + "/external/broker/public/deposits/xbrl/{id}",
    "csv": BASE + "/external/broker/public/deposits/consult/csv/{id}",
}
MODELES_V1 = ("m01", "m81", "m02", "m82", "m07", "m87")
ENTETES = {"User-Agent": "evaluation-pme-fixtures/0.1", "Accept": "*/*"}


def _get(url: str) -> bytes | None:
    requete = urllib.request.Request(url, headers=ENTETES)  # noqa: S310 — URL fixe https
    try:
        with urllib.request.urlopen(requete, timeout=90) as r:  # noqa: S310
            return bytes(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None  # format non disponible pour ce dépôt
        raise


def lister(bce: str) -> list[dict[str, object]]:
    depots: list[dict[str, object]] = []
    page = 0
    while True:
        brut = _get(LISTE.format(page=page, bce=bce))
        if brut is None:
            break
        corps = json.loads(brut)
        depots.extend(corps.get("content", []))
        if corps.get("last", True):
            break
        page += 1
    return depots


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("bce")
    p.add_argument("--depuis", type=int, default=2020, help="année de clôture minimale")
    p.add_argument("--max", type=int, default=10, help="nombre maximal de dépôts")
    a = p.parse_args()
    bce = "".join(c for c in a.bce if c.isdigit()).zfill(10)
    dossier = RACINE / "fixtures" / "cbso" / bce
    dossier.mkdir(parents=True, exist_ok=True)
    retenus = [
        d
        for d in lister(bce)
        if int(str(d.get("periodEndDateYear", 0))) >= a.depuis
        and str(d.get("modelId", "")).split("-")[0] in MODELES_V1
    ]
    retenus.sort(key=lambda d: str(d.get("periodEndDate")), reverse=True)
    for d in retenus[: a.max]:
        ref = str(d["reference"])
        (dossier / f"{ref}.json").write_text(
            json.dumps(d, indent=2, ensure_ascii=False), "utf-8"
        )
        obtenus = []
        for ext, modele in FORMATS.items():
            cible = dossier / f"{ref}.{ext}"
            if not cible.exists():
                contenu = _get(modele.format(id=d["id"]))
                if contenu is None:
                    continue
                cible.write_bytes(contenu)
                time.sleep(0.5)  # courtoisie envers le service public
            obtenus.append(ext)
        print(
            f"{bce} {d['periodEndDate'][:10]} {d['modelId']} {d['language']} {ref}: {obtenus}"
        )


if __name__ == "__main__":
    main()

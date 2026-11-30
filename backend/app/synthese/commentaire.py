"""Commentaire analytique de la synthèse (SPEC §10).

- Sans clé d'API : trame déterministe à compléter par l'analyste, préremplie avec les faits du
  dossier (fourchette, méthodes, ratios favorables et défavorables, alertes, hypothèses à
  vérifier). Aucun texte n'est inventé : chaque puce cite une donnée calculée.
- Avec clé (`ANTHROPIC_API_KEY`) : le LLM rédige un commentaire à partir de la seule trame
  ci-dessus (aucune donnée brute supplémentaire) ; il ne calcule rien (règle 6 de CLAUDE.md).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.core.decimal_utils import texte_entier, texte_pourcentage
from app.methodes.base import MethodResult
from app.ratios.analyse import Analyse
from app.retraitements.hypotheses import HypotheseEffective
from app.synthese.calcul import ResultatSynthese

SECTIONS = ("Facteurs de valeur", "Forces", "Faiblesses", "Points de due diligence")
MAX_PUCES = 6
PARAMETRES_EVALUATION = (
    "rf_olo_10_ans",
    "prime_risque_marche",
    "prime_taille",
    "prime_specifique",
    "croissance_terminale",
    "decote_illiquidite",
    "decote_minoritaire",
    "prime_controle",
    "isoc_taux_normal",
)
CONSIGNE_LLM = (
    "Tu es analyste en évaluation d'entreprises belges. À partir de la trame factuelle fournie, "
    "rédige en français un commentaire analytique sobre, en quatre parties : facteurs de valeur, "
    "forces, faiblesses, points de due diligence. N'utilise que les faits et chiffres de la "
    "trame, sans en ajouter, sans recalculer et sans conclusion de prix. Format : titres suivis "
    "de puces courtes."
)


def _valeur(v: Decimal | None, unite: str) -> str:
    if v is None:
        return "—"
    if unite == "pourcentage":
        return texte_pourcentage(v)
    if unite in {"euros", "euros_etp"}:
        return f"{texte_entier(v)} €"
    if unite == "jours":
        return f"{texte_entier(v)} jours"
    return f"{v:.2f}".replace(".", ",")


def trame(
    analyse: Analyse,
    resultats: list[MethodResult],
    synthese: ResultatSynthese,
    hypotheses: dict[str, HypotheseEffective],
) -> str:
    puces: dict[str, list[str]] = {s: [] for s in SECTIONS}
    v = synthese.valeur_100
    if v.centrale is not None:
        puces["Facteurs de valeur"].append(
            f"Valeur de 100 % des fonds propres : {texte_entier(v.centrale)} € "
            f"(fourchette {texte_entier(v.basse or v.centrale)} € – "
            f"{texte_entier(v.haute or v.centrale)} €), "
            f"{'participation minoritaire' if synthese.contexte == 'minoritaire' else 'contrôle'}."
        )
    for lg in sorted(synthese.lignes, key=lambda x: -x.poids)[:MAX_PUCES]:
        puces["Facteurs de valeur"].append(
            f"{lg.nom} ({lg.instance}) : {texte_entier(lg.centrale or Decimal(0))} €, poids "
            f"{texte_pourcentage(lg.poids)}."
        )
    for serie in analyse.ratios:
        if not serie.valeurs:
            continue
        dernier = serie.valeurs[-1]
        texte = f"{serie.libelle} : {_valeur(dernier.calcul.valeur, serie.unite)}"
        if dernier.couleur == "vert" and len(puces["Forces"]) < MAX_PUCES:
            puces["Forces"].append(texte + " (favorable).")
        elif dernier.couleur == "rouge" and len(puces["Faiblesses"]) < MAX_PUCES:
            puces["Faiblesses"].append(texte + " (défavorable).")
    for e in synthese.ecarts:
        puces["Points de due diligence"].append(
            f"Écart de {texte_pourcentage(e.ecart)} entre {e.instance_a} et {e.instance_b} : "
            f"{e.causes}."
        )
    alertes = [a for c in analyse.controles[-1:] for a in c.alertes] + analyse.alertes
    alertes += [a for r in resultats if r.active for a in r.alertes]
    for a in alertes:
        if a.niveau != "info" and len(puces["Points de due diligence"]) < 2 * MAX_PUCES:
            puces["Points de due diligence"].append(a.message)
    a_verifier = [
        cle
        for cle in PARAMETRES_EVALUATION
        if (h := hypotheses.get(cle)) is not None and h.a_verifier and not h.surchargee
    ]
    if a_verifier:
        puces["Points de due diligence"].append(
            "Paramètres laissés à leur valeur par défaut, à confirmer à la date d'évaluation : "
            + ", ".join(a_verifier)
            + "."
        )
    lignes = []
    for section in SECTIONS:
        lignes.append(section)
        lignes += [f"- {p}" for p in dict.fromkeys(puces[section])] or ["- (à compléter)"]
        lignes.append("")
    return "\n".join(lignes).strip() + "\n"


def rediger_llm(client: Any, modele: str, texte_trame: str) -> str:  # noqa: ANN401
    """Rédaction par le LLM à partir de la trame seule ; renvoie le texte produit."""
    reponse = client.messages.create(
        model=modele,
        max_tokens=1500,
        system=CONSIGNE_LLM,
        messages=[{"role": "user", "content": texte_trame}],
    )
    return "".join(b.text for b in reponse.content if getattr(b, "type", "") == "text").strip()

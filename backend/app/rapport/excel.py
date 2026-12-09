"""Export Excel du dossier (SPEC §11) : toutes les données et tous les calculs, formules visibles.

Feuilles : Dossier (identification, contexte, paramètres et sources) ; Comptes (rubriques BNB ×
exercices, valeurs extraites) ; Agrégats, Ratios, Pont normatif (une ligne par calcul et par
exercice) ; une feuille par méthode chiffrée (étapes, ratios clés, tableaux) ; Synthèse.

Chaque ligne de calcul : libellé | exercice | résultat | formule lisible | entrées (nom, valeur).
Le résultat est une **formule Excel** (décision Q9) quand la formule lisible se traduit
(`core/expr.py`) et que sa réévaluation en Decimal redonne la valeur de l'outil ; sinon la valeur
est écrite avec la mention « valeur de l'outil » (formule descriptive : moyenne, taux composé…).
Une entrée qui est une rubrique BNB de l'exercice, non annualisée et non déduite, renvoie à sa
cellule de la feuille Comptes. Les ratios qui sont un quotient d'agrégats renvoient aux cellules
de la feuille Agrégats (vérifiés de même). La synthèse est entièrement en formules (SOMMEPROD).
Arrondi : aucun (l'affichage Excel formate ; les valeurs gardent leur précision).
"""

from __future__ import annotations

import io
from collections.abc import Iterable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.core.comptes import Calcul
from app.core.expr import analyser, evaluer, proche, vers_excel
from app.extraction.mapping_codes import referentiel
from app.methodes.base import MethodResult
from app.models.dossier import Dossier
from app.synthese.dossier import EvaluationComplete

PRIMAIRE = "14526C"
ENTETE = Font(bold=True, color="FFFFFF")
FOND_ENTETE = PatternFill("solid", fgColor=PRIMAIRE)
GRAS = Font(bold=True)
ATTENUE = Font(color="566673", italic=True)
FORMAT_MONTANT = "#,##0.00"
FORMAT_RATIO = "0.0000"
VALEUR_OUTIL = "valeur de l'outil (formule descriptive)"

#: ratios = quotient d'agrégats (× facteur) : traduits en formules vers la feuille Agrégats
RATIOS_AGREGATS: dict[str, tuple[str, str, Decimal]] = {
    "marge_ebitda": ("ebitda", "base_activite", Decimal(1)),
    "marge_ebit": ("ebit", "base_activite", Decimal(1)),
    "marge_nette": ("resultat_net", "base_activite", Decimal(1)),
    "va_par_etp": ("valeur_ajoutee", "etp", Decimal(1)),
    "bfr_jours": ("bfr_exploitation", "base_activite", Decimal(365)),
    "gearing": ("dette_financiere_nette", "capitaux_propres", Decimal(1)),
    "dette_nette_ebitda": ("dette_financiere_nette", "ebitda", Decimal(1)),
    "couverture_interets": ("ebit", "charges_interets", Decimal(1)),
    "capacite_remboursement": ("dettes_financieres", "caf", Decimal(1)),
    "capex_activite": ("capex", "base_activite", Decimal(1)),
    "vetuste": ("amortissements_cumules_corporels", "valeur_brute_corporelle", Decimal(1)),
}


def _decimal(v: object) -> Any:  # noqa: ANN401 — valeur de cellule
    """Decimal → nombre de cellule (openpyxl accepte Decimal) ; None → cellule vide."""
    return v


class _Feuille:
    """Écriture ligne à ligne avec en-têtes stylés."""

    def __init__(self, ws: Worksheet) -> None:
        self.ws = ws
        self.ligne = 1

    def titre(self, texte: str) -> None:
        c = self.ws.cell(self.ligne, 1, texte)
        c.font = Font(bold=True, size=13, color=PRIMAIRE)
        self.ligne += 2

    def entete(self, colonnes: Iterable[str]) -> None:
        for i, texte in enumerate(colonnes, start=1):
            c = self.ws.cell(self.ligne, i, texte)
            c.font = ENTETE
            c.fill = FOND_ENTETE
            c.alignment = Alignment(wrap_text=True, vertical="center")
        self.ligne += 1

    def ecrire(
        self, valeurs: Iterable[object], *, gras: bool = False, fmt: str | None = None
    ) -> int:
        for i, v in enumerate(valeurs, start=1):
            c = self.ws.cell(self.ligne, i, _decimal(v))
            if gras:
                c.font = GRAS
            if fmt and isinstance(v, Decimal | int) and not isinstance(v, bool):
                c.number_format = fmt
        self.ligne += 1
        return self.ligne - 1

    def largeurs(self, largeurs: dict[str, float]) -> None:
        for col, largeur in largeurs.items():
            self.ws.column_dimensions[col].width = largeur


class Classeur:
    def __init__(self, dossier: Dossier, complete: EvaluationComplete) -> None:
        self.dossier = dossier
        self.c = complete
        self.wb = Workbook()
        self.comptes: dict[
            tuple[str, str], tuple[str, Decimal]
        ] = {}  # (code, date) → (réf, valeur)
        self.agregats: dict[tuple[str, str], tuple[str, Decimal | None]] = {}
        self.dates = [e.date_cloture for e in complete.analyse.exercices]
        self.formules = 0
        self.valeurs_outil = 0

    # --- lignes de calcul ------------------------------------------------------------------

    def bloc_calcul(
        self, f: _Feuille, libelle: str, date: str | None, calc: Calcul, fmt: str = FORMAT_MONTANT
    ) -> str:
        """Écrit un calcul ; renvoie la référence absolue de la cellule résultat."""
        ligne = f.ligne
        ws = f.ws
        ws.cell(ligne, 1, libelle)
        ws.cell(ligne, 2, date or "")
        ws.cell(ligne, 4, calc.formule)
        refs: dict[str, str] = {}
        for i, (nom, v) in enumerate(calc.entrees.items()):
            col = 5 + 2 * i
            ws.cell(ligne, col, nom).font = ATTENUE
            cible = ws.cell(ligne, col + 1)
            source = self.comptes.get((nom, date or ""))
            if source is not None and v is not None and source[1] == v:
                cible.value = f"={source[0]}"
            else:
                cible.value = _decimal(v)
            cible.number_format = FORMAT_MONTANT
            refs[nom] = f"{get_column_letter(col + 1)}{ligne}"
        resultat = ws.cell(ligne, 3)
        jetons = analyser(calc.formule, set(calc.entrees))
        if (
            jetons is not None
            and calc.valeur is not None
            and proche(evaluer(jetons, calc.entrees), calc.valeur)
        ):
            resultat.value = vers_excel(jetons, refs)
            self.formules += 1
        else:
            resultat.value = _decimal(calc.valeur)
            if calc.valeur is not None:
                ws.cell(ligne, 4).value = f"{calc.formule} — {VALEUR_OUTIL}"
                self.valeurs_outil += 1
        resultat.number_format = fmt
        resultat.font = GRAS
        if calc.notes:
            ws.cell(ligne, 5 + 2 * len(calc.entrees), " ; ".join(calc.notes)).font = ATTENUE
        f.ligne += 1
        return f"'{ws.title}'!${get_column_letter(3)}${ligne}"

    # --- feuilles ----------------------------------------------------------------------------

    def feuille_dossier(self) -> None:
        ws = self.wb.active
        assert ws is not None  # noqa: S101 — classeur neuf
        ws.title = "Dossier"
        f = _Feuille(ws)
        d = self.dossier
        f.titre(f"Évaluation — {d.societe.denomination}")
        for cle, v in (
            ("Dénomination", d.societe.denomination),
            ("Numéro d'entreprise", d.societe.bce or ""),
            ("Forme juridique", d.societe.forme_juridique or ""),
            (
                "Date d'évaluation",
                d.contexte.date_evaluation.isoformat() if d.contexte.date_evaluation else "",
            ),
            ("Objet", d.contexte.objet.value if d.contexte.objet else ""),
            ("Profil", d.contexte.profil.value if d.contexte.profil else ""),
            ("Quote-part évaluée", d.contexte.quote_part_evaluee),
            ("Nombre d'actions", d.contexte.nombre_actions or ""),
            ("Secteur de référence", d.contexte.secteur_reference or ""),
            ("Export généré le", datetime.now(UTC).strftime("%d/%m/%Y %H:%M UTC")),
        ):
            f.ecrire([cle, v])
        f.ligne += 1
        f.titre("Paramètres retenus (défauts du fichier de paramètres ou saisies du dossier)")
        f.entete(["Paramètre", "Valeur", "Source", "Saisi pour le dossier", "À vérifier"])
        for h in self.c.analyse.hypotheses.values():
            f.ecrire(
                [
                    h.cle,
                    h.valeur,
                    h.source,
                    "oui" if h.surchargee else "non",
                    "oui" if h.a_verifier else "non",
                ]
            )
        f.largeurs({"A": 32, "B": 18, "C": 90, "D": 20, "E": 12})

    def feuille_comptes(self) -> None:
        f = _Feuille(self.wb.create_sheet("Comptes"))
        f.titre("Rubriques BNB par exercice (valeurs extraites ou saisies)")
        exercices = sorted(self.dossier.exercices, key=lambda e: e.date_cloture)
        f.entete(
            [
                "Code",
                "Libellé",
                *(e.date_cloture.strftime("%d/%m/%Y") for e in exercices),
                "Sources",
            ]
        )
        ref = referentiel()
        codes = sorted(
            {c for e in exercices for c in e.lignes},
            key=lambda c: (ref[c].section if c in ref else "9", c),
        )
        for code in codes:
            valeurs = [e.lignes[code].valeur if code in e.lignes else None for e in exercices]
            sources = {e.lignes[code].source.type.value for e in exercices if code in e.lignes}
            ligne = f.ecrire(
                [
                    code,
                    ref[code].libelle if code in ref else "",
                    *valeurs,
                    ", ".join(sorted(sources)),
                ],
                fmt=FORMAT_MONTANT,
            )
            for i, e in enumerate(exercices):
                v = valeurs[i]
                if v is not None and e.duree_mois == 12:
                    self.comptes[(code, e.date_cloture.isoformat())] = (
                        f"'Comptes'!${get_column_letter(3 + i)}${ligne}",
                        v,
                    )
        f.largeurs({"A": 10, "B": 60})
        f.ws.freeze_panes = "C4"

    def feuille_agregats(self) -> None:
        f = _Feuille(self.wb.create_sheet("Agrégats"))
        f.titre("Agrégats par exercice (phase 3)")
        f.entete(["Agrégat", "Exercice", "Résultat", "Formule", "Entrées (nom, valeur)…"])
        for date, agregats in self.c.analyse.agregats.items():
            for cle, calc in agregats.items():
                ref = self.bloc_calcul(f, cle, date, calc)
                self.agregats[(cle, date)] = (ref, calc.valeur)
        f.largeurs({"A": 30, "B": 12, "C": 18, "D": 60})

    def feuille_ratios(self) -> None:
        f = _Feuille(self.wb.create_sheet("Ratios"))
        f.titre("Ratios par exercice (couleur = repère de l'outil)")
        f.entete(["Ratio", "Exercice", "Résultat", "Formule", "Entrées (nom, valeur)…"])
        for serie in self.c.analyse.ratios:
            for v in serie.valeurs:
                date = v.date_cloture.isoformat()
                ligne = f.ligne
                self.bloc_calcul(f, serie.libelle, date, v.calcul, FORMAT_RATIO)
                self._formule_ratio(f.ws, ligne, serie.id, date, v.calcul.valeur)
        f.largeurs({"A": 46, "B": 12, "C": 14, "D": 60})

    def _formule_ratio(
        self, ws: Worksheet, ligne: int, ident: str, date: str, valeur: Decimal | None
    ) -> None:
        """Remplace une valeur d'outil par une formule vers la feuille Agrégats si vérifiée."""
        cellule = ws.cell(ligne, 3)
        if ident not in RATIOS_AGREGATS or isinstance(cellule.value, str) or valeur is None:
            return
        num, den, facteur = RATIOS_AGREGATS[ident]
        n, d = self.agregats.get((num, date)), self.agregats.get((den, date))
        if n is None or d is None or n[1] is None or not d[1]:
            return
        if not proche(n[1] / d[1] * facteur, valeur):
            return
        cellule.value = f"={n[0]}/{d[0]}" + (f"*{facteur}" if facteur != 1 else "")
        ws.cell(
            ligne, 4
        ).value = f"{ws.cell(ligne, 4).value} — formule vers la feuille Agrégats".replace(
            f" — {VALEUR_OUTIL}", ""
        )
        self.formules += 1
        self.valeurs_outil -= 1

    def feuille_pont(self) -> None:
        f = _Feuille(self.wb.create_sheet("Pont normatif"))
        f.titre("Pont comptable → normatif et retraitements")
        n = self.c.analyse.normatif
        if n is None:
            return
        f.entete(["Rubrique", "Exercice", "Résultat", "Formule", "Entrées (nom, valeur)…"])
        champs = (
            "ebitda_comptable",
            "ebitda_normatif",
            "amortissements_et_provisions",
            "ebit_normatif",
            "resultat_financier_normatif",
            "resultat_avant_impot_normatif",
            "impot_normatif",
            "resultat_net_normatif",
            "capex",
            "variation_bfr",
            "fcf_normatif",
        )
        for p in n.ponts:
            date = p.date_cloture.isoformat()
            for champ in champs:
                self.bloc_calcul(f, champ, date, getattr(p, champ))
            for lg in p.lignes:
                f.ecrire(
                    [
                        f"  ajustement : {lg.libelle}",
                        date,
                        lg.montant,
                        lg.niveau,
                        lg.justification or ("automatique" if lg.automatique else ""),
                    ],
                    fmt=FORMAT_MONTANT,
                )
        nr = self.c.analyse.normalisation
        if nr is not None:
            f.ligne += 1
            f.titre(f"Agrégats normatifs retenus — {nr.description()}")
            f.ecrire(["Base des méthodes de rendement", "", nr.base_evaluation])
            f.ecrire(["Base des méthodes de multiples", "", nr.base_multiples])
            if nr.recommandation is not None:
                f.ecrire(
                    ["Base recommandée", nr.recommandation.methode, nr.recommandation.justification]
                )
            for d, poids in nr.poids.items():
                f.ecrire([f"Poids {d[:4]}", d, poids], fmt=FORMAT_RATIO)
            for agregat in nr.lignes:
                self.bloc_calcul(f, f"{agregat.libelle} (retenu)", None, agregat.retenue)
        f.ligne += 1
        f.titre("Bilan normatif")
        for libelle, calc in (
            ("Dette financière nette", n.dette_financiere_nette),
            ("Dette nette ajustée", n.dette_nette_ajustee),
            ("Total hors exploitation", n.total_hors_exploitation),
            ("BFR d'exploitation", n.bfr),
            ("BFR normatif", n.bfr_normatif),
            ("Écart de BFR", n.ecart_bfr),
        ):
            if calc is not None:
                self.bloc_calcul(
                    f, libelle, n.date_reference.isoformat() if n.date_reference else None, calc
                )
        f.largeurs({"A": 40, "B": 12, "C": 18, "D": 60})

    def feuille_methode(self, r: MethodResult) -> None:
        f = _Feuille(self.wb.create_sheet(r.instance[:31]))
        f.titre(
            f"{r.methode_id} — {r.nom}"
            + ("*" if r.renvoi else "")
            + (" (calcul intermédiaire)" if r.intermediaire else "")
        )
        f.entete(["", "Basse", "Centrale", "Haute", "Poids renormalisé"])
        f.ecrire(
            ["Fourchette", r.basse, r.centrale, r.haute, r.poids_normalise],
            gras=True,
            fmt=FORMAT_MONTANT,
        )
        if r.renvoi:
            f.ecrire([f"* {r.renvoi}"])
        for a in r.alertes:
            f.ecrire([f"Alerte ({a.niveau}) : {a.message}"])
        f.ligne += 1
        f.entete(["Étape", "", "Résultat", "Formule", "Entrées (nom, valeur)…"])
        for e in r.etapes:
            self.bloc_calcul(
                f, e.libelle, None, e, FORMAT_RATIO if e.unite != "euros" else FORMAT_MONTANT
            )
        f.ligne += 1
        f.entete(["Ratio clé", "", "Valeur", "Interprétation"])
        for k in r.ratios_cles:
            f.ecrire([k.libelle, "", k.valeur, k.interpretation or ""], fmt=FORMAT_RATIO)
        for t in r.tableaux:
            f.ligne += 1
            f.ws.cell(f.ligne, 1, t.titre).font = Font(bold=True, color=PRIMAIRE)
            f.ligne += 1
            f.entete(["", *t.colonnes, "Détail"])
            for lg in t.lignes:
                f.ecrire(
                    [lg.libelle, *lg.valeurs, lg.detail or ""], gras=lg.total, fmt=FORMAT_MONTANT
                )
        f.largeurs({"A": 46, "B": 16, "C": 18, "D": 60})

    def feuille_synthese(self) -> None:
        f = _Feuille(self.wb.create_sheet("Synthèse"))
        s = self.c.synthese
        f.titre("Synthèse — valeur de 100 % des fonds propres (formules)")
        f.entete(
            [
                "Instance",
                "Méthode",
                "Basse",
                "Centrale",
                "Haute",
                "Poids",
                "Facteur de contexte",
                "Motif",
            ]
        )
        premiere = f.ligne
        for lg in s.lignes:
            f.ecrire(
                [
                    lg.instance,
                    lg.nom + ("*" if lg.renvoi else ""),
                    lg.basse if lg.basse is not None else lg.centrale,
                    lg.centrale,
                    lg.haute if lg.haute is not None else lg.centrale,
                    lg.poids,
                    lg.facteur_contexte,
                    lg.motif_facteur,
                ],
                fmt=FORMAT_MONTANT,
            )
        derniere = f.ligne - 1
        if not s.lignes:
            f.ecrire(["Aucune méthode pondérée : synthèse impossible."])
            return

        def plage(col: str) -> str:
            return f"{col}{premiere}:{col}{derniere}"

        total = f.ecrire(
            [
                "Valeur 100 %",
                "Σ poids × facteur × valeur",
                *(f"=SUMPRODUCT({plage(c)},{plage('F')},{plage('G')})" for c in "CDE"),
            ],
            gras=True,
        )
        quote = f.ecrire(["Quote-part évaluée", s.quote_part], fmt=FORMAT_RATIO)
        f.ecrire(
            ["Valeur de la quote-part", "", *(f"={c}{total}*$B${quote}" for c in "CDE")], gras=True
        )
        if s.nombre_actions:
            nb = f.ecrire(["Nombre d'actions", s.nombre_actions])
            f.ecrire(["Valeur par action", "", *(f"={c}{total}/$B${nb}" for c in "CDE")], gras=True)
        for ligne in range(total, f.ligne):
            for col in "CDE":
                f.ws[f"{col}{ligne}"].number_format = FORMAT_MONTANT
        for renvoi in dict.fromkeys(lg.renvoi for lg in s.lignes if lg.renvoi):
            f.ecrire([f"* {renvoi}"])
        f.ligne += 1
        libelle = "participation minoritaire" if s.contexte == "minoritaire" else "contrôle"
        f.ecrire([f"Contexte : {libelle} ({s.motif_contexte})"])
        f.ecrire(
            [
                "Justification de la pondération",
                self.dossier.synthese.justification_ponderation or "(à compléter)",
            ]
        )
        for a in s.alertes:
            f.ecrire([f"Alerte ({a.niveau})", a.message])
        f.largeurs({"A": 28, "B": 34, "C": 18, "D": 18, "E": 18, "F": 10, "G": 12, "H": 50})

    def produire(self) -> bytes:
        self.feuille_dossier()
        self.feuille_comptes()
        self.feuille_agregats()
        self.feuille_ratios()
        self.feuille_pont()
        for r in self.c.evaluation.resultats:
            self.feuille_methode(r)
        self.feuille_synthese()
        self.wb.move_sheet("Synthèse", offset=-(len(self.wb.sheetnames) - 2))
        tampon = io.BytesIO()
        self.wb.save(tampon)
        return tampon.getvalue()


def exporter_excel(dossier: Dossier, complete: EvaluationComplete) -> bytes:
    return Classeur(dossier, complete).produire()

"""PDF fictif au format d'un rapport « Compte de résultats » / « Bilan » de logiciel comptable.

Données entièrement inventées (aucune société réelle) : mise en page reprenant celle des
rapports des logiciels belges (rubrique « code - libellé », comptes à 6 chiffres, colonne
« Solde » à droite, totaux par rubrique).
"""

from __future__ import annotations

import pymupdf

Ligne = tuple[str, str | None]


def entete(
    annee: int = 2024, tva: str = "0123.456.749", titre: str = "Compte de résultats"
) -> list[Ligne]:
    return [
        (titre, None),
        ("Societe Exemple SRL", None),
        (f"TVA BE {tva}", None),
        (str(annee), None),
        ("Rubrique Solde", None),
    ]


#: compte de résultats détaillé, ancien schéma (exceptionnels hors exploitation)
DETAILLE: list[Ligne] = [
    ("70 - Chiffre d'affaires", None),
    ("700000 Ventes de marchandises", "500.000,00"),
    ("Total 70 - Chiffre d'affaires", "500.000,00"),
    ("74 - Autres produits d'exploitation", None),
    ("744000 Produits divers d'exploitation", "10.000,00"),
    ("Total 74 - Autres produits d'exploitation", "10.000,00"),
    ("60 - Approvisionnements et marchandises", None),
    ("604000 Achats de marchandises", "200.000,00"),
    ("Total 60 - Approvisionnements et marchandises", "200.000,00"),
    ("61 - Services et biens divers", None),
    ("610000 Loyers", "20.000,00"),
    ("613000 Honoraires de gestion", "60.000,00"),
    ("Total 61 - Services et biens divers", "80.000,00"),
    ("62 - Rémunérations, charges sociales et pensions", None),
    ("620200 Appointements employés", "100.000,00"),
    ("Total 62 - Rémunérations, charges sociales et pensions", "100.000,00"),
    ("630 - Amortissements et réductions de valeur", None),
    ("630200 Dotations aux amortissements sur", None),
    ("immobilisations corporelles", "30.000,00"),
    ("Total 630 - Amortissements et réductions de valeur", "30.000,00"),
    ("631/4 - Réductions de valeur sur stocks et créances", None),
    ("634000 Reprise de réductions de valeur", "-2.000,00"),
    ("Total 631/4 - Réductions de valeur sur stocks et créances", "-2.000,00"),
    ("640/8 - Autres charges d'exploitation", None),
    ("640000 Taxes", "3.000,00"),
    ("Total 640/8 - Autres charges d'exploitation", "3.000,00"),
    ("9901 - Bénéfice d'exploitation", "99.000,00"),
    ("75 - Produits financiers", None),
    ("751000 Produits des actifs circulants", "1.000,00"),
    ("Total 75 - Produits financiers", "1.000,00"),
    ("65 - Charges financières", None),
    ("650000 Intérêts sur dettes", "4.000,00"),
    ("Total 65 - Charges financières", "4.000,00"),
    ("9902 - Bénéfice courant", "96.000,00"),
    ("76 - Produits exceptionnels", None),
    ("763000 Plus-values sur réalisation d'immobilisés", "5.000,00"),
    ("Total 76 - Produits exceptionnels", "5.000,00"),
    ("66 - Charges exceptionnelles", None),
    ("664000 Autres charges exceptionnelles", "1.000,00"),
    ("Total 66 - Charges exceptionnelles", "1.000,00"),
    ("9903 - Bénéfice de l'exercice avant impôts", "100.000,00"),
    ("67/77 - Impôts sur le résultat", None),
    ("670000 Impôts belges sur le résultat", "25.000,00"),
    ("771000 Régularisation d'impôts", "-1.000,00"),
    ("Total 67/77 - Impôts sur le résultat", "24.000,00"),
    ("9904 - Bénéfice de l'exercice", "76.000,00"),
    ("9905 - Bénéfice de l'exercice à affecter", "76.000,00"),
]

#: même exercice sans le détail des comptes (rubriques seules)
AGREGE: list[Ligne] = [
    ("70 - Chiffre d'affaires", "500.000,00"),
    ("74 - Autres produits d'exploitation", "10.000,00"),
    ("60 - Approvisionnements et marchandises", "200.000,00"),
    ("61 - Services et biens divers", "80.000,00"),
    ("62 - Rémunérations, charges sociales et pensions", "100.000,00"),
    ("630 - Amortissements et réductions de valeur", "30.000,00"),
    ("631/4 - Réductions de valeur sur stocks et créances", "-2.000,00"),
    ("640/8 - Autres charges d'exploitation", "3.000,00"),
    ("9901 - Bénéfice d'exploitation", "99.000,00"),
    ("75 - Produits financiers", "1.000,00"),
    ("65 - Charges financières", "4.000,00"),
    ("9902 - Bénéfice courant", "96.000,00"),
    ("763 - Plus-values sur réalisation d'actifs immobilisés", "5.000,00"),
    ("664/8 - Autres charges exceptionnelles", "1.000,00"),
    ("9903 - Bénéfice de l'exercice avant impôts", "100.000,00"),
    ("67/77 - Impôts sur le résultat", "24.000,00"),
    ("9904 - Bénéfice de l'exercice", "76.000,00"),
    ("9905 - Bénéfice de l'exercice à affecter", "76.000,00"),
]


def pdf(lignes: list[Ligne], en_tete: list[Ligne] | None = None, par_page: int = 45) -> bytes:
    """PDF A4 : libellé à gauche, montant aligné à droite (colonne « Solde »)."""
    doc = pymupdf.open()
    toutes = (en_tete if en_tete is not None else entete()) + lignes
    for debut in range(0, len(toutes), par_page):
        page = doc.new_page(width=595, height=842)
        for i, (texte, montant) in enumerate(toutes[debut : debut + par_page]):
            y = 50 + i * 16
            page.insert_text((40, y), texte, fontsize=9)
            if montant is not None:
                largeur = pymupdf.get_text_length(montant, fontsize=9)
                page.insert_text((540 - largeur, y), montant, fontsize=9)
    contenu: bytes = doc.tobytes()
    doc.close()
    return contenu

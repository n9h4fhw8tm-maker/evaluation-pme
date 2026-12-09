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


ENTETE_BILAN: list[Ligne] = [
    ("Bilan", None),
    ("À la date du 31/12/2024", None),
    ("Societe Exemple SRL", None),
    ("TVA BE 0123.456.749", None),
    ("Solde", None),
]

#: bilan détaillé : réductions de valeur sur clients (409), paiement en circulation (sous-compte
#: de banque créditeur), compte courant débiteur au passif (48), compte d'attente (499), report
#: du résultat sans numéro de compte, code « 47/8 »
BILAN: list[Ligne] = [
    ("ACTIF", None),
    ("20/28 - Actifs immobilisés", None),
    ("22/27 - Immobilisations corporelles", None),
    ("22 - Terrains et constructions", None),
    ("221000 Constructions", "300.000,00"),
    ("229000 Amortissements sur constructions", "-100.000,00"),
    ("Total 22 - Terrains et constructions", "200.000,00"),
    ("Total 22/27 - Immobilisations corporelles", "200.000,00"),
    ("Total 20/28 - Actifs immobilisés", "200.000,00"),
    ("29/58 - Actif circulants", None),
    ("30/36 - Stocks", None),
    ("340000 Marchandises", "50.000,00"),
    ("Total 30/36 - Stocks", "50.000,00"),
    ("40/41 - Créances à un an au plus", None),
    ("40 - Créances commerciales", None),
    ("400000 Clients", "120.000,00"),
    ("409000 Réductions de valeur actées", "-20.000,00"),
    ("Total 40 - Créances commerciales", "100.000,00"),
    ("41 - Autres créances", None),
    ("412000 Impôts à récupérer", "5.000,00"),
    ("Total 41 - Autres créances", "5.000,00"),
    ("Total 40/41 - Créances à un an au plus", "105.000,00"),
    ("54/58 - Valeurs disponibles", None),
    ("550000 Banque", "64.500,00"),
    ("5500099 Paiements fournisseurs en circulation", "-1.000,00"),
    ("Total 54/58 - Valeurs disponibles", "63.500,00"),
    ("499 - Comptes d'attente", None),
    ("499000 Compte d'attente", "500,00"),
    ("Total 29/58 - Actif circulants", "219.000,00"),
    ("TOTAL DE L'ACTIF", "419.000,00"),
    ("PASSIF", None),
    ("10/15 - Capitaux propres", None),
    ("10 - Capital", None),
    ("100 - Capital souscrit", None),
    ("100000 Capital souscrit", "100.000,00"),
    ("Total 100 - Capital souscrit", "100.000,00"),
    ("Total 10 - Capital", "100.000,00"),
    ("13 - Réserves", None),
    ("130000 Réserve légale", "10.000,00"),
    ("Total 13 - Réserves", "10.000,00"),
    ("14 - Bénéfice (Perte) reporté(e)", None),
    ("149 - Bénéfice (Perte) en cours", "50.000,00"),
    ("Allocations de l'exercice en cours", "-20.000,00"),
    ("Bénéfice (Perte) des périodes précédentes", "130.000,00"),
    ("Total 14 - Bénéfice (Perte) reporté(e)", "160.000,00"),
    ("Total 10/15 - Capitaux propres", "270.000,00"),
    ("17/49 - Dettes", None),
    ("17 - Dettes à plus d'un an", None),
    ("173000 Emprunt bancaire", "60.000,00"),
    ("Total 17 - Dettes à plus d'un an", "60.000,00"),
    ("42/48 - Dettes à un an au plus", None),
    ("44 - Dettes commerciales", None),
    ("440000 Fournisseurs", "70.000,00"),
    ("Total 44 - Dettes commerciales", "70.000,00"),
    ("47/8 - Autres dettes", None),
    ("471000 Dividendes à payer", "20.000,00"),
    ("489000 Compte courant administrateur", "-1.000,00"),
    ("Total 47/8 - Autres dettes", "19.000,00"),
    ("Total 42/48 - Dettes à un an au plus", "89.000,00"),
    ("Total 17/49 - Dettes", "149.000,00"),
    ("TOTAL DU PASSIF", "419.000,00"),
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

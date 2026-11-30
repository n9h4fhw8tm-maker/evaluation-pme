# Codes BNB — référentiel vérifié (phase 0)

> Mis à jour le 30/11/2026 après réception des fixtures et accès au site de la BNB.

## 1. Sources de vérification

| Source | Fichier (dans le projet) | Rôle |
|---|---|---|
| Modèles normalisés officiels BNB, release 2021 v8 (complet / abrégé / micro, sociétés avec et sans capital) | `reference/bnb/release_2021_fr_modele_*.pdf` | Existence du code et schémas où il figure |
| Liste des modèles CBSO (webservices code lists 1.00.07) | `reference/bnb/cbso_webservices_codes_lists_*.xlsx` | Identifiant de modèle → schéma |
| Taxonomie XBRL CBSO 26.0.15 | `reference/bnb/nbb-cbso-26.0.15.zip` | Pour la phase 2 (lecture XBRL) |
| Fixture CSV CBSO — ACTEUS SRL, exercice 2023, modèle `m87-f` (micro sans capital) | `fixtures/raw/…2024-00194137.csv` | Valeurs réelles |
| Fixture Excel multi-exercices — O2Be SRL, 2018 à 2025, schéma abrégé | `fixtures/raw/…O2Be-annualaccounts.xlsx` | Valeurs réelles sur 8 exercices |
| Fixture Excel multi-exercices — BRAUNS SA, 2007 à 2025, schéma abrégé, société à capital | `fixtures/raw/…BRAUNS-annualaccounts.xlsx` | Valeurs réelles ; 2025 = cas de non-récurrent massif (76A de 5,5 M€ dans 9900) |

Liste brute extraite des modèles : `reference/bnb/codes_modeles.csv` (2.347 lignes : modèle, page,
section, code, libellé), produite par `tools/extraire_codes_modeles.py`.

**Statuts** :
- **VERIFIE (modèle + fixture)** : le code figure dans le modèle officiel et une valeur réelle
  cohérente a été trouvée dans une fixture ;
- **VERIFIE (modèle)** : le code figure dans le modèle officiel, pas encore rencontré en fixture ;
- `TODO-VERIFIER` : non confirmé (il n'en reste que dans la §4).

## 2. Contrôles arithmétiques effectués sur les fixtures

121 identités vérifiées, **aucun écart** (tolérance 1 € pour les exercices déposés en unités) :

- actif : 20/58 = 20 + 21/28 + 29/58 ; 21/28 = 21 + 22/27 + 28 ; 22/27 = 22 + … + 27 ;
  29/58 = 29 + 3 + 40/41 + 50/53 + 54/58 + 490/1 ; 40/41 = 40 + 41 ;
- passif : 10/49 = 10/15 + 16 + 17/49 ; 10/15 = 10/11 + 12 + 13 + 14 + 15 + 19 ;
  **17/49 = 17 + 42/48 + 492/3** (les comptes de régularisation sont dans 17/49) ;
  42/48 = 42 + 43 + 44 + 46 + 45 + 47/48 ;
- résultats : **9901 = 9900 − 62 − 630 − 631/4 − 635/8 − 640/8 + 649 − 66A** ;
  9903 = 9901 + 75/76B − 65/66B ; 9904 = 9903 + 780 − 680 − 67/77 ; 9905 = 9904 + 789 − 689 ;
- affectations : 9906 = 9905 + 14P ; et 14P(N) = 14(N-1) d'un exercice à l'autre (O2Be, 2021 → 2025) ;
- annexe (ACTEUS) : 8199 = 8199P + 8169 − 8179 (+ 8189) ; 8329 = 8329P + 8279 (…) ;
  22/27 = 8199 − 8329 ; 8279 = 630.

**Exercices antérieurs à 2020** (BRAUNS 2007-2019) : l'identité 9903 ne tient pas quand il y a des
résultats exceptionnels (anciens codes 76/66, hors de 9903 dans l'ancien schéma). Conforme à la
décision Q4 : hors périmètre V1, le test de référence ne contrôle que les exercices 2020+.

## 3. Points tranchés par la vérification

| Point | Constat | Conséquence |
|---|---|---|
| 20/28 cité dans la spec | **N'existe pas** dans les modèles 2020+. Le total des actifs immobilisés est **21/28** ; 20 est présenté à part. | `mapping_codes.py` utilise 21/28. Spec à corriger (§5). |
| 9900 marge brute | Présent en abrégé et micro uniquement, et **inclut 76A** (« Dont : produits d'exploitation non récurrents »). | La marge brute normative = 9900 − 76A. |
| 70 et 60/61 en abrégé/micro | Mentions **facultatives** (astérisque dans le modèle). Absentes des deux fixtures. | Confirme la bascule sur 9900 et la saisie facultative du CA. |
| Micro vs abrégé | Le bilan du micro a **le même détail** que l'abrégé (22 à 27, 40, 41, 172/3…). Différences surtout dans les annexes (pas de 9087 en micro). | Un seul jeu de règles de bilan pour A et M. |
| Dettes financières > 1 an | Complet : 170, 171, 172, 173, 174. Abrégé/micro : **172/3** et **174/0** seulement. | Dette nette : utiliser 170/4 + 42 + 43 ; leasing isolable seulement en complet. |
| 650 charges des dettes | **Complet uniquement.** En abrégé/micro, seul 65 (charges financières récurrentes) est disponible. | Couverture des intérêts en abrégé : 65 utilisé comme approximation, signalée. |
| Apport | Sociétés à capital : 10 (100, 101), 11 (1100/10, 1109/19). Sociétés sans capital (SRL, SC) : **110** disponible, **111** indisponible. | Détection de la forme → jeu de codes. |
| 693 / 793 | **N'existent plus.** Le report en affectations utilise le code **14**. | Supprimés de la liste. |
| 9902 | N'existe plus (ancien schéma). | Supprimé. |
| Effectif | 9087 en complet et abrégé, **pas en micro**. Bilan social : 1001/1002/1003 en complet. | VA/ETP indisponible en micro sans saisie. |
| 8722 | « Nombre d'actions correspondantes » (annexe état du capital). Valeur 0 dans la fixture ACTEUS. | Utile pour le calcul par action, à compléter par saisie. |
| 91611 / 91621 | Hypothèques sur actifs propres : valeur comptable des immeubles grevés / montant de l'inscription. | Alimente les engagements (ANCC, M9). |
| Code d'identification du modèle | Champ « Model code » du CSV (`m87-f`). Liste officielle : m02/m82 complet, m01/m81 abrégé, m07/m87 micro (avec / sans capital), m05/m04/m08 associations. | Détection automatique du schéma. |

## 3 bis. Vérifications de la phase 2

- **XBRL** : 2.285 valeurs comparées sur 19 dépôts (5 sociétés, modèles complet / abrégé / micro,
  avec et sans capital, FR et NL, taxonomies 22.18 à 26.0) avec le CSV publié par la BNB pour le
  même dépôt : **0 écart**, bilan social compris (codes par colonne, ex. 1001-1002-1003-1003P).
- **PDF** : 1.572 valeurs comparées : **0 écart** à l'euro près ; tableaux multi-colonnes non lus.
- **Export Excel** : identique aux XBRL des mêmes exercices (le dépôt rectificatif est suivi).
- **76 / 66** : rubriques de l'annexe « Résultats » (non récurrents) des schémas complet et abrégé.
- Codes du bilan social : vérifiés par la correspondance XBRL ; les libellés du référentiel restent
  issus d'une lecture imparfaite des tableaux du modèle (statut inchangé dans `codes_bnb.csv`).

## 4. Restant à vérifier (`TODO-VERIFIER`)

| Élément | Pourquoi | Quand |
|---|---|---|
| Libellés des codes du bilan social | Valeurs vérifiées via XBRL ; libellés à reprendre de la taxonomie | Phase 3 (ratio VA/ETP) |
| Annexe immobilisations complet par catégorie (8191 à 8195 pour la valeur d'acquisition, etc.) | Lus dans le modèle, à confirmer sur une fixture complète | Dès réception d'une fixture complète |
| Taxonomies antérieures à 22.18 | Non embarquées (repli sur 23.0 validé pour 22.18 / 22.19) | Si un dépôt plus ancien en XBRL est importé |
| Ligne « Marge brute » sans code dans l'export Excel | Le code 9900 est absent de cette ligne dans l'export. Je la rattache à 9900 par sa position **et** je la contrôle par l'identité de 9901 (vérifiée sur les 8 exercices). | Phase 2 : règle explicite et testée |

## 5. Référentiel des codes (généré depuis les modèles officiels et les fixtures)

C = complet, A = abrégé, M = micro. « *(sociétés à capital)* » : code présent seulement dans les
modèles pour sociétés à capital.

### Actif

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 20 | FRAIS D’ÉTABLISSEMENT | X | X | X | — | VERIFIE (modèle) |
| 21/28 | ACTIFS IMMOBILISÉS | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 21 | Immobilisations incorporelles | X | X | X | — | VERIFIE (modèle) |
| 22/27 | Immobilisations corporelles | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 22 | Terrains et constructions | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 23 | Installations, machines et outillage | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 24 | Mobilier et matériel roulant | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 25 | Location-financement et droits similaires | X | X | X | — | VERIFIE (modèle) |
| 26 | Autres immobilisations corporelles | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 27 | Immobilisations en cours et acomptes versés | X | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 28 | Immobilisations financières | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 280/1 | Entreprises liées | X | · | · | — | VERIFIE (modèle) |
| 280 | Participations | X | · | · | — | VERIFIE (modèle) |
| 281 | Créances | X | · | · | — | VERIFIE (modèle) |
| 282/3 | participation | X | · | · | — | VERIFIE (modèle) |
| 282 | Participations | X | · | · | — | VERIFIE (modèle) |
| 283 | Créances | X | · | · | — | VERIFIE (modèle) |
| 284/8 | Autres immobilisations financières | X | · | · | — | VERIFIE (modèle) |
| 284 | Actions et parts | X | · | · | — | VERIFIE (modèle) |
| 285/8 | Créances et cautionnements en numéraire | X | · | · | — | VERIFIE (modèle) |
| 29/58 | ACTIFS CIRCULANTS | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 29 | Créances à plus d’un an | X | X | X | — | VERIFIE (modèle) |
| 290 | Créances commerciales | X | X | X | — | VERIFIE (modèle) |
| 291 | Autres créances | X | X | X | — | VERIFIE (modèle) |
| 3 | Stocks et commandes en cours d’exécution | X | X | X | — | VERIFIE (modèle) |
| 30/36 | Stocks | X | X | X | — | VERIFIE (modèle) |
| 30/31 | Approvisionnements | X | · | · | — | VERIFIE (modèle) |
| 32 | En-cours de fabrication | X | · | · | — | VERIFIE (modèle) |
| 33 | Produits finis | X | · | · | — | VERIFIE (modèle) |
| 34 | Marchandises | X | · | · | — | VERIFIE (modèle) |
| 35 | Immeubles destinés à la vente | X | · | · | — | VERIFIE (modèle) |
| 36 | Acomptes versés | X | · | · | — | VERIFIE (modèle) |
| 37 | Commandes en cours d’exécution | X | X | X | — | VERIFIE (modèle) |
| 40/41 | Créances à un an au plus | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 40 | Créances commerciales | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 41 | Autres créances | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 50/53 | Placements de trésorerie | X | X | X | — | VERIFIE (modèle) |
| 50 | Actions propres | X | · | · | — | VERIFIE (modèle) |
| 51/53 | Autres placements | X | · | · | — | VERIFIE (modèle) |
| 54/58 | Valeurs disponibles | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 490/1 | Comptes de régularisation | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 20/58 | TOTAL DE L'ACTIF | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |

### Passif

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 10/15 | CAPITAUX PROPRES | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 10/11 | Apport | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 10 | Capital *(sociétés à capital)* | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 100 | Capital souscrit *(sociétés à capital)* | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 101 | Capital non appelé6 *(sociétés à capital)* | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 11 | En dehors du capital *(sociétés à capital)* | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 1100/10 | Primes d’émission *(sociétés à capital)* | X | X | X | — | VERIFIE (modèle) |
| 1109/19 | Autres *(sociétés à capital)* | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 12 | Plus-values de réévaluation | X | X | X | — | VERIFIE (modèle) |
| 13 | Réserves | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 130/1 | Réserves indisponibles | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 130 | Réserve légale | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 1311 | Réserves statutairement indisponibles | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 1312 | Acquisition d’actions propres | X | X | X | — | VERIFIE (modèle) |
| 1313 | Soutien financier | X | X | X | — | VERIFIE (modèle) |
| 1319 | Autres | X | X | X | — | VERIFIE (modèle) |
| 132 | Réserves immunisées | X | X | X | — | VERIFIE (modèle) |
| 133 | Réserves disponibles | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 14 | Bénéfice (Perte) reporté(e) (+)/(-) | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 15 | Subsides en capital | X | X | X | — | VERIFIE (modèle) |
| 19 | Avance aux associés sur la répartition de l’actif net7 | X | X | X | — | VERIFIE (modèle) |
| 16 | PROVISIONS ET IMPÔTS DIFFÉRÉS | X | X | X | — | VERIFIE (modèle) |
| 160/5 | Provisions pour risques et charges | X | X | X | — | VERIFIE (modèle) |
| 160 | Pensions et obligations similaires | X | X | X | — | VERIFIE (modèle) |
| 161 | Charges fiscales | X | X | X | — | VERIFIE (modèle) |
| 162 | Grosses réparations et gros entretien | X | X | X | — | VERIFIE (modèle) |
| 163 | Obligations environnementales | X | X | X | — | VERIFIE (modèle) |
| 164/5 | Autres risques et charges | X | X | X | — | VERIFIE (modèle) |
| 168 | Impôts différés | X | X | X | — | VERIFIE (modèle) |
| 17/49 | DETTES | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 17 | Dettes à plus d’un an | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 170/4 | Dettes financières | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 170 | Emprunts subordonnés | X | · | · | — | VERIFIE (modèle) |
| 171 | Emprunts obligataires non subordonnés | X | · | · | — | VERIFIE (modèle) |
| 172 | assimilées | X | · | · | — | VERIFIE (modèle) |
| 173 | Etablissements de crédit | X | · | · | — | VERIFIE (modèle) |
| 174 | Autres emprunts | X | · | · | — | VERIFIE (modèle) |
| 175 | Dettes commerciales | X | X | X | — | VERIFIE (modèle) |
| 1750 | Fournisseurs | X | · | · | — | VERIFIE (modèle) |
| 1751 | Effets à payer | X | · | · | — | VERIFIE (modèle) |
| 176 | Acomptes sur commandes | X | X | X | — | VERIFIE (modèle) |
| 178/9 | Autres dettes | X | X | X | — | VERIFIE (modèle) |
| 42/48 | Dettes à un an au plus | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 42 | Dettes à plus d'un an échéant dans l'année | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 43 | Dettes financières | X | X | X | — | VERIFIE (modèle) |
| 430/8 | Etablissements de crédit | X | X | X | — | VERIFIE (modèle) |
| 439 | Autres emprunts | X | X | X | — | VERIFIE (modèle) |
| 44 | Dettes commerciales | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 440/4 | Fournisseurs | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 441 | Effets à payer | X | X | X | — | VERIFIE (modèle) |
| 46 | Acomptes sur commandes | X | X | X | — | VERIFIE (modèle) |
| 45 | Dettes fiscales, salariales et sociales | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 450/3 | Impôts | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 454/9 | Rémunérations et charges sociales | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 47/48 | Autres dettes | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 492/3 | Comptes de régularisation | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 10/49 | TOTAL DU PASSIF | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |

### Compte de résultats

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 70/76A | Ventes et prestations | X | · | · | — | VERIFIE (modèle) |
| 70 | Chiffre d’affaires | X | X | X | — | VERIFIE (modèle) |
| 71 | en cours d'exécution: augmentation (réduction) (+)/(-) | X | · | · | — | VERIFIE (modèle) |
| 72 | Production immobilisée | X | · | · | — | VERIFIE (modèle) |
| 74 | Autres produits d'exploitation | X | · | · | — | VERIFIE (modèle) |
| 76A | Produits d’exploitation non récurrents | X | X | X | — | VERIFIE (modèle) |
| 60/66A | Coût des ventes et des prestations | X | · | · | — | VERIFIE (modèle) |
| 60 | Approvisionnements et marchandises | X | · | · | — | VERIFIE (modèle) |
| 600/8 | Achats | X | · | · | — | VERIFIE (modèle) |
| 609 | Stocks: réduction (augmentation) | X | · | · | — | VERIFIE (modèle) |
| 61 | Services et biens divers | X | · | · | — | VERIFIE (modèle) |
| 62 | Rémunérations, charges sociales et pensions (+)/(-) | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 630 | corporelles | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 631/4 | dotations (reprises) (+)/(-) | X | X | X | — | VERIFIE (modèle) |
| 635/8 | (utilisations et reprises) (+)/(-) | X | X | X | — | VERIFIE (modèle) |
| 640/8 | Autres charges d'exploitation | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 649 | de restructuration (-) | X | X | X | — | VERIFIE (modèle) |
| 66A | Charges d’exploitation non récurrentes | X | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 9901 | Bénéfice (Perte) d'exploitation (+)/(-) | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 75/76B | Produits financiers | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 75 | Produits financiers récurrents | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 750 | Produits des immobilisations financières | X | · | · | — | VERIFIE (modèle) |
| 751 | Produits des actifs circulants | X | · | · | — | VERIFIE (modèle) |
| 752/9 | Autres produits financiers | X | · | · | — | VERIFIE (modèle) |
| 76B | Produits financiers non récurrents | X | X | X | — | VERIFIE (modèle) |
| 65/66B | Charges financières | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 65 | Charges financières récurrentes | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 650 | Charges des dettes | X | · | · | — | VERIFIE (modèle) |
| 651 | commerciales: dotations (reprises) (+)/(-) | X | · | · | — | VERIFIE (modèle) |
| 652/9 | Autres charges financières | X | · | · | — | VERIFIE (modèle) |
| 66B | Charges financières non récurrentes | X | X | X | — | VERIFIE (modèle) |
| 9903 | Bénéfice (Perte) de l’exercice avant impôts (+)/(-) | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 780 | Prélèvement sur les impôts différés | X | X | X | — | VERIFIE (modèle) |
| 680 | Transfert aux impôts différés | X | X | X | — | VERIFIE (modèle) |
| 67/77 | Impôts sur le résultat (+)/(-) | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 670/3 | Impôts | X | · | · | — | VERIFIE (modèle) |
| 77 | fiscales | X | · | · | — | VERIFIE (modèle) |
| 9904 | Bénéfice (Perte) de l’exercice (+)/(-) | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 789 | Prélèvement sur les réserves immunisées | X | X | X | — | VERIFIE (modèle) |
| 689 | Transfert aux réserves immunisées | X | X | X | — | VERIFIE (modèle) |
| 9905 | Bénéfice (Perte) de l’exercice à affecter (+)/(-) | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |

### Affectations

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 9906 | Bénéfice (Perte) à affecter (+)/(-) | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 14P | Bénéfice (Perte) reporté(e) de l’exercice précédent (+)/(-) | X | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 791/2 | Prélèvement sur les capitaux propres | X | X | X | — | VERIFIE (modèle) |
| 791 | sur l’apport | X | · | · | — | VERIFIE (modèle) |
| 792 | sur les réserves | X | · | · | — | VERIFIE (modèle) |
| 691/2 | Affectation aux capitaux propres | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 691 | à l’apport | X | X | X | — | VERIFIE (modèle) |
| 6920 | à la réserve légale | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 6921 | aux autres réserves | X | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 794 | Intervention des associés dans la perte | X | X | X | — | VERIFIE (modèle) |
| 694/7 | Bénéfice à distribuer | X | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 694 | Rémunération de l’apport | X | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 695 | Administrateurs ou gérants | X | X | X | — | VERIFIE (modèle) |
| 696 | Travailleurs | X | X | X | — | VERIFIE (modèle) |
| 697 | Autres allocataires | X | X | X | — | VERIFIE (modèle) |

### Annexe — état des immobilisations corporelles (complet : par catégorie, ex. 6.3.1 terrains et constructions ; 6.3.2 à 6.3.6 suivent le même schéma de numérotation)

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 8161 | Acquisitions, y compris la production immobilisée | X | · | · | — | VERIFIE (modèle) |
| 8171 | Cessions et désaffectations | X | · | · | — | VERIFIE (modèle) |
| 8181 | Transferts d’une rubrique à une autre | X | · | · | — | VERIFIE (modèle) |
| 8191 | Valeur d’acquisition au terme de l’exercice | X | · | · | — | VERIFIE (modèle) |
| 8211 | Actées | X | · | · | — | VERIFIE (modèle) |
| 8221 | Acquises de tiers | X | · | · | — | VERIFIE (modèle) |
| 8231 | Annulées | X | · | · | — | VERIFIE (modèle) |
| 8241 | Transférées d’une rubrique à une autre (+)/(-) | X | · | · | — | VERIFIE (modèle) |
| 8251 | Plus-values au terme de l’exercice | X | · | · | — | VERIFIE (modèle) |
| 8271 | Actés | X | · | · | — | VERIFIE (modèle) |
| 8281 | Repris | X | · | · | — | VERIFIE (modèle) |
| 8291 | Acquis de tiers | X | · | · | — | VERIFIE (modèle) |
| 8301 | Annulés à la suite de cessions et désaffectations | X | · | · | — | VERIFIE (modèle) |
| 8311 | Transférés d’une rubrique à une autre (+)/(-) | X | · | · | — | VERIFIE (modèle) |
| 8321 | l’exercice | X | · | · | — | VERIFIE (modèle) |

### Annexe — état des dettes

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 8801 | Dettes financières | X | · | · | — | VERIFIE (modèle) |
| 8811 | Emprunts subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8821 | Emprunts obligataires non subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8831 | Dettes de location-financement et dettes assimilées | X | · | · | — | VERIFIE (modèle) |
| 8841 | Etablissements de crédit | X | · | · | — | VERIFIE (modèle) |
| 8851 | Autres emprunts | X | · | · | — | VERIFIE (modèle) |
| 8861 | Dettes commerciales | X | · | · | — | VERIFIE (modèle) |
| 8871 | Fournisseurs | X | · | · | — | VERIFIE (modèle) |
| 8881 | Effets à payer | X | · | · | — | VERIFIE (modèle) |
| 8891 | Acomptes sur commandes | X | · | · | — | VERIFIE (modèle) |
| 8901 | Autres dettes | X | · | · | — | VERIFIE (modèle) |
| 8802 | Dettes financières | X | · | · | — | VERIFIE (modèle) |
| 8812 | Emprunts subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8822 | Emprunts obligataires non subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8832 | Dettes de location-financement et dettes assimilées | X | · | · | — | VERIFIE (modèle) |
| 8842 | Etablissements de crédit | X | · | · | — | VERIFIE (modèle) |
| 8852 | Autres emprunts | X | · | · | — | VERIFIE (modèle) |
| 8862 | Dettes commerciales | X | · | · | — | VERIFIE (modèle) |
| 8872 | Fournisseurs | X | · | · | — | VERIFIE (modèle) |
| 8882 | Effets à payer | X | · | · | — | VERIFIE (modèle) |
| 8892 | Acomptes sur commandes | X | · | · | — | VERIFIE (modèle) |
| 8902 | Autres dettes | X | · | · | — | VERIFIE (modèle) |
| 8912 | Total des dettes ayant plus d’un an mais 5 ans au plus à courir | X | X | · | — | VERIFIE (modèle) |
| 8803 | Dettes financières | X | · | · | — | VERIFIE (modèle) |
| 8813 | Emprunts subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8823 | Emprunts obligataires non subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8833 | Dettes de location-financement et dettes assimilées | X | · | · | — | VERIFIE (modèle) |
| 8843 | Etablissements de crédit | X | · | · | — | VERIFIE (modèle) |
| 8853 | Autres emprunts | X | · | · | — | VERIFIE (modèle) |
| 8863 | Dettes commerciales | X | · | · | — | VERIFIE (modèle) |
| 8873 | Fournisseurs | X | · | · | — | VERIFIE (modèle) |
| 8883 | Effets à payer | X | · | · | — | VERIFIE (modèle) |
| 8893 | Acomptes sur commandes | X | · | · | — | VERIFIE (modèle) |
| 8903 | Autres dettes | X | · | · | — | VERIFIE (modèle) |
| 8913 | Total des dettes ayant plus de 5 ans à courir | X | X | · | — | VERIFIE (modèle) |
| 8921 | Dettes financières | X | X | · | — | VERIFIE (modèle) |
| 8931 | Emprunts subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8941 | Emprunts obligataires non subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8951 | Dettes de location-financement et dettes assimilées | X | · | · | — | VERIFIE (modèle) |
| 8961 | Etablissements de crédit | X | · | · | — | VERIFIE (modèle) |
| 8971 | Autres emprunts | X | · | · | — | VERIFIE (modèle) |
| 8981 | Dettes commerciales | X | X | · | — | VERIFIE (modèle) |
| 8991 | Fournisseurs | X | X | · | — | VERIFIE (modèle) |
| 9001 | Effets à payer | X | X | · | — | VERIFIE (modèle) |
| 9011 | Acomptes sur commandes | X | X | · | — | VERIFIE (modèle) |
| 9021 | Dettes salariales et sociales | X | X | · | — | VERIFIE (modèle) |
| 9051 | Autres dettes | X | X | · | — | VERIFIE (modèle) |
| 9061 | Total des dettes garanties par les pouvoirs publics belges | X | X | X | — | VERIFIE (modèle) |
| 8922 | Dettes financières | X | X | · | — | VERIFIE (modèle) |
| 8932 | Emprunts subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8942 | Emprunts obligataires non subordonnés | X | · | · | — | VERIFIE (modèle) |
| 8952 | Dettes de location-financement et dettes assimilées | X | · | · | — | VERIFIE (modèle) |
| 8962 | Etablissements de crédit | X | · | · | — | VERIFIE (modèle) |
| 8972 | Autres emprunts | X | · | · | — | VERIFIE (modèle) |
| 8982 | Dettes commerciales | X | X | · | — | VERIFIE (modèle) |
| 8992 | Fournisseurs | X | X | · | — | VERIFIE (modèle) |
| 9002 | Effets à payer | X | X | · | — | VERIFIE (modèle) |
| 9012 | Acomptes sur commandes | X | X | · | — | VERIFIE (modèle) |
| 9022 | Dettes fiscales, salariales et sociales | X | X | · | — | VERIFIE (modèle) |
| 9032 | Impôts | X | X | · | — | VERIFIE (modèle) |
| 9042 | Rémunérations et charges sociales | X | X | · | — | VERIFIE (modèle) |
| 9052 | Autres dettes | X | X | · | — | VERIFIE (modèle) |
| 9062 | promises sur les actifs de la société | X | X | · | — | VERIFIE (modèle) |
| 9072 | Dettes fiscales échues | X | X | X | — | VERIFIE (modèle) |
| 9073 | Dettes fiscales non échues | X | · | · | — | VERIFIE (modèle) |
| 450 | Dettes fiscales estimées | X | · | · | — | VERIFIE (modèle) |
| 9076 | Dettes échues envers l’Office National de Sécurité Sociale | X | X | X | — | VERIFIE (modèle) |
| 9077 | Autres dettes salariales et sociales | X | · | · | — | VERIFIE (modèle) |

### Annexe — résultats (complet)

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 740 | des pouvoirs publics | X | · | · | — | VERIFIE (modèle) |
| 9086 | Nombre total à la date de clôture | X | · | · | — | VERIFIE (modèle) |
| 9087 | Effectif moyen du personnel calculé en équivalents temps plein | X | X | · | — | VERIFIE (modèle) |
| 9088 | Nombre d’heures effectivement prestées | X | · | · | — | VERIFIE (modèle) |
| 620 | Rémunérations et avantages sociaux directs | X | · | · | — | VERIFIE (modèle) |
| 621 | Cotisations patronales d’assurances sociales | X | · | · | — | VERIFIE (modèle) |
| 622 | Primes patronales pour assurances extralégales | X | · | · | — | VERIFIE (modèle) |
| 623 | Autres frais de personnel | X | · | · | — | VERIFIE (modèle) |
| 624 | Pensions de retraite et de survie | X | · | · | — | VERIFIE (modèle) |
| 635 | Dotations (utilisations et reprises) (+)/(-) | X | · | · | — | VERIFIE (modèle) |
| 9110 | Actées | X | · | · | — | VERIFIE (modèle) |
| 9111 | Reprises | X | · | · | — | VERIFIE (modèle) |
| 9112 | Actées | X | · | · | — | VERIFIE (modèle) |
| 9113 | Reprises | X | · | · | — | VERIFIE (modèle) |
| 9115 | Constitutions | X | · | · | — | VERIFIE (modèle) |
| 9116 | Utilisations et reprises | X | · | · | — | VERIFIE (modèle) |
| 640 | Impôts et taxes relatifs à l’exploitation | X | · | · | — | VERIFIE (modèle) |
| 641/8 | Autres | X | · | · | — | VERIFIE (modèle) |
| 9096 | Nombre total à la date de clôture | X | · | · | — | VERIFIE (modèle) |
| 9097 | Nombre moyen calculé en équivalents temps plein | X | · | · | — | VERIFIE (modèle) |
| 9098 | Nombre d'heures effectivement prestées | X | · | · | — | VERIFIE (modèle) |
| 617 | Frais pour la société | X | · | · | — | VERIFIE (modèle) |

### Annexe — droits et engagements hors bilan

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 9149 | SOCIÉTÉ POUR SÛRETÉ DE DETTES OU D'ENGAGEMENTS DE TIERS | X | X | X | — | VERIFIE (modèle) |
| 9150 | Effets de commerce en circulation endossés par la société | X | X | X | — | VERIFIE (modèle) |
| 9151 | Effets de commerce en circulation tirés ou avalisés par la société | X | · | · | — | VERIFIE (modèle) |
| 9153 | société | X | · | · | — | VERIFIE (modèle) |
| 91611 | Valeur comptable des immeubles grevés | X | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 91621 | Montant de l'inscription | X | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 91631 | autorisé à prendre inscription en vertu du mandat | X | X | X | — | VERIFIE (modèle) |
| 91711 | l’enregistrement | X | X | X | — | VERIFIE (modèle) |
| 91721 | lequel le mandataire est autorisé à procéder à l’enregistrement en ver | X | X | X | — | VERIFIE (modèle) |
| 91811 | La valeur comptable des actifs grevés | X | X | X | — | VERIFIE (modèle) |
| 91821 | Le montant maximum à concurrence duquel la dette est garantie | X | X | X | — | VERIFIE (modèle) |
| 91911 | Le montant des actifs en cause | X | X | X | — | VERIFIE (modèle) |
| 91921 | Le montant maximum à concurrence duquel la dette est garantie | X | X | X | — | VERIFIE (modèle) |
| 92011 | La valeur comptable du bien vendu | X | X | X | — | VERIFIE (modèle) |
| 92021 | Le montant du prix non payé | X | X | X | — | VERIFIE (modèle) |
| 91612 | Valeur comptable des immeubles grevés | X | X | X | — | VERIFIE (modèle) |
| 91622 | Montant de l'inscription | X | X | X | — | VERIFIE (modèle) |
| 91632 | autorisé à prendre inscription en vertu du mandat | X | X | X | — | VERIFIE (modèle) |
| 91712 | l’enregistrement | X | X | X | — | VERIFIE (modèle) |
| 91722 | lequel le mandataire est autorisé à procéder à l’enregistrement en ver | X | X | X | — | VERIFIE (modèle) |
| 91812 | La valeur comptable des actifs grevés | X | X | X | — | VERIFIE (modèle) |
| 91822 | Le montant maximum à concurrence duquel la dette est garantie | X | X | X | — | VERIFIE (modèle) |
| 91912 | Le montant des actifs en cause | X | X | X | — | VERIFIE (modèle) |
| 91922 | Le montant maximum à concurrence duquel la dette est garantie | X | X | X | — | VERIFIE (modèle) |
| 92012 | La valeur comptable du bien vendu | X | X | X | — | VERIFIE (modèle) |
| 92022 | Le montant du prix non payé | X | X | X | — | VERIFIE (modèle) |
| 9213 | Marchandises achetées (à recevoir) | X | · | · | — | VERIFIE (modèle) |
| 9214 | Marchandises vendues (à livrer) | X | · | · | — | VERIFIE (modèle) |
| 9215 | Devises achetées (à recevoir) | X | · | · | — | VERIFIE (modèle) |
| 9216 | Devises vendues (à livrer) | X | · | · | — | VERIFIE (modèle) |
| 9220 | Montant estimé des engagements résultant de prestations déjà effectuée | X | X | X | — | VERIFIE (modèle) |

### Annexe — relations avec les administrateurs

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 9500 | Créances sur les personnes précitées | X | X | X | — | VERIFIE (modèle) |
| 9501 | Garanties constituées en leur faveur | X | X | X | — | VERIFIE (modèle) |
| 9502 | Autres engagements significatifs souscrits en leur faveur | X | X | X | — | VERIFIE (modèle) |
| 9503 | Aux administrateurs et gérants | X | · | · | — | VERIFIE (modèle) |
| 9504 | Aux anciens administrateurs et anciens gérants | X | · | · | — | VERIFIE (modèle) |
| 9505 | Emoluments du (des) commissaire(s) | X | · | · | — | VERIFIE (modèle) |
| 95061 | Autres missions d’attestation | X | · | · | — | VERIFIE (modèle) |
| 95062 | Missions de conseils fiscaux | X | · | · | — | VERIFIE (modèle) |
| 95063 | Autres missions extérieures à la mission révisorale | X | · | · | — | VERIFIE (modèle) |
| 95081 | Autres missions d’attestation | X | · | · | — | VERIFIE (modèle) |
| 95082 | Missions de conseils fiscaux | X | · | · | — | VERIFIE (modèle) |
| 95083 | Autres missions extérieures à la mission révisorale | X | · | · | — | VERIFIE (modèle) |

### Passif — codes propres aux schémas abrégé / micro

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 110 | Disponible *(sociétés sans capital : SRL, SC)* | X | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 111 | Indisponible *(sociétés sans capital : SRL, SC)* | X | X | X | XLSX | **VERIFIE** (modèle + fixture) |
| 172/3 | financement et dettes assimilées | · | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 174/0 | Autres emprunts | · | X | X | — | VERIFIE (modèle) |

### Compte de résultats — codes propres aux schémas abrégé / micro

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 9900 | Marge brute (+)/(-) | · | X | X | CSV, XLSX | **VERIFIE** (modèle + fixture) |
| 60/61 | biens divers* | · | X | X | — | VERIFIE (modèle) |
| 753 | Dont: subsides en capital et en intérêts | · | X | X | — | VERIFIE (modèle) |

### Annexe — état des immobilisations corporelles (abrégé / micro : total)

| Code | Libellé (modèle BNB) | C | A | M | Fixture | Statut |
|---|---|:-:|:-:|:-:|---|---|
| 8169 | Acquisitions, y compris la production immobilisée | · | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 8179 | Cessions et désaffectations | · | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 8189 | Transferts d’une rubrique à une autre | · | X | X | — | VERIFIE (modèle) |
| 8199 | Valeur d’acquisition au terme de l’exercice | · | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 8219 | Actées | · | X | X | — | VERIFIE (modèle) |
| 8229 | Acquises de tiers | · | X | X | — | VERIFIE (modèle) |
| 8239 | Annulées | · | X | X | — | VERIFIE (modèle) |
| 8249 | Transférées d’une rubrique à une autre (+)/(-) | · | X | X | — | VERIFIE (modèle) |
| 8259 | Plus-values au terme de l'exercice | · | X | X | — | VERIFIE (modèle) |
| 8279 | Actés | · | X | X | CSV | **VERIFIE** (modèle + fixture) |
| 8289 | Repris | · | X | X | — | VERIFIE (modèle) |
| 8299 | Acquis de tiers | · | X | X | — | VERIFIE (modèle) |
| 8309 | Annulés à la suite de cessions et désaffectations | · | X | X | — | VERIFIE (modèle) |
| 8319 | Transférés d’une rubrique à une autre (+)/(-) | · | X | X | — | VERIFIE (modèle) |
| 8329 | l’exercice | · | X | X | CSV | **VERIFIE** (modèle + fixture) |

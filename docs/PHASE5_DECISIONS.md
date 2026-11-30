# Phase 5 — Méthodes M5 à M10

Le code fait foi : chaque méthode documente formule, codes BNB, interprétation, seuils et sources
dans la docstring de son module (`backend/app/methodes/m5_*.py` … `m10_*.py`).

## 1. Moteur (compléments)

- **Prérequis sur les paramètres** (`verifier_parametres`) : par exemple « aucun comparable saisi »
  pour M5 ou « aucune transaction saisie » pour M6. La carte est grisée et le lien « Compléter »
  mène à l'écran Méthodes, section « Méthodes inactives — paramètres », pour préparer les données
  avant activation (SPEC §9.2).
- **Sélections antérieures complétées** : une sélection enregistrée avant la livraison d'une
  méthode reçoit cette méthode, inactive et à ses paramètres par défaut.
- **Fourchette ordonnée** : basse = minimum, haute = maximum, même quand une sensibilité joue en
  sens inverse (M8 avec un superprofit négatif).
- **Dépendances** : M7 dépend de M2 et M3, M8 de M2. Une dépendance inactive est calculée en
  « intermédiaire » sous l'instance `M2-continuite`. La double pondération (M7 / M8 avec M2 / M3)
  est signalée.

## 2. M5 — Multiples de sociétés cotées

- **Comparables** : saisis ou importés en CSV. Chaque comparable fournit soit ses agrégats (EV,
  capitalisation, CA, EBITDA, EBIT, résultat net), soit directement ses multiples ; un multiple
  saisi prime. Source obligatoire.
- **Multiple sectoriel Damodaran** : il peut être ajouté comme comparable agrégé (EV/EBITDA,
  EV/EBIT du secteur de référence, mise à jour du 05/01/2026).
- **Statistiques** : Q1, médiane et Q3 par multiple (interpolation linéaire, comme QUARTILE.INC
  d'Excel).
- **Valeur** : moyenne des multiples retenus × (1 − décote de taille) × (1 − décote d'illiquidité).
- **Indicateurs de la cible** :
  - CA (70) ; EV/CA n'est pas applicable si le CA n'est pas publié ;
  - EBITDA, EBIT et résultat net normatifs du dernier exercice ;
  - un indicateur ≤ 0 rend le multiple non applicable.
- **Passage aux fonds propres** : même pont que le DCF (− dette nette ajustée + actifs hors
  exploitation + écart de BFR).
- **Défauts** :
  - multiples retenus : EV/EBITDA, EV/EBIT, P/E ;
  - décote de taille 0 % (à justifier) ;
  - décote d'illiquidité selon le paramètre du dossier (25 %).
- **Positionnement** : marge d'EBITDA, croissance, taille et levier de la cible face à la médiane
  des pairs.

## 3. M6 — Multiples de transactions

- **Transactions** : date, cible, acquéreur, secteur, pays, type de multiple, multiple et source.
  Saisies ou importées en CSV.
- **Statistiques** : Q1, médiane et Q3 par type ; valeur = moyenne des multiples retenus.
- **Aucune prime de contrôle ni décote d'illiquidité** : elles sont incluses dans les prix
  (décision Q6 de la phase 0).
- **Filtre d'ancienneté** facultatif, en années avant la date d'évaluation (à défaut, la dernière
  clôture).
- **Dispersion** : signalée si Q3 ÷ Q1 > 2.

## 4. M7 — Méthode des praticiens

- **Formule** : V = w × ANCC + (1 − w) × valeur de rendement, avec w = 50 % par défaut.
- **Bornes** : la même pondération est appliquée aux bornes basses et hautes de M2 et M3.

## 5. M8 — Rente de goodwill

- **Formules** :
  - superprofit = B − r × ANCC ;
  - goodwill = superprofit × (1 − (1 + k)^−n) ÷ k ;
  - V = ANCC + goodwill.
- **Défauts** :
  - B = moyenne à poids égaux des résultats nets normatifs ;
  - n = 5 ans ;
  - r = OLO 10 ans ;
  - k = taux de capitalisation de M3 ;
  - fourchette k ± 1 point.

## 6. M9 — Capacité de reprise

- **Flux** : FCF normatif moyen (poids égaux) ou celui du dernier exercice.
- **Dette finançable** :
  - annuité = flux ÷ DSCR (1,25×) ;
  - dette totale = annuité × facteur d'annuité (taux du crédit, durée de 7 ans) ;
  - dette d'acquisition = dette totale − dette nette ajustée.
- **Prix** : prix = dette d'acquisition + apport (montant), ou dette d'acquisition ÷ (1 − part
  d'apport).
- **Paramètres sans valeur par défaut** : taux du crédit et apport, à saisir.
- **Fourchette** : taux ± 1 point.

## 7. M10 — Actualisation des dividendes

- **Formule** : V = D₀ × (1 + g) ÷ (k − g), avec D₀ = dividende 694 du dernier exercice (ou
  moyenne des exercices).
- **Défauts** :
  - g = croissance terminale du dossier ;
  - k = taux de capitalisation de M3 ;
  - dividende net de précompte mobilier (30 %) par défaut, signalé par « * » (décision phase 6) ; option « brut » ;
  - fourchette g ± 0,5 point.
- **Indisponible** si aucun dividende n'a été distribué sur la fenêtre.

## 8. Import CSV

- **Accès** : route `POST /api/methodes/{M5|M6}/import-csv` ; le fichier est seulement lu, rien
  n'est enregistré.
- **Format accepté** :
  - séparateur `;`, `,` ou tabulation ;
  - encodage UTF-8 ou Windows-1252 ;
  - montants au format belge ou machine, jamais convertis en float ;
  - pourcentages « 4,5 % ».
- **En-têtes** : alias FR / NL / EN.
- **Lignes invalides** : signalées, pas importées.
- **Modèles téléchargeables** : `frontend/public/modeles/{comparables,transactions}.csv`.

## 9. Constats sur BRAUNS (données réelles, taux OLO de démonstration à 3 %)

- **M5** : non applicable. L'EBITDA et l'EBIT normatifs 2025 sont négatifs (la plus-value de
  cession de 5,5 M€ est exclue du normatif).
- **M8** : superprofit négatif, donc badwill. La valeur (≈ 13,99 M€) est inférieure à l'ANCC.
- **M9** : 18,29 M€. Le FCF normatif moyen comprend 2025, année d'encaissement de la cession du
  stock ; l'option « dernier exercice » ou des poids adaptés sont à juger par l'analyste.
- **M10** : aucun dividende sur le dernier exercice ; l'option « moyenne » est disponible.

## Hypothèses prises

1. M5 : décote de taille de 0 % par défaut ; multiples retenus EV/EBITDA, EV/EBIT, P/E.
2. M7 : poids de l'ANCC à 50 %.
3. M8 : r = OLO 10 ans, k = taux de M3, n = 5 ans.
4. M9 : flux = FCF normatif moyen ; la dette nette existante est refinancée à la reprise ;
   fourchette taux ± 1 point.
5. M10 : dividende net de précompte par défaut (décision utilisateur, phase 6) ; D₀ = dernier exercice.

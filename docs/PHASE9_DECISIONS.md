# Phase 9 — Normalisation pluriannuelle de l'EBITDA (page Retraitements)

Demande : s'inspirer d'un rapport d'évaluation professionnel transmis par l'utilisateur
(confidentiel, non cité ici) et d'un document sur les normalisations d'EBITDA ; permettre des
moyennes des normalisations sur les années retenues, de façon intuitive ; améliorer la page
Retraitements. Le dépôt étant public, aucun nom ni montant de ce rapport n'est repris : seule la
méthode est retenue, avec des exemples génériques.

Le second document est en fait l'étude « La transmission d'entreprises — chiffres-clés et
tendances en Wallonie en 2024 » de Wallonie Entreprendre. Il ne contient pas de liste de
normalisations ; ses repères de marché (multiples, effort propre) sont intégrés (§ 4).

## Décisions de l'utilisateur (01/12/2026)

1. **Base des méthodes** : la moyenne pondérée des agrégats normatifs des années de référence (et
   non plus le seul dernier exercice), modifiable par dossier (« dernier exercice »).
2. **Poids par défaut** : 20 / 30 / 50 % sur les trois derniers exercices.

## 1. Normalisation pluriannuelle (`retraitements/moyenne.py`)

- **Paramètres du dossier** (`Dossier.normalisation`) :
  - poids par exercice (relatifs, ramenés à 100 % ; 0 = exclu) ;
  - base d'évaluation ;
  - valeurs retenues fixées par l'analyste avec justification (colonne « manuel »).
  - API : `PUT /dossiers/{id}/normalisation`.
- **Agrégats saisissables** : chiffre d'affaires, activité, EBITDA, amortissements, résultat
  financier, investissements, variation du BFR. Valeur retenue = valeur fixée, sinon moyenne
  pondérée des exercices où la valeur est connue (poids d'un exercice sans valeur réparti, signalé).
- **Agrégats dérivés** (jamais moyennés séparément, pour rester cohérents) :
  - EBIT = EBITDA − amortissements ;
  - résultat avant impôt = EBIT + résultat financier ;
  - impôt = ISOC du dossier (25 % par défaut) ;
  - résultat net = résultat avant impôt − impôt ;
  - FCF = EBITDA − ISOC sur EBIT − investissements − variation du BFR.
- **Défaut sur moins de trois exercices** : les poids par défaut sont ramenés aux exercices
  disponibles (2 exercices : 37,5 / 62,5 %).

## 2. Méthodes sur la base retenue (`methodes/communs.agregat_normatif`)

- **M5 et M6 (multiples)** : indicateurs de la cible (CA, EBITDA, EBIT, résultat net) sur la base
  retenue ; la base est indiquée sous le tableau des multiples.
- **M4 (DCF)** : activité de l'année 0 et taux préremplis (marge d'EBITDA, amortissements,
  investissements) sur la base retenue.
- **M8 (rente de goodwill)** : bénéfice = résultat net normatif retenu.
- **M9 (capacité de reprise)** : FCF retenu (option « dernier exercice » conservée).
- **M3 (rendement)** : pondère les exercices comme les années de référence du dossier, sauf poids
  saisis dans la méthode (case à cocher dans l'éditeur).
- **Conséquence** : les valeurs changent par rapport à la phase 8 (BRAUNS, sociétés de test). Deux
  tests calculés à la main ont été mis à jour : M3, et M9 (FCF retenu 86,875).

## 3. Page Retraitements

- **Base normative retenue** : activité, EBITDA, EBIT, résultat net et FCF retenus, avec la
  description de la base (« moyenne pondérée 2023 (20 %), 2024 (30 %), 2025 (50 %) »).
- **Années de référence** :
  - préréglages 20/30/50 %, poids égaux, dernier exercice ;
  - poids saisis et poids effectifs ;
  - choix de la base utilisée par les méthodes.
- **Compte de résultats normalisé** (présentation usuelle des rapports d'évaluation) : une colonne par exercice (avec son
  poids), la moyenne pondérée de chaque ligne, y compris de chaque normalisation, et la colonne
  « Retenu » (« fixer » / revenir à la moyenne).
- **Bibliothèque des normalisations** (`retraitements/bibliotheque.py`,
  `GET /referentiel/normalisations`) : 19 modèles en 7 groupes :
  - rémunérations et personnel ;
  - non récurrents ;
  - parties liées ;
  - amortissements ;
  - financier ;
  - dettes assimilées ;
  - actifs hors exploitation.
  Chaque modèle donne une aide, une justification type et un exemple générique.
- **Éditeur pluriannuel** : une normalisation se saisit sur plusieurs exercices à la fois, selon
  quatre modes :
  - écart à une valeur de marché (montant comptabilisé et montant normatif, commun ou par
    exercice ; l'effet est calculé et tracé par le serveur) ;
  - neutraliser un montant ;
  - effet direct ;
  - élément de bilan.
  Un clic sur une ligne la rouvre pour modification ou suppression.
- **Retraitement** : champs `nature`, `valeur_comptable`, `valeur_normative`, `modele`.
  Charge : montant = comptable − normatif ; produit : normatif − comptable.

## 4. Repères Wallonie Entreprendre 2024 (`methodes/marche_wallon.py`)

- Multiples EV/EBITDA par taille de transaction (2022 à 2024) et par secteur (20 secteurs),
  moyenne 5,7× (Vlerick, Belgique : 6,5×).
- Effort propre par type d'acquéreur (de 19 % en MBO à 57 % pour un acquéreur financier), crédit
  vendeur (29 %), earn-out (14 %).
- **M6** : panneau « Repères de marché » avec « Ajouter comme transaction de référence » (multiple
  sectoriel, source citée).
- **M9** : panneau de l'effort propre.

## 5. Exports

- **Rapport PDF** : tableau « Normalisation retenue » (exercices, poids, moyenne, retenu,
  valeurs fixées) ; écarts au marché détaillés dans la liste des retraitements.
- **Excel** : agrégats retenus et poids dans la feuille « Pont normatif ».
- **Présentation client** : nouvelle diapositive « Compte de résultats normalisé ».

## Hypothèses prises

1. Les agrégats dérivés sont recalculés à partir des valeurs retenues, et non moyennés séparément.
2. Un exercice de référence sans valeur (ex. variation du BFR du premier exercice) voit son poids
   réparti sur les autres, ce qui est signalé dans le détail du calcul.
3. Les multiples sectoriels Wallonie Entreprendre ne sont jamais ajoutés automatiquement. Ce sont
   des moyennes déclaratives : c'est l'analyste qui choisit de les reprendre.

## Révision du 09/12/2026 — base d'EBITDA selon la méthode (décision de l'utilisateur)

Recherche des pratiques (sources : guide d'évaluation de l'administration fiscale française,
édition 2026, exemple pondéré 1-2-3 ; Rev. Rul. 68-609, au moins cinq ans ; pratique des
transactions : multiple appliqué à l'EBITDA normalisé récent) :

1. **Poids par défaut 1 / 2 / 3** (≈ 16,7 / 33,3 / 50 %) sur les trois derniers exercices,
   au lieu de 20 / 30 / 50 % ; préréglage « 1 / 2 / 3 » à l'écran.
2. **Deux bases** (`ParametresNormalisation`) :
   - `base_evaluation` (méthodes de rendement : rendement, praticiens, rente de goodwill, DCF) :
     moyenne pondérée par défaut ;
   - `base_multiples` (comparables, transactions, capacité de reprise) : **EBITDA normalisé du
     dernier exercice** par défaut, moyenne pondérée au choix (activité cyclique, dernier
     exercice atypique). `methodes/communs.agregat_normatif(ctx, cle, multiples=True)`.
3. **Cinq exercices recommandés** : l'écran Import les demande (information « utile ») tant que
   moins de 5 exercices sont importés ; le minimum bloquant reste 3.
4. **Base recommandée** (`moyenne.recommander_base`, `NormalisationRetenue.recommandation`) :
   EBITDA normatif des années de référence stable (écart maximal à la moyenne ≤
   `seuil_stabilite_ebitda`, 10 %, à vérifier) → moyenne simple ; tendance continue ou
   résultats irréguliers → moyenne pondérée. Proposition justifiée, affichée à l'écran
   Retraitements (bouton « Appliquer »), dans le rapport PDF et le classeur Excel ; appliquée
   seulement par l'analyste.

Les valeurs des dossiers existants changent : poids par défaut 1 / 2 / 3 et multiples sur le
dernier exercice normalisé.

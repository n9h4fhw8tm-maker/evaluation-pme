# Phase 4 — Moteur de méthodes, sélection, préréglages, M1 à M4

Le code fait foi : chaque méthode documente formule, codes BNB, interprétation, seuils et sources
dans la docstring de son module (`backend/app/methodes/m*.py`, test d'architecture à l'appui).

## 1. Moteur (`methodes/moteur.py`, `base.py`, `registry.py`)

- **Contrat** : chaque plugin reçoit un `ContexteMethode`, qui regroupe le dossier, l'analyse de la
  phase 3 (pont normatif, agrégats, ratios, hypothèses effectives) et les comptes de la fenêtre.
  Il déclare un modèle Pydantic `Parametres`, calcule à partir de ces paramètres et remplit un
  `MethodResult` : fourchette basse / centrale / haute, étapes tracées avec leur unité, tableaux,
  ratios clés et alertes.
- **Instances** : une méthode peut être active plusieurs fois (`M2-continuite`, `M2-liquidation`).
  La variante de M2 se déduit du nom de l'instance.
- **Dépendances** : elles sont triées topologiquement. Une dépendance inactive est calculée et
  marquée « intermédiaire », donc exclue de la synthèse. C'est prêt pour M7 / M8 (phase 5).
- **Pondération** :
  - seules les instances actives, chiffrées et de poids > 0 sont pondérées, avec des poids
    renormalisés ;
  - prérequis manquants ou valeur incalculable : l'instance est signalée et sortie de la
    pondération.
- **Garde-fous** :
  - au moins une méthode active ;
  - alerte si toutes les méthodes actives sont de la même famille ;
  - alerte de double pondération M7 / M8 avec M2 / M3 ;
  - une méthode demandée mais pas encore livrée est ignorée avec un message.
- **Paramètres** :
  - stockés en JSON par instance (décision D5) et validés par le modèle de la méthode à
    l'enregistrement (erreur 422 lisible) ;
  - les valeurs par défaut complètent les champs absents ;
  - aucun `float` accepté.
- **Ratios croisés** : P/B implicite de chaque méthode active par rapport à l'ANC (M1) et à l'ANCC (M2).

## 2. Préréglages (`methodes/presets.py`, décision Q7 de la phase 0)

- **Proposition** : le préréglage est proposé automatiquement à partir du profil et de l'objet du
  dossier. Tant que rien n'est enregistré, la sélection proposée est calculée et affichée comme telle.
- **Application** : appliquer un préréglage remplace la sélection et les paramètres. Les méthodes
  écartées reçoivent une justification préremplie (« Non retenue par le préréglage … — raison de
  pertinence »), modifiable.
- **Préréglage personnalisé** : toute modification manuelle de la sélection fait passer le dossier en « Personnalisé ».
- **Méthodes de la phase 5** : M5, M6 et M10, qui figurent dans certains préréglages, sont ignorées
  jusqu'à leur livraison. Les poids restants sont renormalisés : PME opérationnelle 40 / 15 / 15
  devient 57 / 21 / 21 %.

## 3. M1 — ANC

- **Formule** : ANC = 10/15 − 20.
- **Ratios clés** : solvabilité, couverture des immobilisations ((10/15 + 16 + 17) ÷ 21/28).
- **Pertinence** : « possible » (référence et plancher).

## 4. M2 — ANCC

- **Postes repris** : l'actif est décomposé au niveau le plus fin qui retrouve son total (20/58 →
  20, 21/28, 29/58 → …). Un détail non publié (micro, abrégé) n'est donc jamais perdu ; si les
  postes repris ne totalisent pas 20/58, une alerte est émise.
- **Défauts** :
  - 20 (frais d'établissement) éliminé ;
  - 21 éliminé (goodwill, frais de développement), à rétablir si une valeur cessible est démontrée ;
  - autres postes à leur valeur comptable.
- **Justification obligatoire** pour toute valeur corrigée (centrale, basse ou haute) et pour une
  latence nulle.
- **Latence fiscale** :
  - plus-value × ISOC, en option pleine, actualisée (taux et horizon requis, sinon pleine avec
    alerte) ou nulle ;
  - moins-values sans actif d'impôt, sauf option « bénéfices futurs suffisants ».
- **Passif** : 16 + 17/49 + ajustements (provisions insuffisantes, dettes non comptabilisées, hors bilan).
- **Fourchette** : valeurs basse / haute saisies par poste (fourchette d'expertise) ; à défaut, la
  valeur corrigée.
- **Variante liquidative** :
  - décote de vente forcée par poste (alerte critique si aucune n'est saisie) ;
  - latence pleine sur la plus-value nette ;
  - frais de liquidation et coûts sociaux de rupture ;
  - précompte mobilier (paramètre `precompte_mobilier_dividendes`, 30 %) sur le boni, soit
    ANCC − frais − apport 10/11.
- **Ratios clés** :
  - ANCC / ANC ;
  - part des plus-values latentes ;
  - latence / plus-values ;
  - immobilier (22) / ANCC ;
  - solvabilité et liquidité corrigées ;
  - rentabilité de l'ANCC comparée au taux k de M3 (goodwill / badwill) ;
  - P/B implicites.
- **Pertinence** :
  - « recommandée » pour une holding, une société immobilière ou en difficulté ;
  - « déconseillée » si (21/28 + 3) ÷ 20/58 < 25 % (société peu capitalistique ; seuil retenu
    comme hypothèse) ;
  - sinon « possible ».

## 5. M3 — Valeur de rendement

- **Formules** :
  - B = moyenne pondérée des résultats nets normatifs (pont de la phase 3) ;
  - k = OLO + ERP + prime de taille + prime spécifique (− g en option), sans bêta, selon la SPEC ;
  - V = B ÷ k.
- **Poids par défaut** : égaux pour tous les exercices de la fenêtre (décision utilisateur du
  30/11/2026), modifiables par dossier.
- **Fourchette** : B ÷ (k ± 1 point), écart paramétrable.
- **B ≤ 0** : méthode non significative, sortie de la pondération. Cas de BRAUNS : à poids égaux,
  B = +203 k€ malgré le résultat normatif 2025 de −1,99 M€ (avec des poids croissants 1…5, B serait
  négatif).
- **Pertinence** :
  - « déconseillée » si les résultats sont négatifs, ou pour une société en croissance ou en
    difficulté ;
  - « possible » si le coefficient de variation dépasse 0,5 ;
  - sinon « recommandée ».

## 6. M4 — DCF

- **Point de départ** : activité (70, sinon 9900) et BFR normatif du dernier exercice. Un BFR
  normatif « à saisir » (phase 3) bloque la méthode.
- **Plan** : 5 ans × 3 scénarios. Hypothèses préremplies :
  - croissance : TCAM historique de l'activité ;
  - marge d'EBITDA normatif, amortissements et investissements : moyennes historiques en % de
    l'activité ;
  - BFR en jours : celui du BFR normatif ;
  - scénarios prudent / optimiste : base ∓ 2 points de croissance et de marge (hypothèse) ;
  - toute valeur non dérivable est préremplie à 0 et signalée.
- **FCFF** = EBIT × (1 − t) + amortissements − investissements − ΔBFR. Pas d'impôt si EBIT < 0 ;
  t = ISOC normal.
- **WACC** :
  - βU (corrigé de la trésorerie) et D/E cible du secteur Damodaran Europe, réendetté par Hamada ;
  - Ke = OLO + βL × ERP + prime de taille + prime spécifique ;
  - Kd prérempli à charges d'intérêts ÷ dettes financières, sinon à saisir ;
  - surcharges de βU et de D/E possibles, avec justification (alerte sinon).
- **Valeur terminale** : Gordon sur le FCFF de l'année 5, actualisée en fin d'année 5. g ≥ WACC
  bloque le calcul.
- **Contrôles** :
  - multiple de sortie implicite (VT ÷ EBITDA₅) affiché face au multiple EV/EBITDA du secteur ;
  - alerte si la VT dépasse 75 % de la VE ;
  - convention de mi-année en option (flux uniquement).
- **Passage aux fonds propres** : VE − dette nette ajustée + actifs hors exploitation + écart de
  BFR normatif (phase 3).
- **Fourchette** : prudent / base / optimiste.
- **Sensibilités** (scénario base) : WACC ± 1 point × g ± 0,5 point ; croissance × marge ± 2 points.
  La cellule centrale est égale à la valeur centrale.
- **Ratios clés** :
  - ROCE comparé au WACC ;
  - FCFF / EBITDA ;
  - investissements / amortissements ;
  - part de la VT ;
  - VE / EBITDA normatif ;
  - multiple de sortie ;
  - BFR en jours.

## 7. Référentiel sectoriel (`methodes/data/secteurs_europe.csv`)

- **Source** : A. Damodaran (NYU Stern), *Betas by Sector* et *EV multiples*, Europe, mise à jour
  du 05/01/2026, téléchargés depuis https://pages.stern.nyu.edu/~adamodar/pc/datasets/ (copies dans
  `reference/damodaran/`).
- **Génération** : `tools/generer_secteurs.py` (`make codes`), sans aucune conversion en float.
  Les « NA » deviennent des valeurs absentes.
- **Choix du secteur** : choisi par l'analyste (écran Dossier ou Méthodes ; stocké dans
  `Contexte.secteur_reference`). Il n'y a pas de correspondance automatique NACE → secteur
  Damodaran, ce serait une hypothèse cachée.

## 8. Paramètres de marché

- **OLO 10 ans** : aucune valeur par défaut. M3 et M4 restent indisponibles tant qu'elle n'est pas
  saisie avec sa source.
- **ERP, primes et g** : valeurs YAML par défaut (SPEC §13), modifiables par dossier avec une
  source obligatoire.

## Hypothèses prises

1. Défauts de M2 : 20 et 21 éliminés ; latence pleine.
2. Seuil « peu capitalistique » de 25 % pour la pertinence de M2.
3. M3 : fourchette de k ± 1 point (poids égaux par défaut : décision utilisateur).
4. Valeur terminale du DCF actualisée en fin d'année 5 (écart de ± 2 points entre scénarios : validé
   par l'utilisateur le 30/11/2026).
5. Bêta désendetté corrigé de la trésorerie ; structure cible = D/E sectoriel.
6. Kd prérempli à partir des comptes (charges d'intérêts ÷ dettes financières).
7. Taux d'impôt du DCF = ISOC normal (le régime PME n'est appliqué qu'à l'impôt normatif de la phase 3).

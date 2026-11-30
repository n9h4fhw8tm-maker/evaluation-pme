# Phase 3 — Décisions, sources et hypothèses

Contrôles, retraitements, ratios, modèle de défaillance, écrans Retraitements et Analyse, import de
balance PCMN (reliquat de la phase 2). Le code fait foi : chaque ratio et chaque agrégat porte sa
formule, ses codes BNB et sa source dans sa docstring et dans l'objet `Calcul` affiché en infobulle.

## 1. Accès aux comptes (`core/comptes.py`)

- **Rubrique non publiée** :
  - code du bilan ou du compte de résultats absent = 0 (le modèle BNB omet les rubriques nulles) ;
  - codes facultatifs en abrégé et micro (70, 60/61, 60, 61) absents = inconnus (`None`), jamais 0 ;
  - code d'annexe absent = 0, sauf pour un exercice reconstitué depuis un comparatif (`None`),
    car le comparatif ne reprend pas l'annexe.
- **Annualisation** : les flux (section 4 et flux d'annexe) sont multipliés par 12 / durée pour un
  exercice qui ne dure pas 12 mois ; une note l'indique dans le calcul.
- **Code 19** (avance aux associés sur la répartition de l'actif net) : il est **déduit** des capitaux
  propres (note de bas de page du modèle) ; l'identité 10/15 utilise −19.

## 2. Agrégats (`ratios/agregats.py`)

| Agrégat | Définition |
|---|---|
| Base d'activité | 70 si publié, sinon 9900 (marge brute, qui **inclut 76A** en abrégé / micro) |
| EBITDA | 9901 + 630 + 631/4 + 635/8 ; récurrent : − 76A + 66A |
| EBIT | 9901 ; récurrent : − 76A + 66A |
| Résultat financier récurrent | 75 − 65 |
| Charges d'intérêts | 650 (complet), sinon 65 (approximation : 65 comprend d'autres charges financières) |
| Valeur ajoutée | marge brute − 76A (approximation : 74 et 71/72 restent inclus en abrégé) |
| Dettes financières | 170/4 + 42 + 43 (42 = échéances à un an des dettes à long terme, toutes considérées financières) |
| Trésorerie | 50/53 + 54/58 ; DFN = dettes financières − trésorerie |
| BFR d'exploitation | 3 + 40 − 44 − 46 − 45 |
| Investissements | complet : 8021…8025 + 8161…8166 ; abrégé / micro : 8029 + 8169 |
| ETP | 9087, sinon 1003 (bilan social) |

Constat sur données réelles : en abrégé, une plus-value exceptionnelle (76A) gonfle 9900 et donc les
marges comptables (BRAUNS 2025 : marge d'EBITDA comptable 99,6 %, EBITDA récurrent négatif). Le pont
normatif la neutralise ; les ratios comptables restent comptables.

## 3. Contrôles légaux (`controles/legaux.py`)

Sources secondaires (IRE, CNC), texte officiel du CSA à confirmer au Moniteur belge :
- **Actif net (art. 5:142 CSA)** = 20/58 − 16 − 17/49 − 20. Les frais de R&D non amortis ne sont
  pas identifiables dans les comptes publiés.
- **Sonnette d'alarme** :
  - SRL (art. 5:153) : actif net < 0 ;
  - SA (art. 7:228) : actif net < ½ capital.
- **Tests de distribution** :
  - SRL (art. 5:142) : marge = actif net − capitaux propres indisponibles ;
  - SA (art. 7:212) : marge = actif net − (capital libéré + réserves indisponibles).
  - Ce sont des **estimations** : la marge réelle dépend de la situation à la date de la décision.
- **Test de liquidité (art. 5:143)** : prospectif, non calculable à partir des comptes ; il est seulement rappelé.
- **Variation des capitaux propres** :
  - formule : ΔCP attendue = 9904 − 694/7 + 794 + Δ10/11 + Δ12 + Δ15 − Δ19, tolérance 1 € ;
  - les identités tiennent à 0 € sur tous les dépôts réels testés ;
  - le contrôle a détecté en conditions réelles un dépôt rectificatif non retenu (BRAUNS 2024, XBRL seul).

## 4. Pont comptable → normatif (`retraitements/normalisation.py`)

- **Ajustements automatiques** : 76A / 66A au niveau de l'exploitation ; 76B / 66B au niveau financier.
- **Retraitements saisis** :
  - chacun a une catégorie, un niveau (exploitation, amortissements, financier, bilan), un montant
    (effet sur le résultat, positif = hausse), un impact fiscal (oui / non) et une justification
    obligatoire ;
  - l'exercice est celui de la date de clôture.
- **Impôt normatif** :
  - ISOC 25 % ;
  - taux réduit PME (20 % sur les 100.000 premiers euros) seulement si l'analyste active
    l'hypothèse `isoc_regime_pme`, car les conditions de l'art. 215 CIR 92 ne se lisent pas dans les comptes ;
  - 0 si la base est négative (pas de report de pertes modélisé).
- **FCF normatif** = EBITDA normatif − ISOC(EBIT normatif) − investissements − ΔBFR.
- **Dette nette ajustée** = DFN + dettes assimilées.
  - Dettes assimilées automatiques : dettes fiscales et sociales échues (9072, 9076), dividendes à
    payer (694), provisions 160, 161, 163, 164/5.
  - Dettes assimilées saisies par l'analyste : ajoutées à la liste.
- **Actifs hors exploitation** :
  - rien n'est retenu automatiquement ;
  - pistes proposées à l'analyste (28, 41, 50/53, 9500) ; un clic préremplit le formulaire.
- **BFR normatif et contrôle du BFR** (décision utilisateur du 30/11/2026) :
  - BFR de chaque exercice exprimé en jours d'activité (BFR / activité × 365) ;
  - **référence historique** = médiane de ces ratios sur la fenêtre analysée (médiane plutôt que
    moyenne : une année atypique ne déplace pas la référence) ;
  - **anomalie annuelle** si |ratio − référence| / |référence| > `seuil_anomalie_bfr` (paramètre
    YAML, 25 % par défaut, `a_verifier`, modifiable par dossier) ; testé à partir de 3 exercices ;
    chaque anomalie produit une alerte ;
  - **dernier exercice anormal → saisie obligatoire** : le BFR normatif n'est pas calculé (valeur
    inconnue, alerte critique) ; la valeur mécanique (référence × activité) n'est montrée qu'à titre
    de proposition ; l'écran Retraitements propose un bouton « Saisir » ;
  - dernier exercice normal : BFR normatif = référence × activité du dernier exercice, sauf
    saisie de l'analyste (qui prime toujours) ;
  - activité inconnue : médiane des montants, sans contrôle d'anomalie.
  - Cas réel BRAUNS : 1.571, 1.602, 1.379, 1.078 puis 94 jours → référence 1.379 j ; 2025 s'écarte
    de 93 % → saisie exigée.

## 5. Ratios (`ratios/definitions.py`) et couleurs

- 30 ratios (SPEC §8) et 2 scores de défaillance.
- Chaque ratio a un test calculé à la main, et un test vérifie qu'aucun ratio n'en est dépourvu.
- **Couleurs** : seuils « repères » usuels de l'analyse financière, sans source normative belge. Ils
  sont indicatifs, affichés dans l'infobulle et listés comme hypothèses.
- **Tendance** : comparaison du premier et du dernier exercice ; « stable » si la variation est inférieure à 2 %.
- **Liquidité générale** = 29/58 ÷ 42/48, selon la formule de SPEC §8. Elle inclut donc les
  créances à plus d'un an (29).
- **Fenêtre d'analyse** : 5 exercices au plus, 3 au moins pour les tendances.

## 6. Modèles de défaillance (`ratios/defaillance.py`)

- **Ooghe-Verbaere (1982)**, modèle général. Seul modèle belge aux coefficients publiés ;
  Ooghe-Joos-De Vos est sous licence Graydon.
  - Score : S = 0,2324 + 4,3178·X1 − 11,6782·X2 + 3,1676·X3 − 1,6200·X4 − 0,8353·X5.
  - Seuils : 0,1904 (horizon 1 an) et 0,3939 (3 ans).
  - Source : Ooghe, Spaenjers, Vandermoere, *Business failure prediction: simple-intuitive models
    versus statistical models*, Vlerick WP 2005/22, annexe 6 et tableaux 12-13
    (`reference/defaillance/`).
  - Le dénominateur « 429/3 » de X5 dans la source est lu comme 492/3 (coquille) — hypothèse.
- **Altman Z''** (non industriel, 2000) : 6,56·X1 + 3,26·X2 + 6,72·X3 + 1,05·X4.
  - Les coefficients viennent de la source primaire.
  - Les zones 1,10 / 2,60 viennent de sources secondaires et sont à vérifier.

## 7. Charte graphique (Optivy — Patrimoine & Finance)

- Couleur de marque **#3EB8EB** (logo, bandeau sous l'en-tête). Contraste 2,3:1 sur blanc : jamais
  utilisée pour du texte ni comme fond de texte blanc.
- Couleur primaire (titres, boutons, onglet actif) : **#14526C**, même teinte assombrie (8,6:1 sur
  blanc). Fond #F5F9FB, teinte claire #E3F5FC. Couleurs d'état (vert / orange / rouge) inchangées.
- Graphique : #3EB8EB (activité), #F47230 (EBITDA), #7B5CD6 (résultat net), validés par le
  contrôle de palette (lisibilité, daltonisme) ; légende en couleur de texte.
- Logo : `frontend/public/logo-optivy.png` (recadré), icône `frontend/public/favicon.png`.

## 8. Import de balance PCMN (`extraction/balance_pcmn.py`)

- Référence : PCMN (AR 12/09/1983 adapté par l'AR 18/12/2015), copie de https://plancomptablebelge.be/
  dans `reference/pcmn/`.
- **Table de correspondance** `extraction/data/pcmn_mapping.csv` (préfixe → rubrique, sens, statut) :
  - règle du préfixe le plus long ;
  - les préfixes **A_VERIFIER** (sous-comptes absents de la référence : 434/8, 442/3, 445/9, 457/8,
    643/8, 664/7, 764/8, 6621, 131 sans sous-compte, 110/111 sans sous-compte pour une société à
    capital) ramènent la confiance de la rubrique à 0,7 et génèrent un signalement ;
  - un test vérifie que chaque rubrique cible est un code du référentiel BNB.
- **Lignes de regroupement écartées** : un numéro qui est le préfixe d'un autre compte présent n'est
  pas additionné, pour éviter le double comptage.
- **Reclassements prévus par les notes du PCMN** (14, 18, 21), compte par compte :
  - client (40) créditeur → 440/4 ;
  - fournisseur (44, hors 441) débiteur → 40 ;
  - banque (55) créditrice → 430/8.
- **Schéma produit : abrégé 2020+.**
  - Modèle m01 si un compte 100 est mouvementé, sinon m81.
  - 70 et 60/61 sont publiés.
  - 71, 72 et 74 n'entrent que dans 9900.
  - SRL : 130 → 1319, avec signalement.
- **Balance avant affectation** (pas de comptes 69/79) : le résultat est ajouté au résultat reporté
  (14) pour équilibrer le bilan. Une alerte invite à saisir l'affectation.
- **Balance après affectation** : la section 5 (14P, 691/2, 694/7…) est produite.
- **Contrôles de la balance** :
  - équilibre des classes 1 à 7 (tolérance 1 €) ;
  - comptes sans rubrique (499 d'attente, 18 de liaison) ;
  - identités BNB vérifiées ensuite par le pipeline.
- **Colonnes reconnues** (FR / NL / EN), par ordre de priorité :
  1. soldes débiteur et créditeur ;
  2. solde final ;
  3. solde unique — si les classes 6 et 7 montrent une convention crédit positif, les signes sont inversés et signalés ;
  4. débit − crédit.
- **Période**, par ordre de priorité :
  1. « du … au … » dans l'en-tête, puis dans le nom du fichier ;
  2. une date seule dans le nom ;
  3. la plus récente date de l'en-tête.
  - Sans date de début, un exercice de 12 mois est supposé et signalé.
- **Rang de fiabilité 20** : le plus bas. Un dépôt publié du même exercice remplace la balance. Une
  balance importée après un dépôt ne fait que compléter les rubriques absentes (ex. 70 en abrégé) ;
  le rapprochement signale tout écart sur les rubriques communes.
- **Non testé sur une vraie balance** : la reconnaissance des colonnes doit être validée sur un
  export réel (Winbooks, Exact, Octopus, BOB…).

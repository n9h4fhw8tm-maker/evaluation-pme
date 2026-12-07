# Phase 11 — Valeur fiscale forfaitaire de l'art. 102 CIR 92 (méthode M11)

Demande utilisateur du 07/12/2026 : ajouter comme méthode de valorisation la formule forfaitaire
de l'article 102 CIR 92 (impôt sur les plus-values sur actifs financiers) pour les actions non
cotées au 31/12/2025 — **fonds propres + 4 × EBITDA** — avec un avertissement sur les limites de
la formule lorsqu'elle est sélectionnée, en fonction du bilan publié. Cette demande remplace la
décision du 01/12/2026 (« non intégrée », docs/PHASE10_DECISIONS.md §7).

## 1. Règle légale appliquée

| Élément | Texte (art. 102 CIR 92 ; circulaire 2026/C/74 du 22/07/2026, §§ 158 à 162) | Dans l'outil |
|---|---|---|
| Formule | Fonds propres + 4 × EBITDA (art. 275⁹, § 2, al. 3 CIR 92) | `fonds propres + 4 × EBITDA` |
| Exercice | Dernier exercice comptable clôturé avant le 01/01/2026 (quelle que soit la date de clôture) | Exercice du dossier de date de clôture la plus récente < 01/01/2026 ; un exercice clôturé en 2026 est ignoré |
| EBITDA négatif | Valeur = fonds propres | Idem, note dans l'étape de calcul |
| Valeur la plus élevée | (a) cession à des tiers / constitution / dernière augmentation de capital en 2025 ; (b) formule contractuelle ou option de vente en vigueur au 01/01/2026 ; (c) la formule | Champs facultatifs (a) et (b), montants pour 100 % ; maximum tracé |
| Expertise | Évaluation par un réviseur d'entreprises (non commissaire) ou un expert-comptable certifié (non conseiller habituel), au plus tard le 31/12/2027 | Mentionnée dans l'avertissement d'information |

Montants **publiés**, **non annualisés** (un exercice de 18 mois est pris tel quel) et **non
normalisés** : la loi vise les comptes de l'exercice, pas l'EBITDA récurrent de l'évaluation.

## 2. Méthode (`backend/app/methodes/m11_forfait_art102.py`)

- Famille **« fiscale »** (nouvelle) : valeur de référence fiscale, pas une valeur économique.
- Non incluse dans les préréglages ; pertinence « possible » (ou « déconseillée » quand une limite
  est constatée), raison affichée sur la carte du Choix des méthodes.
- Paramètres : `ebitda_fiscal` (EBITDA au sens de l'art. 275⁹ s'il diffère de l'EBITDA comptable),
  `fonds_propres` (s'ils diffèrent de 10/15), `valeur_transaction_2025`,
  `valeur_formule_contractuelle`.
- Étapes tracées : fonds propres (10/15), EBITDA publié (9901 + 630 + 631/4 + 635/8, codes
  détaillés), EBITDA saisi le cas échéant, valeur forfaitaire, valeur la plus élevée.
- Moteur : M11 pondérée → alerte `valeur_fiscale_ponderee` (poids nul recommandé) ; la famille
  fiscale ne compte pas comme seconde approche (garde-fou « famille unique »).
- Synthèse : ni prime de contrôle ni décote minoritaire proposées (valeur fiscale par action) ;
  cause d'écart propre à la formule (multiple légal uniforme).

## 3. Avertissements « limites de la formule » (calculés sur les comptes publiés)

Affichés sur la carte de la méthode sélectionnée (Choix des méthodes), dans la pertinence avant
sélection, et dans les alertes de l'écran Méthodes, du rapport et de l'export.

| Code | Condition | Limite (sources : OECCBB, Advisius) |
|---|---|---|
| `art102_ebitda_negatif` | EBITDA < 0 | Start-up, phase d'investissement : la formule se réduit aux fonds propres |
| `art102_ebitda_faible` | EBITDA < médiane des exercices précédents (au moins 2) × (1 − `seuil_piste_ecart`, 50 %) | Année faible : la valeur est écrasée |
| `art102_deficitaire` | Résultat 9904 < 0 | Société déficitaire |
| `art102_croissance` | Marge brute 9900 en hausse de plus de `seuil_piste_croissance` (25 %) ou profil « croissance » | Aucune perspective prise en compte |
| `art102_patrimoniale` | Profil holding / immobilière, ou (22 + 28) ÷ 20/58 > `seuil_art102_patrimonial` (50 %), ou produits financiers 75 > \|EBITDA\| | Holding, société patrimoniale : peu d'EBITDA opérationnel, actifs non réévalués |
| `art102_exercice_decale` | Clôture ≠ 31/12 | Résultats du reste de 2025 ignorés (ex. clôture 30/06/2025 : 1er juillet → 31 décembre) |
| `art102_duree_irreguliere` | Exercice ≠ 12 mois | EBITDA non ramené à 12 mois |
| `art102_exercice_2025_absent` | Dernier exercice avant 2026 clôturé avant 2025 | Dépôt 2025 à importer, sinon mauvais exercice |
| `art102_fonds_propres_negatifs` (critique) | 10/15 < 0 | Cas non réglé par le texte |
| `art102_ebitda_comptable` (info) | EBITDA fiscal non saisi | EBITDA comptable utilisé comme approximation |
| `art102_valeur_fiscale` (info) | Toujours | Valeur fiscale, pas économique (dette nette, perspectives, illiquidité ignorées) ; expertise possible jusqu'au 31/12/2027 |

## 4. Hypothèses prises (validées par l'utilisateur le 07/12/2026)

1. **Fonds propres = rubrique 10/15** du bilan de clôture (capital, primes, réserves, résultat
   reporté, subsides en capital, moins l'avance aux associés 19) ; modifiables par dossier.
2. **EBITDA de l'art. 275⁹, § 2, al. 3 CIR 92 approché par l'EBITDA comptable** 9901 + 630 +
   631/4 + 635/8 (définition de l'outil). Le texte de l'art. 275⁹ n'a pas été trouvé dans les
   sources consultées ; l'EBITDA « fiscal » peut différer (saisie prévue).
3. Seuil patrimonial **50 %** de l'actif en terrains et constructions (22) et immobilisations
   financières (28) — `seuil_art102_patrimonial`, `a_verifier: false`.
4. Seuils de chute de l'EBITDA et de croissance : ceux des alertes de normalisation (50 %, 25 %).
5. Valeurs (a) et (b) saisies pour 100 % des actions (la quote-part est appliquée par la synthèse).

## 5. Décisions de l'utilisateur (07/12/2026)

1. Base légale : loi du 6 avril 2026 (Moniteur belge du 21/04/2026) instaurant l'impôt sur les
   plus-values sur actifs financiers ; date confirmée.
2. Hypothèses du §4 validées (fonds propres = 10/15, EBITDA comptable comme approximation de
   l'EBITDA de l'art. 275⁹ avec saisie possible, seuil patrimonial 50 %).
3. Phase 11 validée.

## 6. Sources

- IRE, « Impôt des plus-values sur actifs financiers : méthodes de valorisation des actifs
  financiers non cotés — enseignements issus des travaux préparatoires » (ibr-ire.be).
- Circulaire 2026/C/74 du 22/07/2026 (§§ 158 à 162).
- OECCBB, « Fonds propres + 4 × EBITDA : l'OECCBB appelle à revoir d'urgence cette formule
  fiscale » et « Taxation des plus-values sur actions : la valorisation forfaitaire des PME et
  start-up » (blog.oeccbb.be).
- Advisius, « Plus-values : méthodes de valorisation » (avril 2026).
- IRE-ITAA, note technique concernant la mission de valorisation dans le cadre du nouvel
  article 102 du CIR 1992.

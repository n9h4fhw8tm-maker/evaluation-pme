# Phase 15 — Passage de la valeur d'entreprise à la valeur des titres, sensibilité

Demande de l'utilisateur (09/12/2026, priorités 2 et 4 de la revue générale) : fiabiliser le
passage valeur d'entreprise → valeur des titres (là où se joue le prix d'une cession de PME) et
montrer quels paramètres pèsent le plus sur la valeur. Règles codées, aucune IA.

## 1. Pont valeur d'entreprise → titres

Valeur des titres = valeur d'entreprise − dette nette ajustée + actifs hors exploitation +
écart de BFR (inchangé : M4, M5, M6, M9). La **dette nette ajustée** devient :

    dette financière nette + trésorerie minimale d'exploitation + dettes assimilées retenues

### Trésorerie minimale d'exploitation (`normalisation.tresorerie_minimale`)

- Formule : min(trésorerie ; jours ÷ 365 × (activité − EBITDA)) du dernier exercice ; activité
  = chiffre d'affaires, sinon marge brute (achats alors non compris : signalé).
- Jours : paramètre `jours_tresorerie_minimale` (**18 jours** ≈ 5 % des charges décaissées,
  repère usuel d'environ 5 % du chiffre d'affaires ; à valider), modifiable par
  dossier avec justification (`Dossier.pont_titres.jours_tresorerie_minimale`) ; 0 = aucune.
- Effet : la trésorerie nécessaire au fonctionnement n'est pas excédentaire ; elle n'est plus
  déduite de la dette, ce qui réduit la valeur des titres.

### Dettes assimilées proposées (`normalisation.propositions_pont`)

Proposées par l'outil, **jamais retenues sans décision** de l'analyste (« inclure » avec un
montant, ou « écarter », justification obligatoire) :

| Élément | Règle | Montant proposé |
|---|---|---|
| Autres dettes à plus d'un an (178/9) | rubrique > 0 | 178/9 |
| Impôts sur le résultat dus (450/3) | 450/3 et 67/77 > 0 | min(450/3 ; 67/77) |
| Pécules de vacances provisionnés (454/9) | 454/9 > 0 | à saisir (compte 456) |
| Comptes courants créditeurs (47/48) | 47/48 > dividendes 694 | à saisir |
| Fiscalité latente sur actifs hors exploitation | actifs hors exploitation retenus | à saisir |

Les dettes assimilées automatiques existantes (dettes fiscales et ONSS échues, dividendes,
provisions) restent incluses d'office. API `PUT /dossiers/{id}/pont-titres`
(`ParametresPont`) ; écran Retraitements, carte « Passage à la valeur des titres » ; rapport PDF
(bilan normatif : trésorerie minimale et tableau des dettes examinées avec leur décision).

### BFR de référence

L'écart entre le BFR réel du dernier exercice et le BFR normatif entrait déjà dans le pont
(phase 3) ; il est rappelé dans la formule affichée.

## 2. Analyse de sensibilité (`synthese/sensibilite.py`)

- Valeur des titres évalués recalculée en faisant varier **un paramètre à la fois** (toutes
  choses égales par ailleurs), classement par amplitude (graphique « en tornade »).
- Paramètres : EBITDA normatif ± 10 % (retraitement fictif sur chaque exercice) ; OLO et prime
  de risque du marché ± 0,5 point ; primes de taille et spécifique ± 1 point ; décote
  d'illiquidité ± 5 points ; décote minoritaire ou prime de contrôle ± 5 points (selon le
  contexte) ; trésorerie minimale ± 15 jours. Paramètre non renseigné : non testé, motif affiché.
- Rien n'est enregistré. API `GET /dossiers/{id}/sensibilite` ; écran Synthèse ; rapport PDF
  section 7.

Essai sur un dossier réel (local, non versionné) : avec 30 jours, toute la trésorerie aurait
été jugée nécessaire à l'exploitation ; 18 jours ≈ 4,6 % du chiffre d'affaires.

Sources : [New Constructs](https://www.newconstructs.com/?p=8064) ; [Valens Research](https://www.valens-research.com/uafrs-research-excess-cash-findings-any-cash-above-1x-un-incurred-opex-2x-rd-spend-and-5-of-revenue-is-non-operating) ;
[Wall Street Prep](https://www.wallstreetprep.com/knowledge/working-capital-requirement-wcr/).

## 3. Hypothèses (validées le 09/12/2026)

1. Trésorerie minimale : **18 jours** de charges décaissées (≈ 5 %) (activité − EBITDA), plafonnée à la
   trésorerie ; avec la marge brute comme activité, les achats ne sont pas compris.
2. Impôts dus proposés = min(450/3 ; 67/77) : 450/3 contient aussi TVA et précomptes.
3. Pécules de vacances, comptes courants créditeurs et fiscalité latente : montants à saisir
   (non publiés séparément dans les comptes déposés).
4. Pas de sensibilité : EBITDA ± 10 %, taux ± 0,5 point, primes ± 1 point, décotes ± 5 points,
   trésorerie ± 15 jours.
5. Les tests des méthodes M5, M6, M9 neutralisent la trésorerie minimale (testée à part) : leurs
   calculs à la main restent inchangés.

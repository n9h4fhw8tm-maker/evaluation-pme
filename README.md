# Évaluation PME — sociétés privées belges

Outil d'évaluation de sociétés non cotées belges, à partir de leurs comptes annuels publics
(Centrale des bilans de la BNB). Il couvre tout le parcours de l'analyste : import des dépôts,
validation des valeurs, retraitements, analyse financière, choix et calcul des méthodes, synthèse,
rapport PDF, classeur Excel avec formules et sauvegarde complète du dossier.

Principes : chaque chiffre est **traçable** (fichier, code BNB, exercice, page, ou saisie de
l'analyste) ; **aucune donnée n'est inventée** (une valeur introuvable reste vide et est signalée) ;
calculs en décimal exact, arrondis seulement à l'affichage ; l'IA n'intervient jamais dans un
calcul. Référence fonctionnelle : [`SPEC.md`](SPEC.md).

## Parcours

| Étape | Ce qu'on y fait |
|---|---|
| 1. Dossier | Société, date d'évaluation, objet, profil, quote-part, nombre d'actions, secteur de référence |
| 2. Import | Dépôts XBRL / CSV CBSO (les plus fiables), PDF BNB (OCR si scanné), export Excel multi-exercices, balance PCMN, compte de résultats / bilan en PDF d'un logiciel comptable ; tableau de bord et informations manquantes (à ajouter aux questions au client) dès l'import |
| 3. Validation | Valeurs par code BNB avec leur source (surlignage dans le PDF), contrôles d'identités, corrections tracées, verrouillage par exercice |
| 4. Questionnaire client | Questions issues de l'analyse, toutes facultatives (dirigeants, locaux, frais de groupe, dépenses privées et non admises, subsides, clients, réponses libres, pièces reçues) ; les réponses alimentent les retraitements ; brouillon d'e-mail pour ce qui manque |
| 5. Retraitements | Normalisation pluriannuelle : années de référence pondérées (1/2/3 par défaut ; méthodes de multiples sur le dernier exercice normalisé ; moyenne simple proposée si l'EBITDA est stable), compte de résultats normalisé avec moyenne et valeurs retenues, bibliothèque de normalisations (dirigeant au prix du marché, non récurrents, parties liées, amortissements…), **moteur de retraitement de l'EBITDA** (règles codées, familles A à N : anomalies détectées dans les comptes publiés, au moins deux options par anomalie avec leur défendabilité, recommandation, localisation des rubriques, acceptation une à une ou en masse, pont « EBITDA publié → normalisé » par famille, questions au client), BFR normatif, dette nette ajustée |
| 6. Analyse et ratios | Tableau de bord, ratios par famille avec infobulles (formule, codes, seuils), défaillance (Ooghe-Verbaere, Altman Z'') |
| 7. Choix des méthodes | Préréglages par profil, activation, poids, justification des exclusions |
| 8. Méthodes | M1 ANC, M2 ANCC (continuité / liquidation), M3 rendement, M4 DCF, M5 comparables, M6 transactions, M7 praticiens, M8 rente de goodwill, M9 capacité de reprise (LBO), M10 dividendes, M11 valeur fiscale forfaitaire de l'art. 102 CIR 92 (fonds propres + 4 × EBITDA, avec avertissements sur ses limites) ; paramètres de marché |
| 9. Synthèse | Football field, pondération, contexte (contrôle / minoritaire) et prime / décote choisis par l'analyste, écarts entre méthodes, commentaire |
| 10. Rapport | Points à vérifier avant diffusion, **présentation client** (PowerPoint modifiable et PDF, style banque d'affaires), rapport PDF, classeur Excel, sauvegarde JSON, historique des versions |

La liste des dossiers permet la recherche, la duplication et le rechargement d'une sauvegarde.
La page **Réglages** (en-tête) enregistre les coordonnées du conseiller qui figurent sur la
présentation client ; un **nom de code** de projet peut remplacer le nom de la société (étape Dossier).

## Installation

Prérequis :

- Python 3.12 (et [uv](https://docs.astral.sh/uv/), facultatif mais plus rapide) ;
- Node.js 22 ;
- pour le rapport PDF : les bibliothèques de WeasyPrint (pango) — macOS `brew install pango`,
  Debian / Ubuntu `apt install libpango-1.0-0 libpangoft2-1.0-0` ;
- facultatif : OCR des PDF scannés (`ocrmypdf`, `tesseract` avec les langues `fra` et `nld`,
  `ghostscript`) ; LibreOffice (`soffice`) pour le test de recalcul du classeur Excel.

```bash
make install
```

Configuration facultative : copier `.env.example` en `.env` (jamais commité). Sans clé
`ANTHROPIC_API_KEY`, l'IA de secours est désactivée et l'outil fonctionne entièrement.

## Utilisation

```bash
make dev
```

Ouvrir http://localhost:5173 (l'API tourne sur http://127.0.0.1:8000). Les dossiers sont stockés
dans `backend/data/evaluation.db` (base SQLite locale, non versionnée).

Démarrage rapide : créer un dossier, télécharger 2 ou 3 dépôts CSV ou XBRL de la société sur
[consult.cbso.nbb.be](https://consult.cbso.nbb.be) (un dépôt donne l'exercice et son comparatif),
les déposer à l'étape Import, puis suivre les étapes dans l'ordre. Le taux sans risque (OLO
10 ans) n'a pas de valeur par défaut : il se saisit à l'étape Méthodes, à la date d'évaluation.

## Commandes

| Commande | Effet |
|---|---|
| `make install` | Environnement Python (`backend/.venv`) et dépendances npm |
| `make dev` | API + interface en mode développement |
| `make test` | pytest (avec couverture) + Vitest |
| `make lint` | ruff, ruff format, mypy --strict, ESLint, TypeScript |
| `make e2e` | Test Playwright de bout en bout : parcours complet sur un dossier fictif, base temporaire (navigateur : `npx playwright install chromium`, ou `PW_CHROMIUM=/chemin/chrome`) |
| `make codes` | Régénère les référentiels (codes BNB, correspondance XBRL, secteurs Damodaran) |
| `make fixtures BCE="…"` | Télécharge des dépôts publics de test et leurs JSON attendus (hors Git) |

## Paramètres et sources

Les paramètres belges (ISOC, ERP, primes, décotes, précompte, DSCR…) sont dans
`backend/config/parametres_belgique.yaml`, chacun avec sa source, sa date et la mention « à
vérifier » ; tous sont modifiables par dossier. Les bêtas et multiples sectoriels proviennent du
jeu Damodaran Europe daté (`backend/app/methodes/data/secteurs_europe.csv`). Les codes BNB sont
vérifiés sur les modèles officiels et la taxonomie XBRL (`docs/CODES_BNB_A_VERIFIER.md`).

## Architecture

- `backend/` — Python, FastAPI, Pydantic, SQLite. Cœur de calcul pur (`ratios/`, `methodes/`,
  `retraitements/`, `synthese/`) sans dépendance à l'API ni à la base ; méthodes en plugins
  (`@register`) ; extraction dans `extraction/` ; rapports dans `rapport/`.
- `frontend/` — React, TypeScript, Vite, Tailwind, TanStack Query. L'interface ne fait aucun
  calcul financier : elle affiche et formate (format belge `1.234.567,89 €`, dates `JJ/MM/AAAA`).
- `tools/` — génération des référentiels et des données de test.
- `docs/` — plan d'architecture et décisions de chaque phase.

Conventions de développement : [`CLAUDE.md`](CLAUDE.md).

## Limites de la version 1

- Exercices clôturés avant 2020 (ancien schéma comptable) : importés et signalés, hors analyse.
- Dépôts XBRL de l'ancienne taxonomie « pfs » (avant 2022) : utiliser le CSV ou le PDF.
- PDF : les tableaux multi-colonnes (bilan social, certaines annexes) ne sont pas lus.
- Comparables cotés et transactions (M5, M6) : à saisir ou importer en CSV, pas de base intégrée.
- Interface en français ; la structure de traduction existe (`frontend/src/i18n/fr.ts`) mais une
  partie des textes reste dans les écrans : à centraliser avant une version NL / EN.
- Les valeurs par défaut des paramètres de marché sont à confirmer à chaque date d'évaluation.

## Confidentialité

Les comptes, dossiers et fichiers importés restent sur la machine (`backend/data/`, `fixtures/`,
tous deux exclus de Git). Aucun appel externe n'est fait sans clé d'API configurée.

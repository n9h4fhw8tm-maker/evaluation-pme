# CLAUDE.md — Outil d'évaluation de sociétés privées belges

> À lire au début de chaque session, avec `SPEC.md` (référence fonctionnelle).
> Ce fichier contient les conventions, commandes, décisions d'architecture et points ouverts.

## État du projet

| Phase | Statut |
|---|---|
| 0 — Spec, CLAUDE.md, plan, codes BNB, questions | Validée |
| 1 — Squelette, modèle de données, YAML, Makefile | Validée |
| 2 — Extraction XBRL/CSV/Excel/PDF/OCR/IA, import, écran de validation | Validée |
| 3 — Contrôles, retraitements, ratios (infobulles), balance PCMN | Validée |
| 4 — Moteur de méthodes, sélection, préréglages, M1 à M4 | Validée |
| 5 — Méthodes M5 à M10 | Validée |
| 6 — Synthèse, rapport PDF, exports Excel et JSON | Validée |
| 7 — Finitions UX, README, test Playwright de bout en bout | Validée |
| 8 — Présentation client (PowerPoint natif + PDF), réglages émetteur, nom de code | Validée |
| 9 — Normalisation pluriannuelle, bibliothèque, page Retraitements, repères wallons | Validée |
| 10 — Alertes de normalisation (quality of earnings, note IRE-ITAA), décisions | Validée |
| 11 — Valeur fiscale forfaitaire art. 102 CIR 92 (M11) et ses avertissements | Validée |
| 12 — Moteur de retraitement de l'EBITDA (familles A à N, options, décisions, pont) | Validée |
| 13 — Questionnaire client (non contraignant) et brouillon d'e-mail | Validée |
| 14 — Comptes de logiciel comptable en PDF, informations manquantes à l'import | Validée |
| 15 — Passage valeur d'entreprise → titres (trésorerie minimale, dettes assimilées), sensibilité | Validée |
| 16 — Paramètres de marché en un clic, patrimoine important (détection, préréglage), preuve M2 | Validée |
| 17 — Valeur de marché de l'immobilier et du mobilier (M2), demande au client, cahiers de mission | Validée |

Livrables de la phase 0 :
- `docs/PLAN_ARCHITECTURE.md` — plan d'architecture détaillé
- `docs/CODES_BNB_A_VERIFIER.md` — référentiel des codes BNB vérifié (modèles officiels + fixtures)
- `docs/QUESTIONS_PHASE0.md` — questions métier et techniques bloquantes
- `docs/PHASE3_DECISIONS.md` — agrégats, contrôles CSA, pont normatif, ratios, OV82, balance PCMN
- `docs/PHASE4_DECISIONS.md` — moteur, préréglages, M1 à M4, référentiel sectoriel, hypothèses
- `docs/PHASE5_DECISIONS.md` — M5 à M10, import CSV, compléments du moteur, hypothèses
- `docs/PHASE6_DECISIONS.md` — synthèse, rapport PDF, Excel avec formules, sauvegarde JSON
- `docs/PHASE7_DECISIONS.md` — versions, tableau de bord, finitions, test de bout en bout
- `docs/PHASE8_DECISIONS.md` — présentation client (contenu, rendus PowerPoint et PDF, charte)
- `docs/PHASE9_DECISIONS.md` — normalisation pluriannuelle, bibliothèque, base des méthodes
- `docs/PHASE10_DECISIONS.md` — alertes de normalisation, couverture des documents QoE et IRE-ITAA
- `docs/PHASE11_DECISIONS.md` — méthode M11 (art. 102 CIR 92), règle légale, avertissements, hypothèses
- `docs/PHASE12_DECISIONS.md` — moteur de retraitement de l'EBITDA (processus OPTIVY), seuils, hypothèses
- `docs/PHASE13_DECISIONS.md` — questionnaire client, effet des réponses sur les règles, brouillon d'e-mail
- `docs/PHASE14_DECISIONS.md` — PDF de logiciel comptable, état non fourni = inconnu, informations manquantes
- `docs/PHASE15_DECISIONS.md` — trésorerie minimale, dettes assimilées proposées, sensibilité
- `docs/PHASE16_DECISIONS.md` — paramètres de marché téléchargés, patrimoine important, preuve M2
- `docs/PHASE17_DECISIONS.md` — cahiers de mission d'expertise (normes EVS / IVS, contrôle à la réception)
- `README.md` — présentation, installation, utilisation, limites de la V1

**Règle de phase** : une phase = un arrêt. À la fin de chaque phase : tests verts, commit, résumé
(fait / reste / hypothèses prises / questions), puis attente de validation. Ne rien coder d'une phase
non validée.

## Règles non négociables (rappel de SPEC §2 et §16)

1. **Traçabilité** : toute valeur porte sa source (fichier, code BNB, exercice, page, bbox) ou le statut
   `saisi` / `hypothese`. Toute valeur calculée porte ses étapes (formule + entrées).
2. **Zéro donnée inventée** : un champ introuvable reste `None` et génère un signalement. Jamais de
   valeur par défaut silencieuse pour une donnée comptable.
3. **`Decimal` uniquement** pour les montants et les taux, dans tout le backend. Jamais de `float`
   (ruff + un test d'architecture l'interdisent dans `ratios/`, `methodes/`, `retraitements/`,
   `synthese/`). Arrondi uniquement à l'affichage et à l'export.
4. **Codes BNB** : jamais inventés. Un code non vérifié sur une fixture ou sur la taxonomie BNB porte
   `TODO-VERIFIER` dans `mapping_codes.py` et son test est `@pytest.mark.skip(reason="TODO-VERIFIER")`.
5. **Extraction par code de rubrique**, jamais par libellé.
6. **LLM** : uniquement pour l'extraction de secours et la rédaction de commentaires. Jamais dans un
   calcul. Clé absente → fonction désactivée proprement.
7. **Ambiguïté métier** → question à l'utilisateur, pas d'hypothèse cachée. Toute hypothèse prise est
   listée dans le résumé de fin de phase et dans « Points ouverts » ci-dessous.
8. Ne jamais commiter `.env` ni `fixtures/` (données confidentielles) — voir `.gitignore`.

## Conventions de code

- **Langue** : vocabulaire métier en français dans le code (`dossier`, `exercice`, `retraitement`,
  `actif_net_corrige`), termes techniques génériques en anglais (`registry`, `router`, `schema`).
  Sans accents dans les identifiants. Interface en français, chaînes centralisées (prêt pour NL/EN).
- **Docstrings obligatoires** pour chaque ratio et chaque méthode : formule, codes BNB utilisés,
  interprétation, seuil de référence, source.
- **Montants côté API** : sérialisés en **chaîne** (`"1234567.89"`), jamais en nombre JSON. Le
  frontend ne fait aucun calcul financier ; il formate (format belge `1.234.567,89 €`, dates
  `JJ/MM/AAAA`). Conversion en `number` tolérée uniquement pour tracer les graphiques.
- **Calculs purs** : `ratios/`, `methodes/`, `retraitements/`, `synthese/` ne dépendent ni de FastAPI
  ni de la base. Entrée = objets Pydantic, sortie = objets Pydantic. Déterministes.
- Python 3.12 (compatibilité stricte ; le conteneur dispose de 3.13), typage complet, `mypy --strict`
  sur le backend, `ruff` (règles E, F, I, B, UP, N, S, PL, plus interdiction de `float`).
- Charte Optivy : marque #3EB8EB (décor uniquement, contraste 2,3:1), primaire #14526C pour le
  texte et les boutons ; jetons dans `frontend/src/index.css`, logo dans `frontend/public/`.
- Frontend : TypeScript strict, composants shadcn/ui, appels API centralisés dans `src/api/` via
  TanStack Query, formulaires react-hook-form + zod.

## Commandes

```
make install  # venv Python 3.12 (backend/.venv, via uv si présent) + npm install
make dev      # API http://127.0.0.1:8000 (uvicorn --reload) + interface http://localhost:5173
make test     # pytest (avec couverture) + vitest
make lint     # ruff + ruff format --check + mypy --strict + eslint + tsc --noEmit
make codes    # régénère les référentiels de backend/app/extraction/data/ (déterministe)
make fixtures BCE="0442663260 …"  # télécharge des dépôts publics CBSO + JSON attendus
make e2e      # playwright : parcours complet (ports 8010 / 5180, base temporaire)
```

Structure : `backend/app/{core,models,extraction,controles,retraitements,ratios,methodes,synthese,
rapport,services,api}` ; `frontend/src/{api,lib,i18n,components,pages}`. L'interface appelle `/api`
(proxy Vite vers le port 8000). Base SQLite : `backend/data/evaluation.db` (ignorée par Git).

Extraction (`backend/app/extraction/`) : `pipeline.extraire()` détecte le format puis appelle
`xbrl.py` / `csv_bnb.py` / `excel_export.py` / `pdf_bnb.py` (+ `ocr.py`, `llm_fallback.py`), contrôle
les identités (`controles/identites.py`) et renvoie un `ResultatExtraction`. L'import en base et la
fusion des exercices sont dans `services/import_depots.py` (rangs de fiabilité, lignes manuelles
jamais écrasées, rapprochement des comparatifs).

Données de référence versionnées (`backend/app/extraction/data/`, générées par `make codes`) :
`codes_bnb.csv` (codes des modèles), `xbrl_mapping.csv` (concept + dimensions → code, depuis les
tables de rendu de la taxonomie), `formes_juridiques.csv`. `pcmn_mapping.csv` (préfixe de compte
PCMN → rubrique abrégée, sens, statut VERIFIE / A_VERIFIER) est maintenu à la main
(`balance_pcmn.py`, référence `reference/pcmn/`).

Analyse (phase 3, calculs purs) : `core/comptes.py` (`ComptesExercice` : règle « rubrique non
publiée », annualisation, `Calcul` tracé) → `ratios/agregats.py` → `controles/legaux.py`,
`retraitements/normalisation.py` (pont normatif), `ratios/definitions.py` (décorateur `@ratio`,
docstring obligatoire, un test calculé à la main par ratio), `ratios/defaillance.py` ;
`ratios/analyse.analyser()` assemble le tout pour `GET /api/dossiers/{id}/analyse`.
Méthodes (phase 4) : `methodes/moteur.py` (`evaluation_dossier` : catalogue, configuration enregistrée
ou proposée, résultats, garde-fous) ; plugins `m1_anc.py` … `m4_dcf.py` (`@register`, classe
`Parametres`, `calculer(ctx, params, deps, resultat)`, étapes via `resultat.etape(...)` avec `unite`
et `codes={…}` pour les entrées nommées par code BNB) ; `cout_capital.py` (k, Hamada, Ke, WACC) ;
`secteurs.py` (référentiel Damodaran). API : `GET /dossiers/{id}/evaluation`,
`PUT /dossiers/{id}/methodes`, `POST /dossiers/{id}/methodes/prereglage`,
`GET /referentiel/secteurs`, `POST /methodes/{M5|M6}/import-csv`. Écrans « Choix des méthodes » et
« Méthodes » (éditeurs M2 à M10 ; `EditeurSimple` pour les paramètres scalaires ; section
« Méthodes inactives — paramètres »). Phase 5 : `m5_comparables.py`, `m6_transactions.py`
(`multiples.py` : quartiles, cible, pont), `m7_praticiens.py`, `m8_rente_goodwill.py`,
`m9_lbo.py`, `m10_ddm.py`, `import_csv.py`. Prérequis portant sur les paramètres :
méthode `verifier_parametres(params)` (facultative) ; sélections anciennes complétées
(`completer_configs`) ; bornes basse/haute toujours ordonnées par le moteur.
Synthèse et exports (phase 6) : `synthese/dossier.evaluer_dossier()` (point d'entrée commun écran /
PDF / Excel) → `synthese/calcul.py` (contexte, facteurs, pondération, écarts) et
`synthese/commentaire.py` (trame, LLM facultatif) ; `rapport/pdf.py` + `templates/` (WeasyPrint,
Jinja2), `rapport/graphique.py` (football field SVG), `rapport/excel.py` + `core/expr.py`
(formules traduites et vérifiées), `services/json_io.py` (sauvegarde / rechargement). API :
`/dossiers/{id}/synthese`, `/dossiers/{id}/export.{pdf,xlsx,json}`, `POST /dossiers/import-json`.
Versions (phase 7) : `services/versions.py` (instantané = sauvegarde JSON sans fichiers + résumé ;
restauration en place après instantané de l'état courant ; version automatique au rapport PDF),
API `/dossiers/{id}/versions`. Tableau de bord : `components/TableauDeBord.tsx`. Invalidation des
données dérivées après toute modification : `frontend/src/api/recalcul.ts`.
Présentation client (phase 8) : `presentation/contenu.construire()` (modèle indépendant du format,
mêmes chiffres que `evaluer_dossier`) → `pptx_rendu.py` (python-pptx, graphiques natifs ; seule
conversion en nombres binaires, pour les données de graphique) et `pdf_rendu.py` + `templates/`
(WeasyPrint, SVG en Decimal via `svg.py`, géométrie commune `charte.py`). API
`/dossiers/{id}/presentation.{pptx,pdf}`, `/reglages/emetteur` (table `reglage`). Nom de code :
`Contexte.nom_code`. Bases existantes : colonnes ajoutées au démarrage (`ajouter_colonnes_manquantes`).
Normalisation pluriannuelle (phase 9) : `retraitements/moyenne.normalisation_retenue()` (poids des
années de référence, défaut 1/2/3 ; `base_multiples` = dernier exercice normalisé pour M5, M6, M9 ; base recommandée `recommandation`, valeurs fixées, agrégats dérivés recalculés) →
`Analyse.normalisation` ; `methodes/communs.agregat_normatif(ctx, cle)` = valeur de référence des
méthodes selon `Dossier.normalisation.base_evaluation` (défaut moyenne pondérée) ;
`retraitements/bibliotheque.py` (modèles usuels) ; `methodes/marche_wallon.py` (Wallonie Entreprendre
2024). API `PUT /dossiers/{id}/normalisation`, `/referentiel/normalisations`,
`/referentiel/marche-wallon`. Écran : `components/retraitements/*`.
Alertes de normalisation (phase 10) : `retraitements/detection.detecter_pistes()` (anomalies chiffrées
sur les années de référence, points de contrôle, statut « à traiter / retraitée / écartée /
vérifiée ») → `Analyse.pistes` ; `Retraitement.piste|origine|piece_justificative` ;
`Dossier.decisions_pistes` ; API `PUT|DELETE /dossiers/{id}/pistes/{piste}` ; seuils
`seuil_piste_*` du YAML ; écran `components/retraitements/AlertesNormalisation.tsx` ; gardes IRE-ITAA
dans `synthese/calcul._gardes_ire_itaa` et la valeur liquidative.
Valeur fiscale forfaitaire (phase 11) : `methodes/m11_forfait_art102.py` (famille « fiscale » :
fonds propres 10/15 + 4 × EBITDA publié du dernier exercice clôturé avant le 01/01/2026, non
annualisé ni normalisé ; plus élevée des valeurs transaction 2025 / formule contractuelle /
forfait ; `diagnostiquer()` = avertissements « limites de la formule ») ; pas de prime / décote
de contexte (`SANS_PRIME_CONTROLE`), alerte moteur `valeur_fiscale_ponderee` ; carte « Limites
de la formule » dans `ChoixMethodes.tsx`, éditeur `EditeurM11`.
Moteur de retraitement de l'EBITDA (phase 12, règles codées, aucune IA) : `retraitements/qoe_modele.py`
(familles, options A à D, `Seuils` `seuil_qoe_*`), `detection.py` (règles par famille, P3, P5,
recommandation, localisation des rubriques, questions, recherches suggérées),
`qoe_synthese.py` (contrôles N, revue, pont par famille, alertes P10) → `Analyse.pistes` et
`Analyse.qoe` ; `services/pistes.py` (acceptation d'une option ou en masse, réouverture) ; API
`POST /dossiers/{id}/pistes/{piste}/accepter`, `POST /dossiers/{id}/pistes/accepter-recommandations` ;
`Retraitement.option`, `DecisionPiste.option` ; `Contexte.base_valeur|convention_multiples|
traitement_immobilier`. Écran : `components/retraitements/{AlertesNormalisation,MoteurQoE,
ResumeRetraitements}.tsx`, libellés `lib/qoe.ts`.
Immeuble du dirigeant (complément du 09/12/2026) : `models/immeuble.py` → `Dossier.immeuble_dirigeant`
(colonne JSON) ; `synthese/immeuble.py` (expertise et/ou capitalisation du loyer de marché,
ensemble cédé = titres + immeuble) → `EvaluationComplete.immeuble|ensemble` ; famille C utilise le
loyer de marché de l'immeuble ; API `GET|PUT /dossiers/{id}/immeuble-dirigeant` ; carte
`components/ImmeubleDirigeant.tsx` (écran Synthèse) ; rapport PDF section 7.
Questionnaire client (phase 13, non contraignant) : `models/questionnaire.py` → `Dossier.questionnaire`
(colonne JSON) ; réponses utilisées par `detection.py` (familles A, C, E, F, H, L ; une réponse
sans pièce = déclaration, défendabilité C au mieux ; `marquer_reponse`) ; brouillon d'e-mail
`services/courriel.py` ; API `GET|PUT /dossiers/{id}/questionnaire`,
`GET /dossiers/{id}/questionnaire/courriel` ; étape « Questionnaire client »
(`pages/dossier/Questionnaire.tsx`, `api/questionnaire.ts`).
Comptes de logiciel comptable (phase 14) : `extraction/pdf_comptable.py` (format `pdf_comptable`,
source `document_comptable` ; comptes PCMN → rubriques, ancien schéma 76/66 converti en 76A/66A,
contrôles 9901/9903/9904/9905, rang 20 comme la balance) ; `import_depots._rattacher_annee` /
`_ecarts_sources` ; `ComptesExercice.a_bilan|a_resultats` (état non fourni = rubriques inconnues) ;
`retraitements/donnees_manquantes.py` → `Analyse.donnees_manquantes` ; suppression d'un fichier
importé `import_depots.supprimer_import` (exercices reconstitués par réimport des fichiers
restants, lignes manuelles conservées ; API `DELETE /dossiers/{id}/imports/{fichier}`) ; `Questionnaire.demandes_comptables`
(API `PUT /dossiers/{id}/questionnaire/demandes-comptables`) ; écran `components/DonneesManquantes.tsx`.
PDF fictif de test : `backend/tests/pdf_comptable_fictif.py`.
Pont valeur d'entreprise → titres (phase 15) : `retraitements/normalisation.tresorerie_minimale()` et
`propositions_pont()` → `SyntheseNormative.tresorerie_minimale|propositions_pont`, dette nette ajustée =
DFN + trésorerie minimale + dettes assimilées ; `Dossier.pont_titres` (`ParametresPont`, colonne JSON),
API `PUT /dossiers/{id}/pont-titres`, carte `components/retraitements/PontTitres.tsx`.
Sensibilité : `synthese/sensibilite.sensibilite()` (un paramètre à la fois), API
`GET /dossiers/{id}/sensibilite`, carte `components/SensibiliteValeur.tsx`, rapport PDF section 7.
Test des méthodes : `tests/unit/test_methodes.ctx_de(jours_tresorerie=0)` neutralise la trésorerie minimale.
Paramètres de marché (phase 16) : `services/marche.py` (BCE : OLO, coût du crédit ; Damodaran : ERP ;
lecture pure + `telecharger_http`, remplaçable par `app.state.telecharger_marche` dans les tests),
API `GET /dossiers/{id}/parametres-marche`, `POST …/parametres-marche/appliquer` (hypothèses du
dossier sourcées) ; taux légaux « à vérifier » avec lien officiel ; carte
`components/methodes/MiseAJourMarche.tsx`. Patrimoine important : `retraitements/patrimoine.py` →
`Analyse.patrimoine`, préréglage `patrimonial`, bandeau `components/ProfilPatrimonial.tsx` ;
8199 / 8329 reconstitués des comptes 22 à 27 (bilan PDF) ; annexe inconnue sans dépôt BNB
(`ComptesExercice.depot_publie`). M2 : `PosteActif.preuve`, alerte `preuve_reevaluations`.
Valeur de marché (phase 17) : `methodes/valeurs_marche.py` (lignes 22 à 27, `appliquer` → postes de
toutes les instances M2), API `GET|PUT /dossiers/{id}/valeurs-marche`, carte
`components/methodes/ValeursMarche.tsx` ; `ProfilPatrimonial.methode_patrimoniale_retenue` ; demandes
`comptes_expertise_{immobiliere,mobilier}` ; alerte M2 `valeurs_marche`. Cahiers de mission : `rapport/mission_expertise.py` (`construire_mission` pur,
`generer_docx` avec python-docx), API `GET /dossiers/{id}/mission-expertise-{immobilier|mobilier}.docx`,
liens `components/MissionExpertise.tsx`.
Accueil : archivage (`DossierDB.archive_le`, `POST /dossiers/{id}/archiver|desarchiver`, liste
`GET /dossiers?archives=true`, `GET /dossiers/archives/nombre`, bouton « Archives » de
`pages/DossiersListe.tsx`) et suppression définitive (`DELETE /dossiers/{id}`, confirmation).
Test de bout en bout : `frontend/e2e/parcours.spec.ts`, `frontend/playwright.config.ts` ; données
fictives `frontend/e2e/donnees/` régénérées par `backend/.venv/bin/python tools/generer_donnees_e2e.py`.
Fixtures d'interface : `frontend/src/test-fixtures/{analyse,evaluation,synthese}.json`, régénérées par
`backend/.venv/bin/python tools/generer_analyse_frontend.py` après un changement du modèle `Analyse`.

Fixtures (hors Git) : `fixtures/raw/` (fichiers fournis), `fixtures/cbso/<bce>/<ref>.{pdf,xbrl,csv,json}`
(dépôts publics téléchargés), `fixtures/attendus/` (JSON générés depuis les CSV officiels),
`fixtures/synthetiques/` (PDF scanné de test). Les tests unitaires utilisent `tests/synthetiques.py`
(données fictives) et tournent sans fixtures.

Dépendances facultatives : OCR = paquet `ocrmypdf` + `tesseract` (langues fra, nld) + ghostscript
(sinon l'OCR est désactivé proprement) ; IA de secours = `ANTHROPIC_API_KEY` dans `.env`
(modèle `MODELE_LLM`, défaut `claude-opus-5-5`).

Pièges connus :
- `.gitignore` : n'ignorer que `/backend/data/` (la base), jamais `data/` (cela excluait les
  référentiels de `app/extraction/data/` au commit de la phase 1).
- Base SQLite : pas d'Alembic ; les colonnes **ajoutées** sont créées au démarrage
  (`ajouter_colonnes_manquantes`) ; un renommage ou une suppression exigerait une vraie migration.
- `Exercice.schema_comptes` (et non `schema`, qui masque un attribut Pydantic).
- Vitest : `globals: true` requis pour le nettoyage automatique de Testing Library.
- Les montants d'entrée API doivent être des chaînes : un nombre JSON renvoie 422 « float interdit ».
- Méthodes : les paramètres stockés sont complétés par les défauts (champs ajoutés) ; un
  `MethodeConfig.parametres` vide = paramètres par défaut de l'instance.
- Rapport PDF : WeasyPrint a besoin de pango (et des polices Inter) ; avertissement HarfBuzz-Subset
  sans conséquence. Test de recalcul Excel : LibreOffice (`soffice`), ignoré s'il est absent.
- E2E : Vitest n'inclut que `src/**/*.test.*` (sinon il lancerait `e2e/*.spec.ts`) ; Playwright
  1.63 (même version que le navigateur préinstallé du conteneur). Un formulaire doit se réaligner
  sur la réponse de l'API après enregistrement (le backend normalise : espaces, décimales).
- Taux et poids exposés par l'API : toujours typés `Taux` / `Montant` (sérialisation `format(v, "f")`),
  jamais `Decimal` brut (« 0E+1 » fait planter le formatage de l'interface).
- Infobulles : rendues dans un portail en position fixe (sinon rognées par les tableaux
  `overflow-x-auto`). Recharts exige `ResizeObserver` : doublure dans `src/test-setup.ts`.

## Décisions d'architecture (détail dans docs/PLAN_ARCHITECTURE.md)

- D1 — Cœur de calcul pur Python, API FastAPI mince par-dessus.
- D2 — Type `Montant` = `Decimal` ; type `ValeurTracee` = valeur + source + statut + confiance.
- D3 — Chaque calcul produit des `Etape` (libellé, formule lisible, entrées référencées, résultat) :
  sert à l'écran, au rapport PDF et à l'export Excel.
- D4 — Méthodes = plugins découverts automatiquement dans `methodes/` (décorateur `@register`),
  dépendances résolues par tri topologique.
- D5 — Stockage SQLite : tables normalisées pour les lignes BNB (traçabilité), JSON validé par
  Pydantic pour les paramètres de méthode (variables d'un plugin à l'autre), instantanés JSON pour
  les versions.
- D6 — Recalcul complet du dossier à chaque modification (calcul en mémoire, < 200 ms visé), pas de
  cache incrémental en V1.
- D7 — Visualisation PDF : pages rendues en PNG côté backend (PyMuPDF), surlignage par bbox côté
  frontend. Même mécanique pour PDF natif et PDF océrisé.
- D8 — Paramètres Belgique dans `config/parametres_belgique.yaml` : valeur, source, date,
  `a_verifier: true`. Surcharges par dossier historisées.

## Références BNB (dans `reference/bnb/`, documents publics)

- Modèles officiels 2020+ (PDF) et `codes_modeles.csv` (liste extraite par `tools/extraire_codes_modeles.py`)
- Liste des modèles CBSO (m02/m82 complet, m01/m81 abrégé, m07/m87 micro)
- Taxonomie XBRL 26.0.15 (zip, ~60 Mo, non versionnée)
- Référentiel commenté : `docs/CODES_BNB_A_VERIFIER.md`

## Faits métier vérifiés (ne pas re-déduire)

- Total des actifs immobilisés = **21/28** (20/28 n'existe pas en 2020+).
- 9900 (abrégé/micro) **inclut 76A**. 70 et 60/61 y sont facultatifs.
- 17/49 = 17 + 42/48 + **492/3**.
- 9901 = 9900 − 62 − 630 − 631/4 − 635/8 − 640/8 + 649 − 66A.
- Abrégé/micro : 172/3 et 174/0 (pas 172, 173, 174). 650 : complet uniquement. 9087 : pas en micro.
- SRL/SC : apport 110 (disponible) / 111 (indisponible) ; sociétés à capital : 10, 100, 101, 11.
- Codes suffixés `P` (CSV CBSO) = exercice précédent, publiés dans le dépôt de l'exercice ; `14P` est en
  plus une rubrique à part entière (affectations, deux colonnes).
- XBRL CBSO = dimensionnel : (métrique, dimensions) → code via `xbrl_mapping.csv` ; dim:prd m1 = N,
  m2 = N-1 ; sans dim:prd, période par les dates du contexte. Taxonomies 22.x : repli sur 23.0
  (validé). Ancienne taxonomie « pfs » (dépôts < 2022) : non prise en charge → PDF ou CSV.
- PDF BNB : montants arrondis à l'euro (precision = 1) ; tableaux multi-colonnes (bilan social,
  6.7.1, 6.13) non lus en PDF.
- Un même exercice peut avoir un dépôt initial et un rectificatif (BRAUNS 2024 : +1.000.000 € en 41
  et 14) : seul le CSV l'indique (« Correction flag ») ; le XBRL ne le dit pas.
- Comparatifs parfois republiés en euros entiers : tolérance d'arrondi par identité si tous ses
  montants sont entiers.
- Exercices < 2020 : ancien schéma (76/66 exceptionnels hors de 9903) → hors périmètre V1.
- Code 19 (avance aux associés) est **déduit** des capitaux propres : 10/15 = 10/11 + 12 + 13 + 14 + 15 − 19.
- Rubrique non publiée : code du bilan / résultats absent = 0 ; 70, 60/61, 60, 61 en abrégé/micro
  absents = inconnus ; code d'annexe absent = 0 sauf exercice issu d'un comparatif.
- BFR : référence = médiane des BFR en jours d'activité ; exercice anormal si écart relatif >
  `seuil_anomalie_bfr` ; dernier exercice anormal → BFR normatif à saisir (pas de valeur calculée).
- ΔCP = 9904 − 694/7 + 794 + Δ10/11 + Δ12 + Δ15 − Δ19 (à 1 € près) : vérifié sur tous les dépôts réels.
- Défaillance : Ooghe-Verbaere 1982 (Vlerick WP 2005/22, annexe 6 ; seuils 0,1904 / 0,3939) ;
  Ooghe-Joos-De Vos inutilisable (coefficients sous licence Graydon). Altman Z'' : zones à vérifier.
- Export Excel multi-exercices : « Date de dépôt » 1970-01-01 = valeur inconnue (à traiter comme absente) ;
  lignes 76 et 66 = rubriques de l'annexe « Résultats » (non récurrents), présentes en abrégé ;
  ligne « Marge brute » sans code = 9900.

## Points ouverts

Voir `docs/QUESTIONS_PHASE0.md`. Principaux :
- GitHub : https://github.com/n9h4fhw8tm-maker/evaluation-pme (branche `main`, poussée à chaque phase).
- Balance PCMN : prise en charge (phase 3), à valider sur un export réel de logiciel comptable.
- Seuil d'anomalie du BFR : 25 % validé par l'utilisateur (`seuil_anomalie_bfr`).
- Restauration d'une version en place (après instantané de l'état courant) : validée.
- OLO 10 ans : aucune valeur par défaut, à saisir par dossier (M3, M4 indisponibles sans elle).
- Hypothèses de la phase 4 (défauts M2, fourchette M3, Kd prérempli…) : docs/PHASE4_DECISIONS.md.
  Validé : poids égaux des exercices dans M3 ; scénarios DCF à ± 2 points ; secteur choisi à la main.
- Hypothèses de la phase 5 (décote de taille 0 %, M8 r = OLO / k = taux M3, M9 flux moyen,
  M10 dividende brut) : docs/PHASE5_DECISIONS.md.
- Phase 6, décidé : contexte et prime / décote par méthode saisis par l'analyste (proposition
  « à confirmer » sinon) ; M9 apport à saisir ; M10 net de précompte par défaut, signalé par « * »
  (`MethodResult.renvoi`) ; M5 décote de taille saisie. Détail : docs/PHASE6_DECISIONS.md.
- Origine de l'export Excel multi-exercices (Q16).
- Phase 9, décidé : base des méthodes = moyenne pondérée des années de référence (défaut).
  Révisé le 09/12/2026 : poids par défaut 1/2/3 ; méthodes de multiples (M5, M6, M9) sur
  l'EBITDA normalisé du dernier exercice (`base_multiples`) ; 5 exercices recommandés (3
  minimum) ; moyenne simple recommandée si l'EBITDA est stable (`seuil_stabilite_ebitda` 10 %,
  à vérifier) — docs/PHASE9_DECISIONS.md, révision du 09/12/2026.
- Phase 10, décidé : seuils de détection validés (docs/PHASE10_DECISIONS.md §6).
- Phase 11, décidé : valeur forfaitaire de l'art. 102 CIR 92 **intégrée** (M11, loi du
  6 avril 2026, demande du 07/12/2026, remplace la décision du 01/12/2026). Hypothèses validées le
  07/12/2026 : fonds propres = 10/15 ; EBITDA comptable comme approximation de l'EBITDA de
  l'art. 275⁹ (saisie possible) ; seuil patrimonial 50 % (docs/PHASE11_DECISIONS.md §4).
- Phase 12, décidé : moteur en règles codées, sans IA (07/12/2026). Hypothèses validées :
  production immobilisée 5 % ; CA dans la matérialité seulement s'il est publié ; alerte P10 en
  valeurs absolues ; test P3 non concluant avec moins de 3 exercices (vérifié en ligne) ;
  695 / 696 « à valider » (docs/PHASE12_DECISIONS.md §6). Paramètres `a_verifier` : taux ONSS 25 %, rémunération
  minimale ISOC 45.000 € / 51.000 € (loi du 15/07/2026, texte à vérifier).
- Phase 13, décidé (hypothèses validées le 07/12/2026) : aucun nom demandé ; coût de marché d'un
  dirigeant = brut × temps × (1 + ONSS) quel que soit son statut ; actionnaire passif : coût nul ;
  frais de groupe sans service : prix nul ; concentration clients ≥ 50 % ; subsides mixtes =
  information requise (docs/PHASE13_DECISIONS.md §4).
- Phase 14, validé le 09/12/2026 : sous-rubriques mixtes de l'ancien schéma → exploitation ;
  73 → 74 ; année seule → exercice civil ou rattachement ; un dépôt BNB l'emporte toujours ;
  seuils 3 exercices / 12 mois. Bilan PDF vérifié sur des bilans réels ; validé : reclassements
  sur solde net (40, 44, 54/58), 48 débiteur → 41, compte d'attente 499 non importé.
- Phase 15, validé le 09/12/2026 (docs/PHASE15_DECISIONS.md §3) : trésorerie minimale 18 jours de
  charges décaissées (≈ 5 %) ; impôts dus = min(450/3 ; 67/77) ; montants à saisir pour pécules, comptes
  courants, fiscalité latente ; pas de sensibilité.
- Phase 16, hypothèses validées le 09/12/2026 (docs/PHASE16_DECISIONS.md §5) : ERP = marché mature Damodaran
  (prime pays non ajoutée) ; OLO et crédit au mois de la date d'évaluation ; crédit BCE par défaut
  de M9 / Kd de M4 ; seuil d'amortissement 70 % ; préréglage patrimonial M2 100 %.
- Phase 17, hypothèses validées le 09/12/2026 (docs/PHASE17_DECISIONS.md §3) : M2 retenue = poids > 0 ; Word modifiable ; 3 derniers
  exercices ; qualifications attendues des experts.
- Confidentialité : le dépôt GitHub est public ; ne jamais y citer un rapport ou un dossier client
  (noms, montants) — exemples génériques uniquement. Les valeurs des dossiers changent par rapport à la phase 8.
- Phase 8 : texte d'avertissement de la présentation à faire valider juridiquement ; logo haute
  définition souhaitable (fichier actuel 132 × 175 px).

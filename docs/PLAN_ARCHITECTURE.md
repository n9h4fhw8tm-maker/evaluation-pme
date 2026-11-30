# Plan d'architecture détaillé — Phase 0

> Statut : **proposition, en attente de validation**. Rien n'est codé.
> Référence fonctionnelle : `SPEC.md`. Conventions : `CLAUDE.md`.

---

## 1. Vue d'ensemble

```
            ┌──────────────────────── Frontend React/TS ────────────────────────┐
            │ Dossier → Import → Validation → Retraitements → Ratios → Choix    │
            │ méthodes → Méthodes (onglets) → Synthèse → Rapport                │
            └──────────────┬─────────────────────────────────────────────────────┘
                           │ JSON (montants en chaînes)
            ┌──────────────▼──────────────── API FastAPI (mince) ────────────────┐
            │ /dossiers  /imports  /exercices  /retraitements  /hypotheses      │
            │ /methodes  /calcul  /versions  /exports                           │
            └──────┬────────────────────────────┬────────────────────────────────┘
                   │                            │
   ┌───────────────▼─────────────┐   ┌──────────▼────────────────────────────────┐
   │ Extraction (I/O)            │   │ Cœur de calcul PUR (Decimal, déterministe) │
   │ xbrl · csv · pdf · ocr ·    │   │ controles → retraitements → ratios →       │
   │ llm_fallback · mapping_codes│   │ methodes (plugins) → synthese              │
   └───────────────┬─────────────┘   └──────────┬────────────────────────────────┘
                   │                            │
            ┌──────▼────────────────────────────▼──────┐   ┌──────────────────────┐
            │ Persistance SQLModel / SQLite            │   │ Rapport PDF / Excel / │
            │ + config/parametres_belgique.yaml        │   │ JSON                  │
            └──────────────────────────────────────────┘   └──────────────────────┘
```

Principe central : **le cœur de calcul est une fonction pure**
`evaluer(dossier: DossierInput, params: Hypotheses) -> ResultatsDossier`.
L'API charge le dossier, appelle le cœur, renvoie le résultat. Aucun état caché.

---

## 2. Arborescence détaillée

```
backend/
  app/
    main.py                     # création app FastAPI, CORS dev, montage des routers
    settings.py                 # pydantic-settings : DB_URL, ANTHROPIC_API_KEY (optionnelle), chemins
    core/
      decimal_utils.py          # contexte Decimal (prec=34), D("..."), division sûre, moyennes pondérées
      types.py                  # Montant, Taux, ValeurTracee, Source, Statut, Confiance, Etape, Alerte
      erreurs.py                # DonneeManquante, PrerequisNonRempli…
    models/
      db.py                     # tables SQLModel (voir §3)
      dossier.py                # schémas Pydantic métier (DossierInput, Exercice, Ligne…)
      resultats.py              # ResultatsDossier, MethodResult, RatioResult, Synthese
    extraction/
      mapping_codes.py          # référentiel des codes BNB : code, libellé FR/NL, section, parent,
                                #   schémas où il existe, signe, statut_verification (VERIFIE | TODO-VERIFIER)
      detection.py              # format, schéma (complet/abrégé/micro), langue, BCE, NACE, clôture, durée
      xbrl.py                   # lecture XBRL (lxml), contexte → exercice, concept → code BNB
      csv_bnb.py                # CSV CBSO
      pdf_bnb.py                # pdfplumber : repérage colonne « Codes », colonnes N / N-1, bbox
      ocr.py                    # ocrmypdf (fra+nld) si pas de couche texte ; désactivé si absent
      llm_fallback.py           # Anthropic SDK ; uniquement pour les codes manquants ; JSON validé
      balance_pcmn.py           # balance Excel → rubriques (table de correspondance PCMN)
      rapprochement.py          # comparatifs N-1 du dépôt N vs dépôt N-1 → reclassements
      pipeline.py               # orchestration : détecte → extrait → contrôle → score de confiance
    controles/
      equilibre.py              # 20/58 = 10/49, sous-totaux = Σ rubriques (arbre de mapping_codes)
      capitaux_propres.py       # variation CP vs résultat, dividendes, opérations sur l'apport
      alertes_csa.py            # CP négatifs, sonnette d'alarme, tests de distribution
      schema_abrege.py          # bascule CA ↔ marge brute 9900
    retraitements/
      categories.py             # rémunération dirigeant, ATN, loyers liés, non récurrents, …
      normalisation.py          # pont comptable → normatif par exercice
      dette_nette.py            # dette financière nette ajustée, dettes assimilées
      hors_exploitation.py      # actifs hors exploitation
      bfr.py                    # BFR normatif (moyenne, saisonnalité saisie)
      impot_normatif.py         # ISOC 25 % / taux réduit PME avec conditions
    ratios/
      base.py                   # décorateur @ratio(id, famille, formule, codes, seuils, source)
      rentabilite.py  croissance.py  liquidite.py  activite.py
      solvabilite.py  investissement.py  defaillance.py
      registry.py               # liste, calcul par exercice, tendance
    methodes/
      base.py                   # Protocol ValuationMethod, PrerequisResult, Pertinence, MethodResult
      registry.py               # découverte auto (pkgutil) + @register + tri topologique
      presets.py                # préréglages (méthodes actives + poids)
      m01_anc.py  m02_ancc.py  m03_rendement.py  m04_dcf.py  m05_multiples_cotes.py
      m06_multiples_transactions.py  m07_praticiens.py  m08_rente_goodwill.py
      m09_capacite_reprise.py  m10_ddm.py
    synthese/
      ponderation.py            # renormalisation des poids sur méthodes actives
      fourchette.py             # basse / centrale / haute ; quote-part ; par action
      decotes.py                # minoritaire, contrôle, illiquidité (sans double comptage)
      ecarts.py                 # alerte > 30 % et causes probables
      commentaire.py            # trame + LLM optionnel
    rapport/
      pdf.py  templates/*.html  # WeasyPrint
      excel.py                  # openpyxl
      json_io.py                # export / import complet du dossier
    api/
      routes_dossiers.py  routes_import.py  routes_exercices.py  routes_retraitements.py
      routes_hypotheses.py  routes_methodes.py  routes_calcul.py  routes_exports.py
    services/
      calcul.py                 # charge dossier → cœur pur → résultats
      versions.py               # instantanés
  config/parametres_belgique.yaml
  tests/
    unit/ (un fichier par ratio / méthode, exemples calculés à la main)
    reference/ (fixtures réelles, skip si absentes)
    architecture/ (interdiction float, indépendance du cœur vis-à-vis de FastAPI)
frontend/
  src/
    api/ (client + hooks TanStack Query)   lib/format.ts (format belge depuis chaînes)
    pages/ DossiersListe, Dossier/{Identite, Import, Validation, Retraitements, Ratios,
           ChoixMethodes, Methodes/[id], Synthese, Rapport}
    components/ (Stepper, TableauMontants, InfobulleRatio, CarteMethode, VisionneusePdf,
                 FootballField, TableauSensibilite, BadgePertinence, ChampTrace)
fixtures/  (ignoré par git)   CLAUDE.md   SPEC.md   Makefile
```

---

## 3. Modèle de données

### 3.1 Types de base (backend/app/core/types.py)

```python
Montant = Decimal          # jamais float
Taux    = Decimal          # 0.25 = 25 %

class Source(BaseModel):
    type: Literal["xbrl", "csv", "pdf", "ocr", "llm", "balance", "saisie", "hypothese", "calcul"]
    fichier: str | None
    page: int | None
    bbox: tuple[Decimal, Decimal, Decimal, Decimal] | None   # pour le surlignage
    code_bnb: str | None
    exercice: date | None
    texte_brut: str | None          # chaîne lue avant conversion, pour audit

class ValeurTracee(BaseModel):
    valeur: Montant | None          # None = introuvable → signalé
    source: Source
    confiance: Decimal              # 0..1
    statut: Literal["extrait", "corrige", "saisi"]
    valeur_origine: Montant | None  # conservée si corrigée
    commentaire: str | None

class Etape(BaseModel):             # traçabilité des calculs
    id: str; libelle: str
    formule: str                    # ex. "ANC = 10/15 − 20"
    entrees: dict[str, Ref]         # Ref = code BNB + exercice, ou id d'hypothèse, ou id d'étape
    resultat: Montant | None
```

### 3.2 Tables SQLite

| Table | Contenu | Remarque |
|---|---|---|
| `dossier` | id, bce, dénomination, forme, NACE-BEL, siège, région, contexte (date, objet, profil, quote-part, nb_actions), préréglage | |
| `fichier_import` | id, dossier_id, nom, sha256, format, schéma détecté, langue, date d'import | fichier stocké sur disque `data/uploads/` |
| `exercice` | id, dossier_id, date_clôture, durée_mois, schéma, langue, verrouillé, fichier_source_id | |
| `ligne_bnb` | exercice_id, code, valeur (TEXT décimal), source (JSON), confiance, statut, valeur_origine | 1 ligne par code × exercice |
| `retraitement` | id, dossier_id, exercice_id, catégorie, libellé, montant, impact_fiscal, justification | |
| `hypothese` | dossier_id, clé, valeur, source, date, modifié_le, défaut_yaml | surcharge du YAML |
| `methode_config` | dossier_id, methode_id, active, poids, paramètres (JSON), justification_exclusion | |
| `comparable` / `transaction` | données de marché par dossier (M5/M6) | import CSV |
| `version` | dossier_id, horodatage, libellé, instantané JSON (hypothèses + résultats) | |

Les montants sont stockés en `TEXT` (représentation exacte du `Decimal`), jamais en `REAL`.

---

## 4. Extraction

### 4.1 Pipeline
1. **Détection du format** (extension + signature) : XBRL, CSV, PDF (texte ou image), Excel.
2. **Détection des métadonnées** : BCE, dénomination, forme, NACE, clôture, durée, langue, schéma
   (complet / abrégé / micro, déduit de l'identifiant de modèle du dépôt et/ou des codes présents).
3. **Extraction par code** : chaque extracteur renvoie `{code: ValeurTracee}` pour N et N-1.
4. **Contrôles immédiats** (équilibre, sous-totaux) → baisse de confiance des codes en cause.
5. **Codes attendus mais absents** → liste « à compléter » ; option LLM de secours sur ces seuls codes.
6. **Rapprochement** des comparatifs N-1 avec le dépôt N-1 s'il est importé.
7. **Annualisation** si durée ≠ 12 mois : valeurs brutes conservées, valeurs annualisées (compte de
   résultats × 12 / durée) utilisées dans les ratios, signalement visible.

### 4.1 bis Formats constatés sur les fixtures

| Format | Exemple | Particularités |
|---|---|---|
| **CSV CBSO** (un dépôt par fichier) | ACTEUS, `m87-f` | En-tête clé/valeur : n° de dépôt, BCE, dates de début et de fin, **code de modèle**, langue, devise, dénomination, adresse, forme juridique, date d'AG, indicateurs de liquidation et de correction. Puis une ligne par code. Les codes suffixés **`P`** (14P, 8199P, 8329P) désignent l'exercice précédent. Codes vides omis. |
| **Export Excel multi-exercices** | O2Be, 2018-2025 | Une colonne par exercice, colonnes Libellé / Code. Métadonnées par exercice (dates, AG, dépôt, modèle, version). La ligne « Marge brute » n'a pas de code : rattachée à 9900 et contrôlée par l'identité de 9901. Ligne des dates décalée d'une colonne. Les exercices 2018-2019 relèvent de l'ancien schéma (10/100/101, 76/66) : importés, signalés, hors fenêtre N à N-4 par défaut. |

Détection du schéma : par le **code de modèle** (m02/m82 complet, m01/m81 abrégé, m07/m87 micro ;
liste officielle dans `reference/bnb/`), sinon par le libellé du modèle, sinon par les codes présents.

### 4.2 PDF natif (pdfplumber)
Les comptes BNB ont une colonne « Codes » stable. Algorithme : extraction des mots avec coordonnées →
repérage de la colonne des codes (motif `^\d{2,4}[A-Z]?(/\d{1,4}[A-Z]?)?$` aligné verticalement) →
repérage des colonnes de montants N et N-1 par en-tête d'exercice → appariement par ligne (même
ordonnée, tolérance) → conversion du format belge (`1.234.567,89`, montants négatifs `-` ou entre
parenthèses selon le modèle — **à vérifier sur fixtures**) → bbox conservée.

Confiance : 1,0 si le code est attendu dans le schéma, la valeur bien formée et les sous-totaux
cohérents ; décote si incohérence, OCR, ou appariement ambigu.

### 4.3 XBRL / CSV
Lecture directe. La correspondance concept XBRL → code BNB sera construite **à partir de la
taxonomie officielle** (labels/références), pas à la main. Nécessite l'accès à la taxonomie (voir
questions).

### 4.4 LLM de secours
- Appelé uniquement pour des codes explicitement manquants, avec le texte de la ou des pages.
- Sortie contrainte par un schéma Pydantic (code, valeur en chaîne, page, citation textuelle).
- Validation : la citation doit être retrouvée dans le texte de la page, sinon rejet.
- Statut `extrait` + source `llm` + confiance plafonnée (ex. 0,5) → toujours surligné à la validation.

### 4.5 Écran de validation
Visionneuse PDF (pages PNG rendues par PyMuPDF) à gauche, tableau des codes à droite. Clic sur une
valeur → page et bbox surlignées. Champs douteux surlignés. Correction en un clic (statut `corrige`,
valeur d'origine conservée). Verrouillage de l'exercice.

---

## 5. Cœur de calcul

### 5.1 Contrôles (§6 de la spec)
Arbre des rubriques défini une seule fois dans `mapping_codes.py` (parent → enfants, par schéma) ;
les contrôles de sous-totaux en découlent automatiquement. Contrôles CSA paramétrés par forme
juridique (SRL / SA / SC…) avec référence d'article (à valider).

### 5.2 Retraitements
Chaque retraitement = ligne (exercice, catégorie, montant, impact fiscal, justification obligatoire).
Le pont produit, par exercice : EBITDA, EBIT, résultat net et FCF **normatifs**, avec une `Etape` par
ajustement. Sorties transverses : dette financière nette ajustée, dettes assimilées, actifs hors
exploitation, BFR normatif.

### 5.3 Ratios
Décorateur `@ratio` portant les métadonnées (formule en codes, interprétation, seuils, source) →
alimente directement les infobulles. Gestion explicite des cas : dénominateur nul ou donnée absente
→ `None` + motif, jamais 0. Schéma abrégé sans CA → bascule sur 9900 signalée.

### 5.4 Moteur de méthodes (plugins)
```python
@register
class ActifNetComptable:
    id = "M1"; nom = "Actif net comptable"; famille = "patrimoniale"; dependances = []
    def prerequis(self, d) -> PrerequisResult: ...
    def pertinence(self, d) -> Pertinence: ...
    def parametres_defaut(self, d) -> ParamsM1: ...
    def calculer(self, d, params, deps: dict[str, MethodResult]) -> MethodResult: ...
```
- `registry.py` importe automatiquement tous les modules de `methodes/` : ajouter un fichier suffit.
- Ordre de calcul : tri topologique ; une dépendance inactive est calculée et marquée
  `intermediaire=True` (exclue de la synthèse).
- `MethodResult` : basse / centrale / haute, `etapes`, `ratios_cles`, `alertes`, `sensibilites`.
- Paramètres de chaque méthode = modèle Pydantic propre → formulaire généré côté frontend à partir
  du schéma JSON (limite le code spécifique par méthode).

### 5.5 Préréglages (proposition — à valider, voir questions)

| Préréglage | Méthodes actives (poids proposés) |
|---|---|
| Holding / immobilière | M2 ANCC 70 % · M3 rendement 30 % · M1 en référence (0 %) |
| PME opérationnelle | M4 DCF 40 % · M5/M6 multiples 30 % · M3 15 % · M2 15 % |
| Croissance | M4 DCF 60 % · M5 25 % · M6 15 % |
| Difficulté / liquidation | M2-liquidation 70 % · M2-continuité 30 % (deux instances de M2, décision Q7) |
| Minoritaire | M10 DDM 40 % · M3 30 % · M4 30 % (+ décote minoritaire) |

Garde-fous : M7 et M8 incluent déjà M2/M3 → avertissement de double pondération si M7/M8 et M2/M3
sont tous actifs avec poids > 0. M6 inclut une prime de contrôle → pas de prime de contrôle
supplémentaire sur M6.

### 5.6 Synthèse
Renormalisation des poids sur les méthodes actives ; fourchette pondérée ; décotes / primes selon
l'objet ; 100 % / quote-part / par action ; alerte d'écart > 30 % entre méthodes ; football field.

---

## 6. API (principales routes)

| Verbe | Route | Rôle |
|---|---|---|
| GET/POST | `/dossiers` | liste (recherche), création, duplication `POST /dossiers/{id}/dupliquer` |
| POST | `/dossiers/{id}/imports` | upload → extraction → exercices proposés |
| GET | `/imports/{id}/pages/{n}.png` | rendu de page pour la visionneuse |
| PATCH | `/exercices/{id}/lignes/{code}` | correction / saisie ; `POST …/verrouiller` |
| CRUD | `/dossiers/{id}/retraitements` | |
| GET/PATCH | `/dossiers/{id}/hypotheses` | défauts YAML + surcharges |
| GET/PATCH | `/dossiers/{id}/methodes` | sélection, poids, paramètres, justifications, préréglage |
| GET | `/dossiers/{id}/resultats` | calcul complet (contrôles, ratios, méthodes, synthèse) |
| POST | `/dossiers/{id}/versions` | instantané |
| GET | `/dossiers/{id}/export.{pdf,xlsx,json}` ; `POST /dossiers/import-json` | |

Recalcul instantané : toute mutation renvoie les résultats recalculés (ou invalide la requête
`resultats` côté TanStack Query) ; saisie débouncée (~300 ms).

---

## 7. Frontend

- Parcours en étapes avec stepper persistant ; étapes non accessibles grisées tant que les
  prérequis manquent (ex. aucun exercice validé).
- Tableau de bord KPI dès l'import (CA/marge brute, EBITDA, résultat, CP, dette nette, trésorerie).
- `lib/format.ts` : formatage belge **à partir des chaînes** (pas de passage par `float`).
- `ChampTrace` : affiche une valeur + icône de source (survol : fichier, page, code, statut).
- `CarteMethode` : interrupteur, badge de pertinence, raison, prérequis manquants avec lien.
- Design sobre (palette neutre, typographie dense, chiffres tabulaires alignés à droite).

---

## 8. Tests et qualité

- **Unitaires** : un test par ratio et par méthode, sur un exemple calculé à la main (calcul détaillé
  en commentaire).
- **Référence** : `tests/reference/` parcourt `fixtures/*/attendu.json` ; `skip` si absent.
- **Invariants** : property-based (Hypothesis) sur l'équilibre et les sous-totaux.
- **Architecture** : test qui échoue si `float(` ou un littéral flottant apparaît dans le cœur de
  calcul, ou si le cœur importe FastAPI / SQLModel.
- Couverture ≥ 90 % sur `extraction/`, `ratios/`, `methodes/` (pytest-cov, seuil bloquant).
- Frontend : Vitest (format, composants clés), Playwright de bout en bout (phase 7).

---

## 9. Phase 1 — ce qui sera fait après validation

1. `git init`, `.gitignore` (`.env`, `fixtures/`, `data/`, caches), `Makefile`.
2. Backend : FastAPI + SQLModel + settings, `core/types.py`, modèles de données, migration initiale
   (création des tables), route `/health`, `config/parametres_belgique.yaml` complet avec sources et
   dates, chargeur YAML validé.
3. `mapping_codes.py` initial : structure de données + codes de la liste, **tous `TODO-VERIFIER`**.
4. Squelettes vides : `methodes/registry.py` avec découverte auto, `ratios/base.py`.
5. Frontend : Vite + React + TS + Tailwind + shadcn/ui + TanStack Query, routes des étapes (pages
   vides), liste des dossiers, création d'un dossier.
6. Tests : pytest (types, YAML, registry, test d'architecture), Vitest (format belge).
7. Critère de fin : `make dev` et `make test` fonctionnent.

## 10. Risques identifiés

| Risque | Parade |
|---|---|
| Mise en page PDF BNB variable selon modèle/année | Tests de référence par modèle ; confiance + LLM ciblé |
| Changement de schéma 2020 (CSA) : codes modifiés | Référentiel de codes versionné par modèle ; question posée |
| Absence de CA en schéma abrégé | Bascule sur 9900 + saisie facultative |
| Paramètres de marché périmés | Date + mention « à vérifier » partout, rappel dans le rapport |
| Excel « avec formules » coûteux à générer depuis Python | Décision Q9 : petit langage d'expressions interne (`core/expr.py`), évalué en `Decimal` **et** traduisible en formule Excel, pour les calculs concernés |
| Schémas abrégé et micro sans CA ni 650 | Bascule 9900 ; couverture d'intérêts sur 65, signalée ; CA en saisie facultative |

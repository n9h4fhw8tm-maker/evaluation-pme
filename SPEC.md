# SPEC — Outil d'évaluation de sociétés privées belges

> Document de référence du projet. À relire au début de chaque session et avant chaque phase.

---

## 0. Rôle et posture

Tu es à la fois :
1. **un expert en évaluation de sociétés non cotées en Belgique** (niveau réviseur d'entreprises / M&A PME). Tu maîtrises les comptes annuels au format de la Centrale des Bilans de la BNB, le CSA et la fiscalité belge des sociétés ;
2. **un développeur full-stack senior** spécialisé en outils financiers.

Si la facilité technique entre en conflit avec la rigueur de l'évaluation, la rigueur l'emporte. En cas de doute métier, tu poses la question plutôt que de supposer.

---

## 1. Objectif

Construire une application web d'évaluation de sociétés privées belges, professionnelle, fiable et intuitive. Elle permet de :
- importer les comptes annuels (BNB) et en extraire automatiquement toutes les données ;
- contrôler, retraiter et analyser 3 à 5 exercices avec un jeu complet de ratios ;
- **choisir, pour chaque dossier, les méthodes d'évaluation à appliquer** ;
- produire une synthèse en fourchette de valeur et un rapport d'évaluation exportable.

Cible : un analyste produit une évaluation argumentée en moins de 30 minutes.

---

## 2. Principes non négociables

1. **Traçabilité** : chaque chiffre renvoie à sa source (fichier, code BNB, exercice, page) ou est marqué comme saisie ou hypothèse manuelle.
2. **Zéro donnée inventée** : un champ introuvable reste vide et est signalé. Il n'est jamais estimé en silence.
3. **Hypothèses paramétrables** : chaque taux, prime, décote ou paramètre fiscal est modifiable, avec sa valeur par défaut, sa source et sa date.
4. **Calculs déterministes** : tous les calculs sont faits dans un moteur Python testé, avec `Decimal` pour les montants (jamais de `float`). L'arrondi n'intervient qu'à l'affichage. L'IA (LLM) sert uniquement à l'extraction en secours et aux commentaires rédigés.
5. **Multi-exercices** : au minimum 3, idéalement 5 (N à N-4).
6. **Sélection des méthodes par dossier** : seules les méthodes actives sont calculées, présentées dans la synthèse et reprises dans le rapport. Les méthodes écartées sont justifiées.

---

## 3. Stack et architecture

**Backend** : Python 3.12, FastAPI, Pydantic v2, SQLModel + SQLite
- Analyse PDF : pdfplumber (+ PyMuPDF pour le rendu des pages)
- OCR : ocrmypdf / Tesseract (langues fra + nld), facultatif
- XBRL : lxml
- Exports : openpyxl (Excel), WeasyPrint (PDF)
- Tests : pytest, ruff, mypy

**Frontend** : React + TypeScript + Vite, Tailwind, shadcn/ui, Recharts, TanStack Query, react-hook-form + zod
- Tests : Vitest, Playwright (parcours principal)

**LLM de secours pour l'extraction** : SDK Anthropic, clé dans `.env` (`ANTHROPIC_API_KEY`). Si la clé est absente, la fonction est désactivée proprement. Sortie JSON validée par un schéma Pydantic.

**Arborescence cible** :
```
backend/
  app/
    api/                # routes FastAPI
    extraction/         # xbrl.py, csv_bnb.py, pdf_bnb.py, ocr.py, llm_fallback.py, mapping_codes.py
    controles/          # contrôles de cohérence
    retraitements/      # normalisation
    ratios/             # une fonction par ratio, documentée
    methodes/           # un fichier par méthode + registry.py
    synthese/
    rapport/            # templates PDF/Excel
    models/             # Pydantic / SQLModel
  config/parametres_belgique.yaml
  tests/
frontend/
  src/ (pages par étape, composants, hooks API)
fixtures/               # dépôts BNB réels fournis par l'utilisateur + JSON attendus
CLAUDE.md
SPEC.md
Makefile                # make dev / make test / make lint
```

---

## 4. Modèle de données (dossier)

```
Dossier
├─ societe: bce, denomination, forme_juridique, nace_bel, siege, region
├─ contexte: date_evaluation, objet (cession 100 % | minoritaire | succession/donation |
│            apport | litige | levée de fonds | restructuration), profil (holding |
│            immobilière | PME opérationnelle | croissance | difficulté), quote_part_evaluee
├─ exercices[]: date_cloture, duree_mois, schema (complet|abrégé|micro), langue,
│     lignes{code_bnb: {valeur, source{type, fichier, page}, confiance, statut(extrait|corrigé|saisi)}}
├─ retraitements[]: code/libellé, exercice, montant, catégorie, justification, impact_fiscal
├─ hypotheses: paramètres globaux (Rf, ERP, ISOC, TVA…) avec source et date
├─ methodes[]: {id, active, poids, parametres, justification_exclusion, resultat}
├─ synthese: fourchette basse/centrale/haute, décotes/primes, commentaire
└─ versions[]: instantanés horodatés des hypothèses et résultats
```

---

## 5. Module Import et extraction

**Formats acceptés, du plus fiable au moins fiable :**
1. XBRL / CSV téléchargés depuis consult.cbso.nbb.be (lecture directe des codes)
2. PDF BNB natif (texte extractible), analysé par code de rubrique
3. PDF scanné : OCR, puis même analyse
4. Balance comptable Excel (PCMN) : correspondance des comptes vers les rubriques

**Règle clé** : extraire par **code de rubrique**, jamais par libellé. Les libellés changent selon la langue (FR/NL/DE), les codes restent stables.

**Détection automatique** : schéma (complet, abrégé ou micro), langue, n° BCE, dénomination, forme juridique, NACE-BEL, date de clôture, durée de l'exercice. Si l'exercice ne dure pas 12 mois : annualiser et signaler.

**Correspondance minimale** (`mapping_codes.py`, à compléter de façon exhaustive et à **vérifier sur les fixtures et sur la taxonomie BNB**) :
- Actif : 20, 21, 22/27 (22, 23, 24, 25, 26, 27), 28, 20/28, 29, 3, 40/41, 50/53, 54/58, 490/1, 29/58, 20/58
- Passif : 10/15 (apport, réserves 13, résultat reporté 14, subsides 15), 16 (dont impôts différés), 17, 42, 43, 44, 45, 46, 47/48, 492/3, 42/48, 10/49
- Résultats : 70, 9900 (marge brute du schéma abrégé), 60, 61, 62, 630, 631/4, 635/8, 640/8, 76A/66A (non récurrents d'exploitation), 9901, 75/76B, 65/66B, 9903, 67/77, 9904, affectations (dont dividendes)
- Annexes : état des immobilisations (valeurs brutes, acquisitions, cessions, amortissements cumulés), effectif moyen ETP (9087 / bilan social), dettes garanties, droits et engagements hors bilan, relations avec les entreprises liées

**Écran de validation** :
- PDF et valeurs extraites côte à côte, un clic sur une valeur surligne sa source ;
- score de confiance par champ, champs douteux surlignés ;
- correction manuelle en un clic (statut « corrigé », valeur d'origine conservée) ;
- verrouillage de l'exercice une fois validé.

---

## 6. Contrôles de cohérence

- Total actif = total passif (20/58 = 10/49), et chaque sous-total = somme de ses rubriques.
- Variation des capitaux propres cohérente avec le résultat, les dividendes et les opérations sur l'apport.
- Les comparatifs N-1 du dépôt N correspondent au dépôt N-1 (sinon : reclassement détecté et affiché).
- Alertes : capitaux propres négatifs, actif net insuffisant (procédure de sonnette d'alarme du CSA), tests de liquidité et de solvabilité avant distribution.
- **Schéma abrégé sans CA** : les ratios basculent automatiquement sur la marge brute (9900), et le CA est proposé en saisie facultative.

---

## 7. Retraitements / normalisation

Écran « pont » du comptable vers le normatif, ligne par ligne, chaque ajustement étant justifié :
- rémunération du dirigeant (salaire ou management fee) ramenée au niveau du marché ;
- avantages de toute nature, voitures de société, frais privés ;
- loyers payés à des parties liées ramenés au marché ;
- éléments non récurrents (76A/66A, 76B/66B), plus-values de cession, subsides ponctuels ;
- actifs hors exploitation isolés : immobilier non opérationnel, placements, trésorerie excédentaire, comptes courants d'associés débiteurs ;
- BFR normatif (moyenne et saisonnalité) ;
- dettes assimilées : arriérés fiscaux et sociaux, provisions (pensions, litiges), dividendes à payer, dettes envers associés, leasing ;
- impôt normatif : ISOC 25 %, taux réduit PME paramétrable avec ses conditions d'accès.

**Sorties** : EBITDA, EBIT, résultat net et FCF normatifs par exercice ; dette financière nette ajustée ; liste des actifs hors exploitation.

---

## 8. Ratios

Chaque ratio est une fonction documentée : formule en codes BNB, interprétation, seuil de référence. Il est calculé pour chaque exercice, avec la tendance et une comparaison sectorielle NACE si des données sont disponibles. Tout est affiché en infobulle.

- **Rentabilité** : marge brute, marge EBITDA, marge EBIT, marge nette ; ROE, ROA, ROCE ; VA/ETP ; frais de personnel/VA
- **Croissance et stabilité** : TCAM du CA, de la marge brute et de l'EBITDA ; coefficient de variation des résultats
- **Liquidité** : liquidité générale (29/58 ÷ 42/48), liquidité réduite, trésorerie nette, BFR en jours de CA
- **Activité** : DSO = 40 / (70 × (1 + TVA)) × 365 ; DPO = 44 / ((60+61) × (1 + TVA)) × 365 ; DIO = 3 / 60 × 365 ; rotation de l'actif
- **Solvabilité** : CP/total passif, gearing, dette nette/EBITDA, couverture des intérêts, capacité de remboursement, autofinancement
- **Investissement** : capex/CA, capex/amortissements, vétusté (amortissements cumulés / valeur brute)
- **Risque de défaillance** : modèle belge Ooghe-Verbaere (ou Ooghe-Joos-De Vos), Altman Z'' en complément, avec un code couleur feu tricolore

---

## 9. Moteur de méthodes et sélection par dossier

### 9.1 Architecture « plugin »

Chaque méthode est un fichier dans `methodes/`, enregistré dans `registry.py`. Ajouter une méthode ne doit pas obliger à modifier le reste du code.

```python
class ValuationMethod(Protocol):
    id: str
    nom: str
    famille: Literal["patrimoniale", "rendement", "flux", "marche", "mixte", "acheteur"]
    dependances: list[str]                                     # ex. M7 dépend de M2 et M3
    def prerequis(self, dossier) -> PrerequisResult: ...       # disponible / données manquantes + lesquelles
    def pertinence(self, dossier) -> Pertinence: ...           # recommandée | possible | déconseillée + raison
    def parametres_defaut(self, dossier) -> BaseModel: ...
    def calculer(self, dossier, params) -> MethodResult: ...   # basse / centrale / haute, étapes détaillées,
                                                               # ratios_cles, alertes
```

### 9.2 Sélection des méthodes (étape dédiée du parcours)

- Grille de cartes, une par méthode : nom, famille, description courte, **interrupteur actif/inactif**.
- Badge de pertinence calculé selon le profil, le contexte et les données : *recommandée*, *possible* ou *déconseillée*, avec la raison.
- Si des prérequis manquent, la carte est grisée, avec la raison et un lien vers le champ à compléter (ex. « Multiples : aucun comparable saisi »).
- **Préréglages** : Holding / immobilière · PME opérationnelle · Croissance · Difficulté / liquidation · Minoritaire · Personnalisé. Le préréglage est proposé automatiquement à partir du profil du dossier.
- La sélection, les poids et les paramètres sont **sauvegardés par dossier**.
- Au moins une méthode doit être active. Avertissement si toutes les méthodes actives appartiennent à la même famille (recommandation : au moins deux familles).
- Les dépendances sont calculées en arrière-plan si besoin, et affichées comme « calcul intermédiaire » sans entrer dans la synthèse.
- Toute modification de la sélection déclenche un recalcul instantané et la renormalisation des poids sur les seules méthodes actives.
- Chaque méthode écartée reçoit une justification (préremplie à partir de la pertinence, modifiable), reprise en annexe du rapport.

### 9.3 Catalogue des méthodes

Pour chaque méthode : entrées, formule, paramètres par défaut, **panneau « ratios clés de la méthode »**, cas où elle est pertinente et ses limites.

#### M1 — Actif net comptable (ANC)
- ANC = 10/15 − frais d'établissement (20).
- Ratios clés : solvabilité, couverture des immobilisations, P/B implicite.
- Usage : référence de départ et plancher indicatif, rarement retenue seule.

#### M2 — Actif net corrigé (ANCC)
Réévaluation **poste par poste** du bilan à la date d'évaluation. Chaque ligne indique : valeur comptable → valeur corrigée → écart → source/justification → latence fiscale.

**Actif :**
- 20 Frais d'établissement : éliminés (non-valeur).
- 21 Incorporels : goodwill acquis et frais de développement éliminés, sauf valeur cessible démontrée. Marques, brevets et licences retenus à leur valeur de marché, justifiée.
- 22 Terrains et constructions : valeur vénale (rapport d'expertise, ou valeur saisie avec sa source). Option frais de mutation paramétrable selon la région.
- 23 à 27 Installations, machines, mobilier, véhicules, leasing : valeur d'usage ou de marché.
- 28 Immobilisations financières : participations à leur propre valeur (possibilité de lier un autre dossier de l'outil pour une filiale) ; créances et cautionnements à leur valeur recouvrable.
- 3 Stocks : dépréciation pour obsolescence ou rotation lente, valeur nette de réalisation.
- 40/41 Créances : douteuses, ancienneté, recouvrabilité des comptes courants d'associés débiteurs.
- 50/53 Placements : valeur de marché. 54/58 Trésorerie : valeur nominale. 490/1 : contrôle de réalité.

**Passif et engagements :**
- Provisions insuffisantes : litiges, garanties, remise en état, pensions / assurance groupe sous-financée.
- Dettes non comptabilisées, dividendes décidés et non payés.
- Engagements hors bilan : garanties données, leasings opérationnels.
- 15 Subsides en capital : retenus nets de l'impôt différé, avec vérification des conditions de remboursement.

**Latence fiscale** (taux ISOC paramétrable), en trois options par ligne :
- 100 % (actif destiné à être vendu) ;
- actualisée (avec un horizon de réalisation paramétrable) ;
- 0 % (actif d'exploitation durable, justification obligatoire).

Les moins-values ne génèrent un actif d'impôt que si des bénéfices futurs le permettent.

**Variantes (sélecteur) :**
- **Continuité d'exploitation** (par défaut).
- **Valeur liquidative** : décote de vente forcée par catégorie d'actif, frais de liquidation, coûts sociaux de rupture, fiscalité du boni de liquidation (paramétrable).

**Sorties** : tableau-pont ANC → ANCC, ANCC total et par action.

**Ratios clés** :
- ANCC/ANC (ampleur de la réévaluation) ;
- part des plus-values latentes dans l'ANCC ;
- latence fiscale / plus-values ;
- immobilier / ANCC ;
- solvabilité corrigée (ANCC / total actif corrigé) ;
- liquidité corrigée ;
- **rentabilité de l'ANCC** (résultat net normatif / ANCC) comparée au coût des fonds propres : indicateur de goodwill (au-dessus) ou de badwill (en dessous) ;
- P/B implicite des autres méthodes actives par rapport à l'ANCC.

**Pertinence** : recommandée pour les holdings, sociétés immobilières, sociétés capitalistiques et en difficulté ; déconseillée comme méthode principale pour les sociétés de services peu capitalistiques (sous-évaluation), mais utile comme plancher.

#### M3 — Valeur de rendement
- V = bénéfice net normatif (moyenne pondérée sur 3 à 5 ans, poids paramétrables) / k, avec k = OLO 10 ans + prime de risque + prime de taille + prime spécifique (− g en option).
- Ratios clés : ROE comparé à k, stabilité des résultats, taux de distribution, P/E implicite.

#### M4 — DCF (FCFF)
- Plan à 5 ans construit sur des drivers (croissance du CA, marge EBITDA, capex en % du CA, BFR en jours, taux d'IS), préremplis depuis l'historique et modifiables. Trois scénarios : prudent, base, optimiste.
- FCFF = EBIT × (1 − t) + D&A − capex − ΔBFR.
- WACC :
  - Ke = OLO 10 ans + β réendetté (Hamada, à partir du β désendetté sectoriel Europe) × ERP + prime de taille + prime spécifique ;
  - Kd après impôt ;
  - structure financière cible sectorielle (pas la structure comptable).
- Valeur terminale par Gordon (g ≤ croissance nominale de long terme), contrôlée par un multiple de sortie. Alerte si la valeur terminale dépasse 75 % de l'EV. Convention de mi-année en option.
- Passage de l'EV aux fonds propres : − dette nette ajustée − dettes assimilées + actifs hors exploitation ± écart de BFR normatif.
- Ratios clés : ROCE comparé au WACC, FCF/EBITDA, capex/D&A, BFR en jours, EV/EBITDA implicite.
- Tableaux de sensibilité WACC × g et croissance × marge.

#### M5 — Multiples de sociétés cotées comparables
- EV/CA, EV/EBITDA, EV/EBIT, P/E. Comparables importables en CSV, avec médiane et quartiles.
- Décotes de taille et d'illiquidité paramétrables.
- Ratios clés : positionnement de la cible face aux pairs (marge, croissance, taille, levier) pour justifier où elle se place dans la fourchette.

#### M6 — Multiples de transactions
- Base de transactions saisie ou importée (date, cible, secteur, multiple, source). Prime de contrôle déjà incluse dans les prix : pas de double comptage.
- Ratios clés : identiques à M5.

#### M7 — Méthode des praticiens
- V = (ANCC + valeur de rendement) / 2, pondération modifiable. Dépend de M2 et M3.

#### M8 — Rente de goodwill (superprofits / UEC)
- GW = Σ actualisée sur n années (par défaut 5) de (bénéfice normatif − r × ANCC) ; V = ANCC + GW. Dépend de M2.
- Ratios clés : superprofit annuel, rentabilité de l'ANCC comparée à r.

#### M9 — Capacité de reprise (vision acheteur / LBO)
- Prix finançable = dette d'acquisition supportable (cash-flow disponible, durée de 5 à 7 ans, taux, DSCR minimum paramétrable) + apport du repreneur.
- Ratios clés : DSCR, dette/EBITDA à l'entrée, capacité de remontée de dividendes.

#### M10 — Actualisation des dividendes (DDM), facultative
- Pertinente pour les participations minoritaires. Ratios clés : taux de distribution, rendement du dividende, croissance du dividende.

---

## 10. Synthèse

- Graphique « football field » : une barre min-max par **méthode active**, avec la fourchette finale superposée.
- Pondération proposée selon le préréglage, modifiable et justifiée.
- Fourchette basse / centrale / haute, pour 100 % des fonds propres, pour la quote-part évaluée et par action. Décote minoritaire et prime de contrôle appliquées selon le contexte.
- Alerte si deux méthodes actives s'écartent de plus de 30 %, avec une explication des causes probables.
- Commentaire analytique (rédigé par le LLM si disponible, sinon trame à compléter) : facteurs de valeur, forces, faiblesses, points de due diligence.

---

## 11. Rapport

- **PDF** — rapport d'évaluation structuré :
  1. identification de la société ;
  2. date, contexte et objet de l'évaluation ;
  3. analyse historique et ratios ;
  4. retraitements ;
  5. méthodes retenues (détail des calculs et ratios clés de chacune) ;
  6. méthodes écartées et leur justification ;
  7. synthèse ;
  8. hypothèses et sources ;
  9. limites.
- **Excel** : toutes les données et tous les calculs, avec les formules visibles.
- **JSON** : sauvegarde et rechargement complet d'un dossier.

---

## 12. UX

- Parcours en étapes : Dossier → Import → Validation → Retraitements → Analyse et ratios → **Choix des méthodes** → Méthodes (un onglet par méthode active) → Synthèse → Rapport.
- Tableau de bord de KPI et graphiques d'évolution disponible dès l'import.
- Recalcul instantané à chaque modification d'hypothèse.
- Format belge : 1.234.567,89 € et dates JJ/MM/AAAA. Interface en FR (structure prête pour NL/EN).
- Liste des dossiers avec recherche ; historique des versions ; duplication d'un dossier.
- Design sobre, de type banque d'affaires, lisible et dense sans être chargé.

---

## 13. Paramètres par défaut

Stockés dans `config/parametres_belgique.yaml`. Chaque entrée comporte une valeur, une source, une date et la mention « à vérifier à la date d'évaluation ». Tous sont modifiables par dossier.

- Rf : OLO 10 ans (saisie à la date d'évaluation)
- ERP : environ 5,5 à 6 %
- β sectoriels : Europe (Damodaran)
- Prime de taille : 2 à 5 %
- Prime spécifique : 0 à 5 %
- Décote d'illiquidité : 20 à 30 %
- ISOC : 25 % (taux réduit PME paramétrable)
- TVA : 21 %
- g terminal : 2 %
- DSCR minimum : 1,25x
- Durée du crédit d'acquisition : 7 ans

---

## 14. Qualité et tests

- Un test pytest par ratio et par méthode, sur un exemple calculé à la main (valeurs attendues en commentaire).
- **Tests de référence** sur les dépôts réels de `fixtures/` : les valeurs extraites doivent correspondre au JSON attendu.
- Contrôles d'invariants : bilan équilibré, sous-totaux cohérents.
- Couverture ≥ 90 % sur `extraction/`, `ratios/` et `methodes/`.
- `ruff` + `mypy` sans erreur ; Vitest + un test Playwright couvrant tout le parcours sur un dossier de test.

---

## 15. Plan de travail (une phase = un arrêt pour validation)

| Phase | Contenu | Critère de fin |
|---|---|---|
| 0 | Lecture de la spec, création de `CLAUDE.md`, plan d'architecture détaillé, liste des codes BNB à vérifier, questions | Plan validé par l'utilisateur |
| 1 | Squelette backend et frontend, modèle de données, config YAML, Makefile | `make dev` et `make test` fonctionnent |
| 2 | Extraction XBRL/CSV, PDF, OCR, LLM de secours ; écran de validation | Tests de référence verts sur les fixtures |
| 3 | Contrôles, retraitements, ratios | Tests verts, ratios affichés avec infobulles |
| 4 | Moteur de méthodes, écran de sélection, préréglages, M1 à M4 | Sélection sauvegardée par dossier, tests verts |
| 5 | M5 à M10 | Tests verts |
| 6 | Synthèse, rapport PDF, exports Excel et JSON | Rapport complet généré sur une fixture |
| 7 | Finitions UX, README, test Playwright de bout en bout | Parcours complet sans erreur |

À la fin de chaque phase : tests verts, commit, puis résumé (fait / reste / hypothèses prises / questions). **Arrêt et attente de validation.**

---

## 16. Règles de travail pour Claude Code

- Commence en **mode plan**. Ne code rien avant la validation de la phase 0.
- **Ne jamais inventer un code BNB** : chaque code est vérifié sur les fixtures ou la taxonomie BNB. Un code non vérifié est marqué `TODO-VERIFIER`, avec un test ignoré (`skip`).
- `Decimal` pour tous les montants ; arrondi uniquement à l'affichage.
- Chaque fonction de ratio ou de méthode a une docstring : formule, codes BNB utilisés, interprétation, source.
- Tiens `CLAUDE.md` à jour : conventions, commandes, décisions d'architecture, points ouverts.
- Toute ambiguïté métier est résolue par une question, pas par une hypothèse cachée.
- Ne jamais commiter `.env` ni les fixtures contenant des données confidentielles si le dépôt est poussé en ligne (ajouter `fixtures/` au `.gitignore` si nécessaire).

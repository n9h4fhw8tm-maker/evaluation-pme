# CLAUDE.md — Outil d'évaluation de sociétés privées belges

> À lire au début de chaque session, avec `SPEC.md` (référence fonctionnelle).
> Ce fichier contient les conventions, commandes, décisions d'architecture et points ouverts.

## État du projet

| Phase | Statut |
|---|---|
| 0 — Spec, CLAUDE.md, plan, codes BNB, questions | Validée |
| 1 — Squelette, modèle de données, YAML, Makefile | **Livrée, en attente de validation** |
| 2 → 7 | À faire |

Livrables de la phase 0 :
- `docs/PLAN_ARCHITECTURE.md` — plan d'architecture détaillé
- `docs/CODES_BNB_A_VERIFIER.md` — référentiel des codes BNB vérifié (modèles officiels + fixtures)
- `docs/QUESTIONS_PHASE0.md` — questions métier et techniques bloquantes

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
- Frontend : TypeScript strict, composants shadcn/ui, appels API centralisés dans `src/api/` via
  TanStack Query, formulaires react-hook-form + zod.

## Commandes

```
make install  # venv Python 3.12 (backend/.venv, via uv si présent) + npm install
make dev      # API http://127.0.0.1:8000 (uvicorn --reload) + interface http://localhost:5173
make test     # pytest (avec couverture) + vitest
make lint     # ruff + ruff format --check + mypy --strict + eslint + tsc --noEmit
make codes    # régénère reference/bnb/codes_modeles.csv puis backend/app/extraction/data/codes_bnb.csv
make e2e      # playwright (phase 7)
```

Structure : `backend/app/{core,models,extraction,controles,retraitements,ratios,methodes,synthese,
rapport,services,api}` ; `frontend/src/{api,lib,i18n,components,pages}`. L'interface appelle `/api`
(proxy Vite vers le port 8000). Base SQLite : `backend/data/evaluation.db` (ignorée par Git).

Pièges connus :
- `Exercice.schema_comptes` (et non `schema`, qui masque un attribut Pydantic).
- Vitest : `globals: true` requis pour le nettoyage automatique de Testing Library.
- Les montants d'entrée API doivent être des chaînes : un nombre JSON renvoie 422 « float interdit ».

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
- Codes suffixés `P` (CSV CBSO) = exercice précédent.
- Exercices < 2020 : ancien schéma (76/66 exceptionnels hors de 9903) → hors périmètre V1.
- Export Excel multi-exercices : « Date de dépôt » 1970-01-01 = valeur inconnue (à traiter comme absente) ;
  lignes 76 et 66 = agrégats (76A + 76B, 66A + 66B) ; ligne « Marge brute » sans code = 9900.

## Points ouverts

Voir `docs/QUESTIONS_PHASE0.md`. Principaux :
- Pas de dépôt GitHub : le travail n'est pas sauvegardé hors du conteneur (Q2).
- Fixtures manquantes : PDF BNB, schéma complet, XBRL (Q17). L'utilisateur autorise le
  téléchargement de dépôts publics sur la BCE / consult.cbso.nbb.be (phase 2).
- Origine de l'export Excel multi-exercices (Q16).
- Modèle de défaillance : choix en phase 3 selon le critère retenu (Q5).

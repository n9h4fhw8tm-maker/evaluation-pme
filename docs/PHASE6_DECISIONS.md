# Phase 6 — Synthèse, rapport PDF, exports Excel et JSON

## 1. Synthèse (`synthese/calcul.py`, `synthese/dossier.py`)

- **Point d'entrée unique** `evaluer_dossier()` (analyse → méthodes → synthèse). L'écran, le rapport
  PDF et l'export Excel donnent donc les mêmes chiffres.
- **Contexte** : **choisi par l'analyste** à l'écran Synthèse (décision utilisateur). Tant qu'il
  n'est pas choisi, l'outil propose (et signale « à confirmer ») :
  - « participation minoritaire » si l'objet est « minoritaire » ou si la quote-part évaluée est
    inférieure à 50 % ;
  - sinon « contrôle ».
- **Prime / décote par méthode** : **case à cocher par méthode** (décision utilisateur),
  enregistrée avec le dossier. Tant qu'elle n'est pas cochée ou décochée, proposition signalée
  « à confirmer » :
  - contrôle : × (1 + prime de contrôle), sauf M6 (prime déjà dans les prix), M9 (prix d'un
    repreneur qui prend le contrôle) et M10 (vision minoritaire) ;
  - minoritaire : × (1 − décote minoritaire), sauf M10 (déjà une valeur de minoritaire) ;
  - paramètres du dossier : décote minoritaire 20 %, prime de contrôle 0 % (décision Q6 de la
    phase 0).
- **Valeur de 100 %** = Σ poids renormalisés × facteur × valeur. Une borne basse ou haute absente
  prend la valeur centrale de la méthode (signalé).
- **Quote-part** = valeur de 100 % × quote-part évaluée.
- **Par action** = valeur de 100 % ÷ nombre d'actions (si renseigné).
- **Écarts** : chaque paire de méthodes pondérées dont l'écart (max − min) ÷ min dépasse 30 %
  (`seuil_ecart_methodes`) est signalée, avec les causes probables selon les familles des deux
  méthodes (tableau `CAUSES`).
- **Pondération** : modifiable à l'étape « Choix des méthodes ». La justification de la
  pondération et le commentaire sont enregistrés avec le dossier.
- **Commentaire analytique** (`synthese/commentaire.py`) :
  - IA désactivée (votre choix) : trame factuelle préremplie (facteurs de valeur, forces et
    faiblesses tirées des couleurs des ratios, points de due diligence tirés des écarts, alertes et
    paramètres restés par défaut), à compléter ;
  - avec une clé : le LLM rédige à partir de cette seule trame, sans calcul ni donnée
    supplémentaire.

## 2. Rapport PDF (`rapport/pdf.py`, `templates/rapport.html`, WeasyPrint)

- **Structure** : couverture aux couleurs d'Optivy (logo, valeur centrale, fourchette, dates des
  paramètres et des données sectorielles), puis les 9 sections de la SPEC §11.
- **Contenu des sections** :
  - section 5 : étapes, ratios clés et tableaux de chaque méthode retenue, calculs intermédiaires
    compris ;
  - section 6 : méthodes écartées avec leur pertinence et leur justification ;
  - section 8 : paramètres, avec leur statut (saisi pour le dossier / défaut à vérifier) et les
    documents importés ;
  - section 9 : limites, dont les méthodes non chiffrées et un BFR normatif non saisi.
- **Football field** : dessiné en SVG côté serveur (`rapport/graphique.py`, coordonnées en
  Decimal), même rendu qu'à l'écran.
- **Mise en page** : pied de page « Évaluation de … — document confidentiel » et numéro de page ;
  police Inter ; format belge (`rapport/format.py`, arrondi seulement à l'affichage).
- **Dépendances** : WeasyPrint ≥ 62 et Jinja2 (pango requis sur la machine).

## 3. Export Excel (`rapport/excel.py`, `core/expr.py`) — décision Q9

- **Feuilles** : Dossier (paramètres et sources), Synthèse, Comptes (rubriques × exercices),
  Agrégats, Ratios, Pont normatif, une feuille par méthode.
- **Ligne de calcul** : libellé | exercice | **résultat** | formule lisible | entrées (nom, valeur).
- **Traduction des formules** : la formule lisible est traduite en formule Excel seulement si elle
  est arithmétique sur ses entrées et si sa réévaluation en Decimal redonne la valeur de l'outil.
  Sinon (moyenne, taux composé…), la valeur est écrite avec la mention « valeur de l'outil ».
- **Entrées** : une entrée qui est une rubrique BNB de l'exercice renvoie à la feuille Comptes.
- **Ratios** : les ratios qui sont un quotient d'agrégats renvoient à la feuille Agrégats
  (`RATIOS_AGREGATS`, vérifiés de même).
- **Synthèse** : entièrement en formules (SOMMEPROD, quote-part, par action).
- **Vérification** : BRAUNS donne 735 formules ; recalculées par LibreOffice, aucune en erreur, et
  la synthèse recalculée égale la valeur de l'outil (test automatique si LibreOffice est présent).

## 4. Sauvegarde JSON (`services/json_io.py`)

- **Contenu** :
  - le `Dossier` complet (lignes tracées avec leurs sources, retraitements, hypothèses saisies,
    méthodes et paramètres, synthèse) ;
  - les métadonnées d'exercice (fichier source, rang, référence de dépôt, comparatif) ;
  - les fichiers importés en base64 (option `fichiers=false` pour les exclure).
- **Import** (`POST /dossiers/import-json`) :
  - crée un nouveau dossier ;
  - refuse un format, une version ou une empreinte de fichier incorrects ;
  - l'aller-retour redonne exactement les mêmes valeurs, la même sélection et les mêmes fichiers
    (testé).

## 5. API et écrans

- **API** :
  - `GET /dossiers/{id}/synthese` ;
  - `PUT /dossiers/{id}/synthese` (justification, commentaire) ;
  - `POST /dossiers/{id}/synthese/commentaire` (proposition) ;
  - `GET /dossiers/{id}/export.{pdf,xlsx,json}` ;
  - `POST /dossiers/import-json`.
- **Écran Synthèse** : valeurs, football field, tableau des poids et facteurs, écarts,
  justification, commentaire.
- **Écran Rapport** : points à vérifier avant diffusion et les trois téléchargements.
- **Liste des dossiers** : bouton « Importer une sauvegarde ».
- **Base de développement** : colonnes `justification_ponderation`, `contexte_synthese` et
  `facteurs_contexte` ajoutées ; supprimer
  `backend/data/` (pas de migrations).

## Décisions de l'utilisateur (après livraison)

1. Contexte et application de la prime / décote : **saisis manuellement** (les règles ci-dessus ne
   sont plus que des propositions, signalées « à confirmer » à l'écran, dans les alertes du
   rapport et dans les points à vérifier de l'écran Rapport).
2. M9 : l'apport du repreneur reste **à saisir** (aucun défaut).
3. M10 : dividendes **nets de précompte mobilier** par défaut (taux général 30 %,
   `precompte_mobilier_dividendes`), signalés par un **astérisque** et une note sur l'écran,
   dans le football field, le PDF et l'Excel (`MethodResult.renvoi`). Option « brut » conservée.
4. M5 : décote de taille **saisie manuellement** (champ de l'éditeur M5, 0 % tant qu'elle n'est
   pas saisie, avec sa justification).

## Hypothèses prises

1. Proposition par défaut des facteurs : pas de prime de contrôle sur M6, M9, M10 ; pas de décote
   minoritaire sur M10.
2. Proposition par défaut du contexte : « minoritaire » si quote-part évaluée < 50 % (ou objet
   « minoritaire »).
3. Borne absente d'une méthode : valeur centrale retenue pour cette borne.
4. Valeur par action = valeur de 100 % ÷ nombre d'actions (après facteur de contexte).

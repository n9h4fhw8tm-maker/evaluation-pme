# Phase 7 — Finitions UX, README, test de bout en bout

## 1. Finitions de l'interface (SPEC §12)

- **Historique des versions** (SPEC §4 « versions[] », §12) :
  - `services/versions.py` ; API `GET/POST /dossiers/{id}/versions` et
    `POST /dossiers/{id}/versions/{vid}/restaurer` ;
  - un instantané = sauvegarde JSON du dossier sans le contenu des fichiers (ils restent dans le
    dossier), plus un résumé (valeur de 100 %, contexte, méthodes et poids) ;
  - une version est créée à la demande (écran Rapport) et **automatiquement à chaque rapport PDF
    émis** (trace de ce qui a été diffusé) ;
  - la restauration enregistre d'abord l'état courant (« Avant restauration de … ») : rien n'est
    jamais perdu ; les fichiers sources restent rattachés aux exercices.
- **Tableau de bord dès l'import** : chiffres clés du dernier exercice (et du précédent) avec le
  détail de leur calcul, et graphique d'évolution, aux étapes Import et Analyse et ratios. Aucune
  variation calculée par l'interface (règle : pas de calcul financier côté frontend).
- **Étape Dossier** : quote-part évaluée et nombre d'actions désormais modifiables (ils ne
  l'étaient qu'à la création, et le nombre d'actions nulle part).
- **Synthèse** : bouton « Confirmer les propositions » (contexte et prime / décote proposés
  enregistrés comme choix en un clic).
- **Recalcul instantané** : toute modification (import, correction d'une valeur, verrouillage,
  contexte, retraitement, hypothèse) invalide l'analyse, l'évaluation et la synthèse
  (`api/recalcul.ts`). Avant, une correction pouvait rester invisible jusqu'à 10 secondes.
- **Défaut corrigé** : après « Enregistrer » à la Synthèse, le commentaire restait marqué comme
  modifié (le backend retire les espaces de fin) ; le formulaire se réaligne sur la valeur
  enregistrée. Même principe à l'étape Dossier.
- Écran provisoire « étape à venir » supprimé (toutes les étapes sont livrées).

## 2. Test de bout en bout (`make e2e`)

- `frontend/e2e/parcours.spec.ts` (Playwright) : création du dossier, secteur et nombre
  d'actions, import de trois dépôts CSV, validation et verrouillage, retraitement, analyse,
  préréglage et exclusion justifiée de M5 / M6, OLO et Kd, synthèse confirmée et commentée,
  points avant diffusion tous remplis, téléchargements PDF / Excel / JSON vérifiés, version
  enregistrée puis restaurée, rechargement de la sauvegarde dans un nouveau dossier (même valeur).
- Critère : **aucune** erreur de console, exception ou réponse d'API en erreur sur tout le
  parcours.
- Isolation : backend sur le port 8010 avec une base et un dossier de fichiers temporaires,
  interface sur le port 5180 (`API_CIBLE`) ; la base de développement n'est jamais touchée.
- Données : société fictive générée par `tools/generer_donnees_e2e.py` (`frontend/e2e/donnees/`,
  versionnées car fictives) : trois exercices cohérents (identités, variation des capitaux
  propres = résultat − dividendes).

## 3. Documentation

- `README.md` : présentation, parcours, installation (dont pango pour WeasyPrint), utilisation,
  commandes, paramètres et sources, architecture, limites de la V1, confidentialité.
- `.env.example` (versionné) : variables facultatives.

## Hypothèses prises

1. Version automatique à chaque téléchargement du rapport PDF (pas pour l'Excel ni le JSON).
2. Restauration d'une version **en place** (et non dans un nouveau dossier), précédée d'un
   instantané automatique de l'état courant — **validé par l'utilisateur**.

Également validé à la livraison : seuil d'anomalie du BFR à 25 % (`seuil_anomalie_bfr`,
`a_verifier: false`).
3. Les dossiers et versions existants ne migrent pas : base de développement inchangée pour cette
   phase (pas de nouvelle colonne).

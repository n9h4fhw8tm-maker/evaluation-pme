# Phase 8 — Présentation client « prête à remettre »

Demande : une présentation haut de gamme, inspirée des documents des banques d'affaires, avec
graphiques, pour présenter l'évaluation au client.

## Décisions de l'utilisateur

1. **Formats** : PowerPoint modifiable (graphiques natifs, retouchables) **et** PDF.
2. **Nom de code** facultatif par dossier (ex. « Projet Atlas ») : il remplace la dénomination sur
   la couverture, dans les pieds de page et dans le nom du fichier.
3. **Émetteur** : Optivy et le nom, la fonction, l'e-mail et le téléphone du conseiller, saisis une
   fois (page « Réglages »).

## Architecture (`backend/app/presentation/`)

- `modele.py` : présentation indépendante du format (diapositives, blocs KPI / puces / tableau /
  graphique ; graphiques : histogramme, pont, football field).
- `contenu.py` : construction à partir de `evaluer_dossier()`. Aucun calcul nouveau : mêmes
  chiffres que l'écran, le rapport et l'Excel. Chaque page porte une phrase-message (le constat)
  et sa source.
- `pptx_rendu.py` (python-pptx) : 16:9, graphiques PowerPoint natifs. C'est le seul endroit où des
  montants deviennent des nombres binaires, au dernier moment, pour les données des graphiques
  (exigence de python-pptx). Textes et tableaux restent issus du Decimal.
- `pdf_rendu.py` + `templates/` (WeasyPrint) : mêmes pages, graphiques SVG calculés en Decimal
  (`svg.py`) ; géométrie commune dans `charte.py`.
- API :
  - `GET /dossiers/{id}/presentation.pptx` ;
  - `GET /dossiers/{id}/presentation.pdf` (crée la version « Présentation client émise ») ;
  - `GET/PUT /reglages/emetteur`.
- Interface :
  - carte « Présentation client » à l'écran Rapport ;
  - champ « Nom de code » à l'étape Dossier ;
  - page « Réglages » (lien dans l'en-tête).
- Base de données : table `reglage` et colonne `dossier.nom_code`. **Mise à jour automatique des
  bases existantes** (`ajouter_colonnes_manquantes`) : les colonnes ajoutées par une nouvelle version
  sont créées au démarrage, sans perte des dossiers.

## Plan de la présentation

1. Couverture (nom du projet, objet, date d'évaluation, émetteur, « Strictement confidentiel »).
2. Avertissement : texte type, à faire valider juridiquement.
3. Sommaire.
4. Section « Synthèse » : valeur, fourchette, quote-part, valeur par action, méthodes retenues,
   points clés.
5. Section « La société » :
   - profil ;
   - performance historique (activité, EBITDA, résultat net, marges) ;
   - structure financière (capitaux propres, dette nette, ratios) ;
   - pont EBITDA comptable → normatif.
6. Section « Évaluation » :
   - méthodologie (méthodes retenues et écartées avec motif) ;
   - une page par méthode retenue (pour le DCF : flux projetés et sensibilité WACC × g) ;
   - football field ;
   - de la valeur 100 % à la valeur par titre.
7. Section « Conclusion » : commentaire de l'analyste, ou à défaut la trame factuelle, présentée
   comme telle.
8. Annexes : hypothèses de marché et sources, ratios sur la période, documents analysés.
9. Contact.

## Charte et lisibilité

- Fond blanc, primaire #14526C, marque #3EB8EB, typographie Inter (PDF) / Arial (PowerPoint, police
  présente partout).
- Palette des séries : palette validée de l'outil (cyan, orange, violet ; écart de couleur ≥ 24 pour
  les daltoniens). Une série seule est en primaire.
- Contraste du cyan et de l'orange < 3:1 : les valeurs sont donc toujours écrites sur les barres.
- Un seul axe des valeurs par graphique, légende dès deux séries, unité affichée (k€ / M€).

## Hypothèses prises

1. Texte d'avertissement standard, à faire valider par votre conseil juridique.
2. Version automatique à l'émission de la présentation PDF (pas du PowerPoint, qui est un document
   de travail).
3. Le nom de code ne masque pas la dénomination dans la page « Profil de la société » (document
   destiné au client lui-même).
4. Logo : le seul fichier disponible fait 132 × 175 pixels. Une version haute définition (PNG
   ≥ 600 px ou SVG) améliorerait la netteté de la couverture.

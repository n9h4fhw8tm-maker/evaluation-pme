# Phase 13 — Questionnaire client et brouillon d'e-mail

Décisions de l'utilisateur (07/12/2026, phase 12 Q2, Q4, Q16, Q18) : questionnaire **sur la
plateforme**, **non contraignant** si le client ne répond pas ; **brouillon d'e-mail** pour ce
qui manque ; saisie simple des dépenses non admises par exercice ; aucune IA.

## 1. Fonctionnement

- Nouvelle étape « Questionnaire client » (après Validation, avant Retraitements).
- Toutes les réponses sont facultatives ; un questionnaire vide est accepté. Sans réponse, la
  question reste « information requise » et part dans le brouillon d'e-mail.
- Les réponses alimentent aussitôt le moteur de retraitement (recalcul complet, D6).
- Hiérarchie des preuves (processus OPTIVY, P4) : une réponse est une **déclaration du
  dirigeant** ; sans pièce, le retraitement est au mieux de défendabilité C et n'est jamais
  « recommandé ». La case « pièce reçue » le relève au niveau des pièces.
- Brouillon d'e-mail : objet, corps (questions sans réponse avec les documents utiles, puis
  documents attendus pour les réponses données), rappel du caractère facultatif, signature des
  Réglages ; aucun envoi : « Copier » ou « Ouvrir dans la messagerie » (lien `mailto:`). Les
  recherches en ligne suggérées sont destinées à l'analyste et n'y figurent pas.
- Rapport PDF : informations communiquées par le client (avec l'état de la pièce) et
  informations encore demandées.

## 2. Contenu du questionnaire et effet sur les règles

| Section | Champs | Effet (famille) |
|---|---|---|
| A. Dirigeants | Fonction (pas de nom), statut, temps consacré, actionnaire passif, coût total par exercice, repère de marché propre et sa source, compte utilisé ; pièces reçues | Coût effectif = Σ coûts déclarés ; coût de marché = rémunération brute (propre ou repère général) × temps consacré × (1 + ONSS), nul pour un actionnaire passif ; effet = effectif − marché (C sans pièce, B avec) |
| C. Locaux | Propriété / location tiers / location partie liée, surface (m²), loyer payé par exercice, bail reçu | Loyer lié aligné sur le marché (loyer/m² × surface) ; surface reprise pour l'immeuble ; locaux non liés : alignement sans objet (D) |
| E. Frais de groupe | Frais facturés par exercice, service réel (oui / non), pièces | Sans service réel : prix de pleine concurrence nul, frais neutralisés (C, B avec pièces) ; « ne pas retraiter » devient D |
| F. Dépenses privées, DNA | Dépenses privées par exercice, pièces ; dépenses non admises (ISOC) par exercice | Avec pièces : montant prouvé (A) ; sans pièce : estimation (C, jamais recommandée) ; DNA citées dans le constat |
| H. Subsides | Récurrents / ponctuels / en partie ponctuels | Ponctuels : retrait recommandé (à valider) ; récurrents : maintien ; mixtes : information requise |
| L. Clients | Part des cinq premiers clients | Constat ; concentration ≥ 50 % signalée (risque à refléter dans le taux, pas dans l'EBITDA) |
| Autres questions | Réponse libre et « document reçu » pour chaque question issue de l'analyse | Question marquée répondue ; réponse reprise dans le rapport |

## 3. Technique

- Modèle `app/models/questionnaire.py` (`Questionnaire`, `Dirigeant`, `ReponseQuestion`),
  `Dossier.questionnaire`, colonne JSON `dossier.questionnaire` (ajoutée au démarrage),
  sauvegarde JSON et versions.
- Règles : `retraitements/detection.py` (`_couts_dirigeants`, familles A, C, E, F, H, L ;
  `marquer_reponse`) ; `QuestionClient.cle|repondue|reponse|document_recu`.
- E-mail : `services/courriel.py` (fonction pure). API : `GET|PUT /dossiers/{id}/questionnaire`,
  `GET /dossiers/{id}/questionnaire/courriel`.
- Écran : `pages/dossier/Questionnaire.tsx`, `api/questionnaire.ts` ; page Retraitements :
  questions marquées « Répondue », lien vers le questionnaire.

## 4. Hypothèses (validées par l'utilisateur le 07/12/2026)

1. Aucun nom de personne n'est demandé (fonction seulement), par confidentialité.
2. Coût de marché d'un dirigeant calculé comme celui d'un directeur salarié (× (1 + ONSS)),
   quel que soit son statut actuel : c'est le coût de remplacement pour un repreneur.
3. Actionnaire passif : coût de remplacement nul (processus §5.A).
4. Frais de groupe sans service réel : prix de marché nul.
5. Concentration des clients signalée à partir de 50 % pour les cinq premiers clients.
6. Subsides « en partie ponctuels » : montant ponctuel à préciser (information requise).
7. Le brouillon d'e-mail ne contient ni les recherches en ligne ni les montants du dossier.

## 5. Décision de l'utilisateur (07/12/2026)

Phase 13 et hypothèses du §4 validées.

## 6. Complément (07/12/2026) : report des montants dans l'éditeur

Demande de l'utilisateur : ne pas laisser de cases vides à remplir soi-même pour les alertes à
retraiter.

- Chaque anomalie porte la série de sa rubrique (`PisteNormalisation.serie_publiee`) pour tous
  les exercices de la fenêtre : rubrique des comptes déposés (640/8, 74, 631/4, 635/8, 75, 76A,
  66A, 62, 740, 72, 649, 70 ou 9900, 9503 publié), sinon réponse du questionnaire (coût des
  dirigeants, loyer payé à une partie liée, frais de groupe, dépenses privées).
- Chaque option préremplit tous les exercices : exercice non retraité → montant publié en
  comptable et en normatif (effet nul) ; mode « neutraliser » → 0. L'éditeur affiche la ligne
  « Publié — code « libellé » » et n'enregistre que les exercices dont l'effet n'est pas nul.
- Montant non publié et questionnaire sans réponse (ex. loyer payé à une partie liée) : la
  case reste vide, faute de donnée (règle « zéro donnée inventée ») ; l'éditeur renvoie au
  questionnaire client, dont la réponse est ensuite reportée automatiquement. Repère de marché
  absent : le montant normatif reste à saisir (recherche en ligne suggérée).
- Limites signalées (demande du 07/12/2026) : chaque alerte « Information requise » affiche
  « Retraitement manuel nécessaire » (montant non publié : questionnaire, repère de marché ou
  saisie avec « Retraiter ») et chaque alerte « À valider » affiche « Validation manuelle
  nécessaire » (exclue de l'acceptation en masse) ; l'en-tête de la carte compte ces alertes,
  les options non chiffrées portent « À chiffrer : retraitement manuel », et le rapport PDF
  reprend la mention pour les alertes encore à traiter.


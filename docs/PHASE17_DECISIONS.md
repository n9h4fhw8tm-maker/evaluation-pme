# Phase 17 — Cahiers de mission d'expertise (immobilier, matériel et mobilier)

Demande du 09/12/2026 : à partir d'expertises reçues, proposer un document téléchargeable qui
présélectionne les informations nécessaires pour valoriser l'immobilier et le matériel / mobilier
de la société (actif net comptable corrigé, méthode patrimoniale), sur la base des meilleures
pratiques d'expertise.

## 1. Ce qui est produit

- `backend/app/rapport/mission_expertise.py` : `construire_mission(dossier, "immobilier" |
  "mobilier")` (fonction pure, modèle `Mission`) et `generer_docx()` (Word modifiable,
  python-docx).
- API `GET /dossiers/{id}/mission-expertise-{immobilier|mobilier}.docx`.
- Boutons de téléchargement : bandeau « Patrimoine important détecté » et demande
  « expertise immobilière » de l'écran Import ; éditeur de l'actif net corrigé (M2).

Contenu de chaque cahier :
1. Données du dossier préremplies : société, forme, BCE, siège, objet de l'évaluation, **date de
   valeur = date d'évaluation** (à défaut : clôture du dernier exercice, signalée) ; pour
   l'immobilier, occupation et surface déclarées au questionnaire, immeuble du dirigeant.
2. Valeurs comptables publiées (3 derniers exercices) : valeur nette (22, ou 23 à 27), valeurs
   d'acquisition et amortissements de l'annexe (8191 à 8196 / 8321 à 8326 en schéma complet ;
   total 8199 / 8329 sinon) et taux d'amortissement. Aucune valeur n'est proposée à l'expert.
3. Contenu attendu du rapport, avec la norme de référence : qualification et indépendance, date
   de valeur, base de valeur, identification, surfaces, environnement, méthodes, résultats.
4. Grille de contrôle à la réception du rapport (à remplir par l'analyste).
5. Références.

## 2. Exigences retenues (sources publiques)

- Base de valeur : valeur vénale / valeur de marché (EVS 1, IVS 104), hors frais d'acquisition
  et TVA ; immobilier libre d'occupation et occupé à un loyer de marché ; matériel en continuité
  d'exploitation et en réalisation (IVS 300, IVS 104 liquidation / vente forcée).
- Au moins deux méthodes réconciliées (IVS 105) : comparaison sur au moins trois transactions
  conclues (pas des prix demandés), capitalisation de la valeur locative de marché, coût de
  remplacement déprécié pour les biens spécialisés ; note de calcul recalculable.
- Environnement : extrait conforme BDES (Wallonie), inventaire de l'état du sol (Bruxelles),
  bodemattest (OVAM) ; inventaire amiante de l'employeur (Code du bien-être au travail, livre VI,
  titre 3) ; aléa d'inondation. Une valeur « hors pollution » est une hypothèse à chiffrer.
- Double comptage : installations incorporées à l'immeuble valorisées une seule fois ; matériel
  rapproché du registre des immobilisations ; biens de tiers (leasing, renting) identifiés.
- Une liste établie par la direction n'est pas une expertise (niveau de preuve « estimation de
  la société » dans M2, phase 16).

## 3. Hypothèses (à valider)

1. Format Word modifiable (l'analyste complète l'adresse et les parcelles, puis l'envoie).
2. Les trois derniers exercices importés sont repris ; un exercice reconstitué d'un comparatif
   est exclu.
3. Qualification attendue : géomètre-expert inscrit au Conseil fédéral ou évaluateur certifié
   (REV, MRICS) pour l'immobilier ; expert en matériel industriel ou commissaire-priseur pour le
   matériel.

# Phase 17 — Valeur de marché de l'immobilier et du mobilier (méthode patrimoniale), cahiers de mission

## 0. Saisie de la valeur de marché (demande du 09/12/2026, objectif principal)

Quand l'actif net corrigé (M2) est retenu, l'outil repère l'immobilier (22) et le matériel et le
mobilier (23 à 27 ; 22/27 si le bilan ne les détaille pas) et demande leur valeur de marché :
- carte « Valeur de marché de l'immobilier et du mobilier » (écran Méthodes, `#valeurs-marche`) :
  valeur comptable, valeur de marché, source, niveau de preuve ; l'enregistrement met à jour la
  valeur corrigée des postes de toutes les instances de M2 (`methodes/valeurs_marche.py`, API
  `GET|PUT /dossiers/{id}/valeurs-marche`) ; une sélection seulement proposée est alors
  enregistrée ; la fiscalité latente est calculée par M2 ;
- un bien totalement amorti (valeur comptable nulle) peut recevoir une valeur de marché ;
- « Demander au client » : demandes `comptes_expertise_immobiliere` et
  `comptes_expertise_mobilier` (questionnaire et brouillon d'e-mail), proposées quand la méthode
  patrimoniale est retenue (`retraitements/patrimoine.methode_patrimoniale_retenue` : poids de
  M2 > 0 dans la sélection enregistrée ou le préréglage proposé) ;
- alerte M2 `valeurs_marche` tant qu'un poste corporel non nul reste à sa valeur comptable ;
- bandeau « Patrimoine important » de l'écran Import : lien vers la carte.

Comme dans un rapport de réviseur, l'ANCC additionne alors la valeur d'expertise de l'immobilier
et la valeur de marché du matériel, chacune nette de la fiscalité latente sur sa plus-value.


Demande du 09/12/2026 : à partir d'expertises reçues, proposer un document téléchargeable qui
présélectionne les informations nécessaires pour valoriser l'immobilier et le matériel / mobilier
de la société (actif net comptable corrigé, méthode patrimoniale), sur la base des meilleures
pratiques d'expertise.

## 1. Cahiers de mission (complément facultatif)

- `backend/app/rapport/mission_expertise.py` : `construire_mission(dossier, "immobilier" |
  "mobilier")` (fonction pure, modèle `Mission`) et `generer_docx()` (Word modifiable,
  python-docx).
- API `GET /dossiers/{id}/mission-expertise-{immobilier|mobilier}.docx`.
- Liens de téléchargement : carte de saisie (avec la demande au client) et demande
  « expertise immobilière » de l'écran Import.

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

## 3. Hypothèses (validées le 09/12/2026)

0. Méthode patrimoniale « retenue » = M2 avec un poids > 0 (sélection enregistrée ou préréglage
   proposé) ; la saisie s'applique aussi à la variante liquidative (décotes en plus).

1. Format Word modifiable (l'analyste complète l'adresse et les parcelles, puis l'envoie).
2. Les trois derniers exercices importés sont repris ; un exercice reconstitué d'un comparatif
   est exclu.
3. Qualification attendue : géomètre-expert inscrit au Conseil fédéral ou évaluateur certifié
   (REV, MRICS) pour l'immobilier ; expert en matériel industriel ou commissaire-priseur pour le
   matériel.

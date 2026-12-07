# Phase 10 — Alertes de normalisation de l'EBITDA (quality of earnings)

Objectif (demande utilisateur du 01/12/2026) : vérifier que les deux documents de référence sont
intégralement pris en compte et créer des **alertes automatiques pour chaque normalisation de
l'EBITDA**, avec la possibilité de **décider comment les traiter**.

Documents (publics) :

- **[QoE]** BDO USA, « Purchase Price Wars – EBITDA vs. Adjusted EBITDA and why it matters »
  (2016) — analyse de la qualité des résultats dans une transaction.
- **[IRE]** IRE-ITAA, note technique concernant la mission de valorisation dans le cadre du nouvel
  article 102 du CIR 1992.

## 1. Couverture des documents

| Élément du document | Prise en compte |
|---|---|
| [QoE] EBITDA publié → ajustements de la direction → ajustements issus des diligences | Origine de chaque retraitement : « proposé par la direction (à vérifier) » / « diligences de l'analyste » ; pièce justificative ; rapport PDF |
| [QoE] Ajustements dans les deux sens | Détection des écarts à la hausse comme à la baisse ; effet signé (charge : comptable − normatif ; produit : normatif − comptable) |
| [QoE] Pièces justificatives, scepticisme | Champ « pièce justificative » ; décision « écartée / vérifiée » avec justification obligatoire |
| [QoE] Analyse des tendances de croissance et de marge (revenu exceptionnel) | Détecteur `activite_exceptionnelle` ; modèle « activité exceptionnelle » |
| [QoE] Litiges | Point de contrôle `litiges_restructuration` ; modèles litiges, honoraires, autres charges inhabituelles (640/8) |
| [QoE] Frais de gestion facturés par l'actionnaire | Point de contrôle `parties_liees` ; modèle frais de gestion intragroupe |
| [QoE] Dépenses personnelles du propriétaire | Point de contrôle `frais_prives` ; modèle avantages de toute nature |
| [QoE] Créances douteuses, dépréciations de stocks inhabituelles | Détecteur `reductions_valeur` (631/4) ; modèle réductions de valeur exceptionnelles |
| [QoE] Indemnités de licenciement, restructuration (remplacement des postes) | Point de contrôle ; modèle indemnités de licenciement (aide : poste remplacé ?) |
| [QoE] Rémunérations variables non récurrentes | Modèle dédié (alternative du point « dirigeant ») |
| [QoE] Plus- et moins-values de cession | 76A / 66A exclus automatiquement ; détecteur 74 (cessions courantes) ; contrôle de récurrence des 76A / 66A |
| [QoE] Indemnités d'assurance | Détecteur 74 ; modèle indemnités d'assurance |
| [QoE] Écarts aux normes comptables, ajustements d'audit non comptabilisés, écritures de clôture | Point de contrôle `ajustements_audit` ; modèle dédié ; exercice de durée irrégulière signalé |
| [QoE] Reprises de provisions constituées antérieurement | Détecteur `provisions` (635/8, reprises négatives comprises) |
| [QoE] Reclassements (exploitation ↔ financier) | Point de contrôle `reclassements` ; modèle de reclassement ; détecteur des produits financiers (75) |
| [QoE] Acquisitions et cessions | Détecteur `variation_perimetre` (28) ; modèle pro forma |
| [QoE] Carve-out (allocations de frais de groupe) | Couvert par « frais de gestion intragroupe au prix de marché » |
| [IRE] EBITDA récurrent pour DCF et multiples | Déjà en place (phase 9 : moyenne pondérée des années de référence) |
| [IRE] Actifs non opérationnels ; immeuble utilisé = cash-like si loyer de marché budgété | Détecteur `immeuble` (22 / total du bilan) ; modèles immeuble hors exploitation + loyer de marché |
| [IRE] Fonds de roulement anormal | Alerte `bfr_anormal` reliée au contrôle du BFR (phase 3) |
| [IRE] Engagements hors bilan (debt-like) | Détecteur `engagements_hors_bilan` (9149, 9501, 9502) ; modèle dette assimilée |
| [IRE] Combinaison approche par les coûts + approche par les revenus « tout à fait exceptionnelle », généralement déconseillée | Alerte de synthèse `combinaison_patrimoniale_rendement` |
| [IRE] Valeur de liquidation comme minimum | Alerte de synthèse `sous_valeur_liquidative` |
| [IRE] Phrase obligatoire sur les informations prospectives | Rapport PDF (Limites) et présentation client (Avertissement) |
| [IRE] Latence fiscale dans l'actif net | Déjà en place (M2, phase 4) |
| [IRE] Formule forfaitaire de l'art. 102 CIR (fonds propres + 4 × EBITDA fiscal) | Non intégrée le 01/12/2026, puis **intégrée en phase 11** (méthode M11, docs/PHASE11_DECISIONS.md) |
| [IRE] Facteurs ESG, contenu de la lettre de mission | Hors du périmètre calculé (relèvent du rapport rédigé par l'analyste) |

## 2. Détection (`backend/app/retraitements/detection.py`, fonction pure)

- **Anomalies chiffrées** (années de référence pondérées uniquement) : un poste s'écarte de la
  médiane des années de référence (à défaut de la fenêtre, au moins trois exercices connus) de
  plus de `seuil_piste_ecart` (50 %) **et** de plus de `seuil_piste_materialite` (1 %) de
  l'activité moyenne. Postes : 74, 640/8, 631/4, 635/8, 75 ; frais de personnel 62 comparés au
  dernier exercice (`seuil_piste_personnel`, 10 %) ; variation d'activité (`seuil_piste_croissance`,
  25 %, et écart à la croissance médiane) ; 76A / 66A publiés dans au moins 3 exercices ;
  variation des immobilisations financières (28) > 5 % du total du bilan ; BFR anormal.
- **Proposition** : valeur comptable de l'exercice, valeur normative = médiane ; l'éditeur est
  prérempli, l'analyste ajuste selon les pièces.
- **Points de contrôle** (toujours présents) : rémunération du dirigeant (« attention » si aucun
  personnel salarié), parties liées (« attention » si créances sur dirigeants, 9500), frais privés,
  litiges / restructuration, ajustements d'audit, reclassements ; subsides (740) ; non-récurrents
  publiés ; immeuble ; engagements hors bilan ; exercice de durée irrégulière.
- Pourquoi la médiane des années de référence : un niveau ancien, abandonné, ne doit pas faire
  signaler les années récentes cohérentes entre elles (constaté sur un dossier réel).
- Seuils : `config/parametres_belgique.yaml`, `a_verifier: true` (hypothèses de l'outil), modifiables
  par dossier comme toute hypothèse.

## 3. Décision de l'analyste

- **Retraiter** : ouvre l'éditeur avec le modèle proposé (ou un modèle alternatif), les montants
  proposés, l'origine et la pièce justificative ; le retraitement porte l'identifiant de l'alerte
  (`Retraitement.piste`) → statut « retraitée ».
- **Écarter** (anomalie jugée normale) / **Vérifié, rien à retraiter** (point de contrôle) :
  justification obligatoire, horodatée (`Dossier.decisions_pistes`, colonne JSON) ;
  **Rouvrir** annule la décision.
- Identifiant d'une anomalie = détecteur + années : une nouvelle année anormale rouvre l'alerte.
- Retraitements saisis avant la phase 10 : rattachés aux points de contrôle par leur modèle de
  bibliothèque.
- API : `PUT /dossiers/{id}/pistes/{piste}` (`statut`, `justification`),
  `DELETE /dossiers/{id}/pistes/{piste}` ; alertes dans `GET /dossiers/{id}/analyse` → `pistes`.

## 4. Restitution

- Page Retraitements : carte « Alertes de normalisation » (anomalies, puis points de contrôle ;
  « Que vérifier ? », codes BNB, source ; alertes traitées masquées par défaut).
- Rapport → Avant diffusion : nombre d'alertes à traiter.
- Rapport PDF, section 4 : tableau des alertes et décisions ; origine et pièce de chaque
  retraitement ; limites : anomalies non traitées, phrase obligatoire sur le prospectif.
- Synthèse : alertes IRE-ITAA (combinaison patrimoniale + rendement, valeur inférieure à la valeur
  liquidative).
- Bibliothèque : 32 modèles (13 nouveaux).

## 5. Correctif

- Un poids nul (`0 / 1,0`) était sérialisé « 0E+1 » et faisait planter l'écran Retraitements
  (formatage des taux). `NormalisationRetenue.poids` est désormais typé `Taux` (sérialisation en
  notation décimale) ; test de non-régression.

## 6. Hypothèses prises (validées par l'utilisateur le 01/12/2026)

1. Seuils de détection : écart 50 %, matérialité 1 % de l'activité, personnel 10 %, croissance
   25 %, immeuble 30 % du bilan, périmètre 5 % du bilan.
2. 76A / 66A « douteux » s'ils sont publiés dans au moins 3 exercices de la fenêtre.
3. Points de contrôle de diligence toujours affichés (6) : ils disparaissent une fois vérifiés.
4. Les alertes de synthèse IRE-ITAA sont des avertissements, jamais des blocages.

Phase 12 : la détection est reprise par le moteur de retraitement (docs/PHASE12_DECISIONS.md) ;
l'écart de 50 % et la matérialité de 1 % sont remplacés par la variation de 30 % et la matérialité
P5 du processus OPTIVY ; les seuils personnel (10 %) et immeuble (30 %) sont conservés.

## 7. Décisions de l'utilisateur (01/12/2026)

1. Valeur fiscale forfaitaire de l'art. 102 CIR : non intégrée (décision remplacée le 07/12/2026 :
   méthode M11, phase 11).
2. Seuils par défaut : validés (`a_verifier: false` dans le YAML).
3. Phases 8, 9 et 10 validées.

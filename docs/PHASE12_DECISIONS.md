# Phase 12 — Moteur de retraitement de l'EBITDA (processus OPTIVY v1.0)

Demande utilisateur du 07/12/2026 : automatiser la section « Retraitements » selon le processus
« Moteur de retraitement de l'EBITDA (sociétés belges non cotées) », OPTIVY v1.0, décembre 2026.

## 1. Décisions de l'utilisateur (07/12/2026)

| # | Question | Décision |
|---|---|---|
| 1 | IA ou règles | **Tout en règles codées, le plus précis possible ; aucune IA** (le texte du processus, écrit pour une IA, sert de spécification) |
| 2 | Questionnaire client | Oui, non contraignant (phase 13) |
| 3 | Annexe | Rubriques chiffrées de l'annexe et mandataires du dépôt ; pas le texte libre |
| 4 | Dépenses non admises | Saisie simple par exercice (phase 13, questionnaire) |
| 5 | Repères de marché | Saisis par dossier avec leur source ; **recherche en ligne suggérée à l'utilisateur, seulement si l'information manque** |
| 6 | ONSS, rémunération minimale ISOC | Recherchés et inscrits au YAML, **source toujours citée dans le calcul** |
| 7 | Seuils | « Les plus optimaux » : choix délégué à l'outil (§4) |
| 8 | Application | Rien n'entre dans l'EBITDA des méthodes sans accord ; **acceptation en masse possible** ; justification dans le rapport et la synthèse |
| 9 | Statuts | Statut proposé par l'outil + décision de l'analyste |
| 10 | Options | Au moins deux par anomalie ; **retraitements exercice par exercice** (non-récurrents signalés chaque année) avec **l'endroit et le libellé de la rubrique** dans les comptes |
| 11 | Contrepartie (P6) | Rappel seulement |
| 12 | Réglages du dossier | Base de valeur, convention IFRS 16, traitement de l'immobilier |
| 13 | Pro forma | Colonne séparée, hors EBITDA normalisé tant qu'ils ne sont pas acceptés |
| 14 | Base d'EBITDA | Inchangée (poids 20 / 30 / 50 validés en phase 9) |
| 15 | Export JSON du format §9 | Non |
| 16 | Questions au client | Questionnaire sur la plateforme + brouillon d'e-mail pour ce qui manque (phase 13) |
| 17 | Données inaccessibles hors ligne | Demander à l'utilisateur une recherche sur un site conseillé |
| 18 | Découpage | Phase 12 = moteur ; phase 13 = questionnaire et e-mail ; pas d'IA |

## 2. Moteur (`backend/app/retraitements/`, fonctions pures)

- `qoe_modele.py` : familles A à N, options (`OptionRetraitement` : montants par exercice signés,
  préremplissage, sens, défendabilité A à D, avantages, risques, contrepartie, hypothèses et
  sources, modèle de bibliothèque, niveau du pont, pro forma), localisations, questions,
  recherches suggérées, revue, pont par famille, alertes, `Seuils`.
- `detection.py` : règles par famille, test P3, matérialité P5, recommandation (§6.6 :
  défendabilité la plus élevée, puis l'option la plus prudente ; jamais D ni pro forma), statut
  proposé (§6.7), codes d'affichage « A-01 », statut de décision.
- `qoe_synthese.py` : contrôles de cohérence (N), revue des 14 familles, pont « EBITDA publié →
  normalisé » par famille (variantes « avec suggestions à valider » et « avec pro forma »),
  alertes globales P10, questions priorisées, niveau de confiance.
- `services/pistes.py` : accepter une option (retraitements par exercice marqués `option`,
  justification automatique avec défendabilité et source, ou décision « ne pas retraiter »),
  accepter toutes les recommandations, rouvrir (supprime seulement les retraitements créés par
  l'acceptation).
- API : `POST /dossiers/{id}/pistes/{piste}/accepter` (`option`, `justification`),
  `POST /dossiers/{id}/pistes/accepter-recommandations`, `PUT|DELETE /dossiers/{id}/pistes/{piste}`
  (rejet justifié, réouverture) ; `GET /dossiers/{id}/analyse` → `pistes`, `qoe`.

## 3. Règles par famille (rubriques vérifiées dans `codes_bnb.csv`)

| Famille | Déclencheurs (comptes publiés) | Options principales |
|---|---|---|
| A | Aucun personnel (62 ou ETP nuls) ; 695 / 696 en affectation ; 9503 (complet, publié) sous le plancher fiscal ; variation de 9503 > 30 % | Coût de marché (brut × (1 + ONSS)) − coût effectif (B) ; directeur recruté si cession à 100 % (C) ; 695 + 696 portés en charge (B, « à valider ») ; ne pas retraiter (C) |
| B | 76A / 66A (chaque exercice, détail 6.12 du complet) ; 640/8 > 30 % de la médiane ; activité hors tendance > 30 % | Exclusion automatique conservée (A) ou réintégration si récurrent (P3) ; ramener à la médiane (B, à valider) ; neutraliser la marge exceptionnelle (B, à chiffrer) |
| C | Immeuble (22) significatif ou traitement « hors exploitation » ; loyers à des parties liées | Loyer normatif = loyer/m² × surface (B) ; ne pas retraiter si dans l'exploitation (A) |
| D | Location-financement (25), convention post-IFRS 16 | Pre-IFRS 16 : aucun retraitement (A) ; post : rajouter les loyers (C) + dette de location |
| E | 28, 9501, 9502, 9294, 9295 | Pleine concurrence (B) ; pro forma autonome (C) |
| F | 9500 (compte courant débiteur) | Montant prouvé (A) ; estimation sans pièce (C, jamais appliquée) |
| G | 62 d'une année de référence ≠ dernier niveau (> 10 %) ; ETP en hausse ou baisse > 10 % | Alignement (C) ; pro forma année pleine (C) ; ne pas retraiter (B) |
| H | 740 (annexe du complet) | Retirer les aides ponctuelles (B) ou garder les aides récurrentes (P3) |
| I | 631/4 dotées ≥ 2 des 3 derniers exercices ; 631/4, 635/8 inhabituels (EBIT) | Coût normatif moyen réintégré (B) |
| J | 72 > 5 % de l'activité ; 649 | Déduire la production non soutenue (C) ; neutraliser 649 (A) |
| K | 490/1, 492/3 en forte variation ; exercice ≠ 12 mois ; ajustements d'audit ; reclassements | Reclassement documenté (A) |
| L | 28 en forte variation ; concentration des clients | Retirer l'activité arrêtée (B) ; pro forma (C) |
| M | 74 > 30 % de la médiane | Ramener à la médiane (B, à valider) |
| N | 9901 recalculé (complet : 70/76A − 60/66A ; abrégé : 9900 − 62 − 630 − 631/4 − 635/8 − 640/8 + 649 − 66A) ; rubriques négatives ; exercice manquant | Contrôles (alerte critique si écart) |
| Hors EBITDA | 75 inhabituel ; engagements hors bilan ; BFR anormal | Pont de valeur seulement |

Codes non utilisés car absents des modèles BNB ou non vérifiés : 618 et 6201 (comptes PCMN, pas
des rubriques) ; 1003, 1013, 1023 (bilan social, `TODO-VERIFIER`) → l'effectif vient de 9087.

## 4. Seuils retenus (choix délégué à l'outil)

| Paramètre | Valeur | Motif |
|---|---|---|
| `seuil_qoe_variation` | 30 % | Valeur du processus (§5.B) ; l'écart à 2 écarts-types n'est pas retenu : 3 à 5 exercices ne donnent pas un écart-type fiable |
| Matérialité P5 | min(3 % de l'EBITDA publié, 0,5 % du CA s'il est publié, 5.000 €) | Valeurs du processus ; le CA n'est utilisé que s'il est publié (jamais extrapolé) |
| `qoe_annees_recurrence` | 3 (récurrent si présent ≥ 2 fois) | Processus (P3) |
| `seuil_qoe_alerte_ajustements` | 25 % (somme des valeurs absolues) | Processus (P10) ; valeurs absolues pour ne pas masquer des ajustements de sens contraires |
| `seuil_qoe_production_immobilisee` | 5 % de l'activité | Le processus laisse « X % » : 5 % retenu, validé le 07/12/2026 (aucun blanc) |
| `seuil_piste_personnel`, `seuil_piste_immeuble` | 10 %, 30 % | Validés en phase 10, conservés |
| `seuil_piste_materialite` | supprimé | Remplacé par la matérialité P5 |
| `seuil_piste_ecart`, `seuil_piste_croissance` | 50 %, 25 % | Conservés pour M11 seulement (validée en phase 11) |

## 5. Paramètres sourcés (YAML)

- `onss_taux_patronal_marchand` = 25 % (Securex Lex4You ; fichier des taux de l'ONSS) —
  `a_verifier: true`.
- `isoc_remuneration_minimale_dirigeant` = 45.000 € (art. 215, al. 3, 4° CIR 92, jusqu'à
  l'exercice d'imposition 2026) et `isoc_remuneration_minimale_dirigeant_2027` = 51.000 € (loi du
  15/07/2026 selon l'OECCBB ; texte officiel à vérifier) — `a_verifier: true`. Plancher de
  cohérence uniquement, jamais un repère de marché.
- `benchmark_remuneration_dirigeant_brute`, `benchmark_loyer_m2`, `surface_exploitee_m2` :
  aucune valeur par défaut ; saisis avec leur source (page Retraitements, « Repères de marché »).

## 6. Hypothèses (validées par l'utilisateur le 07/12/2026)

1. Seuil de production immobilisée : 5 % de l'activité (aucun seuil laissé en blanc).
2. Matérialité : le chiffre d'affaires n'entre dans le seuil P5 que s'il est publié.
3. Alerte P10 calculée sur la somme des valeurs absolues des retraitements acceptés (et de
   l'exclusion automatique des 76A / 66A).
4. **Test P3 non concluant avec moins de 3 exercices** (révisé après vérification en ligne : la
   pratique de la due diligence juge la récurrence sur un historique suffisant, sans durée
   standard ; un guide recommande cinq ans). Aucune présomption de récurrence n'est tirée de deux
   exercices : un non-récurrent publié dans les deux passe « à valider », avec une demande des
   comptes antérieurs.
5. 9503 n'est utilisé que s'il est publié (schéma complet) ; il couvre tous les administrateurs.
6. Rémunération versée en affectation (695 / 696) : portée en charge proposée « à valider »
   (elle peut s'ajouter à une rémunération de marché).
7. Une anomalie « ne pas retraiter » acceptée est enregistrée comme décision « non retraitée »
   avec justification automatique.

## 7. Restitution

- Page Retraitements : carte des anomalies par famille (statut proposé, recommandation et
  montants, détail « Options, localisation et questions », Accepter / Modifier / Rejeter),
  bouton « Accepter les N recommandation(s) », points mineurs ; pont par famille ; questions au
  client avec la recherche suggérée ; revue des familles ; repères de marché.
- Écran Dossier : base de valeur, convention IFRS 16, traitement de l'immobilier.
- Synthèse : « Normalisation de l'EBITDA » (EBITDA publié et normalisé par exercice, alertes,
  décisions et justifications).
- Rapport PDF (section 4) : pont par famille, anomalies avec option recommandée et décision,
  revue des familles, informations demandées au client.

## 8. Sources

- Processus de retraitement de l'EBITDA OPTIVY v1.0 (décembre 2026), fourni par l'utilisateur.
- Avis CNC 2016/24 (non récurrents) et 2016/15 (rémunération des dirigeants), cités par le
  processus.
- Art. 215 CIR 92 ; OECCBB, « Faut-il porter la rémunération du dirigeant à 51.000 EUR ? ».
- Securex Lex4You et ONSS (socialsecurity.be) pour le taux de cotisations patronales.
- Récurrence (P3) : TIKR, « How to Adjust Financial Statements for One-Time Items » (examen des
  répétitions sur plusieurs années, cinq ans recommandés) ; Windes, « Non-recurring expenses »
  (charges « non récurrentes » contestées par les acheteurs) ; Crowe, « Assess the Earnings a
  Buyer Can Reasonably Rely On ».

## Complément du 09/12/2026 — immeuble appartenant au dirigeant (décision de l'utilisateur)

Constat : un immeuble utilisé par la société mais appartenant au dirigeant (à titre personnel ou
via une société liée) n'est pas un actif de la société ; l'outil ne faisait que ramener le loyer
payé au prix du marché (famille C). Décision : **valoriser l'immeuble à part**.

- Saisie à l'écran Synthèse (carte « Immeuble du dirigeant (hors société) »), API
  `GET|PUT /dossiers/{id}/immeuble-dirigeant`, `Dossier.immeuble_dirigeant`
  (`models/immeuble.py`), sauvegarde JSON et versions comprises.
- Valeur (`synthese/immeuble.py`, décision « les deux ») : valeur d'expertise saisie (centrale)
  et/ou capitalisation du loyer de marché (loyer annuel ÷ taux de rendement locatif brut, à
  saisir avec sa source) ; fourchette = min / max des deux. Loyer de marché = loyer saisi pour
  l'immeuble, sinon loyer par m² × surface. Valeur vénale hors frais d'acquisition et hors
  fiscalité du vendeur.
- Valeur des titres inchangée : l'EBITDA supporte un loyer de marché ; le retraitement de la
  famille C utilise le même loyer que l'immeuble (cohérence P6). Alertes : loyer au dirigeant
  non déclaré au questionnaire (indiquer « locaux loués à une partie liée », loyer 0 si mise à
  disposition gratuite) ; retraitement du loyer encore à valider ; immeuble non valorisé.
- Immeuble cédé avec la société : **valeur de l'ensemble cédé** = valeur des titres évalués +
  valeur de l'immeuble, borne par borne, affichée à l'écran Synthèse et dans le rapport PDF
  (section 7), sans modifier la valeur des titres.

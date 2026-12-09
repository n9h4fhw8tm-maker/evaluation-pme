# Phase 16 — Paramètres de marché en un clic, patrimoine important, preuve des réévaluations

Demandes de l'utilisateur (09/12/2026), après la comparaison avec un rapport de réviseur
(actif net corrigé ; rapport non versionné, confidentiel) : mettre à jour en un clic toutes les
données saisies à la main qui ont une source fiable ; détecter à l'import un patrimoine
important et proposer le préréglage adapté ; afficher le niveau de preuve des réévaluations.

## 1. Paramètres de marché en un clic (`services/marche.py`)

| Paramètre | Source téléchargée | Période |
|---|---|---|
| `rf_olo_10_ans` | BCE, série IRS.M.BE.L.L40.CI.0000.EUR.N.Z (Belgique, obligations d'État à 10 ans, moyenne mensuelle) | mois de la date d'évaluation (à défaut : dernier publié) |
| `prime_risque_marche` | A. Damodaran (NYU Stern), Country Risk Premiums : prime d'un marché mature (implied ERP) ; prime pays Belgique indiquée, non ajoutée (comprise dans l'OLO) | dernière mise à jour (avertissement si > 6 mois de la date d'évaluation) |
| `taux_credit_entreprises` (nouveau) | BCE, série MIR.M.BE.B.A2I.AM.R.A.2240.EUR.N (Belgique, coût composite des nouveaux crédits aux sociétés non financières) | mois de la date d'évaluation |

- Écran Méthodes, carte « Mise à jour des paramètres de marché » : « Vérifier les sources »
  (téléchargement à la demande), comparaison dossier / publié, sélection, « Appliquer au
  dossier ». Rien n'est appliqué sans clic ; les valeurs sont téléchargées à nouveau par le
  serveur à l'application (jamais reprises du navigateur) et deviennent des hypothèses du
  dossier avec leur source (série, période, date de téléchargement).
- API : `GET /dossiers/{id}/parametres-marche`, `POST /dossiers/{id}/parametres-marche/appliquer`.
- `taux_credit_entreprises` sert de taux par défaut du crédit d'acquisition (M9) et du coût de la
  dette (M4) quand ils ne sont pas saisis (étape tracée).
- **Taux légaux** (ISOC, rémunération minimale, précompte, TVA, ONSS, droits d'enregistrement) :
  aucune source téléchargeable ; listés « à vérifier » (marqués à vérifier ou datés de plus de
  12 mois) avec le lien officiel (SPF Finances, Fisconetplus, ONSS, administrations fiscales
  régionales). Les repères de rémunération et de loyer restent à saisir (recherches suggérées).
- Seules des données publiques sont téléchargées ; aucune donnée du dossier n'est envoyée.

## 2. Patrimoine important (`retraitements/patrimoine.py`)

Signaux (dernier exercice) :
1. (22 + 28 + 50/53) ÷ 20/58 ≥ `seuil_art102_patrimonial` (50 %) ;
2. 22 ÷ 20/58 ≥ `seuil_piste_immeuble` (30 %) ;
3. immeuble détenu (22 > 0) et immobilisations corporelles amorties à ≥
   `seuil_patrimoine_amortissement` (**70 %**, à valider) : 8329 ÷ 8199.

Pour un bilan PDF de logiciel comptable, 8199 et 8329 sont reconstitués par numéro de compte
(soldes débiteurs et créditeurs des comptes 22 à 27). Détection → bandeau à l'écran Import
(signaux chiffrés, bouton « Appliquer le préréglage ») ; préréglage proposé par défaut quand
aucun profil n'est choisi ; information manquante « Expertise du bien immobilier » (priorité
importante). Préréglage **« Évaluation patrimoniale »** : M2 actif net corrigé 100 % ; M1 et
M11 (forfait art. 102) affichés en comparaison, hors pondération ; motifs d'exclusion du DCF et
des multiples repris dans le rapport.

## 3. Correctif : annexe d'un document comptable

Un exercice issu d'un document comptable ou d'une balance (sans dépôt BNB) n'a pas d'annexe :
une rubrique d'annexe absente (investissements 8169…) est désormais **inconnue**, et non nulle
(`ComptesExercice.depot_publie`). Un exercice entièrement saisi à la main reste traité comme un
dépôt.

## 4. Preuve des réévaluations (M2)

Chaque poste réévalué peut porter sa preuve : expertise indépendante, estimation de la
société, estimation de l'analyste. Le tableau ANC → ANCC l'affiche ; une alerte totalise les
plus-values sans expertise indépendante (montant, part de l'ANCC) « à corroborer ».

## 5. Hypothèses (validées le 09/12/2026)

1. Prime de risque : prime d'un marché mature de Damodaran (prime pays non ajoutée, l'OLO
   belge l'intégrant) ; avertissement si l'estimation date de plus de 6 mois.
2. OLO et crédit : moyenne mensuelle du mois de la date d'évaluation.
3. Coût du crédit aux entreprises (BCE) comme taux par défaut de M9 et Kd par défaut de M4.
4. Seuil d'amortissement des immobilisations corporelles : 70 %.
5. Préréglage patrimonial : M2 seul pondéré (100 %), M1 et M11 en comparaison.

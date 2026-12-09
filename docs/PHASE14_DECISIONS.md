# Phase 14 — Comptes de logiciel comptable en PDF et informations manquantes

Demande de l'utilisateur (09/12/2026) : lire les comptes de résultats (et bilans) en PDF produits
par un logiciel comptable pour compléter les données manquantes, calculer l'EBITDA et les
performances ; à l'import, afficher ce qui manque et permettre d'inclure ces informations dans
les questions au client. Aucune IA (décision du 07/12/2026) : règles codées uniquement.

## 1. Lecteur `extraction/pdf_comptable.py`

- **Reconnaissance** : PDF dont les 6 premières lignes contiennent « Compte de résultats » ou
  « Bilan » et au moins 3 lignes « code - libellé » (rubriques du schéma légal). Un dépôt BNB
  (modèle officiel) reste lu par `pdf_bnb.py`. Nouveau format `pdf_comptable`, source
  `document_comptable`.
- **Par numéro de compte, jamais par libellé** : chaque compte à 6 chiffres (ou plus) est rattaché
  à la rubrique BNB du préfixe le plus long de `data/pcmn_mapping.csv`, comme la balance PCMN.
  Sans détail des comptes, la rubrique du document est reprise.
- **Ancien schéma converti** (AR du 18/12/2015, transposition de la directive 2013/34/UE ; avis
  CNC 2016/24) : les logiciels présentent encore 76 / 66 « exceptionnels » et 9902 « bénéfice
  courant ». Comptes PCMN 760, 7620, 7630, 764-768 → 76A ; 761, 7621, 7631, 769 → 76B ; 660, 6620,
  6630, 664-667, 6690 → 66A ; 661, 668… → 66B. Le 9901 recalculé inclut donc 76A − 66A, comme
  dans les modèles BNB 2020+ ; le pont normatif les exclut de l'EBITDA normalisé.
- **Signes** : la colonne « Solde » montre charges et produits en positif ; le signe suit la
  rubrique sous laquelle le compte est présenté (une reprise de réduction de valeur ou une
  régularisation d'impôt négative reste négative).
- **Contrôles** (tolérance 1 €) : somme des comptes = « Total » de chaque rubrique ; 9903, 9904,
  9905 recalculés = document ; 9901 recalculé = 9901 du document + 76A − 66A. Écart → alerte
  critique ; sinon « Contrôles conformes ».
- **Période** : période explicite (« du … au … ») reprise ; année seule → exercice civil supposé,
  signalé, puis **rattaché à l'exercice du dossier clôturé la même année** à l'import
  (alerte `rattachement_annee`).
- **Traçabilité** : page et zone (bbox, Decimal) de chaque montant ; confiance 0,7 pour les
  rattachements supposés.
- **Fusion** : rang de fiabilité égal à celui de la balance (20). Un dépôt BNB l'emporte
  toujours ; le document complète les rubriques absentes. Un montant qui diffère de plus de 1 €
  de la source retenue est signalé (`ecart_sources`), sans rien remplacer.
- Rubriques 664-667 / 764-768 du PCMN : statut passé de A_VERIFIER à VERIFIE (rubriques BNB
  664/7 et 764/8 des modèles officiels, liste PCMN du processus OPTIVY §3.2).

### Bilan (vérifié sur quatre bilans réels, 09/12/2026)

- **Date** : « À la date du JJ/MM/AAAA » = date de clôture ; exercice de 12 mois supposé
  (début non indiqué), signalé.
- **Codes du document** : « 47/8 » = 47/48, « 490/1/6 » = 490/1. Un total du document sans
  détail des comptes (report du résultat 14 présenté en lignes sans numéro, rubrique sans
  comptes) est repris tel quel ; un agrégat n'est recalculé que si l'une de ses composantes est
  présente.
- **Reclassements** (compensation interdite entre créances et dettes, PCMN) :
  - clients, fournisseurs et valeurs disponibles : sur le **solde net de la rubrique** ; le
    compte de réductions de valeur 409 et les sous-comptes de paiements en circulation d'une
    banque font partie de la rubrique (sinon ils seraient reclassés à tort au passif) ;
  - dette diverse (48) de solde débiteur (compte courant d'administrateur débiteur) :
    **compte par compte** vers les autres créances (41).
- **Comptes sans rubrique** (compte d'attente 499) : non importés, montant signalé ; le bilan
  importé est déséquilibré d'autant jusqu'au classement à l'étape Validation.
- **Contrôles** : équilibre, total de l'actif et total du passif (après reclassements et hors
  comptes sans rubrique), capitaux propres 10/15 = document. Les quatre bilans réels concordent
  à 1 € près.
- Un document d'un seul état n'est pas signalé « rubriques clés absentes » pour l'autre état :
  celui-ci figure dans les informations manquantes.

## 2. État non fourni = inconnu (`core/comptes.py`)

Un exercice sans aucune rubrique du bilan (par exemple issu d'un compte de résultats seul) a ses
rubriques du bilan, de l'affectation et de l'annexe **inconnues** (`None`), jamais nulles ; sans
compte de résultats, celles du compte de résultats sont inconnues. La présence d'un état se juge
sur la section propre de chaque rubrique (« 14P » relève de l'affectation, pas du bilan).
Conséquence : fonds propres, dette nette, ANC, M11… restent indisponibles tant que le bilan
manque, au lieu de valoir 0.

## 3. Informations manquantes (`retraitements/donnees_manquantes.py`)

Liste calculée à chaque analyse (`Analyse.donnees_manquantes`), affichée à l'écran Import :

| Identifiant | Règle | Priorité |
|---|---|---|
| `comptes_aucun_exercice` | aucun exercice | importante |
| `comptes_exercices_anterieurs` | moins de 3 exercices (moyenne pondérée, test P3) | importante |
| `comptes_exercice_manquant_<date>` | trou entre deux clôtures (> durée + 5 jours) | importante |
| `comptes_bilan_<date>` | exercice sans bilan | importante |
| `comptes_resultats_<date>` | exercice sans compte de résultats | importante |
| `comptes_situation_intermediaire` | dernière clôture > 12 mois avant la date d'évaluation | importante |
| `comptes_chiffre_affaires` | 70 non publié (abrégé / micro), marge brute 9900 montrée | utile |
| `comptes_effectif` | 9087 absent alors que 62 > 0 | secondaire |
| `comptes_investissements` | acquisitions de l'exercice (annexe) inconnues | secondaire |

Chaque élément porte l'effet sur les calculs, le document à obtenir, la question et, s'il y en a,
les chiffres publiés qui la motivent. Case « Inclure dans les questions au client » (ou « Tout
inclure ») → `Questionnaire.demandes_comptables` (API
`PUT /dossiers/{id}/questionnaire/demandes-comptables`). Les éléments inclus deviennent les
premières questions au client : carte « Informations comptables demandées » du questionnaire,
brouillon d'e-mail, liste de la page Retraitements. Une réponse saisie les marque « Réponse
reçue ». Rien n'est estimé à la place d'une donnée manquante.

## 4. Hypothèses

Validées le 09/12/2026 (1 à 4, 6 et 7 ; un dépôt BNB l'emporte **toujours**) ; la lecture du
bilan (5) a été vérifiée sur les bilans réels transmis. Validés le 09/12/2026 également : les
règles de reclassement du bilan (§1, « Bilan ») et le non-import du compte d'attente 499.

1. Sans détail des comptes, les sous-rubriques mixtes de l'ancien schéma (762, 763, 764/9, 662,
   663, 664/8, 669) sont rattachées à l'exploitation (76A / 66A) : signalé, confiance 0,7.
2. Rubrique 73 de l'ancien schéma (cotisations, dons, legs et subsides) → 74.
3. Document daté d'une année seule → exercice civil, ou rattaché à l'exercice du dossier clôturé
   la même année.
4. Rang de fiabilité égal à la balance : un dépôt BNB l'emporte toujours.
5. Lecture d'un **bilan** PDF de logiciel comptable : vérifiée sur quatre bilans réels
   (totaux de l'actif, du passif et capitaux propres identiques au document).
6. Le schéma produit est l'abrégé 2020+ : 74 et 76A sont compris dans la marge brute 9900 (comme
   en abrégé BNB) et ne sont pas repris séparément.
7. Seuils des informations manquantes : 3 exercices minimum, 12 mois d'ancienneté maximum.

## 5. Suppression d'un fichier importé (demande du 09/12/2026)

Écran Import, liste « Fichiers importés » : bouton « Supprimer » (confirmation), API
`DELETE /dossiers/{id}/imports/{fichier}` (`import_depots.supprimer_import`).
- Le fichier stocké et son enregistrement sont supprimés ; il peut être réimporté ensuite.
- Les exercices non verrouillés sont **reconstitués** à partir des fichiers restants, relus dans
  leur ordre d'import avec les mêmes règles de fusion : une valeur que le fichier supprimé avait
  remplacée retrouve celle de la source suivante (par exemple la balance après suppression du
  dépôt BNB).
- Les lignes corrigées ou saisies à la main sont conservées ; un exercice sans plus aucune donnée
  est supprimé.
- Refus si un exercice verrouillé contient des valeurs du fichier (le déverrouiller d'abord).
- Les retraitements, décisions et réponses au questionnaire du dossier ne sont pas modifiés.

## 6. Sources

- AR du 18/12/2015 (transposition de la directive 2013/34/UE) et modèles BNB 2020+ (rubriques
  76A / 66A, 9900 en abrégé) — `reference/bnb/`.
- Avis CNC 2016/24 (produits et charges non récurrents), avis CNC 2016/15 (rémunération des
  dirigeants).
- PCMN (AR du 12/09/1983, plan comptable minimum normalisé) — `reference/pcmn/`.
- Processus OPTIVY de retraitement de l'EBITDA, §3.1 (définition de l'EBITDA) et §3.2 (comptes
  non récurrents).

# Questions de la phase 0 — réponses et décisions

> Mis à jour le 30/11/2026. « Décision » = ce qui sera appliqué. « Reco par défaut » = question
> restée sans réponse : ma recommandation s'applique tant que vous ne dites pas autre chose.

## Réponses reçues

| # | Question | Réponse | Décision |
|---|---|---|---|
| Q1 | Fixtures | Fournies : CSV CBSO ACTEUS (2023, micro) + export Excel O2Be (2018-2025, abrégé). Les deux fichiers Excel envoyés sont **identiques** (même empreinte). | Rangées dans `fixtures/raw/` (hors Git). Il manque encore : un schéma **complet**, un **PDF** BNB, un **XBRL**. |
| Q2 | Dépôt Git | « Je ne comprends pas » | Expliqué ci-dessous, en attente. |
| Q3 | Accès réseau BNB | Autorisé | Fait : modèles officiels, liste des modèles et taxonomie téléchargés dans `reference/bnb/`. |
| Q4 | Périmètre des schémas | Accord | V1 = modèles 2020+ pour sociétés : complet (m02/m82), abrégé (m01/m81), micro (m07/m87). Ancien schéma : reconnu, signalé, pas extrait automatiquement. Associations et comptes consolidés hors V1. |
| Q5 | Modèle de défaillance | « Le plus pertinent » | Critère retenu : le modèle doit fonctionner sur un **schéma abrégé ou micro** (pas de CA ni d'achats publiés, ce qui est le cas des deux fixtures) et ses coefficients doivent venir d'une **publication vérifiable**. Choix entre Ooghe-Verbaere et Ooghe-Joos-De Vos fait en phase 3 sur cette base, avec la référence citée. Altman Z'' (qui n'utilise pas le CA) en complément. |
| Q7 | Double instance de M2 et poids | « Le plus pertinent » | M2 peut être activée **deux fois** (continuité et liquidative), affichées séparément. Poids des préréglages : tableau de `PLAN_ARCHITECTURE.md` §5.5. |
| Q9 | Excel avec formules | Oui | Vraies formules Excel pour ratios, ANC/ANCC, rendement, DCF et synthèse ; valeurs + formule en texte pour l'extraction et les retraitements. |

## Q2 expliquée simplement

Un **dépôt** (en anglais *repository*) est un dossier en ligne, sur le site GitHub, qui conserve
le code du projet et tout son historique.

Pourquoi c'est important : je travaille dans un ordinateur temporaire dans le cloud. Quand la
session se termine ou reste inactive, **cet ordinateur est effacé, et tout ce que j'ai écrit avec
lui**. Le dépôt GitHub sert de sauvegarde permanente : j'y envoie le travail à la fin de chaque
phase, et vous pouvez le récupérer à tout moment.

Ce qu'il faut faire (5 minutes) :
1. créer un compte gratuit sur github.com si vous n'en avez pas ;
2. relier GitHub à Claude : https://claude.ai/connect-github ;
3. créer un dépôt **privé** vide (bouton « New repository »), par exemple `evaluation-pme` ;
4. me donner son nom (`votre-identifiant/evaluation-pme`).

Vos fichiers clients (`fixtures/`) ne seront **jamais** envoyés sur GitHub.

En attendant, je peux continuer, mais le travail reste exposé à une perte.

## Reco par défaut appliquée (questions sans réponse)

| # | Sujet | Appliqué par défaut |
|---|---|---|
| Q6 | Décotes | Minoritaire 20 % (fourchette 15-25 %), prime de contrôle 0 %, illiquidité 25 % (20-30 %), toutes « à justifier » |
| Q8 | ISOC PME, droits d'enregistrement | Paramètres YAML avec conditions de l'art. 215 CIR 92 et taux régionaux, tous « à vérifier à la date d'évaluation » |
| Q10 | Données sectorielles, β | Import CSV versionné et daté (Damodaran Europe), pas d'accès en ligne |
| Q11 | Rémunération normative du dirigeant | Saisie justifiée par l'analyste |
| Q12 | Utilisateurs | Application locale mono-utilisateur |
| Q13 | LLM | Modèle Claude configurable ; seul le texte des pages concernées est envoyé |
| Q14 | Balance PCMN | Fin de phase 2 |
| Q15 | Python | Code compatible 3.12, testé sous 3.13 dans ce conteneur |

## Nouvelles questions

**Q16 — Origine de l'export Excel O2Be.** D'où vient ce fichier (consult.cbso.nbb.be, un logiciel
comptable, un fournisseur de données) ? C'est un format non prévu par la spec, très pratique
(8 exercices d'un coup) : je propose de le supporter comme format d'import à part entière.
Il a deux particularités que je gère : la ligne « Marge brute » n'a pas de code, et la ligne des
dates est décalée d'une colonne par rapport à celle des années.

**Q17 — Fixtures manquantes.** Pour couvrir la phase 2, il me faudrait encore si possible :
un dépôt **PDF** BNB (n'importe quelle société), un **schéma complet** (grande PME), et un
fichier **XBRL** s'il est téléchargeable là où vous trouvez les comptes. Le CSV et l'Excel
suffisent pour démarrer.

# Décisions

## 1. Ce qui bloque la mise en production (E1, E4)

### Contexte

Quatre développeurs, dont un de l'ESN qui ne doit avoir aucun accès à la production. Plusieurs livraisons par semaine. Une faille critique doit être corrigée en production en moins de 72 heures, week-end compris. Un contrôle qui bloque sans raison finit désactivé.

### Options étudiées

1. Déploiement automatique dès la fusion sur main, la relecture de la PR servant de seule barrière.
2. Approbation humaine du déploiement dans un environnement GitHub protégé, en plus des contrôles automatiques.
3. Tout bloquer : Trivy sur HIGH et CRITICAL, Checkov bloquant, même sans correctif disponible.
4. Ne rien bloquer et seulement alerter.

### Choix

Option 2, avec des contrôles bloquants choisis un par un :

- le job `deploy` ne part que d'un push sur `main` et attend l'approbation d'un relecteur de l'environnement `production` (Mehdi ou Lamiae ; deux personnes pour qu'une absence ne bloque pas une correction urgente) ; les administrateurs ne peuvent pas passer outre ;
- il ne démarre que si `secrets` (Gitleaks), `app` (tests, Trivy) et `infra-plan` (Rego) sont verts ;
- Trivy bloque uniquement les CRITICAL qui ont un correctif : ce sont les seules qu'on peut corriger tout de suite, donc les seules qui comptent pour E4 ;
- côté E4, la correction arrive sans attendre un commit : rescan quotidien du SBOM de production et Dependabot quotidien, qui ouvrent une issue ou une PR.

Délai E4 dans le pire cas : faille publiée un vendredi soir → issue le samedi à 6 h 30 et PR Dependabot dans la journée → relecture, approbation et déploiement (environ 5 minutes de pipeline). Il reste plus de 48 heures de marge.

### Options écartées et pourquoi

- Option 1 : la personne qui fusionne pourrait aussi être celle qui a écrit le code si la protection de branche est mal réglée ; l'approbation du déploiement ajoute un second regard au dernier moment, là où l'ESN n'a aucun droit.
- Option 3 : Checkov signale 15 points qui demandent un SKU Premium ou un réseau privé absent de l'environnement du cours ; les rendre bloquants arrêterait toute livraison et l'équipe les désactiverait. Bloquer une faille sans correctif ne la corrige pas.
- Option 4 : contraire à E1 et E4.

### Risque accepté

- Deux approbateurs seulement : si les deux sont absents pendant 72 heures, E4 n'est pas tenu. Accepté pour garder peu de personnes capables d'ouvrir la production.
- Une CRITICAL sans correctif peut partir en production ; elle reste visible dans le rapport Trivy et sera bloquée dès qu'un correctif existe.
- Les PR Dependabot ne sont pas fusionnées automatiquement : une personne doit relire. C'est voulu (E1), mais cela fait dépendre E4 d'un humain disponible.
- Pas d'analyse statique du code (SAST) : le code est petit et couvert par les tests du contrôle d'accès ; à ajouter si l'équipe grandit.

### Trace (commit ou run)

[commit 521889d](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/521889d) (job `deploy` et environnement), [commit 1df4e91](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/1df4e91) (veille et Dependabot), [run 48090388194](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090388194) (déploiement approuvé), [run 48088546309](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48088546309) (Trivy bloque).

## 2. Accès du pipeline à la plateforme et secrets (E2)

### Contexte

Le pipeline doit lire Azure sur chaque PR (plan Terraform) et écrire en production lors d'un déploiement. Les PR peuvent venir du développeur de l'ESN. Aucun secret de production ne doit être dans le dépôt ni connu d'un développeur.

### Options étudiées

1. Un secret de principal de service Azure (client secret) stocké dans les secrets GitHub.
2. OIDC (identité fédérée) : GitHub prouve à Azure qui lance le job, Azure donne un jeton de quelques minutes. Une seule identité ou deux identités séparées.
3. Un runner auto-hébergé dans Azure avec une identité managée.

### Choix

Option 2 avec **deux identités** :

- **PLAN**, lecture seule, acceptée pour les sujets `pull_request` et `main` : sert au plan, à la dérive et à la lecture des alertes ;
- **DEPLOY**, Contributor sur le groupe de ressources, acceptée **uniquement** pour le sujet `environment:production`, donc seulement après approbation.

Dans l'application, aucun mot de passe non plus : une identité managée tire l'image (AcrPull) et lit/écrit les documents (Storage Blob Data Contributor) ; la clé partagée du stockage et le compte admin du registre sont désactivés. Les jetons des agents ne sont jamais stockés : la variable `AGENTS_HASHES` ne contient que leurs empreintes SHA-256, générées par l'administrateur avec `python -m coffre.jeton`.

### Options écartées et pourquoi

- Option 1 : un secret qui dure des mois, copiable par un workflow modifié dans une PR, à faire tourner à la main.
- Une seule identité OIDC : un workflow modifié dans une PR de l'ESN aurait les droits d'écriture.
- Option 3 : un serveur de plus à maintenir et à sécuriser ; un runner auto-hébergé qui exécute des PR est lui-même une cible.

### Risque accepté

- La chaîne de connexion d'Application Insights est dans l'état Terraform (stocké dans Azure, accès Entra ID seulement) et en secret de la Container App. Elle permet d'envoyer de la télémétrie, pas de lire les documents.
- DEPLOY est Contributor sur tout le groupe de ressources : plus large que nécessaire, mais imposé par Terraform qui crée les ressources. Elle n'est utilisable qu'après approbation.
- Les empreintes des jetons sont une variable du dépôt, visibles des membres ; elles ne permettent pas de retrouver un jeton de 256 bits.

### Trace (commit ou run)

[commit d7a9c3e](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/d7a9c3e) (OIDC), [commit 6e42cc5](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/6e42cc5) (identité managée, clé partagée désactivée), [commit 9810f07](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/9810f07) (Gitleaks, empreintes des jetons), [run 48090388194](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090388194).

## 3. Preuve de ce qui tourne en production (E3)

### Contexte

Pour la version en ligne, Portelune doit pouvoir dire quel code, quelles dépendances et quel pipeline l'ont produite.

### Options étudiées

1. Étiqueter l'image avec le numéro de commit.
2. Déployer par digest + SBOM gardé en artefact du run.
3. Option 2 + signature Cosign sans clé et attestation du SBOM dans le registre, vérifiées avant le déploiement.
4. Attestation de provenance SLSA complète.

### Choix

Option 3 :

- l'image est déployée par son digest `sha256` (règle Rego R6 : un `image` sans digest est refusé) ;
- Cosign signe l'image sans clé : le certificat contient le dépôt, le workflow `chaine.yml` et la branche `main` ;
- le SBOM CycloneDX est attaché à l'image comme attestation signée ;
- avant `terraform apply`, `cosign verify` et `verify-attestation` exigent cette identité exacte ;
- `/health` renvoie la version (commit) et le digest, et le test de fumée vérifie que c'est bien le digest attendu.

Réponse à la question « qu'est-ce qui tourne ? » : `/health` donne le commit et le digest, `cosign verify` donne le run et le workflow, l'attestation donne les dépendances.

### Options écartées et pourquoi

- Option 1 : une étiquette peut être déplacée vers une autre image ; elle ne prouve rien.
- Option 2 : un artefact disparaît au bout de 90 jours et n'empêche pas de déployer une image venue d'ailleurs.
- Option 4 : plus complète, mais la signature avec l'identité du workflow et le SBOM répondent déjà aux trois questions de E3 pour un coût bien plus faible.

### Risque accepté

- Les signatures sans clé reposent sur Sigstore (service public) : s'il est indisponible, on ne peut pas déployer. Accepté : c'est bloquant dans le sens sûr.
- Le registre Basic ne vérifie pas lui-même les signatures : la vérification est faite par le pipeline. Une personne avec des droits d'écriture directs sur Azure pourrait contourner ; la dérive le verrait le lendemain (image différente de l'état).

### Trace (commit ou run)

[commit 521889d](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/521889d), [run 48090388194](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090388194) (signé, vérifié, déployé), [run 48088679890](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48088679890) (image non signée refusée).

## 4. Détecter une modification manuelle avec une identité en lecture seule (E5)

### Contexte

E5 demande de repérer une modification faite à la main. La méthode habituelle est `terraform plan` avec rafraîchissement. Mais une fois la Container App créée, l'identité PLAN (lecture seule) reçoit un 403 : Terraform veut lire les secrets de l'application (`listSecrets`), ce qui exige un droit d'écriture.

### Options étudiées

1. Donner à PLAN un rôle qui permet de lire les secrets.
2. Lancer la détection de dérive avec l'identité DEPLOY, sur un planning.
3. Plan de PR sans rafraîchissement (`-refresh=false`) et un script de dérive séparé qui compare, avec des lectures simples, les réglages de sécurité réels à l'état Terraform.
4. Azure Policy en mode audit.

### Choix

Option 3. `scripts/derive.py` lit l'état Terraform (`terraform show -json`) et compare chaque jour à 6 h : TLS, HTTPS, accès public, clés partagées du stockage ; accès public des conteneurs ; admin et accès anonyme du registre ; image et HTTP non sécurisé de l'application et du job ; étiquettes ; rôles ajoutés ou retirés sur le stockage et le registre. Une différence ouvre une issue. La correction se fait en relançant le déploiement, qui réapplique le code.

### Options écartées et pourquoi

- Option 1 : donner les secrets de production à une identité utilisable depuis une PR contredit E2.
- Option 2 : DEPLOY ne doit servir qu'après une approbation humaine (E1) ; un planning qui l'utiliserait seul casse ce principe.
- Option 4 : utile, mais une Azure Policy s'attribue au niveau de l'abonnement ; nos identités n'ont de droits que sur notre groupe de ressources.

### Risque accepté

- Le script ne surveille que les réglages qu'on a listés, pas toutes les propriétés de chaque ressource.
- Jusqu'à 24 heures entre la modification et sa détection.
- Le plan de PR n'est pas rafraîchi : il compare le code à l'état connu, pas à Azure. La dérive est couverte par le script, et le plan final avant `apply` est fait par DEPLOY avec rafraîchissement.

### Trace (commit ou run)

[commit 4797371](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/4797371), [run 48090901611](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090901611) (dérive détectée, issue ouverte), [run 48092125036](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48092125036) (aucune différence après redéploiement).

## 5. Détecter une attaque et prévenir quelqu'un (E6)

### Contexte

La fuite de l'an dernier venait d'une boîte e-mail d'agent compromise. Pour le coffre, les attaques probables sont : essayer des jetons d'agent, deviner des numéros de dossier, déposer des fichiers piégés par un lien. Une personne doit être prévenue.

### Options étudiées

1. Lire les journaux à la main de temps en temps.
2. Microsoft Defender for Cloud / Sentinel.
3. Journaux dans Application Insights + une règle d'alerte Azure Monitor sur les refus répétés, avec envoi d'e-mail.

### Choix

Option 3. L'application journalise les refus et les lectures de documents (événements JSON avec l'agent et le dossier). La règle `alerte-projet-g2-refus-repetes` compte les réponses 401, 403, 404 et 415 sur 5 minutes ; au-delà de 20, alerte de sévérité 1 et e-mail au groupe d'actions. Le seuil laisse passer quelques erreurs d'un agent qui se trompe, mais pas un balayage. L'alerte, le groupe d'actions et l'adresse e-mail (variable `ALERT_EMAIL`) sont dans Terraform.

### Options écartées et pourquoi

- Option 1 : personne n'est prévenu, contraire à E6.
- Option 2 : payant par ressource surveillée et activé au niveau de l'abonnement, où nous n'avons pas de droits ; trop lourd pour un petit service.

### Risque accepté

- Une attaque lente (moins de 20 essais en 5 minutes) ne déclenche pas l'alerte ; les jetons de 256 bits rendent ce type d'attaque inutile.
- Un agent dont le jeton est volé et qui lit ses propres dossiers ne déclenche aucun refus. Les lectures sont journalisées (`document_lu`) pour l'enquête, mais ne sont pas alertées.
- Un seul canal (e-mail) ; pas d'astreinte le week-end.

### Trace (commit ou run)

[commit 1df4e91](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/1df4e91), [run 48090455043](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090455043) (40 faux jetons, alerte Sev 1 en moins de 3 minutes).

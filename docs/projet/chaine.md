# Chaîne DevSecOps

## Architecture de l'infrastructure en production

Composants, flux et identités. Aucune identité ne porte de mot de passe : le pipeline entre dans Azure par OIDC, l'application par une identité managée.

![Architecture de l'infrastructure en production](architecture.png)

| Identité | Qui l'utilise | Droits | Quand |
|---|---|---|---|
| PLAN (OIDC) | pipeline, sur une PR ou sur main | Lecture seule sur le groupe de ressources | plan Terraform, dérive, démo d'attaque |
| DEPLOY (OIDC) | pipeline, job `deploy` | Contributor sur le groupe de ressources | seulement dans l'environnement `production`, après approbation |
| id-projet-g2-coffre (managée) | l'application et le job de purge | AcrPull sur le registre, Storage Blob Data Contributor sur le stockage | en permanence |
| Agents | personnes de Portelune | lecture de leurs dossiers seulement | jeton personnel, seule son empreinte est en production |

## Chaîne, du commit à l'exploitation

```mermaid
flowchart LR
  A[Commit sur une branche] --> B[Pull request]
  B --> C{Contrôles PR<br/>Gitleaks · pytest · Trivy<br/>plan + Rego · Checkov}
  C -- rouge --> X[Fusion impossible<br/>à corriger]
  C -- vert --> D[Relecture puis fusion sur main]
  D --> E[Mêmes contrôles sur main]
  E --> F{Approbation humaine<br/>environnement production}
  F --> G[Push ACR · signature Cosign<br/>attestation SBOM]
  G --> H{Vérification signature<br/>+ Rego sur le plan final}
  H --> I[terraform apply<br/>image par digest]
  I --> J[Test de fumée /health<br/>digest attendu]
  J --> K[Exploitation]
  K --> L[Dérive chaque jour 6 h]
  K --> M[Rescan du SBOM chaque jour 6 h 30]
  K --> N[Alerte refus répétés<br/>e-mail]
  K --> O[Dependabot chaque jour]
```

Workflows : [`chaine.yml`](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/blob/main/.github/workflows/chaine.yml) (PR et main), [`derive.yml`](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/blob/main/.github/workflows/derive.yml), [`veille-prod.yml`](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/blob/main/.github/workflows/veille-prod.yml), [`dependabot.yml`](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/blob/main/.github/dependabot.yml). Règles : [`policy/`](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/tree/main/policy).

Budget de minutes : un run complet sur main dure environ 5 minutes (jobs `secrets`, `app` et `infra-plan` en parallèle, puis `deploy`). Une PR qui ne touche que la documentation ne lance rien ; la dérive et la veille prennent chacune moins de 2 minutes par jour.

### Contrôles

| Contrôle | Étape | Ce qu'il détecte | Bloque, alerte ou périodique | Pourquoi |
|---|---|---|---|---|
| Gitleaks 8.30.1 sur tout l'historique | Code (PR et main) | Un secret commité, même effacé ensuite | Bloque | E2. Un secret poussé est déjà fuité ; c'est le seul contrôle qui l'empêche d'aller plus loin. Aucun faux positif sur notre dépôt, donc pas de raison de le rendre souple |
| Tests pytest (13 tests) | Build (PR et main) | Une régression, surtout du contrôle d'accès (un agent qui lit le dossier d'un autre, type refusé, lien après décision) | Bloque | Le contrôle d'accès est la promesse principale faite après la fuite : on ne livre pas un code qui la casse |
| Image non root + `/health` au démarrage | Build | Image qui tourne en root ou ne démarre pas | Bloque | Évite de livrer une image cassée ; limite l'impact d'une faille dans l'application |
| Trivy 0.77.0 sur l'image | Test (PR et main) | Vulnérabilités des dépendances Python et du système | Bloque seulement les CRITICAL **avec correctif** ; rapport complet en artefact | E4. Bloquer une faille sans correctif arrêterait les livraisons sans rien pouvoir y faire : elle finirait désactivée. Le reste est visible dans le rapport |
| SBOM CycloneDX (Trivy) | Build | — (inventaire) | Artefact gardé 90 jours, puis attesté dans le registre | E3. Liste exacte des dépendances de l'image |
| Plan Terraform + Conftest (17 tests Rego, règles R1 à R6) | Plan (PR et main) puis juste avant `apply` | HTTPS désactivé, stockage public ou avec clé partagée, TLS faible, admin ou accès anonyme du registre, rôle trop large, image sans digest | Bloque | E5. Une configuration dangereuse est refusée avant d'exister. Chaque règle correspond à une menace de `menaces.md` |
| Checkov 3.4.14 | Plan (PR et main) | Écarts aux bonnes pratiques Azure | Rapport seulement (soft fail) | Beaucoup de règles demandent des options payantes ou absentes de l'environnement partagé (voir Résultats). Les points importants pour nous sont déjà bloqués par nos règles Rego |
| Environnement `production` (approbation de Mehdi ou Lamiae, branche main seule, admins non dispensés) | Release | Un déploiement que personne n'a relu | Bloque (attente humaine) | E1. Personne ne déploie seul ; le développeur de l'ESN n'est pas relecteur et l'identité DEPLOY n'existe que dans cet environnement |
| Signature Cosign sans clé + attestation SBOM, puis `cosign verify` de l'identité du workflow sur main | Release / Deploy | Une image qui ne vient pas de notre pipeline sur main | Bloque | E3. On ne déploie que ce que notre pipeline a construit, prouvé par la signature |
| Image par digest (règle R6) + test de fumée qui compare le digest de `/health` | Deploy | Une étiquette déplacée, une mauvaise image en ligne | Bloque | E3. Le digest désigne un contenu exact, une étiquette peut changer |
| Dérive (`derive.yml` + `scripts/derive.py`) | Exploitation | Un réglage de sécurité, une image, une étiquette ou un rôle modifié à la main dans Azure | Périodique (chaque jour 6 h) ; ouvre une issue | E5. Une modification manuelle est repérée en moins de 24 h, avec l'identité en lecture seule |
| Rescan du SBOM de production (`veille-prod.yml`) | Exploitation | Une faille critique publiée **après** le déploiement | Périodique (chaque jour 6 h 30) ; ouvre une issue | E4. Le délai de 72 h commence à la publication de la faille, pas au prochain commit |
| Dependabot (pip, docker, actions) | Exploitation | Une nouvelle version, notamment de sécurité | Périodique ; ouvre une PR qui repasse toute la chaîne | E4. La correction arrive déjà prête, il ne reste qu'à relire et approuver |
| Alerte Azure Monitor `refus-repetes` | Exploitation | Plus de 20 réponses 401/403/404/415 en 5 minutes (jetons essayés, dossiers devinés, fichiers piégés) | Alerte (Sev 1, e-mail) | E6. Une personne est prévenue en quelques minutes |

### Résultats

| Résultat | Contrôle | Corrigé ou accepté | Justification | Lien |
|---|---|---|---|---|
| Aucun secret dans l'historique | Gitleaks | — | Les jetons de démo n'ont jamais été commités, seules leurs empreintes sont en variable | [run 48090388194](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090388194) |
| 13 tests verts, dont les refus d'accès | pytest | — | — | [run 48090388194](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090388194) |
| Aucune CRITICAL corrigeable dans l'image livrée | Trivy | — | Image de base `python:3.12.16-slim-trixie` épinglée par digest, pip retiré de l'image | [run 48090388194](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090388194) |
| Démo : Django 3.2.0 ajouté, 6 CRITICAL, pipeline arrêté | Trivy | Corrigé (PR non fusionnée) | Montre que le contrôle bloque vraiment | [PR 12](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/pull/12), [run 48088546309](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48088546309) |
| Démo : conteneur de documents rendu public, 2 refus R3 | Conftest | Corrigé (PR non fusionnée) | Montre que la règle R3 bloque | [PR 11](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/pull/11), [run 48088496745](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48088496745) |
| Démo : image non signée, « no signatures found » | Cosign verify | Corrigé (PR non fusionnée) | Montre qu'une image extérieure est refusée | [PR 13](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/pull/13), [run 48088679890](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48088679890) |
| Plan en lecture seule refusé (403 sur `listSecrets`) une fois les ressources créées | Plan Terraform | Corrigé | `-refresh=false` pour le plan de PR ; la dérive est vérifiée à part par `scripts/derive.py` | [commit 4797371](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/commit/4797371) |
| Démo : étiquette ajoutée à la main sur le stockage | Dérive | Corrigé par redéploiement | Issue ouverte automatiquement, puis retour à 14 ressources sans différence | [run 48090522894](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090522894), [run 48090901611](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090901611), [run 48092125036](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48092125036) |
| Démo : 40 requêtes avec un faux jeton, alerte Sev 1 déclenchée en moins de 3 minutes | Alerte | — | E-mail reçu par l'équipe | [run 48090455043](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48090455043) |
| 6 PR Dependabot ouvertes (dont Python 3.15 et versions d'actions) | Dependabot | En attente de relecture | Aucune n'est une correction critique ; elles passent la chaîne comme toute PR | [PR Dependabot](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/pulls?q=is%3Apr+author%3Aapp%2Fdependabot) |
| Checkov : 15 réussis, 15 en échec | Checkov | 15 acceptés | Détail ci-dessous | [run 48080223577](https://github.com/efrei-st2dso/st2dso-2026-projet-groupe-2/actions/runs/48080223577) |

Échecs Checkov acceptés :

| Règle | Sujet | Justification |
|---|---|---|
| CKV_AZURE_164 | Images de confiance dans l'ACR | Couvert autrement : signature Cosign vérifiée avant chaque déploiement (la fonction Azure demande le SKU Premium) |
| CKV_AZURE_163 | Scan de vulnérabilités dans l'ACR | Couvert autrement : Trivy dans le pipeline et rescan quotidien du SBOM |
| CKV_AZURE_233, 165, 166, 167, 237 | ACR : zones, géo-réplication, quarantaine, rétention, endpoints dédiés | Fonctions du SKU Premium (environ 10 fois le prix du Basic). Service de quelques agents : non justifié |
| CKV_AZURE_139, CKV_AZURE_59, CKV2_AZURE_33 | Accès réseau public au registre et au stockage, pas d'endpoint privé | L'environnement Container Apps partagé du cours n'a pas de réseau virtuel. Compensé : aucun accès anonyme, clé partagée désactivée, accès par Entra ID seulement |
| CKV_AZURE_206 | Réplication du stockage | LRS suffit : documents de test, conservés 30 jours au plus ; corbeille de 7 jours contre les suppressions |
| CKV2_AZURE_1 | Clé de chiffrement gérée par le client | Chiffrement Microsoft + chiffrement d'infrastructure (double) activés. Une clé client demande un Key Vault à gérer, sans gain pour des documents de test |
| CKV_AZURE_33 | Journaux du service Queue | Nous n'utilisons pas les files |
| CKV2_AZURE_21 (×2) | Journaux de lecture des blobs | Les lectures sont déjà journalisées par l'application (événement `document_lu`, avec l'agent et le dossier) dans Application Insights |

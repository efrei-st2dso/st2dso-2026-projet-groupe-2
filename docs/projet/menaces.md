# Menaces

## Périmètre

Le service : le coffre de documents de Portelune (API FastAPI dans Azure Container Apps), le stockage des pièces des candidats (compte de stockage Azure, conteneurs `documents` et `dossiers`) et le job qui purge les dossiers 30 jours après la décision.

La chaîne de livraison : le dépôt GitHub (code, Terraform, règles Rego, workflows), le pipeline GitHub Actions et ses deux identités Azure (PLAN en lecture seule, DEPLOY), le registre d'images privé (ACR), l'état Terraform et l'abonnement Azure.

Acteurs pris en compte : un attaquant extérieur sur Internet, un agent dont le poste ou le jeton est compromis (c'est ce qui est arrivé l'an dernier), un développeur qui se trompe, le développeur de l'ESN (contributeur sans accès à la production), un mainteneur de dépendance compromis.

Méthode du TP 1 : pour chaque actif on se demande qui peut l'attaquer et comment (usurpation, modification, fuite, indisponibilité, élévation de droits), puis on garde les menaces les plus probables et les plus graves. Priorité : **haute** = fuite de dossiers de candidats ou code non relu en production ; **moyenne** = atteinte possible mais limitée par un autre contrôle ; **basse** = gêne sans fuite de données.

## Menaces retenues

| Menace | Cible (service ou chaîne) | Exigence concernée | Priorité | Contrôle qui la couvre |
|---|---|---|---|---|
| Un agent lit les documents d'un dossier qui n'est pas le sien | Service (API) | Besoin du client | Haute | Vérification du propriétaire du dossier à chaque requête (réponse 404), tests pytest |
| Un jeton d'agent volé ou deviné est utilisé depuis Internet | Service | E6 | Haute | Jetons aléatoires de 256 bits, seule leur empreinte est stockée ; alerte Azure Monitor sur les refus répétés, e-mail |
| Un lien de dépôt envoyé au candidat sert à lire ou à écraser des documents | Service | Besoin du client | Moyenne | Le lien ne permet que le dépôt (aucune lecture), il ne marche plus après la décision, 10 documents de 5 Mo au plus ; seule l'empreinte du lien est stockée |
| Un fichier malveillant (exécutable) est déposé | Service | Besoin du client | Moyenne | Types reconnus par leurs premiers octets, pas par le nom : PDF, PNG, JPEG seulement (réponse 415) |
| Les documents sont lisibles publiquement ou par une clé partagée | Plateforme (stockage) | E5 | Haute | Règles Rego R2 et R3 bloquantes, clé partagée désactivée, script de dérive quotidien |
| Un développeur pousse du code directement en production, ou le développeur de l'ESN déploie | Dépôt, pipeline | E1 | Haute | Déploiement seulement depuis `main` via l'environnement `production` avec approbation d'un relecteur ; l'ESN n'est pas relecteur ; identité DEPLOY limitée à cet environnement |
| Un secret (mot de passe, clé, jeton) est commité dans le dépôt | Dépôt | E2 | Haute | Gitleaks sur tout l'historique, bloquant ; aucun secret Azure : OIDC sans mot de passe |
| Le pipeline (ou une PR de l'ESN) obtient des droits d'écriture sur Azure | Pipeline | E1, E2 | Haute | OIDC avec deux identités : PLAN lecture seule pour les PR, DEPLOY seulement pour `environment:production` |
| Une image non construite par notre pipeline est déployée (registre modifié, image remplacée) | Registre | E3 | Haute | Déploiement par digest, signature Cosign sans clé, vérification de l'identité du workflow avant `apply`, règle R6 |
| On ne sait plus quel code ni quelles dépendances tournent en production | Pipeline, plateforme | E3 | Moyenne | SBOM CycloneDX attesté avec l'image, digest et commit renvoyés par `/health`, résumé du run |
| Une dépendance a une faille critique publiée et reste en production | Service, chaîne | E4 | Haute | Trivy bloquant sur les CRITICAL corrigeables, Dependabot quotidien, rescan quotidien du SBOM de production |
| Une configuration dangereuse est déployée (stockage public, admin du registre, rôle trop large) | Plateforme | E5 | Haute | Conftest (Rego) sur le plan Terraform, bloquant en PR et avant `apply` |
| Quelqu'un modifie la production à la main dans le portail Azure | Plateforme | E5 | Moyenne | Workflow de dérive quotidien qui compare Azure à l'état Terraform et ouvre une issue |
| Une attaque en production passe inaperçue | Service | E6 | Haute | Journaux dans Application Insights, alerte sur plus de 20 refus en 5 minutes, e-mail à l'équipe |
| Une action GitHub ou une image de base compromise s'introduit dans le build | Pipeline | E3, E4 | Moyenne | Image de base épinglée par digest, outils téléchargés par version fixe, Dependabot pour les actions |
| L'état Terraform (qui contient des valeurs sensibles) est lu | Plateforme | E2 | Moyenne | État dans un compte de stockage Azure accessible seulement par Entra ID, jamais dans le dépôt |

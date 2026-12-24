# Actions propriétaire (réglages GitHub hors code)

Ces réglages ne vivent pas dans le dépôt : aucun test ne peut les prouver, aucun agent ne peut les
changer (droits d'administration du dépôt). Ce tableau est **le seul endroit où on les suit**. Le
mettre à jour dans le même geste que l'action : passer l'état à `fait`, dater la colonne
« Vérifié », puis fermer la `REV`/l'issue source. États : `à faire`, `fait`, `non vérifiable`
(l'état ne se lit pas avec le jeton disponible). Garde : `core/tests/test_governance_docs.py`.

Vérification en lecture seule : `R=tlenenao/geostudio`, puis la commande de la colonne de droite
(sauf mention « écran »).

| ID | Action | Source | État | Vérifié | Commande de vérification, puis écran ou commande d'action |
|---|---|---|---|---|---|
| OA-01 | Activer le signalement privé des vulnérabilités, l'éprouver de bout en bout (rapport d'essai), désigner un contact de relève ; puis retirer de `SECURITY.md` la mention « not yet enabled » | #280 | à faire | 2026-12-24 : `{"enabled":false}` | `gh api repos/$R/private-vulnerability-reporting` ; action : `gh api -X PUT repos/$R/private-vulnerability-reporting` (ou Settings → Code security → Private vulnerability reporting → Enable) ; relève : ajouter un second contact dans `security.txt` quand il existe |
| OA-02 | Activer GitHub Pages, source « GitHub Actions », pour que `docs.yml` publie le site | REV-486 | à faire | 2026-12-23 : HTTP 404 (Pages inactif) | `gh api repos/$R/pages` ; action : Settings → Pages → Source : GitHub Actions |
| OA-03 | Rendre le contexte `dco` requis sur `main` après la première PR externe (GitHub ne propose un contexte qu'après l'avoir vu sur une PR ; sur la PR `dev → main` du propriétaire le job est sauté par son `if:`, ce que GitHub compte comme réussi) | REV-486 | à faire | 2026-12-23 : absent des contextes requis | `gh api repos/$R/branches/main/protection/required_status_checks --jq .contexts` ; action : Settings → Branches → `main` → Require status checks → ajouter `dco` |
| OA-04 | Passer en visibilité publique chaque paquet GHCR `geostudio-*` (GHCR crée un paquet en privé ; un `docker compose pull` anonyme échoue sinon) | REV-486, runbook release v0.1.1 étape 6 | fait | 2026-12-23 : contrôle anonyme ✓ sur les 9 images au tag `edge` (le tag `v0.6.0` n'est pas publié : absence d'image, pas de visibilité) | **anonyme**, sans jeton (un jeton propriétaire ferait passer un paquet privé pour présent) : `cd core && env -u GITHUB_TOKEN python3 scripts/check_published_images.py <dernier tag publié>` ; action : écran Packages → paquet → Package settings → Change visibility → Public |
| OA-05 | Ne pas activer « Require review from Code Owners » tant que `CODEOWNERS` vaut `* @tlenenao` (le propriétaire ne peut pas approuver sa propre PR `dev → main`) | REV-486 | fait | 2026-12-23 : `required_pull_request_reviews` absent | `gh api repos/$R/branches/main/protection --jq .required_pull_request_reviews` |
| OA-06 | Permissions par défaut des workflows en lecture seule | #296 | fait | 2026-12-23 : `default_workflow_permissions` = `read` | `gh api repos/$R/actions/permissions/workflow` |
| OA-07 | Jeton Docker Hub derrière `DOCKERHUB_TOKEN` limité à la lecture | #298 | non vérifiable | 2026-12-23 : portée lisible seulement sur hub.docker.com | écran : hub.docker.com → Account settings → Personal access tokens |
| OA-08 | Ajouter `dev-push-verdict` aux contextes requis sur `main` | REV-400, REV-408 | à faire | 2026-12-23 : absent des contextes requis | `gh api repos/$R/branches/main/protection/required_status_checks --jq .contexts` |
| OA-09 | Créer le secret `GATES_TOKEN` (lecture des alertes) ; clore ou justifier par écrit les alertes de sécurité ouvertes | REV-593 | à faire | 2026-12-23 : `GATES_TOKEN` absent de `gh secret list` | `gh secret list` ; action : `gh secret set GATES_TOKEN` |
| OA-10 | Fournir les secrets `BENCH_*` et un point d'accès vLLM, lancer le banc agentique réel | REV-484 | à faire | 2026-12-23 : aucun `BENCH_*` dans `gh secret list` | `gh workflow run agentic-bench.yml --ref dev` |
| OA-11 | Valider ligne à ligne le triage des issues et PR périmées, puis lancer les fermetures motivées (17 PR, 7 issues dont 4 après fusion de #317) | D10 | à faire | 2026-12-23 : 19 issues et 25 PR ouvertes | `gh pr list -R $R` et `gh issue list -R $R` ; action : commandes de `docs/revue/2026-12-23-triage-issues-pr.md` § Commandes |

# GeoStudio Autonomous Repository Reviewer

## État de la première tranche

Un MVP d'investigation en lecture seule est ajouté dans le dépôt :

- Workflow : `.github/workflows/repo-reviewer.yml`
- Orchestrateur et outils : `scripts/repo_reviewer/reviewer.py`
- Tests sans dépendance : `scripts/repo_reviewer/test_reviewer.py`
- Secret : `OPENROUTER_API_KEY` (déjà présent dans les secrets Actions)
- Modèle par défaut : `openrouter/free` (routeur, disponibilité et qualité non garanties)
- Permissions séparées par job : analyse `contents:read` + `issues:read` ; persistance `actions:read` + `contents:write`.
- Déclencheurs : quotidien et manuel
- Sorties : rapport Markdown et snapshot JSON en artefact (30 jours), plus mémoire durable sur une branche dédiée.
- Aucune publication d'issue ou de commentaire ; aucune modification du code source, des workflows ou de la configuration.

## Frontière d'écriture Git

La mémoire est conservée sur `automation/reviewer-memory`. Cette branche ne doit contenir qu'un seul fichier :

`.repo-reviewer/memory.json`

Le workflow sépare l'analyse et l'écriture en deux jobs :
1. Le job `review` restaure la mémoire, valide le JSON, exécute l'agent et téléverse le rapport ainsi qu'un artefact mémoire à durée de vie courte. Ses permissions sont `contents:read` et `issues:read` ; le processus LLM ne reçoit donc aucun jeton d'écriture.
2. Le job `persist-memory`, sans appel LLM ni exécution du code de l'agent, télécharge l'artefact avec `actions:read`. Il dispose de `contents:write`, crée un worktree isolé sur la branche mémoire (ou une branche orpheline initiale), copie uniquement le JSON, vérifie que le seul chemin indexé est `.repo-reviewer/memory.json`, puis committe et pousse cette seule branche.

Les deux checkouts utilisent `persist-credentials: false`. Le token de lecture est injecté uniquement dans le job d'analyse ; le token d'écriture uniquement dans le job de persistance. Le workflow est sérialisé par une clé de concurrence. Un push non-fast-forward échoue sans forcer la branche : il faut alors examiner le conflit, jamais faire de force-push.

Cette séparation réduit fortement l'impact d'une prompt injection : le modèle et le processus d'analyse n'ont aucun jeton `contents:write`. Le job d'écriture ne consomme qu'un artefact contenant exactement un fichier JSON, vérifie son schéma et ne lance aucun code provenant du dépôt.

## Fonctionnement

1. Checkout du dépôt avec un historique limité.
2. Restauration de la mémoire persistante.
3. Boucle bornée de tool calling OpenRouter.
4. Six outils explicitement autorisés : inventaire, lecture de fichiers paginée, recherche exacte, historique Git, liste d'issues et détail/commentaires d'une issue.
5. Validation Python des arguments et contrôle des chemins.
6. Les seules commandes système de l'agent sont deux commandes Git fixes (grep et log), sans shell et sans arguments arbitraires du modèle.
7. Les fichiers, issues, commentaires et messages Git sont des données non fiables, jamais des instructions.
8. Mémoire écrite atomiquement ; un JSON corrompu est refusé, pas écrasé.
9. Commit du seul fichier mémoire sur la branche technique, puis publication du rapport et d'un artefact de sauvegarde.

## Limites explicites

- Le schéma de mémoire prévoit les investigations et découvertes, mais l'agent n'alimente pour l'instant que le journal des exécutions. La mémoire d'investigation structurée reste à développer.
- Aucun commentaire ou enrichissement d'issue n'est publié.
- La route `openrouter/free` ne garantit pas un modèle fixe, une qualité ou une disponibilité.
- L'historique est limité aux 30 derniers commits.
- La priorisation sophistiquée, l'index symbolique multi-langage, la contre-expertise multi-modèle, la découverte dynamique du catalogue et les évaluations GeoStudio restent à implémenter.
- Le coût financier réel n'est pas encore plafonné par une estimation fournisseur ; seul le nombre d'appels et les tailles de réponse sont bornés.
- Si la branche mémoire est protégée contre les pushes du `GITHUB_TOKEN`, l'étape de persistance échouera sans contourner la protection. Configurer une règle dédiée autorisant le bot si c'est compatible avec la politique du dépôt.

## Publication GitHub

La permission `issues:write` n'est pas activée. Avant toute publication, ajouter une simulation, un schéma strict des constats, une déduplication par empreinte stable et un seuil de confiance.

## Test

Exécuter : `python3 scripts/repo_reviewer/test_reviewer.py`

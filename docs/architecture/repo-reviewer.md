# GeoStudio Autonomous Repository Reviewer

## État de la première tranche

Un MVP d'investigation en lecture seule est ajouté dans le dépôt :

- Workflow : `.github/workflows/repo-reviewer.yml`
- Orchestrateur et outils : `scripts/repo_reviewer/reviewer.py`
- Tests sans dépendance : `scripts/repo_reviewer/test_reviewer.py`
- Secret : `OPENROUTER_API_KEY` (déjà présent dans les secrets Actions)
- Modèle par défaut : `openrouter/free` (routeur, disponibilité et qualité non garanties)
- Permissions : `contents:write` et `issues:read` au niveau du job ; l'écriture Git est confinée par le workflow à la branche de mémoire dédiée.
- Déclencheurs : quotidien et manuel
- Sorties : rapport Markdown et snapshot JSON en artefact (30 jours), plus mémoire durable sur une branche dédiée.
- Aucune publication d'issue ou de commentaire ; aucune modification du code source, des workflows ou de la configuration.

## Frontière d'écriture Git

La mémoire est conservée sur `automation/reviewer-memory`. Cette branche ne doit contenir qu'un seul fichier :

` .repo-reviewer/memory.json `

Le workflow :
1. Récupère ce fichier depuis la branche de mémoire avant l'investigation.
2. Valide le JSON et son `schema_version`.
3. Exécute l'agent sur le checkout de la branche du projet.
4. Crée un worktree séparé sur la branche mémoire (ou une branche orpheline initiale).
5. Copie uniquement le JSON dans ce worktree.
6. Stage le seul chemin autorisé et vérifie que la liste des chemins indexés est exactement `.repo-reviewer/memory.json`.
7. Committe et pousse uniquement cette branche.

Le checkout utilise `persist-credentials: false`. Le token est injecté uniquement dans les étapes de restauration et de persistance, jamais dans l'environnement OpenRouter. Le workflow est sérialisé par une clé de concurrence. Un push non-fast-forward échoue sans forcer la branche : il faut alors examiner le conflit, jamais faire de force-push.

Le jeton `GITHUB_TOKEN` dispose de `contents:write` au niveau du job, car GitHub Actions ne permet pas de limiter les permissions du même jeton à une étape. La restriction au seul fichier mémoire est donc une garantie du workflow et de ses commandes, pas une permission GitHub native au niveau du chemin. Ne pas ajouter de commande d'écriture générique ou de nouvel outil d'écriture à l'agent. Pour une isolation plus forte, utiliser ultérieurement un GitHub App token dédié à la seule branche de mémoire, si les règles de dépôt le permettent.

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

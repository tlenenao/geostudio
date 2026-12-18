# GeoStudio Autonomous Repository Reviewer

## État de la première tranche

Un MVP d'investigation en lecture seule est ajouté dans le dépôt :

- Workflow : .github/workflows/repo-reviewer.yml
- Orchestrateur et outils : scripts/repo_reviewer/reviewer.py
- Tests sans dépendance : scripts/repo_reviewer/test_reviewer.py
- Secret : OPENROUTER_API_KEY (déjà présent dans les secrets Actions)
- Modèle par défaut : openrouter/free (routeur, disponibilité et qualité non garanties)
- Permissions : contents:read et issues:read
- Déclencheurs : quotidien et manuel
- Sorties : rapport Markdown et snapshot JSON en artefact (30 jours)
- Aucune écriture GitHub : ni commentaire, ni issue, ni commit, ni modification du code.

## Fonctionnement

1. Checkout du dépôt avec un historique limité.
2. Boucle bornée de tool calling OpenRouter.
3. Six outils explicitement autorisés : inventaire, lecture de fichiers paginée, recherche exacte, historique Git, liste d'issues et détail/commentaires d'une issue.
4. Validation Python des arguments et contrôle des chemins.
5. Les seules commandes système sont deux commandes Git fixes (grep et log), sans shell et sans arguments arbitraires du modèle.
6. Les fichiers, issues, commentaires et messages Git sont des données non fiables, jamais des instructions.
7. Mémoire écrite atomiquement ; un JSON corrompu est refusé, pas écrasé.
8. Rapport et mémoire sont téléversés comme artefacts.

## Limites explicites

- La mémoire n'est pas encore versionnée dans Git. L'artefact expire après 30 jours et ne constitue pas une mémoire durable suffisante pour une reprise de long terme.
- Aucun commentaire ou enrichissement d'issue n'est publié.
- La route openrouter/free ne garantit pas un modèle fixe, une qualité ou une disponibilité.
- L'historique est limité aux 30 derniers commits.
- La priorisation sophistiquée, l'index symbolique multi-langage, la contre-expertise multi-modèle, la découverte dynamique du catalogue et les évaluations GeoStudio restent à implémenter.
- Le coût financier réel n'est pas encore plafonné par une estimation fournisseur ; seul le nombre d'appels et les tailles de réponse sont bornés.

## Arbitrage requis avant V2

Le cahier des charges demande une mémoire JSON versionnée dans le dépôt, mais limite aussi les actions GitHub aux issues/commentaires. Ces choix sont incompatibles sans préciser qu'un commit de mémoire est autorisé : il requiert contents:write et crée un commit automatisé. La V1 ne s'octroie donc pas cette permission.

Choix à valider :
- autoriser un commit automatisé limité au répertoire mémoire, avec concurrence et stratégie de conflit ;
- conserver des artefacts/cache externes, en acceptant leurs limites de rétention ;
- utiliser une branche technique dédiée à la mémoire, ce qui reste une écriture Git.

Avant toute publication d'issue/commentaire, ajouter une simulation, un schéma strict des constats, une déduplication par empreinte stable et un seuil de confiance. La permission issues:write n'est pas activée.

## Test

Exécuter : python3 scripts/repo_reviewer/test_reviewer.py

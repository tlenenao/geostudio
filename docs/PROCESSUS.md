# Processus de développement

GeoStudio est écrit en grande partie par des agents IA (Claude), pilotés par le mainteneur
([gouvernance](https://github.com/tlenenao/geostudio/blob/main/GOVERNANCE.md)). Cette page décrit le flux
et les garde-fous ; chaque porte citée est un job réel de `.github/workflows/`.

## Le flux

1. Décision de feuille de route par le mainteneur (`docs/vision/`).
2. Brainstorm, puis spécification et plan datés (`docs/superpowers/specs/`, `docs/superpowers/plans/`).
3. Exécution en TDD, une tâche à la fois, par un agent.
4. Revue par tâche, puis revue finale de la branche : les défauts de croisement entre tâches ne se
   voient qu'à la seconde.
5. Fusion dans `dev`, puis PR `dev` → `main` ouverte par le mainteneur.

## Les garde-fous

Les jobs suivants tournent en CI (`ci.yml` sauf mention) :

- `core-tests`, `shell` : tests du cœur et du shell avec seuils de couverture non régressifs ;
- `api-types-drift` : l'OpenAPI et les types TypeScript générés doivent suivre le code ;
- `feature-health` : toute surface livrée est inventoriée et sa santé mesurée ;
- `commitlint` : commits conventionnels ;
- `core-deps-audit`, `shell-deps-audit`, `codeql.yml`, `gitleaks.yml` : dépendances, analyse statique, secrets ;
- `stack-smoke` : démarrage de la pile ; `cold-install.yml`, `upgrade-test.yml` : installation à froid et montée de version ;
- `connectors-real.yml` : connecteurs contre des services réels ; `agentic-bench.yml` : banc agentique scripté ;
- `dco.yml` : `Signed-off-by` exigé sur les PR externes.

## Ce qui est écrit par des agents

Les commits d'agent portent un trailer `Co-Authored-By: Claude …` et, par choix, pas de `Signed-off-by` :
le DCO atteste qu'une personne a le droit de soumettre le code, ce qui ne s'applique pas à un agent. Le
contrôle `dco` ne s'exécute donc que sur les PR dont l'auteur n'est pas le propriétaire du dépôt ; le
flux interne `dev` → `main` n'est pas concerné et l'historique n'est jamais réécrit pour y ajouter des
signatures. Sur une PR externe, aucune exemption : tout commit non signé est refusé.

## Ce qu'un humain contrôle

- les décisions de la feuille de route et les arbitrages produit ;
- la fusion dans `main` et la publication des versions ;
- l'examen et la fusion des PR externes.

Pas d'engagement de support : voir [SUPPORT](https://github.com/tlenenao/geostudio/blob/main/SUPPORT.md).

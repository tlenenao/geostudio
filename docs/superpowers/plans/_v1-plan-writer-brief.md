# Brief commun des rédacteurs de plans v0.2.1 → v0.4 (2026-12-06)

Tu rédiges **un** plan d'implémentation, au format du skill `superpowers:writing-plans`
(invoque-le et suis-le : en-tête obligatoire, Global Constraints, tâches TDD avec code complet,
commandes exactes, aucun placeholder, auto-revue finale).

## Sources (dans cet ordre)

1. `docs/vision/2026-12-06-feuille-de-route-v1.0.md` : la feuille de route, **§ 6 décisions actées** (priment).
2. Les rapports `docs/revue/analyse-v1.0/0N-*.md` cités par ton périmètre : chaque constat y a une preuve `chemin:ligne`.
3. `CLAUDE.md` (décisions figées, pièges récurrents 1-14 : OpenAPI/types TS à régénérer, câblage compose
   par valeur, jumelles de garde, migration testée sur base non vide dans les deux sens, `toFrontLayer()`…).
4. **Le code réel.** Le récit ment souvent (piège n°12) : relis chaque fichier avant d'écrire une tâche dessus.
   Un constat déjà corrigé dans le code = pas de tâche, le noter dans la section « Écarts » du plan.
   `codegraph explore "<symbole>"` est disponible.

## Contraintes du plan

- Fichier : celui indiqué dans ta mission, sous `docs/superpowers/plans/`. Français pour la prose, code en anglais.
- **Taille d'une tâche** : un livrable testable, qu'un relecteur peut accepter/rejeter seul (½ à 1 jour agent).
  Vise le nombre de tâches indiqué (± 30 %). Pas de tâche « doc seule » : la doc va dans la tâche qui livre.
- Chaque tâche porte : **Files** (chemins exacts, lignes si modif), **Interfaces** (consomme / produit, signatures
  exactes), **Constats** (ids `CORE-nn`… fermés), étapes TDD avec **code complet** (test rouge → falsification →
  implémentation → test vert → commit conventionnel en français).
- **Commandes de test exactes** (ciblées, jamais la suite complète) :
  - cœur : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/<base_du_couloir> uv run pytest tests/<fichier>.py -q --basetemp=<scratchpad>/pt-<couloir>`
  - shell : `cd shell && npx vitest run src/<chemin>.test.ts`
  - E2E ciblé : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`
- **Migrations** : uniquement dans ta plage réservée (voir mission). Chaque migration : upgrade **et** downgrade
  testés sur base non vide (piège n°8), `tenant_id` + audit sur toute nouvelle table.
- Toute route/modèle modifié → étape « régénérer OpenAPI + types TS » (incantation de `CLAUDE.md` § Commandes).
  Toute surface nouvelle (route REST, outil MCP, route shell) → ligne dans `docs/revue/inventaire-fonctionnalites.jsonl`.
- Toute variable d'environnement nouvelle → `.env.example` + `environment:` du **bon** service dans
  `docker-compose.yml` (et prod/Helm si concerné) + règle `core/tests/test_deployability.py` si applicable.
- **Fichiers partagés entre couloirs** (risque de conflit) : `core/app/main.py`, `docker-compose.yml`,
  `.env.example`, `CHANGELOG.md`, `docs/revue/2026-09-04-backlog.md`, `inventaire-fonctionnalites.jsonl`,
  `shell/src/api/itemClient.ts`. Touche-les en **petites insertions localisées** et liste-les dans l'en-tête du plan.
- Dernière tâche du plan = **revue de clôture du couloir** : portes de qualité (ruff, format, mypy du cliquet,
  lint-imports, eslint, prettier, vitest des fichiers touchés, E2E des specs touchées), CHANGELOG (section non
  publiée), backlog/AUD mis à jour, aucun récit dans `CLAUDE.md` § Livré (une ligne max, c'est le contrôleur qui la pose).
- RAM : la machine a ~12 Go pour 3-4 couloirs simultanés. Aucune tâche ne demande `docker compose up`, un build
  d'image ou une suite complète ; un job CI nouveau se teste avec `actionlint` + exécution locale du script.
- Commits : conventionnels, en français, terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, `git add` ciblé.

## Section « Écarts » obligatoire en fin de plan

Liste : constats du périmètre **déjà corrigés** dans le code (preuve), constats **reportés** (raison),
hypothèses que l'implémenteur doit vérifier en premier (ex. comportement d'un outil tiers, piège n°3).

## Ce que tu me rends

Le plan écrit. Puis, en 8 lignes max : nombre de tâches, migrations utilisées, fichiers partagés touchés,
dépendances vers d'autres couloirs, écarts majeurs. **Ne modifie aucun autre fichier, ne commite rien.**

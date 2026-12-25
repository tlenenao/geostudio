# Guide de travail — détail déplacé de CLAUDE.md

Extrait de `CLAUDE.md` le 2026-12-23 (tâche D09 du plan post-nuit) : le
fichier chargé à chaque session avait atteint son plafond de lignes
(`.claude-md-size-threshold`). Les **règles** restent dans `CLAUDE.md` sous
forme condensée ; ce document garde le **contexte** (historique, raisons,
détail des commandes, pointeurs de suivi) tel qu'il y figurait, sans
réécriture. En cas de contradiction, le code prime (piège n°12), puis
`CLAUDE.md`.

## Comment on travaille — contexte

### Suite E2E : historique du « tout vert »

- **TDD systématique** ; chaque feature visible a sa spec E2E Playwright. La
  suite E2E complète est le filet de la migration : elle est **entièrement
  verte** depuis le 2026-09-06 (166 passed / 4 skipped / **0 failed** à cette date ; `analytics-context.spec.ts`, signalé rouge le 2026-10-17, repasse 54/54 à `retries: 0` le 2026-12-06 (couloir ETL v0.4),
  commit `a320c317`). L'échec longtemps réputé « préexistant, cause non
  investiguée » (`e2e/pipeline-builder.spec.ts`, timeout sur le bouton
  « Exécuter ») est diagnostiqué et corrigé : le test ne mockait jamais
  `GET /configs/by-item/pipe-1`, le handler générique de `mocks.ts`
  répondait une config `kind: "app"`, `getPipelineConfig` levait, React
  Query réessayait, la page restait sur « Chargement… ». **Il n'y a donc
  plus d'échec E2E « connu » à qui imputer une régression : tout rouge est
  désormais réel.**

### Branche `dev` : raison de la règle

- Branche de travail : **`dev` uniquement, en local** (décision 2026-09-06,
  après la découverte qu'un `main` local resté figé depuis avant la
  réécriture d'historique de SP-45 divergeait de `origin/main` sur ~2000
  commits — un artefact sans valeur, jamais un état à préserver). Ne pas
  créer ni conserver de branche `main` locale. Promotion vers `main` = **PR
  GitHub `origin/dev` → `origin/main`** (`git push origin dev` puis
  `gh pr create --base main --head dev`), jamais un merge local suivi d'un
  push direct sur `main`. Les worktrees/branches de travail éphémères
  (`.claude/worktrees/agent-*`, branches de reprise) sont supprimés dès leur
  fusion dans `dev` — ne pas laisser le dépôt accumuler des dizaines de
  worktrees/branches orphelins (piège vécu le 2026-09-06 : 29 worktrees et
  autant de branches locales périmées retrouvés en une seule session,
  certains avec des fichiers root-owned laissés par des conteneurs Docker,
  supprimables seulement avec confirmation explicite).

### Clôture d'un SP : raison de la règle

- **À la clôture d'un SP** : une ligne dans `docs/superpowers/livre.md`, et l'entrée
  détaillée dans `docs/superpowers/2026-08-27-historique-execution-continu.md`
  (pas de récit long dans ce fichier — il est chargé à chaque session).
  **Obligatoire dans le même geste, jamais différé** : mettre à jour l'état
  des `GAP-nn` concernés dans `docs/revue/2026-09-04-analyse-gaps.md` (ouvert
  → fermé, référence à la SP), et **régénérer le bilan de fonctionnalités** —
  `cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write` —
  après avoir ajouté à `docs/revue/inventaire-fonctionnalites.jsonl` toute
  surface nouvellement livrée (route REST, outil MCP, route shell). La CI
  refuse une surface non inventoriée (`core/tests/test_feature_inventory.py`) :
  ce n'est plus une discipline, c'est une porte. La matrice datée
  `2026-09-04-matrice-fonctionnalites.md` est **gelée** et ne se met plus à jour.
  Raison (piège n°12, vécu le 2026-09-06) : ces deux documents sont restés des
  mois sans être retouchés pendant que 17 SP fermaient des dizaines de gaps
  qu'ils décrivent — le récit de `### Livré` était correct, mais ces deux
  documents-là, non consultés, avaient dérivé au point de contredire le code
  réel (`backlog.md` gardait 8 entrées `ouvert` déjà fermées). Ne pas laisser
  ces documents rejouer ce piège.

## Commandes — version complète commentée

```bash
# shell (d'abord, car commitlint en dépend)
cd shell && npm ci
npm run test         # Vitest ; doit être entièrement vert, couverture ≥ seuil
                     # (shell/.coverage-threshold)
npm run e2e          # Playwright (VITE_AUTH_MODE=mock) ; doit être
                     # entièrement vert (voir CI sinon)
                     # e2e-oidc/ : suite séparée contre un vrai Keycloak (SP-26)
npm run build        # tsc --noEmit + vite build ; filet de taille de bundle :
                     # node scripts/check-bundle-size.mjs
                     # dist/.vite/manifest.json .bundle-size-threshold

# pre-commit (une fois par poste de travail, après npm ci)
# Note : commitlint dépend de shell/node_modules, donc cd shell && npm ci doit être exécuté d'abord
# `pip install pre-commit` échoue ici (`pip`/`pip3` absents du PATH, pas seulement
# PEP 668 externally-managed-environment).
# `uvx pre-commit` "marche" mais pose des hooks git qui pointent vers un
# binaire dans le cache uv (chemin volatile) : un `uv cache prune` casse
# alors tout commit jusqu'à réinstallation. `uv tool install` dépose un
# binaire persistant sur le PATH (~/.local/bin), hooks git stables.
uv tool install pre-commit
pre-commit install --hook-type pre-commit --hook-type commit-msg

# cœur
cd core && uv sync
uv run pytest        # doit être entièrement vert, couverture ≥ seuil
                     # (.coverage-threshold). CORE_TEST_DATABASE_URL doit
                     # pointer un postgis-test réel, sinon ~185 tests marqués
                     # postgis skippent SILENCIEUSEMENT (piège SP-43). Ce
                     # conteneur n'est PAS tracké par Alembic — après une
                     # migration qui ajoute des colonnes, ALTER TABLE manuel
                     # nécessaire, sinon échecs UndefinedColumn en cascade
                     # sans rapport avec le code sous revue (piège SP-42).
                     # PG_DUMP doit désigner un pg_dump de même version majeure
                     # (ex. "docker exec -i gs-v1-test pg_dump"), sinon test_baseline_schema échoue.
                     # 2-3 sessions concurrentes sur le même postgis-test partagé
                     # produisent des collisions (UniqueViolation, DuplicateTable)
                     # sans rapport avec le code sous revue — rejouer en isolation
                     # avant de s'imputer une régression (piège SP-49).
                     # Aucun test intermittent connu (2026-12-25) : suite shell en ordre
                     # aléatoire sur 6 graines (vitest --sequence.shuffle.tests
                     # --sequence.shuffle.files --sequence.seed=N), collect-offline 42/42.
                     # test_every_compose_substitution_is_documented ne lit que des fichiers
                     # suivis : il n'échoue que si une autre session les modifie pendant le run.
                     # test_features_rls::test_scope_preserves_original_sql_error est
                     # corrigé à la source (db.psycopg_url : le pilote psycopg3 est
                     # forcé, sqlstate n'existe pas en psycopg2).

# portes de qualité (mêmes invocations qu'en CI — cf. .github/workflows/ci.yml)
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py app/ratelimit app/sql_ident.py app/bbox.py app/errors.py app/filter_values.py app/cell_safety.py app/job_timeouts.py app/ogc_crs.py app/egress_guard.py app/job_errors.py app/jobs/engine.py app/jobs/after_commit.py app/jobs/enqueue.py app/settings.py app/error_codes.py app/clock.py app/items app/sharing
uv run lint-imports                      # contrat de couches (40 entrées)
uv run python scripts/check_coverage.py coverage.xml .coverage-threshold   # 85
cd ../shell
npm run lint && npm run format:check
node scripts/check-coverage.mjs coverage/coverage-summary.json \
  .coverage-threshold                    # seuil = shell/.coverage-threshold ; nettoyer dist/ + dist-export/ avant
uvx pre-commit run --all-files           # 8 hooks (commitlint ne sort qu'au commit)

# régénérer la spec OpenAPI + les types TS — À FAIRE dès qu'une route ou un
# modèle change (classe d'oubli n°1 du dépôt). La commande nue échoue en
# ModuleNotFoundError: app ; il faut l'incantation d'api-types-drift :
cd core && PYTHONPATH=. \
  CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types     # → src/api/generated/core-schema.d.ts

# régénérer le bilan de fonctionnalités (SP-61) — À FAIRE à la clôture de
# tout SP qui livre une surface nouvelle (route REST, outil MCP, route
# shell), après l'avoir ajoutée à docs/revue/inventaire-fonctionnalites.jsonl.
# La commande nue échoue en ModuleNotFoundError: scripts — il faut PYTHONPATH=. :
cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write
# --check (sans --write) est la porte CI : sort en erreur si une surface
# n'est pas inventoriée ou si la santé médiane passe sous le plancher mesuré
# (core/scripts/feature_health_thresholds.json). La fraîcheur des rendus
# committés n'est plus bloquante (plus de commit bot ni de diff sur la PR) :
# le job CI publie le bilan frais en artefact `bilan-fonctionnalites` et
# avertit si le snapshot committé est périmé — le régénérer à la clôture d'un SP.
# --check-snapshot applique les mêmes planchers au dernier instantané committé
# (historique-sante.jsonl), sans artefact de couverture local ; il échoue aussi
# si une fonctionnalité inventoriée n'a pas de santé dans le journal.
# Rejeu sur stack réelle : scripts/replay/run.sh (runbook docs/runbooks/2026-10-04-*).

# garde-fou de taille CLAUDE.md + livre.md — câblé en pre-commit et en CI
python3 scripts/check_claude_md_size.py CLAUDE.md .claude-md-size-threshold \
  --entries docs/superpowers/livre.md

# stack
docker compose up -d # nécessite .env (cf. .env.example) ; 14 services par
                     # défaut (postgis, db-init, pgbouncer, minio, minio-data-init,
                     # core, worker, etl-worker, cdc-worker, csp-dynamic-conf-init,
                     # keycloak, keycloak-db-check, shell, traefik) + 5 derrière un profil :
                     # export (export-worker), appexport
                     # (appexport-runtime-builder), observability
                     # (otel-lgtm, postgres-exporter), raster (titiler).
                     # Base sur images publiées (GEOSTUDIO_VERSION) ; depuis
                     # les sources : COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml
```

## Suivis et dette non bloquante

Détail complet (entrées `REV-nnn` ; compteurs dans son sommaire, non dupliqués ici) dans
**`docs/revue/2026-09-04-backlog.md`** — revalidé le 2026-09-06 après une
dérive documentaire (piège n°12, ce document était resté 21 SP sans être
retouché). Ce qui suit est un **pointeur**, pas un résumé — ne pas y
recoller le détail que le backlog porte déjà :

- Jalon **M14** atteint (SP-44, `REV-095`) : `@pytest.mark.qgis` tournait
  contre un sidecar réel, câblé en CI (`core-qgis`) — capacité
  intégralement retirée depuis (sidecar QGIS, GPL-2.0-or-later), cf.
  `docs/superpowers/livre.md`.
- `REV-073`/`075`/`076`/`077` + GAP-68/69 clos par **SP-60** : filets de
  déployabilité/E2E/perf frontend.
- `REV-096` clos par **SP-45** : garde d'egress SSRF sur l'appel LLM du
  copilote.
- `REV-097` clos par **SP-47** : `automation.secrets.manage` garde
  `/secrets`, domaine `app/usage/` créé.
- `aria-expanded`/`aria-controls` : règle ESLint `geostudio/panel-trigger-aria`
  (clôture des 38 REV, `REV-059`/`088` fermés) ; limites de la règle (faux
  négatifs `onClick={ref}`, composants du kit) dans `REV-323`.
- Restauration de sauvegarde : succès partiel, reconnexion OIDC jamais
  vérifiée (`REV-164`) ; `scripts/replay/restore-oidc.sh` existe mais exige
  `down -v` (non exécuté pendant la clôture des 38 REV).
- 4 index fonctionnels pgvector/trgm restent filtrés nommément par le
  comparateur modèle/Alembic (décision actée, `REV-175` clos).
- GAP-72 fermé : **SP-48** (CSP `enforce` par défaut en prod, `report-only`
  en dev, rollback via `CORE_CSP_MODE`) + ADR 0013 : `script-src` = `'self'`
  + origines des extensions **activées** de la table `extensions` (CSP
  globale, union de tous les tenants — limite assumée). Vérification Traefik
  bout-en-bout toujours à faire sur un vrai déploiement (limitation SP-55).
- GAP-57/59/60/62 clos par **SP-50** (fédération : pagination, plafond de
  taille d'egress, dégradation gracieuse sur collection cassée).
  Pagination shell close ensuite par `REV-151` ; `GET /dcat/datasets/{id}`
  reste hors périmètre.
- i18n (SP-29a) + a11y (SP-57a) outillés : `npm run lint` bloque le
  français en dur, `a11y-audit.spec.ts` audite ~17 pages
  (`REV-176`/`177`/`178`).
- Audit pré-release (P01–P15) : reliquats `REV-266` à `REV-272` du backlog
  (stack réelle non rejouée, perf shell, orphelins S3, release/Keycloak,
  décisions produit, `If-Match` partiel, tombstone RGPD) ; le plan
  `docs/revue/audit-2026-09-29/PLAN-CONSOLIDE.md` (P01–P36) est intégralement exécuté,
  reliquats `REV-266` à `REV-293` du backlog.
- Bilan de fonctionnalités outillé (SP-61) : `docs/revue/
  bilan-fonctionnalites.{html,md}`, régénéré par
  `feature_health_cli.py --write`, CI refuse toute surface non
  inventoriée. Matrice `2026-09-04-matrice-fonctionnalites.md` **gelée**,
  ne plus l'éditer (`REV-179`/`180`).
- Questions produit ouvertes : Q10 temps réel (`REV-114`), Q11 offline
  (`REV-120`). Q2 répondue 2026-09-15 : produit horizontal, parité de
  couverture de connecteurs comme différenciateur face à FME —
  `OperationContract` envisagé pour `core/app/pipelines/`, pas encore
  lancé.
- `REV-194` (dérive MinIO vers l'offre commerciale) close par la
  **reconstruction de l'image MinIO depuis les sources AGPL** : ce n'était
  plus une simple veille, `quay.io/minio/minio` ET `minio/minio` (Docker
  Hub) sont devenus totalement injoignables en pull anonyme (vérifié le
  2026-09-25).

## Suivis non bloquants — ce qu'il faut savoir avant de toucher la stack

Contexte détaillé par SP dans l'archive. Pointeurs seulement — ce qui
change le comportement d'une session sur la stack/l'environnement de dev :

- Stack vérifiée de bout en bout (11 services `healthy`, avant `etl-worker`) ; `libexpat1`
  manquant sur `python:3.12-slim`/trixie, corrigé dans `core/Dockerfile`.
- `core` applique `alembic upgrade head` avant `uvicorn`. `shell` restant
  `Created` = généralement `CORE_SECRETS_MASTER_KEY` vide — `docker logs
  core` avant de soupçonner `pg-data`.
- `deploy/postgis/Dockerfile`/`pg_hba.conf` (non commités) sont inertes —
  ne pas les câbler, affaibliraient `scram-sha-256`.
- Conteneur `postgis-test` non tracké par Alembic — `ALTER TABLE` manuel
  après une migration qui ajoute des colonnes, sinon échecs
  `UndefinedColumn` sans rapport.
- Rate limiter clé sur le sujet vérifié (SEC-07) : un jeton non encore validé compte sur
  l'IP ; registre par process (cf. `ratelimit/limiter.py`).
- Ne pas réintroduire `dependency-type` sur l'entrée Dependabot `uv`
  (silencieusement ignoré par GitHub).
- Clé privée `age` de test **toujours lisible** dans l'historique public (`0b4733a1`,
  `b4402f6c`) : révoquée par SEC-01 (refus dans `backup.sh`, D4 sans réécriture),
  cf. `SECURITY.md`. `secret_scanning` est **activé** sur ce dépôt.
- Couverture shell : mesurer après nettoyage de `dist/`/`dist-export/`
  (comptés comme source non couverte sinon).
- Régénération OpenAPI/TS : commande nue échoue, incantation réelle dans
  `ci.yml` (`PYTHONPATH=.` + `CORE_SECRETS_MASTER_KEY` de test).

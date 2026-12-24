# Qualification sur runners des workflows jamais exécutés (#271) — 2026-12-22

Relevé **en lecture seule** (`gh run list`/`gh run view`/`gh api`, 2026-12-22 ~17 h 45 UTC) :
aucun run déclenché, aucun réglage modifié (consigne du couloir : pas d'action GitHub). Un
workflow n'est dit « qualifié » que sur un run GitHub cité par son identifiant ; jamais sur un
passage local. Les workflows de REV-407/485/492 sont arrivés sur `main` (branche par défaut,
seule source des déclencheurs `schedule`/`workflow_dispatch`) le 2026-12-22 à 00 h 14 (CET),
sauf `dco`/`connectors-real`/`docs` (2026-12-08).

## Verdicts par REV

| REV | Workflow / job | Déclencheur | Runs | Verdict sur runner | Preuve |
|---|---|---|---|---|---|
| 407 | `cold-install.yml` | schedule mar., release, dispatch | 1 | **Échec expliqué** : tag v0.6.0 sans images publiées (404 ghcr), #313 ; corrigé dans le code par A03 (`install-tag.sh`, `aa3d554c2`), non rejoué | run 51052504101 |
| 407 | `upgrade-test.yml` | workflow_run (Release), dispatch | 3 | **Échec expliqué** : N-1 = v0.6.0 sans images (exit 125) ; corrigé par A06 (`af2e74458`), non rejoué. Aucune montée verte observée | run 51069542741 |
| 407 | `restore-drill.yml` | schedule lun., dispatch | 11 (4 verts) | **Qualifié** : vert les 07, 14 et 21 déc. (~8 min 30) | run 50783146438 |
| 485 | `connectors-real.yml` | PR, schedule, dispatch | 12 (7 verts) | **Qualifié** : 6 jobs (`plan`, `real-sql`, `real-geo`, `real-ogc`, `real-nosql-mq`, `real-mail-ftp`) verts ; échecs antérieurs du 22 déc. (`real-geo`, `real-nosql-mq`, runs 51006515253 / 51014434163) suivis d'un vert sur la même PR | run 51016728153 |
| 485 | `docs.yml` | PR, push | 18 (18 verts) | **Qualifié** (build seulement ; publication Pages = REV-486, propriétaire) | run 51114874174 |
| 485 | `dco.yml` | PR | 28 (0 exécuté) | **Jamais exécuté** : job `dco` sauté par conception sur les PR du propriétaire, de Dependabot et du bot (`if:`), seules PR ouvertes à ce jour. Se qualifiera à la première PR d'un contributeur externe | run 51114874154 (skipped) |
| 485 | `agentic-bench.yml` | schedule dim. 04 h 41 UTC, dispatch | 0 | **Jamais exécuté** : premier créneau planifié 2026-12-27 | — |
| 485 | `contributor-cold-start.yml` | schedule lun. 04 h 17 UTC, dispatch | 0 | **Jamais exécuté** : premier créneau 2026-12-28 | — |
| 485 | `ci.yml` › `core-s3-real` | push `dev` | — | **Qualifié** | job 157844571125 (run 51114852354) |
| 492 | `ci.yml` › `ogc-conformance` | push `dev` | — | **Qualifié (bloquant)** : Features 1.0 = 210 passés / 5 sautés / 0 échec ; Tiles 1.0 = 15 / 1 / 0 ; STAC, SHACL, XSD verts. **Défaut révélé** : artefact `conformance-results` jamais publié (« No files were found ») — corrigé ici. WMS 1.3 : « format non TestNG (execution), informatif, aucun compte » : les 12 échecs restent non analysés tant que l'artefact manquait | job 157844570227 (run 51114852354) |
| 492 | `tiles-bench.yml` | schedule dim. 03 h 17 UTC, dispatch | 0 | **Jamais exécuté** : premier créneau 2026-12-27 ; porte P4 toujours non attestée | — |
| 492 | `gitleaks.yml` | push, PR | 200 (196 verts) | **Qualifié** | run 51114874251 |

## Défaut corrigé par ce relevé

`actions/upload-artifact` (via `@actions/glob`) écarte une racine de recherche dont le nom commence
par `.` quand `include-hidden-files` est faux (défaut). Deux étapes visaient une telle racine :
`ci.yml` › `ogc-conformance` (`.conformance-results/`, avertissement « No files were found » dans
le job 157844570227) et `nightly-journeys.yml` (`.audit-results/`, même avertissement dans le run
51020041664). `.replay-results/<x>/` n'est pas touché (le nom final ne commence pas par un point :
les artefacts `restore-drill-result` et `cold-install-result` sont bien publiés). Garde :
`core/tests/test_ci_workflows.py::test_hidden_upload_roots_include_hidden_files`.

## Checks publiés et protection de `main`

Contextes requis lus le 2026-12-22 (`GET …/branches/main/protection/required_status_checks`) :
`migrations`, `core`, `core-deps-audit`, `api-types-drift`, `shell`, `shell-e2e-oidc`,
`stack-smoke`, `shell-deps-audit`, `feature-health`, `commitlint`, `claude-md-size`,
`ogc-conformance`. Tous sont des noms de jobs réellement publiés par `ci.yml` (run 51114852354).
Le remplacement `stac-conformance` → `ogc-conformance` **est déjà fait** (contexte présent,
`app_id` nul = toute application) ; aucune procédure restante.

Écarts à la charge du propriétaire (non modifiés ici) :

1. `dev-push-verdict` n'est **pas** requis (REV-408 point 1). Sur une PR `dev` → `main`, `ci.yml`
   saute tous ses jobs (doublon du push `dev`) : les contextes requis passent « skipped », et seul
   `dev-push-verdict` (vert sur la PR, run 51114874220) porte le verdict du push. Procédure :
   Settings › Branches › `main` › Require status checks › ajouter `dev-push-verdict`, ou
   `gh api -X POST repos/<owner>/geostudio/branches/main/protection/required_status_checks/contexts -f 'contexts[]=dev-push-verdict'`.
2. `dco` requis (REV-486) : inutile tant qu'il est sauté sur les PR du propriétaire (sauté = vert).
3. `UPGRADE_GATE_BLOCKING=true` seulement après un premier `upgrade-test` vert (REV-408 point 2).

## Restant pour fermer #271 (dispatch interdit au couloir)

À déclencher par le propriétaire (`gh workflow run <fichier> --ref main`), effets de bord :

| Workflow | Effets de bord / secrets | Sûr à déclencher |
|---|---|---|
| `tiles-bench.yml` | aucun (runner seul) | oui |
| `agentic-bench.yml` | appels LLM sortants vers `BENCH_A_*`/`BENCH_VLLM_*` ; ces secrets sont **absents** du dépôt (liste lue le 2026-12-22) : le run finirait en notice « Banc réel non joué », sans rien qualifier | oui, mais inutile avant de poser les secrets (propriétaire) |
| `contributor-cold-start.yml` | aucun (clone + stack locale au runner) | oui |
| `cold-install.yml` | ouvre/commente une issue sur échec ; tire les images publiées | oui, après publication d'images v0.6.0 |
| `upgrade-test.yml` | idem ; dépend d'une release précédente publiée | après retag v0.6.0 |
| `nightly-journeys.yml` | ouvre une issue sur échec | oui (vérifie aussi A04 et ce correctif d'artefact) |

## Rejeu local de REV-407 sur images `edge` (R07, 2026-12-23)

Aucun run GitHub déclenché (consigne du couloir) : rien n'est dit « qualifié » ici. Rejeu des
scripts réels de `cold-install.yml` et de `try-five-minutes` sur les images `edge` publiées
(révision `84ab7d66b` = `origin/main`, amd64 + arm64), sous Docker Desktop/WSL2. Écarts du banc
local, sans effet sur le chemin testé : pas d'`/etc/hosts` (pas de sudo) → résolution
`geostudio.test` forcée dans Chromium et dans le client HTTP de Playwright ; Caddy et le puits
d'alertes sur le réseau du projet au lieu de `--network host`/`docker0` ; `edge` sans Release →
`GEOSTUDIO_ALLOW_UNPINNED=1` ; pas de cosign → `GEOSTUDIO_VERIFY_SIGNATURES=0` ; images déjà en
cache (durées non « à froid »).

| Workflow | Verdict local | Défauts trouvés au premier passage |
|---|---|---|
| `cold-install.yml` › `cold-install` | **vert** : 253 s (budget 900 s), parcours OIDC + TOTP + carte, alerte reçue | 3, corrigés (ci-dessous) |
| `cold-install.yml` › `try-five-minutes` | **vert** : stack saine en 98 s (budget 300 s) ; `up -d --wait` tient avec les one-shot (`db-init`, `minio-data-init`, `csp-dynamic-conf-init`, `keycloak-db-check`) | aucun |
| `upgrade-test.yml` | rejoué en local par R02 (3 défauts corrigés) ; concurrence `workflow_call` corrigée ici | — |
| `restore-drill.yml` | déjà qualifié sur runner (run 50783146438) | — |

Défauts corrigés (chacun aurait fait échouer le premier run sur runner) :

1. **Formulaire de profil Keycloak** : le compte créé par l'installeur n'a ni prénom ni nom ;
   après l'enrôlement TOTP, `VERIFY_PROFILE` affiche « Update Account Information » et la spec
   attendait l'appel API pour toujours. `e2e-oidc/cold-install.spec.ts` remplit ce formulaire
   comme un humain.
2. **Course à la fin de l'installation** : `install.sh` rend la main quand le cœur répond ; le
   shell n'est routé par Traefik qu'une fois sain (premier healthcheck à 30 s), d'où un 404 sur
   `/` et une spec bloquée. `cold-install.sh` attend que `https://<hôte>/` réponde (120 s max,
   compté dans le budget).
3. **Injection d'alerte impossible** : Grafana 13 (otel-lgtm) n'expose qu'en GET
   `/api/alertmanager/grafana/api/v2/alerts` ; le POST tombe sur la route `{DatasourceUID}` →
   400 « bad request data ». La sonde devient une règle provisionnée toujours en alerte
   (`slo=probe`, intervalle 10 s), reçue par le webhook en ~35 s.

Restent à constater sur runner (propriétaire, après retag v0.6.0 avec images) :
`gh workflow run cold-install.yml --ref main -f tag=v0.6.0`, puis le premier `Upgrade test`.

## Rejeu local de REV-485/492 : banc agentique, démarrage à froid, tuiles (R08, 2026-12-23)

Aucun run GitHub déclenché ; rien n'est dit « qualifié ». Chaque workflow est rejoué avec ses
commandes exactes et un environnement réduit à celui du job (`env -i`), base jetable dans le
conteneur du couloir (PostGIS 16, `CREATE EXTENSION postgis` fait à la main : sur runner,
`POSTGRES_DB` le fait).

| Workflow | Verdict local | Constat |
|---|---|---|
| `agentic-bench.yml` | **plomberie verte** | `alembic upgrade head` avec le seul `DATABASE_URL` du job ; `scripts/ci/agentic-bench.sh vllm` contre un faux point d'accès OpenAI-compatible local (`BENCH_LLM_ALLOW_PRIVATE=true`) : garde d'egress franchie, 53 outils MCP envoyés, 40 tâches jouées, JSON écrit ; `report hosted.json vllm.json --floor 0.85` → tableau + « rouge », code 1. Le faux fournisseur répond sans outil : 1/40, attendu. Aucun taux réel mesuré (secrets `BENCH_*` absents, REV-484) |
| `contributor-cold-start.yml` | **vert hors `make test-db`** | clone neuf : `make setup` 67 s (caches chauds), `make test-core MOD=items` 108 passés en 148 s (budget 600 s). `make test-db` non rejoué (conteneur `gs-test-db` hors du couloir). **Défaut corrigé** : le job construisait `deploy/postgis` (base Docker Hub) sans `docker-mirror`, seul workflow dans ce cas avec `helm-chart` → 429 probable sur runner partagé. Miroir ajouté **sans jeton** : `make` enveloppe npm/uv, la garde #298 ne verrait pas une session ouverte. Garde : `test_contributor_cold_start_pulls_through_the_mirror_without_token` |
| `tiles-bench.yml` | **plomberie verte, P4 rouge (indicatif)** | `measure_tiles.py --rows 1000000 --gate` de bout en bout en 58 s ; machine chargée (load ~5 sur 8 cœurs) : froide p95 607 ms (z0 = 1,4 s, z2 = 1,1 s, z5 = 0,6 s ; z8-14 < 210 ms), cache p95 45 ms, 44,1 req/s, 0 × 503. Les zooms 0-5 dépassent 250 ms d'un facteur 2 à 5 : peu probable que la seule charge l'explique, P4 risque d'échouer aussi sur runner |

Restent à constater sur runner (propriétaire) : `gh workflow run tiles-bench.yml --ref main`
(sûr, sans secret) et `gh workflow run contributor-cold-start.yml --ref main` (après fusion de
ce correctif dans `main`) ; `agentic-bench.yml` seulement après pose des secrets `BENCH_*`.
WMS 1.3 (12 échecs) non rejoué : l'artefact `conformance-results` corrigé le 2026-12-22 doit
d'abord être publié par un run `ogc-conformance` sur `dev`.

# V7 — relecture avant montée de version des images tierces (2026-12-05)

Voie V7 du plan `docs/archive/v0/superpowers/plans/2026-10-31-cloture-dettes-backlog.md`. Règle du plan : un
rapport de relecture **avant** tout changement, puis un rejeu sur stack réelle pour chaque image.
Toutes les affirmations ci-dessous ont été vérifiées contre l'image réelle (piège n°3), jamais
contre la documentation amont.

## Cibles retenues (et écarts au plan)

| Image | Avant | Plan | Retenu | Pourquoi l'écart |
|---|---|---|---|---|
| Keycloak | 24.0.5 | 26 | **26.8.2** | dernier patch 26.x publié sur quay.io |
| Martin | v0.18.0 | 1.16 | **1.16.1** | dernier patch ; tags 1.x sans préfixe `v` |
| Node (shell, appexport ×2) | 22-slim | 25 | **26-slim** (26.14.0) | Node 25 est en fin de vie depuis juin 2026 ; 26 est le LTS actif (« Lithium ») |
| grafana/otel-lgtm | 0.11.4 | 0.37 | **0.42.0** | dernier publié (compose + chart Helm) |
| edoburu/pgbouncer | 1.22.1-p0 | 1.26 | **v1.26.1-p0** | tags désormais préfixés `v` |
| golang (build MinIO) | 1.24-bookworm | 1.25 | **1.26-bookworm** | Go ne supporte que les deux dernières versions (1.27, 1.26) ; 1.25 est hors support |

Node et golang sont épinglés par digest d'index multi-arch (`docker buildx imagetools inspect`).

## Ruptures trouvées et correctifs

### Keycloak 24 → 26

1. **Santé déplacée sur l'interface de management (port 9000)** depuis Keycloak 25. Sur 26.8.2,
   `GET :8080/health/ready` répond **404**, `:9000/health/ready` 200. Les deux sondes du compose
   (dev et prod) seraient restées rouges en permanence, ce qui bloque tout `depends_on:
   service_healthy`. En prod, le port 9000 hérite de `KC_HTTP_RELATIVE_PATH` :
   `:9000/auth/health/ready` (vérifié). Les deux sondes passent sur 9000.
2. **`kcadm.sh config credentials` ne lit plus le mot de passe sur stdin sans console** :
   « Console is not active, but password is required ». L'exemple heredoc de `--help` ne marche
   plus non plus. `scripts/install.sh` (étape admin) aurait échoué au bout de 30 essais. Correctif :
   un `sh -c` du conteneur lit la ligne sur stdin et l'exporte en `KC_CLI_PASSWORD` (variable lue
   par kcadm). Le mot de passe n'apparaît toujours ni en argument ni dans `ps` (P08.04, test
   `test_install_never_passes_the_keycloak_admin_password_as_an_argument` inchangé et vert).
3. `KEYCLOAK_ADMIN`/`KEYCLOAK_ADMIN_PASSWORD` sont dépréciés (KC-SERVICES0110), mais restent
   fonctionnels. Le compose passe à `KC_BOOTSTRAP_ADMIN_USERNAME`/`_PASSWORD`. Les variables du
   service `backup` du même nom sont propres à `backup.sh` : inchangées.

Vérifié sans changement :
- import du realm v24 (`keycloakVersion: 24.0.5`) dans une base vide ;
- **migration d'une base créée par 24.0.5** (« migrated realm master/geostudio to 26.8.2 »),
  à sens unique, donc sauvegarde avant montée ;
- le jeton d'accès porte toujours `sub` (la migration à l'import ajoute le scope `basic`), ainsi
  que `preferred_username`, `email`, `given_name`, `family_name` et `aud=geostudio-core`. Ce sont
  les seuls claims que lit `core/app/auth/dependency.py` ;
- hostname v2 en prod (`KC_HOSTNAME` nu, `/auth`, `xforwarded`) : issuer
  `https://<hôte>/auth/realms/geostudio`, identique à 24 ;
- `kcadm` get/update clients, `update -f -` sur `post.logout.redirect.uris`, create/get users ;
- export partiel du realm par l'API admin (`backup.sh`).

### Martin 0.18 → 1.16

- **Le flag `--base-path` n'existe plus.** `--route-prefix` n'est pas équivalent : il déplace
  aussi les routes servies, ce qui casserait le `stripprefix` Traefik et la sonde. La clé
  `base_path: /admin/martin` de `martin-config.yaml` reproduit exactement l'ancien comportement
  (TileJSON `…/admin/martin/t/{z}/{x}/{y}`, routes à la racine, vérifié).
- Sonde `wget --spider /health` : `wget` est toujours présent, la sonde passe.
- Métriques `/_/metrics` : mêmes noms (`martin_http_requests_total`,
  `martin_http_requests_duration_seconds_bucket`) et même label
  `endpoint="/{source_ids}/{z}/{x}/{y}"`, donc le dashboard et l'alerte SLO restent valides.

### grafana/otel-lgtm 0.11 → 0.42 (Grafana 13.3.2, collecteur 0.166)

- **Exportateurs du collecteur renommés** dans la config amont : `otlphttp/*` devient
  `otlp_http/*`, `otlp/profiles` devient `otlp_grpc/profiles`. `deploy/observability/otelcol-config.yaml`
  (qui remplace entièrement la config amont) est réaligné.
- Vérifié sans changement : chemins de montage `/otel-lgtm/...` et de provisioning Grafana, `curl`
  (sonde), les 4 dashboards GeoStudio + 9 règles + point de contact provisionnés, sous-chemin
  (`/login` 301, `/admin/grafana/login` 200), anonyme Viewer (création de source de données 403,
  P17.01).

### pgbouncer 1.22 → 1.26

Aucune rupture : mêmes variables d'environnement, `psql` présent, sonde `select 1` verte en
`scram-sha-256`, uid 70.

### Node 22 → 26

**Rupture npm 11 (trouvée au rejeu, pas à la relecture)** : `npm ci` sous npm 11.21 refusait le
lockfile (« Missing: minimatch@3.1.5 »). Le régénérer sous npm 11 ne suffisait pas : la dérogation
scopée `"eslint-plugin-jsx-a11y": {"eslint": "$eslint", "minimatch": "^3.1.2"}` (posée en V8 pour
faire accepter eslint 10 au pair `^3…^9` du plugin) est propagée par npm 11 au sous-arbre d'eslint,
qui recevait alors `minimatch` 3 au lieu de sa 10 déclarée. Résultat : eslint plante dans
`@eslint/config-array` (`pathMatches`), vérifié en conteneur. Correctif : `"eslint": "$eslint"`
remonte à la racine des `overrides`, et le scope du plugin ne garde que `minimatch`. Le lockfile ne
perd que `graphql` (pair optionnel de msw, inutilisé). `npm ci` et `eslint` sont verts sous npm 9
(poste local), npm 10 (Node 22, CI) et npm 11 (Node 26, images).

uid/gid 1001 libres (`getent`). La CI
(`setup-node`) reste en Node 22 : la voie V7 ne porte que les images (hors périmètre, à aligner
séparément si voulu).

### golang 1.24 → 1.26 (build MinIO)

Module Go pur : la toolchain plus récente compile `RELEASE.2025-10-15T17-29-55Z`. Vérifié par la
reconstruction de l'image pendant le rejeu.

## Rejeu sur stack réelle

### Résultats (2026-12-05, commit `d642aac6`)

`docker compose --profile observability up -d --build` sur un poste WSL2 (amd64) : les 15 services
`healthy` sur les nouvelles images (keycloak 26.8.2, martin 1.16.1, otel-lgtm 0.42.0, pgbouncer
v1.26.1-p0, shell et MinIO reconstruits).

| Image | Preuve |
|---|---|
| Keycloak 26.8.2 | sondes 9000 vertes ; `e2e-oidc/` : 3 passés / 2 skippés (connexion, déconnexion, copilote 25 tours sans 422 sous jeton OIDC réel) ; `kcadm` avec `KC_CLI_PASSWORD` lu sur stdin : `get clients` OK |
| Martin 1.16.1 | `/health` OK ; TileJSON `…/admin/martin/{source}/{z}/{x}/{y}` (`base_path`) ; `martin_http_requests_total` exposée |
| otel-lgtm 0.42.0 | aucune erreur de config du collecteur au démarrage ; Grafana 13.3.2 : 4 dashboards GeoStudio + 9 règles provisionnés, création de source anonyme 403 ; derrière Traefik HTTPS, 403 sans cookie `gs_admin_session` (passerelle SP-32, attendu) |
| pgbouncer v1.26.1-p0 | `core` (via `pgbouncer:6432`) `/health` : `database: ok` |
| Node 26 (shell) | build `npm ci` + `vite build` dans l'image, shell `healthy` ; runtime nginx (Node au build seulement) |
| golang 1.26 (MinIO) | `minio --version` : `RELEASE.2025-10-15T17-29-55Z`, `go1.26.11` |

Portes cœur : `test_deployability.py` + `test_install_script.py` : 237 passés.

Pour rejouer `e2e-oidc/` en local, le `.env` de dev ne suffit pas : il faut `VITE_AUTH_MODE=oidc`
(shell) et `CORE_LLM_PROVIDER=fake` (core), câblés seulement dans le job CI. Sans eux, la page reste
sur « session expirée » et le test copilote ne trouve pas le champ : ce ne sont pas des régressions V7.

Second passage (profils du `.env` : `export`, `appexport`, `observability`) :

- `scripts/ci/stack-smoke.sh` (cœur en `mock`) : **OK**, avec nginx `.mjs`, import GeoJSON
  presign→worker, lien de partage public, run de pipeline sur le lac, export d'app statique par le
  runtime appexport en Node 26.
- Export PNG + PDF d'une carte par `export-worker` (Playwright) : `done`, fichiers valides
  (`\x89PNG`, `%PDF-1.4`).
- **Défaut produit trouvé et corrigé** (`2d8ca977`) : un rapport planifié sur un signet dont la page
  n'existe plus. La redirection j04-015 (`pageId` inconnu vers la racine de l'app) perdait
  `?exportRender=1`, donc le shell ne levait jamais `data-export-ready`, le worker expirait à
  120 s (« worker crashed or hung ») et chaque déclenchement du cron recommençait. Sur la base
  locale, 2 rapports toutes les 5 min saturaient la file `export`. Après correctif : rendu prêt en
  moins de 5 s, file vidée (22 PDF `done`).
- Portes shell : lint, format, build, taille de bundle, vitest + couverture vertes. CI alignée sur
  Node 26 (`8bb308b6`).

Troisième passage, préparation de la mise en prod :

- **Alertes Dependabot** (38 ouvertes sur `main`) : toutes celles encore présentes sur `dev` sont
  corrigées (`1e91e3aa`, `70793dc1`). OpenTelemetry est monté au correctif minimal (1.45.3) : la
  1.46 déprécie `opentelemetry._logs`, importé par l'instrumentation botocore 0.67b1. `pip-audit
  --strict` est propre et la garde de licences passe (221 paquets).
- **Test oublié par V11-1** (`32562836`) : `test_mcp_configs_bbox.py` et le parcours
  `j11/mcp-api.spec.ts` appelaient encore `save_app_config` sans `expectedVersion`. La CI de la PR
  aurait été rouge.
- **Suite cœur complète** en 4 shards sur des bases configurées comme en CI (`wal_level=logical`,
  wal2json) : 6 506 passés, 0 échec. Les 24 skips sont 3 connecteurs à tester manuellement et
  21 tests Helm, rejoués ensuite avec `helm` 3.19 en conteneur (29 passés).
- **Shell** : vitest, build, taille de bundle, lint ; `npm ci` + eslint sous npm 10 (Node 22) et
  npm 11 (Node 26).
- **Stack reconstruite** sur ces dépendances : 15+ services `healthy`, `e2e-oidc/` 3 passés,
  `stack-smoke.sh` OK, rapports planifiés `done` sous OIDC.

Points soldés ensuite : `e2e-windows` (Rust 1.100.1 casse la fenêtre WebView2 de l'app, Rust épinglé
à 1.99.1, voir l'historique), E2E instables, alerte `glob`, porte arm64 rejouée avant release.

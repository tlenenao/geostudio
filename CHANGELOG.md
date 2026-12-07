# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

**Security posture: self-assessed** (no external audit or third-party penetration test) — STRIDE
threat model (`docs/securite/modele-de-menace.md`), blocking DAST in CI (`scripts/ci/dast.sh`) and an
OWASP ASVS 5.0 level 2 matrix (`docs/securite/asvs-l2.md`); one dedicated instance per organisation.

### Added

- **Disabled account state** (SEC-05, migration 0230): `users.disabled_at`/`disabled_source` and
  `User.is_active`. A disabled account is refused by OIDC/MCP login (403 `this_account_is_disabled`),
  API keys, export tokens, share links it created, scheduled runs, outbound webhooks/triggers and alerts,
  and no longer counts for the last-administrator guard.
- **Disable / re-enable an account** (SEC-05): `POST /v1/compliance/users/{user_id}/disable` and `/enable`
  (`admin.users.manage`, interactive session only) revoke API keys, share links, webhook and public-submission
  tokens, outbound webhooks and file triggers; `GET /v1/users` exposes `disabledAt`. New error code
  `cannot_disable_your_own_account`. Re-enabling restores no revoked credential.

### Changed

- **`scripts/upgrade.sh` hardens the Keycloak realm** (SEC-05/SEC-08): after the stack is up, it applies
  `sslRequired=external`, the password policy, the admin OTP flow and the `geostudio-identity-sync` client
  (with the `kc-admin-api` scope Keycloak 26.8 requires), and grants the `geostudio-admin` role (OTP
  required) to the subjects of `CORE_ADMIN_SUBS`: those admins must enrol an OTP at their next login.
  It now needs `jq` on the host. An upgrade from v0.2/v0.3 therefore no longer leaves the realm
  unhardened; any failed realm step fails the upgrade (rerun the same command).

### Breaking changes

- **Extensions require `integrity`** (SEC-09, partial): the SRI hash is mandatory at registration and can no longer be
  removed by `PATCH`; an extension registered without SRI before v0.4 keeps loading but cannot be re-enabled until
  an `integrity` is set (422 `extension_integrity_required`). The digest length must match its algorithm
  (sha256 = 32 bytes, sha384 = 48, sha512 = 64): a truncated value such as `sha384-abc` is refused, since
  a browser would silently ignore it; unpadded base64 is refused (`=` padding expected). A legacy
  extension whose stored SRI has an invalid length cannot be re-enabled either. The iframe sandbox is
  planned for v0.6.
  **Migrating a legacy extension**: compute the hash of the exact module file served at `moduleUrl`,
  `printf 'sha384-%s\n' "$(curl -fsSL <moduleUrl> | openssl dgst -sha384 -binary | openssl base64 -A)"`,
  then set it with `PATCH /v1/extensions/{id}` and body `{"integrity": "sha384-…"}`, or from
  Administration → Extensions → Modifier (add the `integrity` key to the JSON manifest). Re-enable the
  extension afterwards. Recompute the hash at every new release of the module.
- **New accounts are Reader by default** (SEC-06, D3). Accounts created at first OIDC login
  (outside `CORE_ADMIN_SUBS`/`CORE_ANALYST_SUBS`) now get the Reader role instead of Creator.
  Set `CORE_DEFAULT_ROLE=creator` (or `analyst`) to keep the previous behaviour; `admin` is
  refused at startup. Existing accounts keep their role.
- **Rate limiter keyed on the verified subject** (SEC-07): the budget is counted per authenticated user (REST and `/mcp`), invalid or unknown tokens fall back to the per-IP bucket, and `gsk_` API keys share their creator's interactive budget.
- **MCP write tools require the `mcp:write` OAuth scope** (GEO-05). External MCP clients must
  request it (Keycloak consent screen); without it only read tools answer
  (`[403] scope OAuth « mcp:write » requis`). The built-in copilot requests it. `install.sh`
  creates the scope on existing instances; run it again after upgrading.
- **Five experimental pipeline ops are removed**: `writer.slack`, `reader.ckan`,
  `reader.connector.snowflake`, `reader.connector.bigquery` and `reader.connector.databricks`
  (CORE-07). Pipelines using them fail validation; the matching secret kinds can no longer be
  created.
- **Deterministic pipeline sampling and write order** (DATA-02). `transform.sampler` `random`
  now draws a different sample for a given seed (seeded hash of the stable key — first column
  when unique —, else of the whole row, instead of reservoir sampling; reproducible for a
  given DuckDB version, a DuckDB upgrade may change it).
  `first` and `everyNth` follow the upstream `transform.sort` order (carried through filters,
  attribute calculations and 1:1 geometry transforms; a Hilbert order stays the one computed
  on the geometry at sort time; a `transform.testFilter` placed after a geometry-rewriting
  operation falls back to the stable key), otherwise the stable key (first
  column when unique, else the whole row) instead of the physical read order. Every writer
  except `writer.dataset` (`writer.collection` — the first occurrence of a duplicated key wins
  in `upsert`/`update` —, `writer.export`, file, message and Postgres update/delete writers)
  and `transform.vectorOnRaster` use the same order.
- **Explicit units on pipeline distances** (DATA-01, D14). Every distance parameter of a pipeline
  operation now has an explicit `unit` (`meters` by default = ground meters/m², `native` = CRS
  units): `simplify`, `roundCoordinates`, `snapToLayer`, `densify`, `spatialJoin` (dwithin),
  `neighborFinder`, `cleanAreaGapsOverlaps`, `amalgamateAreas`, `chop`, and the Analysis widget
  `simplify` tool. Stored pipelines are pinned to `unit: "native"` by migration 0200 (unchanged
  results); new nodes default to meters. Area operations in meters (`cleanAreaGapsOverlaps`,
  `amalgamateAreas`) refuse an input extent wider than 1,000 km in radius (+0.41 % area error;
  metropolitan France fits) or crossing the antimeridian (the error suggests `unit='native'`).
  Downgrading 0200 drops the `unit` key (meter nodes become native).

- **Helm: Grafana without anonymous access, password required** (OPS-10). With
  `observability.enabled=true`, `GRAFANA_ADMIN_PASSWORD` must be in `secrets.existingSecret`
  (otherwise the pod stays in `CreateContainerConfigError`); anonymous Grafana access is off. With
  Compose, the password generated by `install.sh` has no effect on an existing `otel-lgtm-data`
  volume (see the upgrade runbook).

- **`docker-compose.yml` runs the published images** (OPS-04): `GEOSTUDIO_VERSION` is required
  and nothing is built by default. To build from source:
  `COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml` (dev, replay and drill scripts do it).
- **`install.sh` is stricter** (OPS-02, OPS-05, OPS-10): it refuses the example secrets of
  `.env.example`, requires an alert webhook (or an explicit waiver), generates the `age` backup key
  (backup active by default, RPO 24 h) and verifies the release's digest-pinned compose and cosign
  signatures by default (`GEOSTUDIO_VERIFY_SIGNATURES=0` to opt out, persisted).

### Upgrade notes

- **New service `etl-worker`** (compose, production overlay, Helm `etlWorker`): `docker compose up -d`
  starts it. Budget rule: `CORE_ETL_WORKER_CONCURRENCY x 2 x CORE_ETL_DUCKDB_MEMORY_LIMIT + 512 MB <= ETL_WORKER_MEM_LIMIT`
  (mini: 1536m, standard: 2560m). Hosts tight on memory can set `CORE_ETL_ENABLED=false`.
  `scripts/install.sh` and `scripts/upgrade.sh` now add the keys missing from the current sizing
  preset to `.env` (existing values are never overwritten), so an instance installed as `standard`
  gets the standard `etl-worker` limits.
- **Periodic maintenance tasks moved from the `etl` queue to a new `maintenance` queue** (consumed by
  `worker`). Jobs already queued as `etl` for those tasks before the upgrade are executed by `etl-worker`
  (same code), no action needed. Custom deployments that list worker queues explicitly must add
  `maintenance` to `worker` and run a dedicated `-q etl` worker.
- **Network entry is now chosen at install time** (OPS-01, D5): `acme` (DNS + Let's Encrypt),
  `proxy` (behind an existing reverse proxy) or `tailscale` (optional). The Tailscale `tunnel`
  service moved out of `docker-compose.prod.yml` into `deploy/ingress/tailscale.yml`;
  `install.sh` persists `COMPOSE_FILE` and `COMPOSE_PROFILES` in `.env`. **Upgrade an instance
  installed before v0.4 with `scripts/upgrade.sh vX.Y.Z` only** (never a bare
  `docker compose up -d`, which would recreate Traefik without ports): it writes `COMPOSE_FILE` in
  Tailscale mode (the only mode then) and derives `COMPOSE_PROFILES` from the capability flags of
  `.env` and the existing profiled containers (TiTiler → `raster`). Re-run `scripts/install.sh`
  afterwards only to change the network entry or resync the realm (see the upgrade runbook).
  Ansible: set `geostudio_ingress` (default `tailscale` for Proxmox/OCI).
- TiTiler (~1 GB) is now opt-in: it only starts with the compose profile `raster`, which also
  drives `CORE_RASTER_ENABLED` and `CORE_TERRAIN3D_ENABLED`. `scripts/upgrade.sh` keeps it on an
  instance where it was running; `scripts/install.sh` adds the profile (with a warning) when either
  flag is already `true` in `.env`; otherwise add `raster` to `INSTALL_PROFILES` /
  `geostudio_profiles`.
- Sizing presets: re-running `scripts/install.sh` on a `.env` without `GEOSTUDIO_SIZE` keeps its
  existing memory/CPU caps (only missing keys get the `mini` values) unless `GEOSTUDIO_SIZE` is
  given explicitly.

- Martin is no longer part of the stack: upgrade with `docker compose up -d --remove-orphans`
  (the runbook and `scripts/install.sh` do it), otherwise the old `martin` container keeps running
  as table owner, outside row-level security.

### Upgrade notes (v0.3 core foundation)

- **Configuration is validated at startup** (CORE-06): `core`, `worker` and `cdc-worker` refuse to
  start on a mistyped value (unknown boolean, negative or zero limit or rate limit, non-integer
  quota or `1.0`-style quota, whitespace-only value) instead of silently falling back to a default.
  Generic booleans now accept `1/0/yes/no/on/off` as well as `true/false`; the capability switches (`CORE_ETL_ENABLED`, `CORE_EXPORT_ENABLED`, `CORE_RASTER_ENABLED`, `CORE_READ_ONLY_MODE`… — 15 of them) still turn on only with `true`, so a capability is never enabled by accident. An empty value still means "use
  the default" (an empty `CORE_MCP_AUDIENCE` now means `geostudio-mcp`; `CORE_LLM_DAILY_TOKENS`
  negative is refused; `=0` rate limits, which used to block everything, are refused;
  `CORE_UPLOAD_MAX_BYTES` 0/negative/non-numeric is refused; raster/terrain/3D-tileset caps must be
  positive). An empty `S3_ENDPOINT_URL` now fails explicitly.
- **Example secrets are refused outside development**: any `ChangezMoi...` value from `.env.example`
  reaching the core (through `DATABASE_URL`, `CDC_DATABASE_URL` or `S3_SECRET_KEY`) aborts startup
  unless `CORE_ENV=development`.
- **Error `code` is now catalogued** (CORE-03): every RFC 7807 response carries a `code` from a
  fixed list (`core/tests/fixtures/error_codes.txt`). Codes previously derived from a literal
  message keep their value; codes derived from messages with an interpolated identifier change to
  a stable value; the rate-limit, read-only, body-size and notification-stream responses gain a
  `code`. New code `secret_kind_deprecated` (HTTP 422) is returned when creating a secret of kind
  `snowflake_dsn`, `bigquery_dsn` or `databricks_dsn` (existing secrets stay readable).
- **Connector drivers are no longer in the default image** (CORE-07): the Snowflake, BigQuery and
  Databricks drivers are removed with their ops; SQL Server, Oracle, MongoDB, RabbitMQ and cloud-blob drivers move to the
  `connectors` extra; Playwright moves to the `export` extra used by the export-worker image. The
  `worker`/`etl-worker` images are built **without** the `connectors` extra: with
  `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED=true`, the `mssql`, `oracle`, `blob`, `mongodb` and
  `rabbitmq` ops fail at run time with an explicit message (they are not refused at write time).
  To install them, build the image with `--build-arg CORE_EXTRAS=connectors` (or, outside Docker,
  `uv sync --extra connectors`).
- **`POST /v1/geocode/batch` is deprecated** (CORE-22), sunset 2027-07-01: use
  `POST /v1/geocode/jobs`. Only successful responses carry the `Deprecation`/`Sunset` headers.
- **Pipeline modules renamed** (CORE-17): `geom2` -> `geometry`, `raster2` -> `raster_processing`,
  `readers2` -> `gdal_readers`, `dbio2` -> `mongodb`, `reliquats` -> `srid_join_topojson`
  (internal import paths; op ids are unchanged). The QGIS algorithm reference
  (`qgis_algorithms.json`) moved to `core/scripts/` and is no longer shipped in the image.
- **Single core replica supported in 1.0** (CORE-08): the Helm chart now defaults to
  `core.replicas: 1` (was 2); multi-replica HA remains a preview. Finished-job retention settings
  are now validated at startup.
- SQLite support is removed from the core (CORE-05): `DATABASE_URL` must be a `postgresql://` URL,
  and the core test suite requires a PostGIS database (`CORE_TEST_DATABASE_URL`).
### Added

- `scripts/upgrade.sh` (OPS-07, D14, from v0.2.0): pre-upgrade backup, digest-pinned target compose
  (`docker-compose.digests.yml`, and `docker-compose.pitr-digests.yml` with PITR) restored if the
  pull fails, resumable after an interruption (`.upgrade-in-progress` marker), `--abandon` after a
  manual restore. Runbook `docs/runbooks/2026-10-17-montee-de-version.md`.
- GitHub Release with notes from this changelog (the tag is refused without its section),
  digest-pinned compose files, one SBOM per image and the Helm chart
  (`oci://ghcr.io/tlenenao/charts/geostudio`). The cosign identity accepts `refs/tags/v*` and
  `refs/heads/main` (an image already signed by `publish-edge` is not re-signed).
- Sizing presets `GEOSTUDIO_SIZE=mini|standard` (8 GB / 16 GB VM, `deploy/sizing/presets.env`),
  with room reserved for the ETL worker.
- Optional point-in-time recovery (D9): `deploy/pitr/docker-compose.pitr.yml`, WAL and base backups
  encrypted with `age`, atomic archiving, retention `PG_WAL_ARCHIVE_RETENTION_DAYS=7`, off-site copy
  never mirrored with deletion. Runbook `docs/runbooks/2026-12-06-pitr-archivage-wal.md`.
- CI: weekly cold install on published images, timed, with a real OIDC login and an injected alert
  (also dispatched by `release.yml` after each release); N-1 → N upgrade on a populated database
  with data fingerprints (`upgrade_snapshot.py`) before each release and after `edge`, advisory
  until `UPGRADE_GATE_BLOCKING=true`; weekly restore drill on published images
  (`DRILL_IMAGE_TAG`, default `edge`; `DRILL_BUILD=1` builds from source).
- Monitoring: `ops-service-up` availability alert (`up == 0` and internal HTTP probes) and
  `ops-pitr-archive` (archive freshness; its queries ship with the base `postgres-exporter` and
  read 0 without PITR).
- CI: nightly replay of 32 user journeys on a real OIDC stack (`nightly-journeys`), with a
  report artifact and an issue on failure (QDC-05). E2E suites run with `retries: 0`; a known
  failure goes to a dated, named quarantine (`shell/e2e/quarantine.json`) that `npm run lint`
  refuses after 14 days (QDC-07).
- `dev-push-verdict` CI job: the `dev → main` PR reuses the verdict of the `dev` push run of the
  same SHA instead of re-running the heavy jobs (REV-400).

- Correctness oracles (hypothesis, MPL-2.0 test dependency) for lake aggregates, time buckets
  and time zones, geodesic measures and buffers, reprojection, MVT tiles and filter parity
  between the DuckDB lake and PostGIS.
- `asOf` (per queried collection) and `lagBytes` on `POST /analytics/sql`; `lagBytes` on
  `GET /collections/{id}/profile`; `lakeAsOf`/`joinLakeAsOf`/`lakeLagBytes` in pipeline run node
  stats (`lagBytes`/`lakeLagBytes` only for `settings.instance.manage`); SQL Lab and the run
  panel show lake freshness.
- `reader.collection` `waitForLake` / `maxWaitSeconds`: bounded wait until the lake has caught up
  with the database before reading (once per run; run fails explicitly on timeout; skipped in
  preview).
- Feature health report: non-weighted `oracle` indicator and an `oracle_requis` CI floor (an
  oracle file must hold at least one non-skipped test with an assertion); the `tests` column is
  renamed `couverture` (it measures coverage, not correctness).

### Changed

- **The pipeline engine is now enabled by default** (decision D8): `CORE_ETL_ENABLED=true` in the
  compose file, `.env.example`, the Helm chart and the installer (`INSTALL_CORE_ETL_ENABLED=0` opts out).
  Pipeline runs no longer execute in the general `worker`: a new **`etl-worker`** service consumes the
  `etl` queue alone and runs **each pipeline run in a disposable subprocess** (AUD-029) with a hard
  deadline (`CORE_PIPELINES_RUN_TIMEOUT_S` + `CORE_ETL_KILL_GRACE_S`, then SIGKILL), a memory budget
  held by the container limit (`ETL_WORKER_MEM_LIMIT`; the kernel kills the run, never the supervisor)
  and its own DuckDB budget (`CORE_ETL_DUCKDB_MEMORY_LIMIT`, 512MB mini / 1GB standard). An
  out-of-memory run fails alone; ingestion, exports and raster jobs are unaffected. This holds for
  runs of pipeline items only: the pipeline preview and the Analysis widget with
  `output=collection` still run inside the `core` process (bounded by the DuckDB memory limit and
  their timeout, not isolated).
  A cancelled run that does not stop within the grace period is killed and marked `cancelled`.
  A killed run is never retried automatically; if checkpoints exist it is offered for manual resume.
  Upgrade note: existing instances keep their choice (the installer reuses the `CORE_ETL_ENABLED` value
  already in `.env`; installs made before this release have `false`); set `CORE_ETL_ENABLED=true` to
  enable pipelines once `ETL_WORKER_MEM_LIMIT` fits the host. `CORE_ETL_DUCKDB_THREADS` (whole number,
  default 2) sets the etl-worker DuckDB threads.
- Alerting: core tile latency SLO threshold lowered from P95 300 ms to 250 ms and CDC slot WAL
  retention alert from 5 GiB to 3 GiB; latency SLOs keep their last state on missing data instead
  of reporting OK (expect more alerts than before).

### Security

- Revoked the test `age` key whose private part is readable in the public git history
  (`backup.sh` refuses its recipient; see `SECURITY.md`). gitleaks now scans the full history.
- Removed Martin (connected as table owner: bypassed row-level security and field masking).
- Rate limiting is keyed on the verified user, never on the raw `Authorization` header;
  JWKS refetches are bounded (cooldown, backoff, short timeout).
- Trivy blocks a release on fixable critical vulnerabilities; `/.well-known/security.txt` added.
- MCP write tools require the `mcp:write` OAuth scope (realm, installer and copilot updated).
- New accounts get the Reader role by default (`CORE_DEFAULT_ROLE`, default `reader`).

### Removed

- Grafana rule `test-alert-always-firing`; workflow `desktop-etl-spike` (desktop-etl frozen, its
  remaining workflows are manual dispatch only).

### Fixed

- `POST /aggregate` (and the self-contained export mini-server) with a bbox crossing the
  antimeridian returned the complement of the area; the extent published by the map is now
  normalised (width >= 360 degrees folded, latitudes bounded); ArcGIS returns a superset for a
  bbox crossing the antimeridian.
- Finished procrastinate jobs are purged daily (`CORE_JOBS_RETENTION_DAYS`, default 30).
- API transactions are bounded (`CORE_DB_API_STATEMENT_TIMEOUT_MS` default 60 s,
  `CORE_DB_API_IDLE_TX_TIMEOUT_MS` default 300 s); the core refuses to start without
  `DATABASE_URL`.
- `/internal/kit-gallery` is no longer part of the production build.
- One version everywhere, checked by CI and by the release gate.
- The restore drill, backup and restore share one bucket list; a failed drill opens (or comments on)
  a `restore-drill` issue.
- Production defects found while moving the core test suite to PostGIS:
  the copilot kept a database transaction open during the LLM call, so the first turn of a new
  account timed out (504); an empty `CORE_LLM_PROVIDER` means "not configured" (503) and an empty
  `CORE_EMBEDDING_PROVIDER` is refused as an unknown provider, instead of silently using the fake
  providers; `/geocode/jobs`, ingestion presign/inspect and
  `DELETE /extensions/{id}` used a session that outlived the request, which answered 403 on the
  first call of a new account.
- Pipelines are deterministic: no more `row_number() OVER ()` without ordering; `spatialJoin`
  `match=first` picks the first match in a stable order and no longer leaks the internal
  `__gs_rid_1` column; service operations (mcpCall, routing,
  zonalStats, raster, httpCall) attach each result to its own row. Node checkpoint fingerprints
  changed: resuming a run that failed before the upgrade recomputes from the start.
- Indicator widget: `avg`/`min`/`max` on a `features` source no longer display the row count;
  a sampled page switches to the exact server aggregate (sample badge otherwise).
- Table widget on a large core collection pages and sorts server-side with the exact total
  ("at least N" beyond the 100,000 count cap) and shows a data error when a page fails; `bbox`
  (extent / spatial cross-filter) is now sent to `/items` by `features` sources.
- CDC consumer acknowledges the WAL position when nothing is buffered (lake lag no longer grows
  forever on a quiet instance).

## [0.2.0] - 2026-12-05

### Upgrade notes for 0.2.0 (breaking changes since 0.1.0, consolidated)

Read before upgrading from 0.1.0 ([upgrade runbook](docs/runbooks/2026-10-17-montee-de-version.md):
back up first, set `GEOSTUDIO_VERSION`, verify, roll back if needed). Each item is detailed in the
sections below.

- **Run the migrations on a backup first**: 0.1.0 → 0.2.0 applies 63 new migrations (0.1.0 ends at 0027), among them
  0046 (aborts, listing the ids, if exact duplicate harvest sources exist), 0070 (FK
  `ON DELETE SET NULL`) and 0071 (HNSW index rebuild, not concurrent).
- **Public submission now requires proof-of-work** (`GET /v1/public/submit/{token}/challenge`);
  third-party clients must solve the challenge. `CORE_PUBLIC_SUBMIT_POW_DISABLED=1` turns it
  off (tests/demos only, never production); the shipped value is `0` in the compose,
  `.env.example` and the Helm chart.
- **`If-Match` is now mandatory on config and item writes** (REV-383): `PUT /v1/configs/{id}`,
  `PUT /v1/configs/by-item/{id}` and `PATCH /v1/items/{id}` answer `428 Precondition Required`
  (RFC 7807) without the header, `412` when stale; `If-Match: *` overwrites explicitly. MCP:
  `save_app_config.expectedVersion` and `update_item.expectedUpdatedAt` are now required (`*`
  accepted for the latter). Rollback, sharing and OGC feature writes are unchanged.
- **Third-party images upgraded** (V7, [review](docs/revue/2026-12-05-v7-relecture-images.md)):
  Keycloak 24.0.5 → 26.8.2, Martin 0.18 → 1.16.1, otel-lgtm 0.11.4 → 0.42.0 (Grafana 13),
  pgbouncer 1.22 → 1.26.1, Node 22 → 26 (shell/appexport images), Go 1.24 → 1.26 (MinIO build).
  **Keycloak migrates its schema in place on first start and cannot be downgraded: back up the
  database first.** Its health endpoint moved to the management port (`9000`); a customised
  compose or probe still pointing at `8080/health/ready` stays unhealthy forever. The admin
  bootstrap variables are now `KC_BOOTSTRAP_ADMIN_USERNAME`/`_PASSWORD`. Martin's `--base-path`
  flag is gone (now `base_path` in `martin-config.yaml`); a custom `otelcol-config.yaml` must use
  the renamed `otlp_http`/`otlp_grpc` exporters.
- **Secrets to re-create**: blob secrets (Azure `accountName` format, GCS `token_uri`, mandatory
  `bucketUrl`) and SMTP secrets with `useTls=false` (non-`localhost` host); no automatic
  migration.
- **`transform.qgis` and the `qgis-worker` sidecar are removed** (GPL); pipelines using it must be
  rewritten with the DuckDB operations. The compose `etl` profile no longer exists.
- **Configuration**: `S3_PUBLIC_ENDPOINT_URL` is required outside `CORE_ENV=development`;
  `scripts/install.sh` sets `CORE_ENV=production` for a public host; Postgres defaults shrink
  (`shared_buffers` 2GB → 512MB: set `PG_MEM_LIMIT`/`PG_SHARED_BUFFERS`/`PG_EFFECTIVE_CACHE_SIZE`
  on a large host before upgrading); services carry `mem_limit`; tooling ports (Martin 3010,
  TiTiler 8000, Grafana 3001, OTLP 4317/4318) and the production Traefik `:8080` are bound to
  loopback only.
- **API clients**: `size` is required on every presign route, the STAC search rejects unknown
  parameters (400/422), OGC Tiles URLs use `{tileMatrix}/{tileRow}/{tileCol}`, app-config
  writes with an unknown widget type, dangling action wiring or an invalid CEL expression are
  refused (422), and failed jobs expose a generic error message.
- **Pipelines**: `transform.join` collision naming (`rightPrefix`), no silent truncation in
  `reader.wfs`/ArcGIS, schedules at least 5 minutes apart and suspended after 3 failures,
  32 operations that talk to a third-party service are *experimental* and off unless
  `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED=true` (`core` **and** `worker`).
- **Collection export**: `CORE_EXPORT_ITEMS_MAX` no longer caps `GET /collections/{id}/export/items`.

### Added

- **Offline field collection (L8, AUD-004/070/071)**: public page `/collect/:token`, IndexedDB
  outbox with idempotent replay (`Idempotency-Key`, `clientOpId`), PWA (service worker, manifest),
  collect kit endpoints, faithful XLSForm import and re-import with diff report (migrations
  0160-0163, ADR 0029). **Breaking (ARC-10 third-party clients)**: proof-of-work is now required by
  default on every public submission (`GET /v1/public/submit/{token}/challenge`); the flag
  `CORE_PUBLIC_SUBMIT_POW_DISABLED` is now wired in the compose, `.env.example` and the Helm
  chart with the value `0` (required) — `1` is for tests/demos only, never production. Offline data is stored unencrypted on the device (see
  `SECURITY.md`).

- **Open standards and API (SP-L6)**: OGC API Records (`/v1/records`) over public item kinds
  with content status, ISO 19139 metadata per collection
  (`/v1/collections/{id}/metadata`), collection keywords and INSPIRE theme (migration 0095),
  udata harvesting connector, WMS 1.1.1 alongside 1.3.0, NTF/Lambert II imports through the IGN
  grid. **Sovereign basemap mode** (`CORE_EXTERNAL_BASEMAPS_ENABLED=false`, AUD-122): new
  maps (creation, import) get a local blank basemap, third-party basemaps (MapLibre demo,
  Carto, IGN Géoplateforme) disappear from pickers, and their origins leave the dynamic CSP.
  It does **not** rewrite existing maps whose style already points to a third party, nor cover
  the pipeline builder preview map, the "swipe" template or the Helm chart's static
  `shell.csp`.

- **FME matrix closure** (2026-10-15): ~85 pipeline ops (attribute/text/MGRS, Shapely geometry,
  raster, NetCDF/GRIB/OSM/CityJSON/WMS/Sentinel-2 readers, email/Slack/SNS/Kinesis/RabbitMQ/MCP
  messaging, cloud-file connectors, `databaseJoin`, SRID 0, 3D draping), secret kinds `oauth2_client`
  and `mongodb_uri`; external-effect writers are never auto-retried. New dependencies `pika`, `mgrs`,
  `pymongo`, `dnspython`. PDAL/TCPIP/JMS reclassified out of scope (ADR 0028).
- **ARC/FME wave 4** (2026-10-14): `writer.collection` `upsert`/`update`/`delete`
  modes and a `<target>__rejected` quarantine (new run status `succeeded_with_rejects`),
  run parameters (`{{param.x}}`, whitelisted keys), incremental dlt reads, automatic
  retry and per-node resume (new run status `retrying`; refused for `append`/`insert`
  writers, use `upsert` or `replace`), outbound webhooks (transactional outbox, HMAC)
  and S3 file triggers, lineage and pre-delete impact view (MCP `get_item_impact`),
  6 pipeline ops (`transform.geocode`, `reader.wfs`, `testFilter`, `sampler`,
  `neighborFinder`, read-only `sqlExecutor`). Migrations 0063-0066. New settings
  `CORE_SQL_EXECUTOR_TIMEOUT_S`, `CORE_PIPELINE_CHECKPOINT_DIR`,
  `CORE_PIPELINE_CHECKPOINT_RETENTION_HOURS`; the geocoding settings now also reach
  the `worker`. Clients polling run status must treat `retrying` as active and
  `succeeded_with_rejects` as terminal.
- **ARC vagues 2-3** (2026-10-13): WMS 1.3.0 / WMTS 1.0.0 rendered by the core
  (`CORE_OWS_WMS_ENABLED`), SLD 1.1 export and MapLibre style import/export,
  relations between collections (migration 0060), square/hex tile binning,
  FileGDB/DXF/DGN/MapInfo import via GDAL (VRT refused), claim-fed OIDC groups
  (migration 0062, `CORE_OIDC_GROUPS_CLAIM`), XLSForm import and field collection,
  Swipe / basemap gallery / feature report / Analysis widgets, app templates and
  print atlas (migration 0061 `export_jobs.scope`), Helm chart.
  `CORE_ANALYSIS_MAX_FEATURES` caps analysis reads.

### Fixed

- **`transform.detectChanges`** (AUD-007): the output now carries the "after" schema (data and
  geometry columns, "before" values for `deleted` rows) plus the status column, so
  `detectChanges -> writer.collection` (`upsert`, `statusColumn`) writes real rows instead of
  empty ones; presence is tested with a sentinel, so NULL or composite keys are no longer
  misclassified. Pipelines that only read key + status now see extra columns.
- **`transform.snapToLayer`** (AUD-006): the secondary input is now reduced to a single geometry
  (`ST_Union_Agg`), so output rows equal input rows instead of N x M; an empty reference keeps
  the original geometry, and `tolerance` must be strictly positive and finite. Datasets
  previously produced by this op were inflated N x M; recompute them.
- **`transform.buffer` `unit=meters`** (AUD-005): the radius is now real metres (local azimuthal
  equidistant projection) instead of EPSG:3857 units (100 m gave ~66 m at 49°N). Buffers already
  materialised were ~30 % too short at French latitudes; recompute them.

### Experimental

- **32 pipeline operations are experimental and off by default.** They call a third-party
  service and have never been replayed against the real service (tests use doubles only):
  `writer.email`, `writer.slack`, `writer.trello`, `writer.servicebus`, `writer.azurequeue`,
  `reader.azurequeue`, `writer.sns`, `writer.kinesis`, `reader.kinesis`, `writer.rabbitmq`,
  `transform.mcpCall`, `reader.cloudfile`, `reader.ckan`, `reader.arcgisonline`, `reader.ftp`,
  `writer.ftp`, `reader.connector.googlesheets`, `reader.connector.snowflake`,
  `reader.connector.bigquery`, `reader.connector.mssql`, `reader.connector.oracle`,
  `reader.connector.databricks`, `reader.connector.blob`, `reader.mongodb`, `reader.wms`,
  `reader.wcs`, `reader.wfs`, `transform.imageFetch`, `transform.webMapTiler`,
  `transform.geocode`, `transform.isochrone`, `transform.route`. Criterion and per-op evidence:
  `docs/revue/2026-10-16-ops-experimentales.md`.
  With `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED=false` (default) they are absent from
  `GET /v1/pipelines/ops`, refused when a pipeline is saved (422) and refused at run time
  (manual, scheduled, webhook: the run fails with a readable message). Set it to `true` on
  `core` **and** `worker` to enable them: the catalogue then flags them `experimental: true` and
  the builder palette shows an "Expérimental" badge. Replay each one against a test instance of
  the service before relying on it (runbook `docs/runbooks/2026-10-16-ops-experimentales.md`).
  `GET /v1/instance` and `GET /v1/me` gain `experimentalOpsEnabled`. **Existing pipelines that
  use one of these ops stop running until the flag is enabled.**
  The exposed catalogue is 91 operations with every capability flag off, 121 with only this
  flag on (152 in the raw registry, reached with file I/O and raster also enabled).

### Changed

- **MCP `create_bookmark` cross-filter shape (breaking)**: `crossFilter` is now nested
  `datasetId → originSourceId → entry` (one entry per emitting widget) instead of the flat
  `datasetId → entry`. An MCP client still sending the flat shape gets a validation error; stored
  bookmarks in the old shape stay readable (tolerant read).
- **OGC API Tiles URL order (SP-L6, breaking)**: the advertised tile template changed from
  `{z}/{x}/{y}` to the standard `{tileMatrix}/{tileRow}/{tileCol}`. Clients following the
  advertised template are unaffected; a client that hard-coded the old order silently gets
  row/column-swapped tiles (no 404).
- **Strict STAC search (SP-L6, breaking)**: `/v1/stac/search` rejects unknown GET parameters
  (400) and unknown POST body fields (422) instead of ignoring them — clients sending `fields`,
  `sortby`, `filter` or `f=json` now fail. An empty or invalid `intersects` geometry is a 400
  (also on OGC Features `geom_intersects`), and a spatial search skips collections without
  geometry instead of failing.
- **Pipelines: correct ETL (SP-L5, breaking)**: `transform.join` names a colliding right-side
  column with `rightPrefix` (default `right_x`) instead of DuckDB's `x_1`, and fails if the
  prefixed name still collides; `reader.wfs` and the ArcGIS reader fail instead of silently
  truncating at their page/feature cap; `transform.reproject`/`reprojectAttribute` accept only
  `EPSG:n` target codes (lowercase is normalized); an enabled schedule's cron must be at least
  5 minutes apart (checked at write time only, disabled schedules and existing configs stay
  readable), evaluated in the policy `timezone`, and suspended after 3 consecutive failures until
  a manual run succeeds (`GET /v1/pipelines/next-run?itemId=` exposes `scheduleSuspended`);
  app templates whose data sources point at a collection now require binding each one to a real
  collection at creation (`bindings`). Migrations 0087-0088.
- **Outbound security and tokens (SP-L2), breaking for `/v1` clients**:
  `size` (bytes, >= 1) is now required on `POST /v1/uploads/presign`,
  `/v1/raster/uploads/presign`, `/v1/terrain3d/uploads/presign` and the attachment presign
  (413 above the cap); `partNumber` of a 3D tileset multipart upload must be 1-10000 (422);
  zonal statistics refuse a window above 16 M pixels; failed jobs now expose a generic error
  message (details stay in the logs, AUD-100), except readable business refusals such as
  "géocodeur occupé". New settings: `CORE_PUBLIC_SUBMIT_TOKEN_HOURLY_LIMIT` (core, default
  1000 accepted submissions per form token and hour), `CORE_EXPORT_TRUSTED_ORIGINS` and
  `CORE_EXPORT_EGRESS_ALLOWLIST` (export-worker; the public S3 endpoint origin is always
  allowed). Export tokens and read-only API keys can call read-only POST routes
  (`aggregate`, STAC `search`).
- **Memory bounds and Postgres tuning (AUD-031/184)**: compose services now carry a
  `mem_limit` (postgis 2g, core 1536m, export-worker 1g, keycloak 1536m, minio 512m,
  titiler 1g with 2 gunicorn workers and `GDAL_CACHEMAX=128`; cdc-worker unbounded by default,
  see `.env.example`), each tunable through a `*_MEM_LIMIT` variable. Postgres settings are
  now tunable with smaller defaults: **`shared_buffers` drops from 2GB to 512MB**,
  `effective_cache_size` 6GB → 2GB, `work_mem` 64MB → 16MB, `max_parallel_workers_per_gather`
  4 → 2. **Existing installs on a large host**: set `PG_MEM_LIMIT`, `PG_SHARED_BUFFERS`
  (~25 % of the limit) and `PG_EFFECTIVE_CACHE_SIZE` in `.env` before upgrading, otherwise
  Postgres restarts with a quarter of its previous buffer cache. `CORE_DUCKDB_MEMORY_LIMIT`
  (per DuckDB connection) defaults to 512MB instead of 2GB, in compose and Helm.
- The base `docker-compose.yml` (built from source) no longer forwards `GEOSTUDIO_VERSION`:
  it reports `dev`; `docker-compose.prod.yml` forwards the deployed image tag.
- **BREAKING, blob secrets (REV-341)**: Azure `accountName` must match
  `^[a-z0-9]{3,24}$` and a GCS service-account `token_uri` must be one of
  Google's OAuth2 endpoints. A blob (Azure/GCS) secret stored outside the new
  format becomes unreadable and **must be recreated**; there is no automatic
  migration.
- **`writer.collection` and sensitive fields (GAP-22)**: column masking now also applies
  to the `append`/`insert` modes. A pipeline whose append writes a sensitive field the
  running user cannot read now fails (or rejects the row, with `onInvalid: "reject"`)
  with `invalid`/`unknown_property` instead of writing it. Rejected rows kept in the
  `<collection>__rejected` quarantine never contain sensitive-field values.

- **`S3_PUBLIC_ENDPOINT_URL` is now required outside `CORE_ENV=development`**
  (REV-315): the core refuses to start with it empty, since presigned links
  would point to the unreachable `minio:9000`. `.env.example` defaults it to
  `http://localhost:9000`; set your public storage URL in production.
- **`scripts/install.sh` sets `CORE_ENV=production`** for any non-local public
  host (REV-315): `.env.example` is copied verbatim and carries the dev-only
  `CORE_ENV=development`, which disabled the S3 public-endpoint guard on
  installed instances. A local host keeps `development` with a warning.
- **Share-link rate limit** (REV-299): the `X-Share-Link-Token` header now
  counts against the same per-IP `share-link` budget as `GET /v1/share-links/*`;
  the budget is configurable via `CORE_RATELIMIT_SHARE_LINK_PER_MIN` (default 60).
- **Release images are signed (cosign keyless, by digest) and ship an SBOM
  attestation** (REV-281 b, ADR 0014): each release also publishes a generated
  `docker-compose.digests.yml` artifact pinning every GeoStudio image by
  `@sha256:` digest; `check_published_images.py --verify-signatures` verifies
  them. Not yet exercised on a real GitHub run.
- Core healthcheck `start_period` raised to 180 s (migrations on a non-empty
  database) and `restart: unless-stopped` on Martin (REV-320).

### Added

- **`transform.httpCall` pipeline operation** (FME HTTPCaller): one HTTP call per row
  (GET/POST/…, json/form/raw/multipart bodies, aggregated pagination, exponential
  retry honouring `Retry-After`, bounded concurrency and rate), per-row errors
  (`httpStatus` success/error/skipped), bound-secret authentication restricted to the
  secret's `baseUrl` (REV-294, redirects not followed), GET-only 20-row preview.
  The exposed catalogue is now 59 operations (61 in the raw registry). New env vars
  `CORE_PIPELINES_HTTP_CALL_MAX_ROWS` and `CORE_PIPELINES_HTTP_CALL_MAX_RESPONSE_BYTES`.
- **40 new pipeline operations**; the exposed catalogue is now 58 operations
  (60 in the raw registry, which also holds `reader.file` and `writer.file`,
  hidden unless `CORE_PIPELINE_FILE_IO_ENABLED=true`), all executed in DuckDB
  or in-process with Shapely (BSD-3-Clause):
  - 15 geometry/coordinate/SRID transformers: `swapCoordinates`,
    `translateGeometry`, `scaleGeometry`, `rotateGeometry`, `createGeometry`,
    `concatCoordinates`, `roundCoordinates`, `extractElevation`,
    `extractDimension`, `countVertices`, `extractCoordinates`, `extractSrid`,
    `setSrid`, `reprojectAttribute`, `formatCoordinates`;
  - 11 schema/cardinality transformers: `bulkRemoveAttributes`,
    `bulkRenameAttributes`, `scanSchema`, `explodeList`, `explodeGeometry`,
    `exposeAttributes`, `validateAttributes`, `sort`, `detectChanges`,
    `mergeChildren`, `mapSchema`;
  - 4 readers: `reader.connector.bigquery`, `reader.connector.mssql`,
    `reader.connector.oracle`, `reader.connector.blob`;
  - `reader.connector.databricks` (Databricks SQL warehouse, secret
    `databricks_dsn`, `databricks-sqlalchemy` Apache-2.0; REV-110) ;
  - 9 replacements for the removed QGIS engine (see *Removed* below):
    `centroid`, `convexHull`, `simplify`, `boundingGeometry`, `snapToLayer`,
    `resolveOverlaps`, `triangulate`, `densify`, `minimumBoundingCircle`.
- `reader.file` / `writer.file` (local files through DuckDB spatial), disabled
  by default and gated by `CORE_PIPELINE_FILE_IO_ENABLED`.
- Optional `groupBy` (list of column names) on `transform.triangulate` and
  `transform.minimumBoundingCircle`: one triangulation / one circle per group
  instead of a single global result; empty (default) keeps the previous
  behaviour. Degenerate inputs (NULL geometry, empty input, non-point geometry
  for `triangulate`) now fail with an explicit pipeline error (HTTP 400 on
  preview) instead of an internal error.
- **Address geocoding (BAN)**: `GET /v1/geocode?q=` proxies the French
  national address base (Géoplateforme, `https://data.geopf.fr/geocodage/search`;
  the former `api-adresse.data.gouv.fr` host is deprecated) behind a dedicated
  SSRF egress guard and a `geocode` rate-limit group. New variables
  `CORE_GEOCODING_URL` (empty = route answers 503) and
  `CORE_GEOCODING_EGRESS_ALLOWLIST` (default `data.geopf.fr`). The map editor
  gets an address search that recentres the map.
- **Natural language to CEL**: new MCP tool `generate_cel_expression` (also in
  the copilot allowlist) and a "Generate" button under `visibleWhen` in the app
  builder; the draft is never applied without a click. v1 covers `visibleWhen`
  only.
- **Time player widget** (`timePlayer`): play/pause, speed and fixed step
  animating the global time range of an app.
- **Sitemap index**: `/sitemap-N.xml` beyond 50,000 URLs (Traefik route added
  in both compose files); `og:image` is derived from `CORE_BASE_URL`.
- **Harvest**: records list per source in the admin page; sources are unique
  per `(tenant, type, url)` (migration 0046) with exponential backoff on
  repeated failures. Alert evaluations record a delivery status per channel
  (migration 0047) and retry only failed channels. MVT tiles carry an `ETag`
  and answer 304. Instance status: `CORE_STALLED_JOB_MINUTES` (default 60) and
  a distinct "not configured" CDC state. Backup: `BACKUP_ALERT_WEBHOOK_URL`
  (webhook when a backup day is abandoned).
- Migration `0049` (index `group_members(user_id)`, `CREATE INDEX CONCURRENTLY
  IF NOT EXISTS`, reversible): a sequential scan found by the real-stack replay.
  Migration `0048` creates `collection_export_jobs`; the worker command must
  listen on the `dataexport` queue (`-q ...,harvest,dataexport`, already in the
  bundled compose files).
- `scripts/replay/run.sh`: orchestrator replaying the user journeys, the OIDC
  suites, the index-plan and memory probes and the restore-with-OIDC
  reconnection on a real stack (runbook
  `docs/runbooks/2026-10-04-rejeu-stack-reelle.md`, report
  `docs/revue/2026-10-04-rapport-rejeu-stack-reelle.md`).
- `actionlint` pre-commit hook (workflows fixed accordingly).
- **Dense vector tiles aggregated at low zoom** (REV-283a): at zoom <=
  `CORE_TILE_AGG_MAX_ZOOM` (default 7, `0` disables, invalid value falls back to
  7 with a warning), a tile with more than 5000 features is served as grid cells
  carrying `point_count` (cell centre, `X-Tile-Aggregated: true`). A bounded
  probe decides first, so a dense tile is read once. The aggregation reads every
  row of the tile envelope: it has its own 3 s statement timeout and answers
  `503` + `Retry-After` when exceeded.
- **Keyset pagination on `GET /collections/{id}/items`** (REV-279a): `cursor`
  query parameter (opaque, in the `next` link; an invalid one answers 400
  `invalid_cursor`); the total is capped, `numberMatched` is omitted and
  `numberMatchedLowerBound: true` is set when it was not counted exactly.
  Offset pagination is still accepted. The data export no longer runs a
  `count(*)` per page.
- **Lake snapshot** (REV-280a): hourly current-state GeoParquet snapshot of the
  CDC lake read by aggregates, DuckDB materialisation and the SQL sandbox
  (`CORE_LAKE_SNAPSHOT_ENABLED`, default `false`; `CORE_LAKE_SNAPSHOT_MIN_DELTA_FILES`
  default 20; `CORE_LAKE_SNAPSHOT_KEEP` default 2; worker only). Tombstones are
  kept; an unreadable snapshot falls back to the raw partitions.
- **Monthly CDC compaction sweep** (REV-280e): `CORE_CDC_COMPACTION_MONTHLY`
  (default `false`, worker) compacts every partition, not only the recent days.
  It never deletes data.
- **`lagBytes` on `POST /collections/{id}/aggregate`** (REV-280f): replication
  lag of the CDC slot in bytes, an instance-wide figure. It is only returned to
  authenticated callers holding `settings.instance.manage`; anonymous and
  share-link callers never see it (`null`).
- **Asynchronous collection export** (REV-283e): migration `0048` creates
  `collection_export_jobs`. New variable `CORE_EXPORT_RUNNING_TIMEOUT_MINUTES`
  (default 60, worker): an export left `running` longer is marked failed.
  Finished exports are purged by the hygiene sweep. Details in *Changed* below.
- **Second geocoding provider and MCP tool** (REV-102): `CORE_GEOCODING_PROVIDER`
  (`ban` default, or `nominatim`), MCP tool `geocode` (same bounds and guards as
  the REST route) and an `addressSearch` widget in the app builder. The
  static and standalone app exports refuse that widget (no core geocoding there).
- **CEL generator extended** (REV-183): the "Generate" assistant now also
  covers table calculated columns and action conditions (`record.*` root
  allowed for a condition); raw CEL strings and bare roots are validated.
- **ADR 0012, connector positioning** (REV-123): documents the choice of
  Databricks/Redshift support, the manual Databricks test and the CloudFetch
  limits.

- `reader.connector.postgres` against Amazon Redshift (REV-110): when the DSN
  host matches `*.redshift.amazonaws.com`, `*.redshift-serverless.amazonaws.com`
  (or the `.cn` variant), the PostgreSQL startup option `-c statement_timeout`
  (assumed rejected by Redshift) is no longer sent; the timeout is applied with
  `SET statement_timeout TO <ms>` on connect instead. **Not verified against a
  real Redshift cluster** (none available): covered by unit tests only; run
  `pytest -m redshift_manual` with `CORE_TEST_REDSHIFT_DSN` set to check it by hand.
  Custom aliases/CNAMEs of a cluster are not detected (only the AWS host suffix is).

### Removed

- **Breaking: the `transform.qgis` pipeline operation and its
  `deploy/qgis-worker/` sidecar have been removed entirely** (GPL-2.0-or-later
  licensing concern — GeoStudio's engine policy requires MIT/BSD/Apache/EDL).
  Removed: the QGIS Processing execution path in `core/app/pipelines/`, the
  `qgis-worker` container and its `docker-compose.yml` wiring (`etl` profile,
  shared `etl-scratch` volume entry), the `core-qgis` CI job, and the
  `geostudio-qgis-worker` published image. The 50-algorithm allowlist
  (`core/app/pipelines/ops/qgis_algorithms.{py,json}`) is kept as a
  historical FME↔QGIS reference table — no row in the coverage matrix
  currently validates against it (the 7 raster rows below are
  `capability_removed`, not `qgis_frozen`) — and nothing in the pipeline
  runtime executes against it.
  **There is no automatic migration.** Any existing pipeline with a
  `transform.qgis` node will fail to load/run after upgrading
  (`OPERATIONS.get("transform.qgis")` returns `None`). 12 of the 19 FME
  transformers this engine used to cover now have a drop-in GeoStudio
  operation; the other 7 (all raster) have no replacement in this release.
  Manual migration table (old `algorithmId` → new op, or none):

  | FME transformer | old QGIS `algorithmId` | replacement |
  |---|---|---|
  | CenterPointReplacer | `native:centroids` | `transform.centroid` |
  | HullReplacer | `native:convexhull` | `transform.convexHull` |
  | Generalizer | `native:simplifygeometries` | `transform.simplify` |
  | BoundingBoxReplacer | `qgis:minimumboundinggeometry` | `transform.boundingGeometry` |
  | Snapper | `native:snapgeometries` | `transform.snapToLayer` |
  | AreaOnAreaOverlayer | `native:union` | `transform.resolveOverlaps` |
  | TINGenerator | `native:delaunaytriangulation` | `transform.triangulate` |
  | SurfaceModeller | `native:delaunaytriangulation` | `transform.triangulate` |
  | Densifier | `native:densifygeometriesgivenaninterval` | `transform.densify` |
  | MinimumSpanningCircleReplacer | `qgis:minimumboundinggeometry` | `transform.minimumBoundingCircle` |
  | Clipper | `native:clip` | `transform.intersection` (`outputGeometry: "intersection"`, equivalent to FME's `Inside` port) |
  | Dissolver | `native:dissolve` | `transform.aggregate` + `ST_Union_Agg` |
  | RasterResampler | `gdal:warpreproject` | *(none — raster unsupported)* |
  | RasterHillshader | `native:hillshade` | *(none)* |
  | RasterSlopeCalculator | `native:slope` | *(none)* |
  | RasterAspectCalculator | `native:aspect` | *(none)* |
  | RasterToPolygonCoercer | `gdal:polygonize` | *(none)* |
  | DEMGenerator | `qgis:tininterpolation` | *(none)* |
  | ContourGenerator | `gdal:contour` | *(none)* |

  Pipeline authors relying on one of the 7 raster QGIS algorithms have no
  migration path in this release — raster support does not exist anywhere in
  the pipeline engine (architectural gap, not a technical one; see
  `docs/superpowers/specs/2026-09-20-vague2-transformers-duckdb-design.md`
  §8.6 and §7.5).

### Changed

- **`CORE_EXPORT_ITEMS_MAX` no longer caps `GET /collections/{id}/export/items`**
  (REV-283e): above `CORE_EXPORT_SYNC_MAX` (default 100000, exact total) the
  route answers `202 {jobId}` and a worker produces the file (queue
  `dataexport`, presigned link valid 24 h, status at
  `GET /collections/{id}/export/jobs/{jobId}`); `CORE_EXPORT_JOB_MAX` (default
  200000, lowered from 500000 after a real 500k-entity run peaked at 73% of the
  worker memory limit, REV-324) caps that job (413 beyond).
  `CORE_EXPORT_ITEMS_MAX` is still read by the ArcGIS FS harvest connector.
- **`geostudio-minio`'s image source changed from a pulled third-party image
  to a from-source AGPL rebuild**: `quay.io/minio/minio` and `minio/minio`
  (Docker Hub) are both locked out of anonymous pull on every tag (401/pull
  access denied, verified 2026-09-25), so `deploy/minio/Dockerfile` now
  compiles the MinIO server from its official sources
  (`github.com/minio/minio`) instead. The bundled MinIO server version moves
  from `RELEASE.2025-09-07T16-13-09Z` to `RELEASE.2025-10-15T17-29-55Z` — a
  one-way upgrade, since MinIO does not support downgrading a data volume
  once it has been started against a newer release, though this specific
  version gap has no known data-format concern. Existing production
  deployments pulling `ghcr.io/tlenenao/geostudio-minio:${GEOSTUDIO_VERSION}`
  will get "manifest unknown" until a new `v*` release tag is cut that
  includes this 9th published image (the same situation already exists for
  `geostudio-titiler`, not a new problem introduced here, but worth calling
  out for MinIO specifically since it is a newly published image).

- **Pre-release audit (P01–P15) — deployment and API notes.**
  - `core` image now installs the dependencies pinned by `uv.lock`.
  - Jobs: the API process opens the procrastinate connector (every
    `.defer()` used to raise `AppNotOpen`); the worker consumes `harvest`
    and runs `CORE_WORKER_CONCURRENCY` jobs (default 4). `GET /health` gains
    `jobsBacklog` (age/size of the job queue; `status` stays the liveness).
  - S3: set `S3_PUBLIC_ENDPOINT_URL` (public URL used to sign presigned
    links); in production Traefik routes it through the new `minio-s3`
    router on the hostname `S3_PUBLIC_HOST` (must point to the instance).
    MinIO CORS comes from `MINIO_API_CORS_ALLOW_ORIGIN`. File imports are
    capped by `CORE_UPLOAD_MAX_BYTES` (512 MiB by default, 413 above).
  - Secrets: the three token HMAC secrets are now generated at install
    (`bootstrap-env.sh`/`install.sh`); an empty key counts as absent and
    share-link creation answers 503 without one. Existing instances with an
    empty secret must generate it.
  - Production Traefik reaches Docker through `docker-socket-proxy` (read-only,
    containers/events only) instead of mounting `docker.sock`. Keycloak dynamic
    client registration is limited by Trusted Hosts (realm import only runs on
    a fresh install; `install.sh` does not resync the policy): **existing
    instances must add it by hand** — see
    `docs/runbooks/2026-10-10-release-v0.1.1-et-protection-main.md` §c.
  - Releases: the `v*` tag must equal `GEOSTUDIO_VERSION` of `.env.example`,
    point to a commit on `main` with a green `ci.yml` (`verify-tag`). The
    published `v0.1.0` has no `minio`/`titiler` image: cut a new release.
  - Database: migration 0043 adds `ON DELETE` to the foreign keys on `items`
    (deleting an item with history now succeeds); writes to a config
    (`PUT /v1/configs/{id}` and `PUT /v1/configs/by-item/{id}`) honour `If-Match` and answer 412 on a stale version
    (app builder at the time; extended to the other editors below); config write bodies are capped at 5 MB (413).
  - Self-contained export: the bundled mini-server answers under `/v1` and the
    image is pinned to the core version that produced the bundle.
  - Authorization: role assignment is capped to the caller's own privileges;
    publishing/sharing requires the item's kind privilege; sensitive fields
    (`sensitiveFields`) are excluded from app exports, pipeline
    `reader.collection`, MCP schema and the collection record.

- **Pre-release audit (P22–P35) — behaviour notes.**
  - Quotas (`CORE_QUOTAS_ENABLED`, `CORE_QUOTA_MAX_*`) are enforced at the single
    creation point of items and collections (REST, MCP, import, pipelines,
    harvest, 3D) and the variables are now wired on the worker too. A refusal
    answers 413 (storage) or 409 (count). No migration.
  - Public item thumbnails are served with a `sandbox` CSP (scripted SVG no
    longer runs in the core origin). The public catalogue lives at `/public`
    and `sitemap.xml` covers all public pages (single file, 50,000 URL cap).
  - MCP tool calls and copilot turns leave `mcp.tool_call` / `copilot.turn`
    rows in `audit_log`; copilot writes require a click confirmation.
- **Breaking (blob secrets)**: `s3_credentials` / `azure_blob_credentials` /
  `gcs_credentials` secrets now carry a `bucketUrl`, mandatory on create/update,
  and `reader.connector.blob` rejects any `path` outside that bucket/prefix
  (REV-197). An existing secret without `bucketUrl` stays readable, but
  pipelines using it fail with a message asking for it to be set: edit the
  secret (no automatic migration). There is no secret edit form in the shell
  yet: use `PUT /v1/secrets/{id}` or delete and re-create the secret. Glob
  wildcards are refused in `bucketUrl`.
- **Breaking (SMTP secrets)**: an SMTP secret with `useTls=false` is refused
  at write time and at send time unless its host is `localhost`; existing
  ones must be re-created with TLS. Port 465 now uses implicit TLS
  (`SMTP_SSL`); STARTTLS certificates are verified.
- **Blob reader limits**: `reader.connector.blob` is capped by
  `CORE_PIPELINES_BLOB_MAX_FILES` (default 100), `CORE_PIPELINES_BLOB_MAX_BYTES`
  (default 1 GiB) and `CORE_PIPELINES_BLOB_TIMEOUT_S` (default 600 s), wired on
  `core` and `worker`. The worker container gets `mem_limit:
  ${WORKER_MEM_LIMIT:-2g}`.
- **Optimistic concurrency on editors**: the map, dataset, pipeline and
  scheduled-report editors send the version they read (`If-Match`) and show a
  conflict notice on 412 instead of silently overwriting; the MCP tool
  `save_app_config` accepts `expectedVersion`. Not yet covered: the edit path
  of the visual query wizard.
- **Pipeline runs**: cancelling an already cancelled run answers 200
  (idempotent); a run cancelled while queued is no longer executed by the
  worker.

- **Upgrade note, migration 0046**: it adds a unique index on harvest sources
  and **aborts, listing the ids, if exact duplicate sources already exist** —
  the core will not start until the duplicates are deleted. URLs are not
  rewritten.
- **Tooling ports bound to loopback**: the host ports of Martin (3010),
  TiTiler (8000), Grafana (3001) and the OTLP receivers (4317/4318) are now
  published on `127.0.0.1` only, and the production Traefik entrypoint
  (`:8080`) no longer listens on the tailnet. Deployments that reached them
  from another host must publish them explicitly.
- **Postgres sessions of the core are forced to UTC** (`SET TIME ZONE`, works
  behind PgBouncer). The procrastinate connector and the CDC consumer are not
  covered yet.
- **Backup**: the off-site rotation now runs even when that day's upload
  failed (previously skipped until the next success).
- Writes of an app config referencing an unknown widget/variable target (action
  wiring, `Message` targets) are now refused with a 422; the shell purges
  orphan references on save. Existing inconsistent apps written through the
  API/MCP will be refused until repaired.
- **Writes of an app config with a widget of unknown type are refused with a
  422** (native types are listed in `core/app/configs/builtin_widget_types.json`,
  checked against the shell registry by a parity test; an enabled extension of
  the tenant is accepted). Existing apps keep loading (the read answers 200 with
  `warnings`) but cannot be saved again until the unknown widget is removed or
  its extension registered. CEL expressions of a config are now parsed by a real
  parser (`cel-python`, syntax only): an invalid expression is refused on write.
- **Optimistic concurrency**: the visual-query wizard and the alert editor send
  `If-Match` and show the 412 conflict message.
- **Job state guards**: `mark_running` is conditional on import, data export,
  app export and harvest jobs, and a stale harvest source is resumed by
  compare-and-swap; a redelivered finished job has no effect. The orphan-object
  sweep now also covers the `uploads` and `attachments` buckets and refuses to
  delete in bulk when the reference list is empty or out of sync. JSON Lines
  upload inspection reads a bounded range instead of the whole object.
- **Shell**: two-pane triptych between 640 and 899 px; map editor tab in the URL
  (`?tab=`); form error summary with focus on the first invalid field; shared
  job-status vocabulary on export, pipeline canvas and SQL Lab; "Load more" on
  harvest records (capped at the core maximum, 1000); dates displayed in
  Europe/Paris; widgets carry a stored `ordinal` (additive, no migration) so
  accessible names such as "Table 2" stay stable; text controls default to
  `h-9` (guard test `hGuard.test.ts`). Dev tooling: ESLint rules
  `geostudio/panel-trigger-aria` and `geostudio/label-no-aria-label` replace
  `check-aria-panel-coverage.mjs`/`lint:aria-panel`, and
  `check-raw-colors.mjs` scans `map/`.
- `feature_health_cli.py --check-snapshot` applies the health floors to the
  committed snapshot (no local coverage artefact needed).

- Shell initial-bundle threshold raised to 735 KB (address search, export job polling).

### Security

- Egress (pipelines, alerts, harvest, search, copilot, Postgres DSN, S3
  endpoint): connections are pinned to the IP address validated by the SSRF
  guard (no DNS rebinding between check and connect). MSSQL and Oracle DSNs
  are pinned too, and `host`/`hostaddr`/proxy options in a DSN query string are
  refused; an Oracle `tcps` DSN is not pinned (the certificate DN is verified
  instead). The `fec0::/10` site-local range is refused by the six egress
  guards.
- The shell's `authFetch` only sends the token to the core's origin and throws
  on any other URL; a relative `VITE_CORE_URL` (`/api`) is resolved against the
  page origin.
- `GET /v1/share-links/{token}` is rate limited per client IP (new
  `share-link` group, 60/min).
- Deleting a referenced secret answers 409 listing only the objects the
  caller can read.

- `X-Forwarded-For` is only honoured from trusted proxies
  (`CORE_TRUSTED_PROXIES`, default loopback + RFC 1918 ranges, i.e. the Docker
  network of Traefik; set explicitly if the core is reachable by other means:
  rate-limit keys are the client IP). IPv6 ULA (`fc00::/7`) is not in the
  default.
- `script-src` allows the origin of each **enabled** extension of the
  `extensions` table (a disabled one no longer widens it); ADR 0013.
- Blob connector: the recursive glob `**` is refused and decompressed gzip bytes
  are capped.

- `admin.collections.manage` now opens read access to a collection's items,
  aggregates, exports, tiles and attachments (REV-185); re-applying the DDL no
  longer reopens a sensitive column to `gis_rls_masked` (REV-186).

### Known limitations

Accepted and documented, not scheduled (also listed in `SECURITY.md`):

- **Extension `script-src` is global (ADR 0013, accepted with a known limit):**
  the CSP is one Traefik configuration for the whole instance, so it is the
  union of the origins of the enabled extensions of **all** tenants. Per-tenant
  isolation is not done because the widget SDK is not open to third parties. A
  multi-tenant operator must not delegate `admin.extensions.manage` to a tenant
  it does not control.
- **GDPR erasure tombstone is conditional (ADR 0015):** the `erased:<sha256>`
  pseudonym is kept as is, **pending a written opinion of the DPO**; no
  tombstone variant is shipped without it. The only delivered full-erasure
  route is `purge_tenant` (irreversible, whole tenant).
- **SMTP egress guard does not pin the IP (REV-338):** the guard validates the
  resolved address, but `smtplib` resolves the name again when connecting, so
  a DNS rebinding window remains on alert e-mail (webhooks and the other
  egress paths are pinned).
- **Experimental pipeline operations:** 32 operations that talk to third-party services are
  never replayed against the real service and ship disabled (see *Experimental* above).
- **Screen reader / touch device:** the accessibility tree and touch gestures
  are covered by automated Playwright specs (`a11y-screen-reader.spec.ts`,
  `touch-map.spec.ts`); no real screen reader (NVDA/JAWS/VoiceOver) nor real
  touch device is part of the test suite (REV-284 d, REV-286 c).

## [0.1.0] - 2026-07-16

Retroactive entry covering everything shipped since the fork from
`gis-project` (2026-07-05, "option C" strangler rewrite) through SP-9's
governance/legal sub-part. See `CLAUDE.md` for the full session-by-session
history this summarizes.

### Added

- **Shell (builder & catalog)**: catalog, sharing/publication, map editor,
  full no-code builder (pages, variables, themes, templates, breakpoints,
  embryonic SDK).
- **Core platform**: JWT/OIDC auth (with a mock mode), `tenants`/`users`/
  `audit_log`, module-boundary linting, `items` module with sharing/
  publication (`can()`, groups, anonymous public items), collection registry
  with live schema introspection and per-collection RLS, OGC API Features
  (Part 1+4) for reading/writing collection data, feature-count tracking.
- **MCP server**: OAuth 2.1 + PKCE authenticated `/mcp` endpoint, 7 business
  tools (`list_items`, `get_item`, `get_app_config`, `save_app_config`,
  `create_item`, `get_sharing`, `set_sharing`), then a v1 with
  `search_catalog`, `query_features`, `create_form_app`. Same repository
  functions and `can()` gate as the REST API.
- **No-code builder features**: Formulaire widget (schema-driven forms with
  overrides, create/update/delete, geometry field), edit-from-selection on
  map/table click, CEL expressions (`visibleWhen`, calculated columns,
  generalized `{ $expr: ... }` bindings on any widget prop), composed
  actions with optional CEL conditions, typed variables.
- **Ingestion pipeline**: background jobs on Postgres (`procrastinate`, no
  broker), file upload via presigned S3 URLs, parsers for GeoJSON/CSV/
  GeoPackage/zipped Shapefile (pure Python + `pyogrio`/`pyproj`, automatic
  CRS reprojection to WGS84), automatic collection + map item creation.
- **Semantic search**: pgvector-backed hybrid search (trigram + vector,
  Reciprocal Rank Fusion) across items and collections, permission-filtered
  before scoring.
- **Web Component SDK**: widget contract for standard Web Components (no
  React required), `WcHost` bridge (props/data/user/navigate as DOM
  properties, event/action wiring, native theme inheritance), a dynamic
  extension registry (`app.extensions`) letting an admin register and
  activate/deactivate externally-hosted widget modules without a shell
  redeploy, server-side permission scoping for extension widget data
  sources, a zero-dependency reference external widget and authoring guide.
- **Collections administration**: admin UI to list, register (from
  introspected PostGIS candidates), edit, share (groups × roles), and
  unregister collections, entirely as a façade over already-audited routes.
- **Governance & legal**: `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`
  (Contributor Covenant v2.1), SPDX Apache-2.0 headers across
  `core/app/`, `core/tests/`, `shell/src/`.
- **CI**: `shell` job (`npm run test`/`npm run e2e`/`npm run build`) added
  alongside the existing `migrations`/`core`/`api-types-drift` jobs; a
  `release.yml` workflow builds and publishes versioned `core`/`shell`/
  `postgis` images to `ghcr.io/tlenenao/geostudio-*` on `vX.Y.Z` tags.

### Changed

- GeoNode, Superset, and Redis fully removed from the compose stack and the
  codebase (milestone M1, 2026-07-09) — all content operations now go
  through the core.
- `pg_featureserv` removed from the compose stack once the shell reads its
  feature layers directly from the core's OGC API Features endpoints.

### Fixed

- A `procrastinate` connector (`SyncPsycopgConnector`) that prevented the
  `worker` service from starting under `docker compose up` — found during
  SP-7's branch-final review but left unresolved there, then fixed in a
  dedicated debugging session on 2026-07-13, outside any SP branch.
- A missing `tenant_id` on the `Config`/`ConfigRevision` ORM models that a
  real Alembic-migrated deployment would have hit as an `IntegrityError` —
  found as a pre-existing, unrelated defect during SP-6b's branch-final
  review, deferred, and fixed in the same 2026-07-13 dedicated debugging
  session as the item above.
- An MCP write path that bypassed the extension-widget permission-scope
  check enforced on the equivalent REST routes — found and fixed during
  SP-8c's branch-final review.

[Unreleased]: https://github.com/tlenenao/geostudio/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/tlenenao/geostudio/releases/tag/v0.2.0
[0.1.0]: https://github.com/tlenenao/geostudio/releases/tag/v0.1.0

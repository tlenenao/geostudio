# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.4] - 2026-12-26

### Added

- **Spatial analysis on the map**: select several features (click, Shift+click, box, keyboard list), see the result of a tool
  on the map right away with its legend, then save it as a collection. New app template "Analyse sur carte".
- **Three analysis tools**: nearest facility, density by hexagons, clustering of points.
- **"Analysis" data source**: applies a tool to another source of the app and recomputes when its filters change. Sign-in
  is required; exported apps do not compute it.

### Security

- **`starlette` 1.x and `idna` updated in the `titiler` image**: seven advisories, two of them high.
- **Back-channel logout** revokes the tokens issued before the logout itself, not before its reception: a session reopened
  since is kept, and a replayed logout token has no effect.
- **Erasing one's own account** no longer leaves the IP address on the `user.erase` audit row; migration 0335 clears past
  rows.

### Fixed

- **Import of French municipalities**: the browser gave up after 35 s while the server could still succeed, so a retry
  created a duplicate. It now waits 120 s.
- **Nearest facility on dense data** ran until the time limit. Beyond five million candidate pairs it is now refused at
  once with advice (reduce the maximum distance or filter), and below that it runs about four times faster. The maximum
  distance of `transform.nearest` is capped at 1,000 km.

## [0.6.3] - 2026-12-25

Version 0.6.2 was tagged but never published: its release gate stopped on a test that depended on the clock. This version
ships everything listed under 0.6.2.

### Security

- **Python packages locked by hash** in the `titiler` and standalone app export images, transitive dependencies included.

## [0.6.2] - 2026-12-25

### Breaking

- **Error codes are an open list**: `code` in error responses is now published with `x-extensible-enum` instead of a
  closed `enum`. The values are unchanged; a client must accept a code it does not know.
- **French communes import moved to preview**: `POST /v1/referentiels/communes` leaves the stable contract
  (`x-stability-level: alpha`). It works as before, but may change in a minor version.

### Changed

- **Published apps display faster**: 2.2 s instead of 3.9 s on slow 4G (measured in CI). Small files are grouped, and a
  text-only app no longer downloads the data widgets.

### Fixed

- **Administrators locked out (403 `second_factor_required`)**: the realm now sets how long the one-time code
  counts in tokens (`default.reference.maxAge`, 10 h). Keycloak defaults to 0, so the `amr` proof vanished one
  second after the code was typed, and at every token refresh. Existing instances: rerun `scripts/install.sh`
  or `scripts/upgrade.sh`.
- **Map tiles and bbox reads ignored the spatial index**: behind row-level security PostgreSQL scanned the whole
  table for every tile (393 ms instead of 0.1 ms on 1M points). `db-init` now declares the PostGIS `&&` operator
  leakproof at every start; the `geom_intersects` filter and CQL2 spatial predicates use the index as well.
- **Dense low-zoom tiles**: aggregated tiles encode each grid cell once instead of every feature, no longer sort
  on disk, and the runtime role turns PostgreSQL JIT off. The geographic limit policy (same rule, new wording) no
  longer skews row estimates; existing collections pick it up the next time a limit is set on them. New and
  imported collections are analyzed at creation.
- **Cold install**: `scripts/install.sh` now creates `.env` and its generated secrets before reading the Compose
  configuration. On a blank machine, v0.6.1 stopped on the mandatory per-service MinIO passwords.
- **Map text without third-party fonts**: raster basemaps no longer fetch glyphs from `demotiles.maplibre.org`; labels,
  cluster counts and sketch text are drawn with local fonts, and now also appear on the blank basemap.
- **Accounts deleted in Keycloak**: a daily sweep now disables every deleted account, not only those holding an API
  key, share link or webhook. The sync secret stays empty when `CORE_OIDC_JWKS_URL` points to an external provider.
- **Existing organization brands**: the contrast check now covers more colour pairs, but only when a brand is saved. A
  brand stored by an earlier version keeps being served and can still be edited.
- **Vector tiles failing after a restore**: `restore.sh` recreates PostGIS, but connections kept open by PgBouncer
  still held the old type identifiers and answered 500. They are now closed at the end of the restore.
- **Registering a table owned by another PostgreSQL role** (loaded with ogr2ogr, for instance) answered 500; it is now
  a 400 that names the cause.
- **Failed downloads of a page part**: the app copilot and a widget's settings panel no longer take the whole page down.
- **Slow first display of published apps**: a public page downloads the data widgets and the expression engine only when
  the app uses them (about 1 s less on slow 4G for a text-only app).
- **Offline entry stuck in the queue**: a scheduled retry that woke up a millisecond early could be dropped; the entry then
  waited for the network to change or the page to come back to the foreground. It is now always rescheduled.
- **Unknown addresses**: they now show "Page not found" instead of a generic error screen without a main landmark.
- **Accessible names**: the notification bell announces its unread count, and pipeline operations no longer hide their
  description behind a shorter label (WCAG 2.5.3).
- **Map widget after data entry**: saved, synced or live changes now appear on the map without moving or reloading it.
- **Live indicators**: a live event now also refreshes exact indicators and dataset-backed widgets.
- **Public app page**: the item, its configuration and the extension list are requested together, while the page code
  downloads (local throttled LCP 3.5 s to 3.0 s).
- **Stale widgets after data entry**: saving, deleting or restoring a record from a form, or syncing offline entries,
  now also refreshes server-paged tables, exact indicators, period comparisons, sparklines and filter options. Only
  the raw source was reloaded. Comparisons also follow the source's refresh interval and live updates.
- **Resumed upgrade without network**: `scripts/upgrade.sh` deleted the pinned image files still listed in
  `COMPOSE_FILE`, which broke every later Compose command. A failed download now leaves them in place.
- **New pipeline draft**: switching between graph and visual mode keeps the title typed at creation, and the visual
  mode is only offered to users who can write data.
- **Brand and app theme editors** now warn when the accent looks like the color of destructive actions, in normal or
  color-blind vision. It is advice only: a red brand can still be saved.
- **Organization look for visitors**: a public or embedded app that uses the organization's brand now shows it to
  signed-out visitors instead of the default look. `GET /share-links/{token}` returns `tenantId`.
- **Upgrade from v0.2/v0.3**: `scripts/keycloak-move-db.sh` lets Keycloak migrate the legacy schema during the
  export. Since Keycloak 26.8.4, the export refused a database written by 26.8.2 ("Database not up-to-date").

## [0.6.1] - 2026-12-24

### Breaking

- **Error code catalogue (`ErrorCode`)**: `brand_not_found` is a new value of the `code` property of every RFC 7807
  error response (404 of `GET/DELETE /v1/tenant/brand` and of the look sheet when a tenant has no brand). A client
  that switches exhaustively on `code` must handle it; oasdiff flags the addition on all 985 error responses, each
  listed in `core/api-breaking-accepted.txt` until the next tag.
- **`ErrorCode` is now published as `x-extensible-enum`** instead of a closed `enum` (ADR 0030, amended): adding an
  error code is no longer a contract break; removing one stays forbidden by the catalogue snapshot. The switch itself
  is flagged by oasdiff against v0.6.0 (`response-property-became-not-enum`) and listed in
  `core/api-breaking-accepted.txt` until the next tag. Generated TypeScript types are unchanged.

### Added

- **OIDC back-channel logout** (`POST /v1/auth/backchannel-logout`, REV-423): a logout made outside the shell
  revokes the subject's tokens; the URL is set on the Keycloak shell client (shipped realm and
  `sync_shell_client`); audiences in `CORE_OIDC_BACKCHANNEL_AUDIENCES`. Helm: set the URL by hand.
- **Audit trail**: `audit_log` rows carry the originating `request_id` and client IP (migration 0334, outside the
  hash chain; the IP is erased on anonymisation) (REV-430).
- **Tenant white-label brand (UI overhaul T13, core side)**: a typed brand document (complete accent palette,
  optional complete neutral palette, radius/shadow/density/motion scales, fonts from an allowlist, WCAG AA
  contrast checked in light and dark) stored per tenant (migration 0332, audited), `GET/PUT/DELETE
  /v1/tenant/brand` (writes under the new `tenant.brand.manage` privilege) and a static, deterministic
  `GET /v1/looks/tenant-{id}.css` (public, ETag/304, `style-src 'self'`; no free-form value reaches the CSS).
- **Tenant brand editor (UI overhaul T14)**: `/admin/brand` (`tenant.brand.manage`) edits the brand with a
  live CSSOM preview in light and dark, lists the contrast pairs the core refuses, and deletes the brand. The
  shell loads `/v1/looks/tenant-<id>.css` once `/me` is known (and at the next boot), applies the
  `tenant-<id>` look only once the sheet has loaded, and offers it, as the default, in the look preferences.
  IBM Plex Sans (OFL) is self-hosted for the brand font allowlist.
- **Public `--gs-*` CSS contract of the SDK (UI overhaul T12)**: `SANDBOX_CSS_VARS` lists the variables
  guaranteed to extensions (semantic colours incl. `--gs-on-accent`/`--gs-on-danger`/`--gs-focus`, radii,
  shadows, fonts), versioned with the DOM contract and documented in the widget guide; the sandbox bridge
  relays them all.

### Changed

- **Loading IGN communes** (`POST /v1/referentiels/communes`) is now a preview, outside the 1.0 API freeze: it depends on
  an external IGN service.
- **App canvas tokens (UI overhaul T15)**: app themes now set the semantic names (`--gs-primary`, `--gs-text`,
  `--gs-border`…) read by the generated utilities; `--gs-color-*` remain as deprecated aliases for
  third-party extensions.
- **No hard-coded styles (UI overhaul T16)**: ESLint rule `geostudio/no-literal-style` rejects literal
  colours, radii, shadows, fonts and durations in `style={{…}}`.

### Fixed

- **Pipeline canvas**: nodes keep their measured size between two renders; a parent re-render used to hide every
  node again until the next resize observation, which could leave them hidden for good (flaky E2E on `main`).
- **Offline collection**: the sync lock is now per queue owner (`gs-sync:<ownerKey>`); on the public collection
  page the shell engine no longer starves the public one, which stayed queued until the next `online` event.
  Playwright and axe-core move to 1.66.1 / 4.14.1.
- **Security**: `/mcp` gets the default request-body cap (32 MiB) like `/v1`; a `Content-Length` header with
  non-ASCII digits no longer raises an internal error; a hosted-layer reference is read from the URL path only,
  never from its query or fragment (REV-503, REV-589); `procrastinate` is capped below 4.
- **Dependency graph**: edges are re-measured on resize and element ids are unique per instance (REV-503).
- **Generative UI**: the A2UI translator is removed (ADR 0040 amendment); `compose_ui` with `format: "a2ui"` is
  refused as `unsupported_format`. OpenUI and JSON Forms stay.
- **Tooling**: 1.0 readiness board (`scripts/release/one_dot_zero_status.py`, gates G1 to G10, shown in the nightly
  summary); manual workflows for the performance baseline, Lighthouse budgets and a p95 API bench; ADR 0047
  (local extension registry and manifest signing) accepted, with its spec and plan.
- **Antivirus coverage (REV-598, REV-599)**: 3D tileset archives are scanned entry by entry; a file above clamd's
  `StreamMaxLength` is refused with `413 file_too_large` instead of a misleading 503; rasters and terrains are
  scanned before GDAL. Remote sources stay out of scope (ADR 0045, REV-600).
- **Security**: the LLM provider host (`copilotProviderHost` of `GET /v1/me`) is only exposed to holders of
  `settings.instance.manage` (REV-574), so the copilot destination notice no longer appears to other roles; MCP
  `search_stac` is subject to the `discovery` rate budget (REV-571); `users.disabled_source` has a CHECK
  constraint (migration 0333, REV-597; the upgrade fails if an existing row holds another value).
- **Imports and styles**: reserved column names (`id`, `tenant_id`, `geom`) are compared case-insensitively, names
  are capped at 63 bytes and made unique ignoring case (`_2` suffix); `geostudio-rasters` is refused as a
  collection `tableName`; imported SLD no longer produces invalid MapLibre `match`/`step` expressions (REV-576,
  REV-494, REV-568). XML responses (ISO 19139, sitemap, SLD, WFS/GML) declare `charset=utf-8` (REV-435). STAC
  `offset` invalid values answer 400 instead of 422, the OpenAPI parameter stays an integer (REV-491).
  Deleting a harvest source emits `item.deleted` for its external items (REV-572). Dependency fixes are applied
  per consumer in one write and the `config.update` audit carries `removedRefs` when several references go
  (REV-507). Legacy v1 configs drop dead form/column/tab keys on migration (REV-530).
- **Shell**: no external basemap is requested before `/instance` answers (REV-566); copilot map styles are refused
  until the collection schema is loaded and the computed domain adds no extra undo entry (REV-469, REV-470);
  aggregates, profile, pipeline preview, zonal and reference import have client timeouts aligned on the server
  bounds (REV-427, partial); `/embed` shows the accessibility statement link (REV-467 d).
- **Per-app look**: an app can carry its own look (`look` in the app config: bento, nordique, terroir, geostudio,
  tenant), applied on its canvas only, in the editor, runtime, static export, embed and reports; the author's font
  choice is now honoured on the canvas (it was silently ignored).
- **Helm chart**: optional `NetworkPolicy` (`networkPolicy.enabled`, off by default); the shell CSP allows the
  built-in basemap origins while external basemaps are enabled and the core origin for the tenant look stylesheet
  (`style-src`); `/embed/<token>` only accepts JWT-shaped tokens and a core outage answers a closed 503 page
  (REV-437, REV-573, REV-569, REV-570).
- **CI and tooling**: the nightly journeys enrol `audit-admin` in OTP (S05) and the DAST probes use the seeded
  credentials; cold install ignores a tag without published images; Trivy gate (SEC-11) fixed at the source
  (shell, postgis, minio, backup, titiler images; no exception added; minio and mc are rebuilt with patched Go
  dependencies, licence notices updated); the `real-geo` job no longer downloads the Monaco extract at run time;
  OpenSSF Scorecard workflow (informative); `dependabot.yml` ignores Node/Python majors and pinned minors.
- **Documentation**: component-platform decision note (#283, #281).
- **WFS/Features axis order follows the CRS identifier form (#320)**: `CRS84` (urn, URI, `CRS:84`) is read and
  written as lon,lat; `urn:ogc:def:crs:EPSG::4326` and the EPSG URI as lat,lon; the short form `EPSG:4326` is
  lon,lat in the Features API, WFS and WMS 1.1.1 (lat,lon only in WMS 1.3.0). A WFS client that sent a short
  `EPSG:4326` bbox or `srsName` in lat,lon is now transposed and must use the urn form. The Features API no longer
  accepts the EPSG urn (lat,lon) form.
- **WMS `GetFeatureInfo` (#325)**: features are picked by true distance (`ST_DWithin`, nearest first) instead of
  envelope overlap, and `FEATURE_COUNT` applies per layer (OGC 06-042 §7.4.3.6).
- **Import (#322)**: empty geometries and coordinates outside WGS84 bounds are refused with an actionable
  message; a GeoJSON `crs` member is honoured; WKT columns go through the same geometry repair as GeoJSON.

- **Entity exports keep the primary key (#334)**: CSV, XLSX, GeoPackage, GeoParquet, FlatGeobuf and
  PMTiles exports (synchronous, background job, ArcGIS dataset export, map GeoPackage) now carry the
  feature's primary key as their **first column**, named `id` — or `feature_id` (then `feature_id_2`…)
  when a non-key property is already called `id`. File contract change: CSV/XLSX columns shift by one;
  consumers reading by header are unaffected. GeoJSON is unchanged (top-level `id`). No API change.

## [0.6.0] - 2026-12-24

**Security posture: self-assessed** (no external audit or third-party penetration test) — STRIDE
threat model (`docs/securite/modele-de-menace.md`), blocking DAST in CI (`scripts/ci/dast.sh`) and an
OWASP ASVS 5.0 level 2 matrix (`docs/securite/asvs-l2.md`); one dedicated instance per organisation.


### Breaking

- **Collection token lifetime (S16, REV-442)**: `POST /v1/collections/{collection_id}/submission-tokens` now
  refuses `expiresInDays` above 90 (was 365) with a 422; tokens already issued keep their expiry.
- **Scheduled report payload (K04)**: `report.format` may now be `xlsx` in responses, `report.bookmarkItemId` is
  optional and nullable (an XLSX report targets `collectionId` instead), and `report.channels` is capped at 20
  on write (422 beyond). Clients reading report configs must accept the new value and a missing bookmark.
- **Strict request bodies (REV-449, ASVS V2.2.1)**: every JSON request body now refuses unknown fields (422
  `extra_forbidden`, published as `additionalProperties: false`) and bounds its strings (`maxLength`: 4096 by
  default, 20 000 for descriptions, abstracts, lineage and analyst SQL, 16 384 inside secret payloads). Alert
  configs bound `messageTemplate` (2000), the e-mail recipient (320) and the webhook URL (2048) on write.
- **API contract, documentation only (#312, ADR 0044)**: `security` is now derived per operation from the
  route dependencies instead of a global "bearer or anonymous". Operations that always required a token no
  longer advertise anonymous access (listed in `core/api-breaking-accepted.txt`); new schemes `shareLinkToken`,
  `adminSession` and `pipelineTriggerToken`; the free `authorization` header parameter is no longer published.
  Runtime behaviour is unchanged.
- **API contract, documentation only (#310, ADR 0044)**: errors are documented as the RFC 7807 bodies the core
  actually serves. New `ProblemDetails` component (`application/problem+json`, `detail` string, `code` from
  `ErrorCode`, optional `errors[] {field, code, message}`); every 422 and the 3 OGC 400 responses use it, and
  `HTTPValidationError`/`ValidationError` are gone. Every operation gains a `default` error response, 401 when
  it accepts a token and 403 when it requires one. Runtime behaviour is unchanged.

### Fixed

- **Import geometry checks (#322)**: every import and append format (GeoJSON, CSV/XLSX/JSON Lines/XML/Parquet
  WKT, GeoPackage/Shapefile/FileGDB/FlatGeobuf/KML/GML, GeoParquet) now refuses empty geometries and
  coordinates outside the WGS84 extent after any declared reprojection, naming the entity/line and the likely
  CRS (e.g. Lambert-93 labelled EPSG:4326); WKT is repaired like GeoJSON (AUD-129). A GeoJSON `crs` member
  (`type: name`) is now honoured and reprojected. Files that used to import silently wrong now fail.

### Added

- **Key management (REV-424)**: cryptographic inventory and key lifecycle policy in
  `docs/securite/inventaire-cryptographique.md`; connector vault ciphertexts now carry an authenticated format
  version and key id (older ciphertexts stay readable and are upgraded on rotation); home-made HS256 tokens (export,
  share link, admin tools) carry a `kid` and a token naming another key is refused. Master key rotation now also
  re-encrypts the copilot API keys (`tenant_llm_settings`), which it previously left undecryptable.
- **Administrator OTP recovery runbook (REV-454)**: `docs/runbooks/2026-12-23-recuperation-otp-administrateur.md`
  resets a lost OTP with `kcadm.sh` through the `master` realm admin, even when the only administrator is locked out.
- **ASVS documents (D04)**: authentication and sessions, authorization matrix (with `docs/reference/privileges-par-route.md`
  generated from the OpenAPI), input limits and validation, uploads guide, and vulnerability remediation delays in
  `SECURITY.md`; quoted values are checked against the code by `core/tests/test_asvs_documents.py`.
- **JSON Forms translator for ephemeral UI (I08)**: `compose_ui` accepts `format: "jsonforms"` with a JSON Forms
  `{uischema}` object; layouts, `Group`, `Label` and `Categorization` become native text, section and tab widgets,
  while `Control`, `rule`, inline `data` and unknown elements are refused (closed by default, same bounds as OpenUI
  and A2UI).
- **ISO 19115/19139 record for every catalog item, XSD-validated (I07)**: `GET /v1/items/{itemId}/metadata` returns a
  `gmd:MD_Metadata` record for a map, app, dashboard, site or dataset item (same visibility as its OGC API Records
  record, which now links to it with `rel=describedby`). Collection records (`/v1/collections/{id}/metadata`) gain the
  character set, metadata standard, edition, maintenance frequency and temporal extent. Both are checked against the
  ISO 19139 XSD in tests.
- **Server-side 3D Tiles from a building collection (I06)**: with `CORE_TILESET3D_ENABLED`,
  `POST /v1/tileset3d/from-collection` (`collectionId`, `title`, optional numeric `heightField`, `defaultHeight`)
  extrudes the collection's footprints into a 3D Tiles 1.0 tileset (quadtree of b3dm/glTF tiles in a local ENU
  frame) in a worker job, under the requester's read rights; the result becomes a `tileset3d` item through the same
  finalisation and proxy as uploaded tilesets. Follow the job with `GET /v1/tileset3d/uploads/{jobId}`. New error code
  `height_field_must_be_numeric`.
- **OGC API Records `datasets` collection aligned with STAC and DCAT-AP (I03)**: `GET /v1/records/collections`
  now lists `catalog` (items) and `datasets` (data collections). Each `datasets` record is built from the same
  collection metadata as `/v1/stac/collections/{id}` and `/v1/dcat/datasets/{id}` (title, description, keywords,
  STAC-style SPDX license, INSPIRE theme, contact, temporal interval, extent), behind the same read gate, and links
  to them (`alternate`), to the ISO 19139 record (`describedby`) and to the Features items (`items`); `q`, `bbox`
  (antimeridian-aware), `type`, `limit`/`page` filters. No new conformance class.
- **OGC API Maps and Coverages subset on rasters (I02)**: with `CORE_RASTER_ENABLED`, `GET /v1/raster/{item_id}/map`
  renders a hosted COG over a CRS84 `bbox` (`width`/`height`, `f=png|jpeg`, `Content-Crs`/`Content-Bbox` headers)
  and `GET /v1/raster/{item_id}/coverage` returns raw values as GeoTIFF in the native CRS (`bbox`, `width`+`height`,
  native read capped at 4096 px). Same guards as raster tiles; no conformance class announced (ADR 0032 amended).
- **OGC API Processes (I01)**: with `CORE_ETL_ENABLED`, every readable pipeline is an asynchronous process
  (`GET /v1/processes`, `GET /v1/processes/{process_id}`, `POST /v1/processes/{process_id}/execution` → 201 +
  `Location: /v1/jobs/{job_id}`, `GET /v1/jobs/{job_id}`, `GET /v1/jobs/{job_id}/results`); run parameters are the
  inputs, the job is a pipeline run (same guards as `POST /v1/pipelines/{item_id}/run`). `/conformance` announces
  Processes `core`, `ogc-process-description` and `json` (pytest evidence, ADR 0032); new error codes
  `job_failed`, `job_result_not_ready`; `ApiError` may carry an RFC 7807 `type` (OGC exception URIs).
- **Data quality score and trend (K08)**: a finished quality report carries `score` (% of features that break
  no `constraint`/`batch` rule) and `GET /v1/collections/{collection_id}/quality-score` returns the latest score,
  the previous one, the trend (`up`/`down`/`stable`) and the chronological history, never mixing masked and
  unmasked reports (migration 0323, `quality_reports.score`).
- **Routing data attribution (K07, ADR 0025 amended)**: every routing result (REST `/v1/routing/*`, MCP tools)
  carries `attribution` (OpenStreetMap, ODbL) and the Directions widget shows it; the ADR records the Valhalla
  dependency (optional `routing` profile, off by default), why OSRM was set aside and where free OSM extracts come from.
- **Batch geocoding quality (K06)**: each row carries the provider match score (`score`, BAN only), a finished
  job exposes a `quality` report (reliable >= 0.8, to check, doubtful < 0.5, unscored, corrected, indexes to
  review) and a row can be corrected by hand (`PATCH /v1/geocode/jobs/{job_id}/results/{index}`, `corrected: true`,
  audited `geocode.correct`; new error codes `geocode_job_not_finished`, `geocode_result_not_found`).
- **Alerts (K05)**: composite thresholds (up to 5 measures bound by label in the condition), consecutive-breach
  persistence (`condition.forEvaluations`), a sliding time window on a date/time field, silences (`silencedUntil`:
  still evaluated, notified once the silence ends if still firing) and acknowledgement of the current firing
  episode (`POST /v1/alerts/{item_id}/acknowledge`, MCP tool `acknowledge_alert`, new error code
  `alert_not_firing`), which stops notification retries.
- **Scheduled reports (K04)**: an XLSX format (dry export of a collection, sensitive columns always masked, link
  given only to readers of the collection), a per-report page layout (A4/A3, portrait/landscape) overriding the
  app's, and several recipients per report (up to 20 channels).
- **Guided spatial analysis (K03)**: the Analysis widget gains a spatial join that brings the other dataset's
  fields (intersects, within, contains or within N metres; first, largest overlap or all matches) and isochrones
  (reachable area in N minutes, shown only when routing is configured), as a preview or a new collection.
- **Time-series chart operators (K02)**: line, area and bar charts can resample their buckets (hour to year, gaps
  filled), draw a rolling window (mean, sum, min, max) and flag simple anomalies by z-score threshold.
- **Data notebook (K01)** (`/analytics/notebook`): a sequence of SQL cells run through the SQL Lab sandbox, each
  shown as a table, bar or line chart; kept per account in the browser and purged at logout.
- **Verified documentation links** (M08): the versioned docs site (mike, search) now fails its strict build on a
  broken link, a missing anchor, or a link/nav entry to an excluded page; anchors are Unicode like GitHub, and the
  Security section (self-assessment, threat model, ASVS L2), previously excluded and missing from the site, is published.
- **`make dev`** (M06): one command from a fresh clone to installed dependencies, a ready test database and a
  healthy stack (`.env` generated if missing, bounded `--wait`); the dev container runs it on creation and the weekly
  `contributor-cold-start` job times the whole path against a 30-minute budget.
- **License compliance report** (M03): `check_licenses.py` and `check-licenses.mjs` now print a per-license count
  and list packages without a declared license; SSPL, BUSL, Elastic and Commons Clause are refused alongside GPL/AGPL,
  a permissive branch of a dual license (`MIT OR GPL`) passes on the Python side, and nested `node_modules` are scanned.
- **SBOM gate** (M02): `verify-published` in `release.yml` now checks, by digest, that each of the 9 images carries
  a CycloneDX SBOM attestation from this repository (`check_published_images.py --verify-sbom`); a missing SBOM
  blocks the pinned compose and the GitHub Release.
- **SLSA provenance and signed release assets** (M01): every published image gets a SLSA v1 build provenance
  attestation pushed next to its digest (verified by `verify-published` with `gh attestation verify`); the Helm
  chart is cosign-signed by digest in GHCR; every Release asset is attested and ships a `<asset>.sigstore.json`
  cosign bundle. `install.sh`/`upgrade.sh` verify the bundle of `docker-compose.digests.yml` before adopting it; a missing bundle is refused for
  any version after v0.6.0 unless `GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS=1`, and an unreachable bundle always stops.
- **Chaos tests** (`scripts/replay/chaos.sh`, weekly `chaos.yml`): the worker, PgBouncer and MinIO are killed in the
  middle of an import on a disposable stack; the interrupted job must end terminal, no procrastinate job may stay
  orphaned, workers must come back on their own and a fresh import must succeed.
- **Frozen SQL plans** (`core/tests/test_sql_plans_frozen.py`): the 20 hottest repository queries are captured
  from the real functions, EXPLAINed and compared to `core/tests/sql_plans/hot_queries.json`; any Seq Scan outside
  a reasoned allowlist fails.
- **Nightly E2E flaky detection** (`e2e-flaky.yml`, `shell/scripts/detect-flaky-e2e.mjs`): the mock E2E suite is
  replayed three times per test; tests that both pass and fail are proposed for quarantine (owner and ticket left
  blank for a human) and open or update the `e2e-flaky` issue.
- **Public API changelog (X07)**: `docs/reference/changements-api.md`, one oasdiff section per released tag, generated by `scripts/release/api_changelog.py` (`--next vX.Y.Z` before tagging); the `api-breaking` CI job fails when it is stale.
- **Helm deployment profiles (X06)**: `deploy/helm/geostudio/profiles/{mini,standard,ha}.yaml`; `mini` and
  `standard` render the caps of `deploy/sizing/presets.env` (guarded by `core/tests/test_helm_chart.py`), `ha` overlays a
  size profile with 2 core replicas, a PodDisruptionBudget and 2 elected cdc-workers (preview, unsupported in 1.0).
- **Extension template (X05)**: `examples/extension-template/` (manifest, widget, README) and a conformance test
  (`core/tests/test_extension_template_conformance.py`) checking every `examples/*/manifest.json` against the v2
  component manifest (ADR 0042), the SRI of `widget.js` and its declared tag, events and actions.
- **Outgoing webhooks v2 (X04)**: signing secret rotation (`POST /v1/webhooks/{id}/rotate-secret`, migration 0324;
  the previous secret also signs `X-GeoStudio-Signature-Previous`/`-V2-Previous` during a grace period), delivery log
  filterable by status with the sent body, and an `/admin/webhooks` page (log, replay, rotation).
- **`gs` CLI** (console script of `geostudio-client`): `health`, `import`, `export` through the core API
  (token from `GS_TOKEN` only), `backup` and `restore` through the production `backup` service (restore needs `--yes`).
- **Python client** (`clients/python`, `geostudio-client`): generated from `core/openapi.json` (one method per
  operation, standard library only), same version as the core, wheel and sdist attached to each GitHub Release.
- **Shared dashboard on a phone (F07)**: on a touch screen, a map widget of an app or dashboard no longer
  traps the page scroll — one finger scrolls the dashboard, two fingers pan/zoom the map (MapLibre cooperative
  gestures, French/English hint). The map's « Entités de la vue » button and measure/sketch toolbar no longer
  overlap each other (they now sit side by side, leaving the map centre free on a phone).
- **Cloud-Optimized GeoTIFF by reference (E08)**: `POST /v1/raster/references` registers a remote HTTPS COG as a
  raster item without copying it (metadata read with range requests; a TIFF that is not a valid COG is refused).
  Closed by default: only hosts listed in `CORE_RASTER_REFERENCE_ALLOWLIST` are accepted, and the URL is
  re-validated on every read (new error code `invalid_raster_reference`). Point clouds (COPC) are not covered.
- **Multi-layer GeoPackage export of a map (E07)**: « Exporter en GeoPackage » in the map editor downloads the
  saved map as one GeoPackage — a table per collection layer and a QGIS `layer_styles` table carrying each layer's
  style (QML, applied by QGIS on load, plus SLD 1.1); same read rules as a collection export (sensitive fields
  masked), synchronous up to `CORE_EXPORT_SYNC_MAX` features.
- **PMTiles export (E06)**: a collection (or an ArcGIS dataset) exports to PMTiles — vector tiles, zoom 0-12,
  one `features` layer — for static hosting without a tile server; collection exports in this format always run
  as a background job, and a selection without geometry is refused (422 `no_geometry`). FlatGeobuf export was
  already available.
- **Raster terrain, resampling and vectorisation in pipelines (E05)**: `transform.rasterTerrain` (slope,
  aspect, hillshade), `transform.rasterResample` and `transform.rasterToPolygons` bring back 5 FME capabilities
  lost with QGIS, on rasterio/GDAL; `transform.surfaceDrape` aspect now points downhill (north-facing slopes
  were reported as 180° instead of 0°). `transform.demGenerator` brings back FME DEMGenerator: a regular grid of
  3D points sampled on a GEOS Delaunay triangulation of points of known altitude (no new dependency).
- **Installable app (F08, REV-120)**: on Chromium browsers, « Installer l'application » appears in the account menu
  once the browser allows it; a tab left open now rechecks for a new version when it becomes visible again.
- **Dashboards on phones (F07, V11)**: on a touch screen, a dashboard map no longer captures the page scroll —
  one finger scrolls the dashboard, two fingers pan and zoom the map (MapLibre cooperative gestures, French hint).
- **Guided first-use tour (F05, V11)**: a « Visite guidée » button on the Get started panel walks new creators
  through Home, Create, Data and Ctrl+K, and ends on the template gallery (`/create`).
- **Sub-pipelines, reusable transformers (P13, DATA-20, REV-540)**: new pipeline op `transform.subPipeline`
  inserts the transforms of another pipeline pinned at a given version (`pipelineId`, `version`, `parameters`
  binding its run parameters). The child pipeline has one reader (its input, replaced by the upstream flow) and
  one writer (its output, never run). The author must read the child at save time and the owner at each run;
  child nodes are validated and run under the parent's identity (collections, secrets). Nesting is capped at
  3 levels; a pipeline used as a sub-pipeline cannot be deleted (409). Lineage follows `pipelineId`.
- **Database busy is a retryable 503 (Z08, REV-405)**: when no pooled connection frees up in time, or a query is
  cancelled by its bound (`statement_timeout`, `lock_timeout`), the API answers `503 database_busy` with
  `Retry-After: 5` instead of a 500; other database errors stay 500. New error code `database_busy`.
- **Live widgets over SSE (Z07, ADR 0026)**: a core collection data source can be set to « En direct »
  (`DataSource.live`); the app opens one read-only SSE stream (`GET /v1/live/collections`) that pushes each
  collection's version, and widgets re-read their usual queries when it changes (60 s polling fallback).
  Notifications and live collections now share one SSE path (`core/app/sse.py`). New error code
  `too_many_live_streams` (429).
- **Rate limits per API key and per tenant (Z06, REV-490)**: each API key has its own budget and also draws
  on its creator's (more keys never mean more budget); an opt-in tenant-wide cap
  (`CORE_RATELIMIT_TENANT_MULTIPLIER`, default 0 = off) aggregates all
  verified callers of a tenant; budgets are listed in Settings > Infrastructure (`rateLimits` in `GET /admin/usage`).
  Config reads by item (`/configs/by-item`, `/public/configs/by-item`) get their own `config-read` budget
  (300/min) and no longer serve a deprecated item anonymously.
- **Dataset semantic layer (DATA-13, REV-547)**: derived `ratio` metrics (`numerator`/`denominator` = simple
  metrics, null on a zero denominator, also as an inline `{agg: "ratio"}` aggregate measure), named `dimensions`
  (field + optional time bucket, queried with `dimensions: [key]`), and app export of statistics sources using
  named metrics or dimensions (resolved into explicit measures at freeze time); ArcGIS datasets stay non-exportable.
- **Network flows, data classification and cost budgets (O09, REV-439, REV-427)** (`docs/securite/flux-et-donnees.md`):
  inbound/internal/outbound flows, four sensitivity levels with their protection requirements, and every costly
  function with its rate-limit group, server bound and client timeout; completeness enforced by CI.
- **PITR restore drill (O04)** (`scripts/replay/pitr-drill.sh`, job `pitr` of `restore-drill.yml`): weekly
  point-in-time restore on the real WAL-archiving overlay, from the encrypted archive only; fails if a row written
  after the target survives.
- **Optional antivirus scanning of uploads (S13, REV-451, ADR 0045)**: a new optional `antivirus` Compose profile (off by default) runs ClamAV's clamd; with `CORE_CLAMAV_ADDRESS=clamav:3310` the core scans attachments, public submissions, thumbnails, map icons, XLSForm files and import sources before any parser or storage. A detected file is deleted and refused (422 `file_infected`); an unreachable scanner refuses the upload (503 `antivirus_unavailable`). New error codes `file_infected` and `antivirus_unavailable`.
- **Content-checked uploads (S12, REV-443/446/453)**: item thumbnails are typed from their bytes (JPEG, PNG, GIF or WebP only) and SVG thumbnails are now refused; the authenticated thumbnail and attachment file routes send `nosniff` and a `sandbox` CSP; an attachment whose bytes are not recognised never keeps an active declared type (HTML, SVG, XML, script), it is stored as `application/octet-stream`. KML/GML external entities are proven never resolved by tests.
- **Security headers and TLS hardening (S11, REV-432 to REV-434, REV-441)**: HSTS now covers subdomains; the dynamic CSP uses `base-uri 'none'`; the public S3 router carries the security headers, Grafana sets its own CSP and the MCP discovery router gets the dynamic CSP. Traefik TLS defaults to TLS 1.2 minimum with ECDHE + AEAD suites only. In `acme` mode, port 80 only redirects the shell: `/api`, `/.well-known` and S3 answer 404 in cleartext instead of redirecting. The core itself now sends `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, HSTS (behind TLS) and `Cache-Control: no-store` on authenticated responses that set no cache policy (covers the Helm core Ingress). Helm CSP is enforced by default. **Breaking**: the admin-tools session cookie is renamed `__Host-gs_admin_session` (`Path=/`); open admin sessions must be relaunched.
- **One MinIO account per service (S10, REV-438)**: the MinIO root account no longer reaches application containers; the new one-shot `minio-init` service creates `geostudio-app` (core, workers; every `geostudio-*` bucket except backups), `geostudio-export`, `geostudio-cdc` and a read-only `geostudio-titiler`, each bound by a policy. New `.env` variables `MINIO_APP_PASSWORD`, `MINIO_EXPORT_PASSWORD`, `MINIO_CDC_PASSWORD`, `MINIO_TITILER_PASSWORD` are generated by `bootstrap-env.sh`, `install.sh` and `upgrade.sh`; `.env` is now created and kept at mode 600.
- **Least-privilege Postgres roles (S09, REV-405/460/461)**: `geostudio_cdc` (BYPASSRLS) now reads only collection tables and the `collections` registry, no longer every platform table (`users`, `api_keys`, `connector_secrets`, `audit_log`…); the runtime keeps only `SELECT` on `alembic_version` and `gs_procrastinate_migrations`; each role carries its own transaction bounds (`statement_timeout`, `idle_in_transaction_session_timeout`), set by `db-init` (migration `0331` grants the registry on fresh installs).
- **Security event logging (S07, REV-429/430)**: the core logs every 401, 403 and 429 response and every egress-guard refusal as a structured `geostudio.security` event (actor, real client IP, `request_id`; path without query string, egress host only); JSON log timestamps are now UTC ISO 8601 with a `Z` suffix; Keycloak login and admin events are enabled with 90-day retention on fresh installs and on upgrade. Logging inventory and policy: `docs/securite/journalisation.md`.
- **Sign-out revokes issued tokens; ID token checks (S06, REV-422/423)**: signing out of the shell calls the new `POST /v1/me/sign-out`, after which the core refuses (401) every OIDC access token issued before, on the REST API and `/mcp` (migration `0329`, `users.tokens_valid_after`); the shell sends a fresh `nonce` on every sign-in redirect and rejects an ID token whose `iss` is not the configured authority or whose `aud` does not include its client.
- **Second factor beyond administrators (S05, REV-419)**: OTP is required from any holder of the new `geostudio-mfa-required` realm role (included in `geostudio-admin`, assignable to any role or group); the core refuses an administrator, or any custom role holding an administration privilege, whose token does not carry `amr: otp` (`403 second_factor_required`, REST and `/mcp`), and the shell then forces a full sign-in; OTP look-ahead window set to 0.
- **Keycloak hardening (S02, REV-414/418/425)**: the master-realm `admin` account gets OTP imposed (scripts, backups and CI now use the `geostudio-automation` service client, new `KC_AUTOMATION_CLIENT_SECRET`); password policy follows ASVS V6.2 (15 to 128 characters, no composition rules, blacklist of common and breached passwords mounted in Keycloak); realm signing key is RSA 4096 (existing instances get a higher-priority key).
- **Unified global search (F02)**: the command palette (Ctrl+K) searches items, collections, users (with
  `admin.users.manage`, opens the filtered users page) and the user guides, grouped by type, with a type filter.
- **MCP tools `delete_feature` and `get_export`, implicit pages in `get_app_config` (REV-544, REV-545, REV-488)**:
  `delete_feature` deletes in two steps (a first call returns a signed 10-minute confirmation token, nothing is
  deleted); `get_export` returns an export's status and a CSV/GeoJSON file up to 256 KiB inline, never a
  presigned link; `get_app_config` lists `effectivePages`, including the implicit `page-1`.
- **Sharing dialog shows each used item's state (UX-08)**: before saving, the maps, datasets and collections an item
  uses are listed with "sharing up to date" or "not visible to <audience>"; a dashboard widget whose data is not
  shared with the reader (403/404) says so and who can grant access instead of a bare "Data error".
- **Extension DOM contract v2 (ADR 0042 § 8)**: an extension registered with `sdkVersion: 2` declares
  `capabilities` (`selection`, typed `eventPayloads`/`actionPayloads`) and gets the cross-filter
  (`crossFilter`, `setSelection`, `clearSelection`) in-DOM and in the sandbox (postMessage protocol v2);
  the frozen v1 contract and protocol are served unchanged.
- **DOM renderer for embeds and reports (ADR 0042 § 8)**: `/embed/:token` and the report/export render
  (`?exportRender=1`) draw a document of the DOM subset without React; any other document keeps `AppRenderer`.
  Reports keep the app's 12-column grid (widget position and width); embeds stack widgets in one column.
- **CI `skip-audit` job** (R13, #317): every `ci.yml` run and every `dev → main` PR fails if a job is
  skipped outside the commented allowlist of `scripts/ci/skip_audit.py`, and summarises
  "N exécutés / M ignorés par conception"; the `dev → main` PR no longer re-triggers `ci.yml`
  (19 skipped duplicates gone), the new `promotion.yml` reuses the `dev` push verdict.
- **Rate limiter: verified-token registry shared between replicas** (O07, REV-404): with
  `CORE_RATELIMIT_BACKEND=postgres`, a token validated on one `core` replica is counted on its user
  from its first request on another (UNLOGGED table `rate_limit_verified_tokens`, migration 0328,
  SHA-256 of the token only, 300 s TTL).
- **Shared vector tile cache** (O06, REV-494): second level shared by every `core` process and replica
  (UNLOGGED table `tile_cache_entries`, migration 0327), bounded by `CORE_TILE_CACHE_SHARED_BYTES`
  (default 256 MiB, 0 = per-process memory only); oldest entries evicted; purged with the tenant.
- **Compare a past version of a map or app (F04)**: the History panel of the five config editors gets a
  Compare button listing every changed path between that version and the current one (read-only,
  `GET /v1/configs/{config_id}/revisions/{version}`); restore is unchanged.
- **Undo/redo in the map editor (F03)**: Undo/Redo buttons and Ctrl+Z / Ctrl+Shift+Z, same bounded history
  (50 steps) as the app builder; camera moves are not history steps and survive undo. In both editors the
  Undo button is now enabled right after an edit (it used to stay greyed out for 400 ms).
- **QGIS project import (REV-541)**: `POST /v1/styles/qgs/import` reads a `.qgs` (pure function, defusedxml):
  remote XYZ/WMS backgrounds become raster layers, vector layers keep their symbology (single, categorized,
  graduated) and are attached in the layers panel to the published collection of the same table or title;
  local sources, paths and credentials never leave the project file.
- **Native LLM clients (REV-542)**: `CORE_LLM_PROVIDER` accepts `anthropic` (Messages API), `mistral` and
  `ollama` (`/api/chat`) besides `openai`, with streaming and tool calls; no new dependency (raw HTTP on the
  egress-guarded client).
- **1.0 release gates** (`scripts/release/check_gates.py`): the 12 go/no-go gates of the 1.0 roadmap checked
  on real evidence (CI runs, weekly restore drills, nightly real-stack journeys, security alerts, persona scores).
- **Nightly journeys board (#311)** (`scripts/release/nightly_board.py`): each nightly run publishes the 7-green-nights
  series (gates V10/V13), night by night with missed nights flagged, in its run summary; a red night still opens the issue.
- **Release freeze** (`.github/release-freeze.json`, CI job `release-freeze`): fixes only before a major release.
- **Security self-assessment** (`docs/securite/auto-evaluation-1.0.md`) and the persona evaluation protocol
  (`docs/revue/personas-1.0/`).
- **Declarative privileges (ADR 0044)**: routes declare their privilege with `RequirePrivilege`/`RequireAnyPrivilege`
  (62 operations migrated by codemod, parity frozen in `core/tests/fixtures/route_privileges.txt`); the OpenAPI
  contract publishes it as `x-required-privilege`.
- **Offline collection off switch (#278, ADR 0038)**: `offlineEnabled` on collections (migration 0312); a
  collection with `offline: false` is never queued nor kept on the device.
- **Offline data expiry (#278, ADR 0038)**: unsent offline entries expire after 30 days; offline kits and the
  local owner key are purged at sign-out when nothing is waiting.
- **Thirty-minute contributor path** in `README.md` and `README.en.md` (`make setup`, `make test-db`,
  `make test-core MOD=items`, `make stack`); a test fails if the docs cite a `make` target the Makefile lacks.
- **GDPR erasure and access completeness (REV-272)**: every column referencing a user is inventoried with its
  erasure decision (`core/app/compliance/user_data.py`, guarded by a test); the user export adds a `records`
  section and locale/timezone, erasure also clears locale/timezone and notification preferences.
- **Configurable retention (Z02)**: `CORE_NOTIFICATIONS_READ_RETENTION_DAYS` / `CORE_NOTIFICATIONS_UNREAD_RETENTION_DAYS`
  (previously hard-coded 90/365 days) and `CORE_RUNS_RETENTION_DAYS` (pipeline runs, report runs, alert evaluations;
  0 = unlimited, default), purged daily while keeping the latest row of each item.
- **Job queue backpressure (Z05)**: once a job type's queue holds `CORE_JOB_QUEUE_MAX_TODO` waiting jobs
  (default 1000, 0 = unlimited; per-queue overrides `CORE_JOB_QUEUE_LIMITS=etl=50,export=200`), new requests get
  `503 job_queue_full` with `Retry-After: 30` instead of piling up; recovery sweeps are never refused; a refused request
  persists nothing (no `pending` report, evaluation, export or index left for a sweep to run later).
- **Idempotency keys on sensitive writes (Z04)**: `POST /uploads`, `POST /export` and `POST /items/{id}/share-links`
  accept an `Idempotency-Key` header; a retry with the same key returns the original result
  (`Idempotent-Replay: true`) instead of a second job or link, the same key for another request is refused (422
  `idempotency_key_reused`). Keys are per tenant and user, kept 30 days (migration 0325).
- **Audit log verification command (Z03)**: `python -m scripts.verify_audit_chain` checks the per-tenant hash chain
  offline (read-only by default), across S3 retention archives (`--archive-dir`, chain must start at seq 1) and
  against externally kept anchors from a previous run (`--anchors`, detects tail truncation or a full rewrite);
  exit code 1 on any break. Runbook `docs/runbooks/2026-12-23-verification-journal-audit.md`.

- **Bulk writes notify webhooks (GEO-22, REV-550)**: an append import or a `writer.collection` run now emits one
  aggregated `feature.changed` (`op: "bulk"`, `fid: null`, `source`, `inserted`/`updated`/`deleted`, `runId`),
  same creator read filter as per-feature events; nothing when no row changed.

- Extension widgets render in a sandboxed iframe (opaque origin, `postMessage` bridge serving the frozen DOM contract v1); in-DOM rendering only for operator-trusted origins (D6, GEO-20).
- Declarative documents carry `schemaVersion` (current: 2); documents without it are treated as 0.2 documents and upgraded on every read and write; the legacy `version` key is deprecated and ignored (GEO-04, ADR 0030). A document newer than the server is refused with the new error code `unsupported_schema_version` (422 on write, 409 on read).
- API contract: CI fails on any breaking change of `/v1` against the last release tag (oasdiff); accepted breaks are listed in `core/api-breaking-accepted.txt` (ADR 0030).
- **Item dependency analysis** (DEPS, D13b): `GET /v1/items/{id}/dependencies` (read-only analysis, depth
  <= 5: dependencies, dependents, access gaps per audience, unavailable references) and
  `POST /v1/items/{id}/dependencies/fixes` (<= 100 fixes: share a dependency as `viewer`, remove a dead
  map-layer / `mapItemId` reference; never removes a share), MCP tools `get_item_dependencies` and
  `fix_item_dependencies` (widening fixes skipped unless `allowBroader: true`), dependencies panel and
  keyboard-navigable graph on the item page, share suggestions after saving a share. No migration.
- **Sample datasets and templates with data** (UX, migration 0250): `GET /v1/samples`,
  `POST /v1/samples/{id}/load` (three fictitious datasets, loaded once per user) and five featured
  templates with data (`POST /v1/templates/{id}/instances`).
- **Dashboard from a map** (UX): `POST /v1/items/{id}/derived-dashboard`, "Create a dashboard from this map".
- **Visible copilot** (UX, GEO-17): surfaces `create`, `map_editor` and `reader` (read-only) on the Create
  page, the map editor and app pages; the installer asks for the LLM provider (`INSTALL_LLM_*`).
- **Disabled account state** (SEC-05, migration 0230): `users.disabled_at`/`disabled_source` and
  `User.is_active`. A disabled account is refused by OIDC/MCP login (403 `this_account_is_disabled`),
  API keys, export tokens, share links it created, scheduled runs, outbound webhooks/triggers and alerts,
  and no longer counts for the last-administrator guard.
- **Disable / re-enable an account** (SEC-05): `POST /v1/compliance/users/{user_id}/disable` and `/enable`
  (`admin.users.manage`, interactive session only) revoke API keys, share links, webhook and public-submission
  tokens, outbound webhooks and file triggers; `GET /v1/users` exposes `disabledAt`. New error code
  `cannot_disable_your_own_account`. Re-enabling restores no revoked credential. Disabled accounts are no
  longer offered by the sharing directory.
- **Account state synchronised from Keycloak** (SEC-05): every minute the `worker` (`maintenance` queue)
  reads the realm with the `geostudio-identity-sync` service client (`view-users`, secret
  `CORE_IDENTITY_SYNC_CLIENT_SECRET`, generated by `install.sh`; empty = synchronisation off). An account
  disabled in Keycloak is disabled in GeoStudio (`disabled_source=idp`) and re-enabled when Keycloak
  re-enables it; an account deleted in Keycloak that still holds an active access is disabled
  (`idp_deleted`). An administrator's decision prevails over the IdP; the last active administrator is
  never disabled by the synchronisation.
- **Blocking DAST of the API in CI** (SEC-12): `scripts/ci/dast.sh` (schemathesis, pinned) runs in the
  `stack-smoke` job against the mock-auth stack and fails on any 5xx; known failures are listed in
  `scripts/ci/dast-known-failures.txt`.
- Shell: preset ranges (last 7/30 days, month/year to date) in the date-range filter (UX-14).
- Shell: public accessibility statement at `/accessibilite` (RGAA 4.1 template, "non-compliant" until the manual audit is done) (UX-18).
- Nightly: LCP p75 measured on `/`, `/public`, a published map and a published app under 4G + CPU x4 (V9).
- **OpenAPI 3.0 document for OGC API Features** (GEO-01, ADR 0032): `GET /v1/api` serves the OGC subset
  of the API (Features Part 1/2/4, queryables, Tiles) converted to OpenAPI 3.0.3; the landing page
  `service-desc` link now points to it (`application/vnd.oai.openapi+json;version=3.0`) and
  `/v1/conformance` announces `ogcapi-features-1/1.0/conf/oas30`. `/openapi.json` stays OpenAPI 3.1.
- **STAC assets and raster collection** (GEO-10): vector items carry a `data` asset, hosted rasters appear in
  the `geostudio-rasters` collection with `cog` assets; `GET /v1/raster/{item_id}/cog` serves a signed COG
  link after `can()` and geographic limits. A vector collection named `geostudio-rasters` is masked in STAC
  while rasters are enabled.
- **Server-side vector tile cache** (GEO-06, AUD-056/099): `CORE_TILE_CACHE_BYTES` (default 64 MiB, 0 = off),
  response header `X-Tile-Cache` (`hit`/`miss`/...), key = role + geographic limits + collection write
  version (append-only journal fed by a trigger, migration 0280); the cache is per process.
- **Declarative attribute indexes** (GEO-08, AUD-099): `GET/POST/DELETE /v1/collections/{id}/indexes`
  (`CREATE INDEX CONCURRENTLY` by a `maintenance` job, migration 0281), "Indexes" tab in the collection
  editor.
- **CI `ogc-conformance` job** (GEO-01): official OGC TeamEngine suites (Features 1.0, Tiles 1.0; WMS 1.3
  informative), ISO 19139 XSD, DCAT-AP SHACL against the live core; **`Tiles bench` workflow** (weekly,
  P4 gate, GEO-07) with a replayable cold/cached/throughput measurement (`docs/revue/mesures-tuiles-v06.md`; the P4 gate was never attested).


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

### Fixed

- **Import parsers fuzzed (T03)** (`core/tests/test_ingestion_fuzz.py`): deeply nested JSON, NaN/infinite
  coordinates (GeoJSON, WKT, GPX/KML) and Shapefile field names outside their `.cpg` encoding now fail the
  import with an explicit message instead of the generic internal error.
- **Helm HA replay on Kubernetes (O08)**: `core` and `shell` pods get a 5 s `preStop` drain (a `rollout
  restart` of 2 `core` pods dropped 3 requests before); the kind smoke Postgres now sets
  `output_plugin_libraries` (the `geostudio_cdc` role could not create its slot). New manual replay
  `scripts/replay/ha-k8s.sh`.
- **Bootstrap without openssl (O01, #272)**: `scripts/bootstrap-env.sh` now checks for openssl before writing `.env`;
  it used to leave a `.env` with the example passwords that a second run silently kept. openssl is listed as a prerequisite.
- **Pipeline connectors no longer use orjson (R09)**: dlt is forced onto simplejson, so connector data never
  goes through orjson (GHSA-x24x-6cph-g679, critical, no upstream fix); unfixable alerts are dismissed in writing
  in `docs/supply-chain.md`.
- **OIDC token without `sub` (R06, REV-457)**: a correctly signed token lacking `sub` now gets 401 on the REST API
  and `/mcp` instead of a 500. The nightly real-stack run also attacks token validation (`scripts/ci/dast-oidc.sh`).
- **Upgrade from v0.2 (R02, gate V5)**: `scripts/upgrade.sh` no longer reports "migrations not at head" (`alembic
  current` crashed in the downgrade guard), and the first geo import after the upgrade no longer fails with "must be
  owner of function app_geo_limit" (`db-init` hands it to the runtime role). Release now checks arm64 is published.
- **Copilot word-by-word replies (REV-543)**: `POST /v1/copilot/turn/stream` emits `token` events while the
  model answers (provider called with `stream: true`, partial `tool_calls` reassembled); the shell shows the reply
  as it arrives. An LLM call cut by an SSE disconnect or the turn deadline now records an estimated usage
  (~4 characters per token) instead of none (REV-548).


- **Sovereign app export (REV-369)**: with `CORE_EXTERNAL_BASEMAPS_ENABLED=false`, a map widget without its own
  basemap is exported with the local blank basemap instead of falling back to the third-party IGN tiles (the
  exported bundle cannot read `/instance`).


- **Indicator in the DOM renderer (#275, V1)**: a sum/avg/min/max computed on a truncated page now shows the
  "sample: n of total" notice, like the React indicator.
- **Collection extent in a projected CRS** (OGC `extent.spatial`, STAC/DCAT): the box is densified before
  reprojection; reprojecting its 4 corners only left up to ~22 km of Lambert-93 data outside the served extent.

- **CQL2 `BBOX`** (found by the Q12 property tests): a west > east box now crosses the antimeridian like `bbox=`
  instead of selecting its complement, a zero-width/height box matches features on it, and a non-ASCII digit in
  `crs`/`bbox-crs`/`filter-crs` is a 400 instead of a 500.

- `POST /aggregate` (and the self-contained export mini-server) with a bbox crossing the
  antimeridian returned the complement of the area; the extent published by the map is now
  normalised (width >= 360 degrees folded, latitudes bounded); ArcGIS returns a superset for a
  bbox crossing the antimeridian.
- Input values refused by Postgres (integer beyond bigint, NUL byte, unconvertible text, too long
  string, malformed date) answer 422 `validation_failed` instead of 500; server-side data errors
  (division by zero…) stay 500. A too long time zone name answers 422 (preferences, configs, pipeline
  schedules); an explicit `null` on a required field of `PATCH /v1/extensions` answers 422.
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

### Changed

- **WFS-T out of scope (I05, ADR 0046)**: `/v1/ows/wfs` stays read-only (`ImplementsTransactionalWFS` = FALSE);
  writes go through OGC API Features Part 4. The OpenAPI description of `GET /v1/conformance` says so.
- **Accessibility statement link on public sites and collection pages** (REV-467): `/sites/:slug` and
  `/collect/:token` now link to `/accessibilite`; extension and desktop fallback messages are translated.


- **`@geostudio/sdk` stays private** (X01, REV-549): decided not to publish to npm; install from the repository
  (`npm pack` in `sdk/`). A test fails if the package gains `publishConfig` or loses `private`.
- **Static typing (Q11)**: `mypy --strict` now covers `app/collections`, `app/features` and 38 of the 50
  `app/pipelines` modules (the 12 others are excluded by name; that list can only shrink); the
  per-file `mypy app/` baseline drops from 76 to 56 errors.
- **Mutation testing (Q10)**: weekly instead of nightly, now also on gsllm's trust boundaries
  (`sanitize`, `verify`); per-module report in the run summary; floors only warn until
  `enforce_from` (2027-01-20), then fail.
- **Dark mode contrast checked per token (F06)**: every ink token is checked against every surface and tint in
  both themes, the system dark theme must match the explicit one value for value, and the raw-colour guard now
  covers `outline-`/`ring-`/`fill-`/`stroke-`/… (the builder's selection outline now follows the theme accent).
- **Typed REST contract (REV-464)**: `ItemRead.resourceType`, notification `kind`/`status`/`itemResourceType`,
  pipeline run, export job, report run and purge receipt `status` are published as enums; `ItemRead.bbox` is a
  4-tuple, `RelatedRecords.features` typed (`id`, `properties`). Report runs now declare the `cancel_requested`/
  `cancelled` statuses they already returned.

- **Offline local data controls (#278, ADR 0038 option 3)**: "Clear local data" in the offline entries list
  erases the listed entries and their files; signing out with unsent entries asks for confirmation first.
- **Moderation (REV-410)**: the new `admin.items.moderate` privilege (Administrator role only) lets an
  administrator unpublish an item published by someone else; it grants nothing else (no edit, no delete, no read
  of private items), and the write is audited as `item.unpublish` with `moderation: true`.
- **Third-party components in copilot answers (ADR 0043 § 2/§ 4)**: the admin extensions page manages the
  `compose_ui` allowlist ("Copilot" column, empty by default); a composed extension that contacts hosts or declares
  effects shows them separately and is mounted in the sandbox only after a signed confirmation.


- **Alert e-mail recipient (REV-445)**: an alert or report e-mail channel now takes exactly one valid address
  (422 otherwise); stored configs written before stay readable.
- **Keycloak identity sync (REV-459)**: no database session is held during the Keycloak HTTP calls, and the
  disabled-users pagination is bounded (the tick fails instead of looping).
- **403 before 404/422 (ADR 0044)**: on the 62 migrated operations, a caller without the privilege now gets
  `403 privilege_required` before any 404/422 raised by the handler's own dependencies.
- **Shell errors (ADR 0044)**: one typed RFC 7807 parser and one formatter for every API error message.
- **Backup from installation (O02, #273)**: a fresh instance (no successful backup yet) runs its first
  backup at startup instead of waiting for `BACKUP_HOUR`; a failed first backup alerts the webhook the same day.
- **Dependency engine (REV-501, REV-502, REV-504)**: the tenant dependency graph is cached until an item,
  collection or config changes (20 000 configs: 0.66 s → 0.01 s); a group grant applied to a dependency expires
  with the root item's share to that group; applying fixes refreshes item lists, impact and publish checks.
- **Publish check (REV-500, REV-508)**: `GET /v1/items/{id}/dependencies?audience=anonymous` simulates the
  anonymous audience before publishing; the publish dialog lists the other dependencies (datasets, transitive)
  an anonymous visitor could not read. Re-saving an item's or a collection's sharing keeps each share's expiry.
- **Node 26** is now the declared minimum (`engines.node`), aligned with CI, Dockerfiles and the READMEs (#294).

- Shell: deck.gl and 3D Tiles are loaded only when a map has a `deck` or `tiles3d` layer; 2D maps no longer download them (SHELL-01).
- Shell: per-chunk bundle budgets and a 5 % initial-load margin now fail CI; initial load is about 607 KB for a 640 KB threshold (SHELL-02, t03-006).
- Shell: destination chunks are preloaded on hover/focus of an item card (SHELL-03).
- Shell: data widgets and the catalogue keep previous results while refetching (no spinner after first load); a widget no longer re-renders when another data source changes (SHELL-04/06).
- Shell: static-export and desktop clients share a single `unsupported` fallback (SHELL-08); `shell/src/ui/{button,card,input}.tsx` removed; SDK example widgets no longer ship in production bundles (SHELL-12/13).
- Core: every built-in widget's props have a JSON Schema, published under `x-widgetProps` in `GET /v1/schemas/app-config` and in OpenAPI; mistyped props are rejected on write (422); unknown keys are rejected too since the 1.0 contract (see Breaking changes, SHELL-10).
- **Navigation** (UX): four spaces (Home/Catalog, Create, Data, Administration); Activity (formerly
  Tasks) is an Administration entry. `/bookmarks`, `/reports` and `/tasks` redirect to `/?tab=views`,
  `/?tab=reports` and `/activity`. "New" offers Map, App, Data, Pipeline; apps, dashboards and sites are
  shown as "App" (`type` accepts a comma-separated list).
- **Visual query is the visual mode of the pipeline editor** (UX): `/datasets/visual-query/*` redirects to
  `/pipelines/*/visual`.
- **Breaking (D13, UX):** the app map widget references a map item (`props.mapItemId`). Migration 0251
  converts inline map settings into map items (sharing copied, previous config kept in history); inline
  settings are still read but no longer authored. Deleting a map referenced by an app returns 409.
- **OGC API Features responses tightened to the official test suite** (GEO-01): an invalid query parameter
  on `GET /v1/collections/{id}/items[/{fid}]` is a 400 (was 422); `Content-Crs` is always sent (CRS84 by
  default); a single feature carries `self` and `collection` links; `GET /v1/collections` returns the same
  `extent`/`crs`/`storageCrs` as `GET /v1/collections/{id}` (one extent query per page); the `limit`
  parameter documents its maximum (1000); Tiles routes have OGC operationIds (`collection.vector.getTile`…).
- **`scripts/upgrade.sh` hardens the Keycloak realm** (SEC-05/SEC-08): after the stack is up, it applies
  `sslRequired=external`, the password policy, the admin OTP flow and the `geostudio-identity-sync` client
  (with the `kc-admin-api` scope Keycloak 26.8 requires), and grants the `geostudio-admin` role (OTP
  required) to the subjects of `CORE_ADMIN_SUBS`: those admins must enrol an OTP at their next login.
  It now needs `jq` on the host. An upgrade from v0.2/v0.3 therefore no longer leaves the realm
  unhardened; any failed realm step fails the upgrade (rerun the same command).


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

- **Capability tokens and sign-out (REV-440, REV-442)**: the admin-tools launch token is POSTed as a form field (`POST /v1/admin-tools/session/{tool}`, 303) instead of riding in the URL; collection (public submit) tokens now expire after at most 90 days (was 365); signing out also forgets the recent-items list.

- **Outbound ports filtered (REV-437)**: every SSRF egress guard now only reaches ports 80 and 443
  (`CORE_EGRESS_ALLOWED_PORTS`; the D7b private LLM endpoint keeps its explicit port), and an instance-wide
  host allowlist (`CORE_EGRESS_ALLOWLIST`, empty by default) applies on top of each domain's own allowlist.
- **Row-level security on platform tables, forced on collections (S08, REV-455)**: migration `0330` enables RLS with a `tenant_isolation` policy on every core table carrying `tenant_id`, and sets `FORCE ROW LEVEL SECURITY` on every collection table (also on new ones), so the runtime role no longer bypasses collection RLS outside `rls_scope`; without `app.tenant_id` the policy falls back to the instance tenant (`default`, ADR 0037: one instance per organisation).
- `app_bump_tile_version()` (`SECURITY DEFINER`) runs with `search_path = pg_catalog, pg_temp` (migration
  0311): the runtime role could shadow an operator in `public` and run it as the migrator (#274).
- One instance = one tenant (ADR 0037) is now guarded by tests and stated in the deployment guides (#277).
- **Anonymous dynamic client registration closed by default (S04, REV-415)**: MCP clients can no longer self-register on Keycloak unless the operator lists redirect hosts in `KEYCLOAK_MCP_DCR_TRUSTED_HOSTS`; `install.sh`/`upgrade.sh` realign the policy on existing instances. Register MCP clients manually or with an initial access token (`deploy/keycloak/README.md`).
- **Keycloak clients and tokens (S03, REV-421)**: exact redirect URIs (`https://HOST/`, no wildcard), password grant off on the application realm's `admin-cli`, refresh tokens rotated and single-use (a replayed one revokes the client session), offline sessions capped at 60 days, no full-scope clients, unused optional scopes removed from `geostudio-shell`; `install.sh`/`upgrade.sh` apply it to existing instances.
- Copilot per-surface authorization table (ADR 0043 § 2 bis) now carries the server tools of each surface and
  is replayed by an exhaustive abuse matrix in CI; the LLM can no longer relay the core-only `confirmWrite`
  and `openCreatedItem` operations to the shell.
- Chart widgets: the advanced ECharts JSON no longer merges `__proto__`, `constructor` or `prototype` keys
  (REV-431).

- **Anonymous read leaks closed** (DEPS): a map with `is_public` set but not published, a raster (its info, its
  COG download `GET /v1/raster/{id}/cog` and its listing in the STAC collection `geostudio-rasters`), a terrain3d,
  a tileset3d and a map icon were readable by anonymous visitors.
- Revoked the test `age` key whose private part is readable in the public git history
  (`backup.sh` refuses its recipient; see `SECURITY.md`). gitleaks now scans the full history.
- Removed Martin (connected as table owner: bypassed row-level security and field masking).
- Rate limiting is keyed on the verified user, never on the raw `Authorization` header;
  JWKS refetches are bounded (cooldown, backoff, short timeout).
- Trivy blocks a release on fixable critical vulnerabilities; `/.well-known/security.txt` added.
- MCP write tools require the `mcp:write` OAuth scope (realm, installer and copilot updated).
- New accounts get the Reader role by default (`CORE_DEFAULT_ROLE`, default `reader`).
- Separate Postgres roles (SEC-02): `geostudio_app` (runtime through PgBouncer: DML on platform tables,
  owner of collection tables, neither superuser nor `BYPASSRLS`, cannot disable or drop the `audit_log`
  guard trigger), `geostudio_migrator`
  (owner of the platform tables; used only by `alembic upgrade` and the procrastinate schema at startup,
  then removed from the environment of `core`, `worker`, `etl-worker` and pipeline subprocesses),
  `geostudio_cdc` (logical replication) and `geostudio_monitor` (`postgres-exporter`).
- Keycloak data on a dedicated database and role (OPS-15).
- Hardened realm (SEC-08), re-applied by `install.sh` and `upgrade.sh`: `sslRequired=external`, password
  policy (12 characters, upper and lower case, digit, not the username or e-mail, last 3 refused), ROPC
  off on `geostudio-shell`, OTP required for the `geostudio-admin` role (granted to `CORE_ADMIN_SUBS`).
- Disabled accounts (SEC-05) are refused at every entry point, including the admin tools gateway, queued
  data exports and queued appends to a collection.
- Alert `messageTemplate` (REV-444): any authenticated account could make `str.format` allocate hundreds of
  MB (`{value:>300000000}`) or read attributes (`{x.__class__}`) at validation, and the worker at
  rendering. Only known simple field names are substituted; format specs, conversions, attributes,
  indexes and unknown fields are refused (422 at write time, clean failure for an older template).
- Decompression bombs (REV-450): KMZ and XLSX files (including `POST /v1/uploads/inspect`, synchronous in
  the API) were decompressed without bound. Archives with more than 10,000 members, more than 2 GiB
  uncompressed or a ratio above 200 beyond 16 MiB are refused before extraction.
- Threat model (STRIDE) and OWASP ASVS 5.0 level 2 matrix (`docs/securite/`), self-assessed; residual
  risks REV-414 to REV-463.

### Breaking changes

- **Operations change: OGC read services on by default** (GEO-11, ADR 0033): `CORE_OWS_ENABLED` and
  `CORE_OWS_WMS_ENABLED` now default to `true` (Settings, compose, Helm): WFS, OGC API Tiles, WMS and WMTS
  routes are mounted, anonymous-reachable for public collections with `owsEnabled`. Collections stay
  unpublished by default (`owsEnabled=false`). Set both to `false` to restore the previous behaviour.
  A `.env` copied from an older `.env.example` still pins `CORE_OWS_ENABLED=false` (and possibly
  `CORE_OWS_WMS_ENABLED=false`): remove those lines to get the new default. Being on by default, these
  routes are no longer `x-experimental` in the published contract and enter the 1.0 freeze (ADR 0030).

- **`POST /v1/collections/empty` validates its body** (found by the DAST of `stack-smoke`): `srid` must be
  within the PostGIS range 1..998999; column names must be unique (case-insensitive), without control
  characters, at most 63 bytes, and `ID`/`TENANT_ID`/`GEOM` are reserved whatever the case; a NUL in `title` is
  refused. Each refusal is a 422 (was a 500 for the cases that broke the DDL).
- **`/v1/conformance` no longer announces** `cql2/advanced-comparison-operators` nor
  `cql2/temporal-functions` (no official test, GEO-01). STAC: an invalid `limit` is now a 400 (was 422) and
  `datetime` requires an RFC 3339 instant with a time zone (bare dates are refused).
- **Built-in widget props are now closed**: unknown keys are rejected on write (422); 0.2 documents are cleaned on read (dead prop keys dropped by the 1→2 migrator) (SHELL-10, GEO-04).
- **Extension widget props are now closed on their manifest** (D6, SHELL-10): in an app, a prop key the extension
  manifest does not declare, or a value of the wrong type, is rejected on write (422); an extension whose manifest
  has `props: []` only accepts empty props. Existing apps are still read (with warnings), but a manifest `PATCH`
  that removes or retypes a prop makes the apps using it impossible to save again until they are fixed. The
  manifest itself is checked too: a prop `default` must match its `type`, and two props cannot share a `name` (422).
- **Stability levels in the REST contract** (ADR 0030): `/v1/extensions*` (SDK preview) and `/v1/routing/*` are
  now published as `x-experimental` / `x-stability-level: alpha`, outside the 1.0 freeze (the criterion is also applied to
  every router behind a switch that is off by default; **to be validated by Tanguy** for copilot and extensions).
- **`POST /v1/items/{id}/sharing/propagate` removed** (DEPS, D13b; never part of a tagged release), with the "Also share the maps and data
  it uses" checkbox and the unshared-source warning of the sharing form. Use
  `GET /v1/items/{id}/dependencies` then `POST /v1/items/{id}/dependencies/fixes`: after saving a share,
  the form now suggests sharing the dependencies the new audience cannot read (group shares pre-checked,
  any widening to all users, anonymous visitors or a broader audience left unchecked).
- **Extensions require `integrity`** (SEC-09, partial): the SRI hash is mandatory at registration and can no longer be
  removed by `PATCH`; an extension registered without SRI before v0.4 keeps loading but cannot be re-enabled until
  an `integrity` is set (422 `extension_integrity_required`). The digest length must match its algorithm
  (sha256 = 32 bytes, sha384 = 48, sha512 = 64): a truncated value such as `sha384-abc` is refused, since
  a browser would silently ignore it; unpadded base64 is refused (`=` padding expected). A legacy
  extension whose stored SRI has an invalid length cannot be re-enabled either, nor can its `moduleUrl`
  be changed without a valid `integrity`. The iframe sandbox is planned for v0.6.
  **Migrating a legacy extension**: compute the hash of the exact module file served at `moduleUrl`,
  `printf 'sha384-%s\n' "$(curl -fsSL <moduleUrl> | openssl dgst -sha384 -binary | openssl base64 -A)"`,
  then set it with `PATCH /v1/extensions/{id}` and body `{"integrity": "sha384-…"}`, or from
  Administration → Extensions → Modifier (add the `integrity` key to the JSON manifest). Re-enable the
  extension afterwards. Recompute the hash at every new release of the module.
- **Extensions run in a sandboxed iframe by default** (D6, SEC-09): existing extensions are migrated to `sandbox`
  (migration 0282). In-DOM execution (`isolation: "trusted"`) requires the module origin in the operator setting
  `CORE_EXTENSIONS_TRUSTED_ORIGINS` (comma-separated https origins, empty by default); otherwise registration and
  `PATCH` return 422 `extension_trusted_origin_not_allowed`. `GET /v1/extensions` returns the effective mode:
  removing an origin from the setting downgrades its extensions to `sandbox` immediately.
  The shell's `script-src` now only admits the origins of **trusted** extensions; sandboxed ones only widen the
  CSP of `/sandbox/`. `CORE_EXTENSIONS_TRUSTED_ORIGINS` and `PUBLIC_BASE_URL` are now also read by the
  `worker` (it renders that CSP): set them identically for `core` and `worker` in custom deployments.
- **Least-privilege database roles** (SEC-02): the core no longer connects as the superuser `gis`.
  Five new secrets in `.env` — `PG_APP_PASSWORD`, `PG_MIGRATOR_PASSWORD`, `PG_CDC_PASSWORD`,
  `PG_MONITOR_PASSWORD`, `KC_DB_PASSWORD` (alphanumeric) — plus `CORE_IDENTITY_SYNC_CLIENT_SECRET`, generated
  by `scripts/install.sh` and `scripts/upgrade.sh`. A new one-shot `db-init` service creates the roles and
  hands over table ownership of an existing instance. Helm (external Postgres): create the roles yourself,
  `DATABASE_URL` must use `geostudio_app` and `CORE_MIGRATION_DATABASE_URL` the migrator (runbook
  `docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md`).
- **Keycloak moves to its own database** (OPS-15): `scripts/keycloak-move-db.sh`, run by `install.sh` and
  `upgrade.sh` when `keycloak-db-check` finds Keycloak data in the `gis` database, exports them and
  imports them into the `keycloak` database (role `keycloak`). Backups and restores include it.
- **`geostudio-realm.json` no longer ships the demo accounts** `alice`/`bob`: they live in
  `deploy/keycloak/geostudio-users-0.json`, imported in development only.
- **ROPC (password grant) is off on `geostudio-shell`**: scripts that took a token with
  `grant_type=password` on this client must use the browser flow or their own client. Test and audit
  stacks get a dedicated `geostudio-e2e` client from `scripts/audit/seed-personas.sh`; the shipped realm
  never contains it.
- **Registering an existing table as a collection** requires it to be owned by `geostudio_app`
  (`ALTER TABLE public.<t> OWNER TO geostudio_app;` as superuser).
- **Downgrading migration 0230 is refused while accounts are disabled** (it would re-enable them), unless
  `GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE` is set.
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

- **Workers start through `python -m scripts.run_worker`** (OPS-14; same options as `procrastinate worker`).
  Compose and Helm are updated. A custom deployment overriding the worker command must switch to it: the
  liveness probe now reads a local heartbeat file written by `scripts.run_worker` and fails otherwise.

### Removed (breaking) — pipeline operations (v0.6-J)

- **11 pipeline operations removed** (DATA-08): `writer.trello`, `writer.sns`, `writer.kinesis`,
  `reader.kinesis`, `writer.servicebus`, `writer.azurequeue`, `reader.azurequeue`, `reader.cloudfile`,
  `transform.mcpCall`, `reader.arcgisonline`, `reader.connector.googlesheets`. None could be
  replayed against the real service in CI. These 11 plus the 5 already removed above are refused on
  save and on run, with the suggested replacement; stored pipelines stay readable.
  `reader.connector.blob` now reads `s3://` only.
  Secret kinds `oauth2_client`, `azure_blob_credentials`, `gcs_credentials` can no longer be created
  (existing ones stay readable; `snowflake_dsn`, `bigquery_dsn` and `databricks_dsn` are covered above).
  A scheduled pipeline that still contains a removed operation fails at every tick until it is fixed.

### Changed — pipeline operations (v0.6-J)

- **No experimental pipeline operation left** (DATA P6): the operations that used to sit behind
  `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED` graduated after replay against real services in CI
  (`connectors-real` workflow): geocode, route, isochrone, blob (S3), SQL Server, Oracle, MongoDB, RabbitMQ,
  email, FTPS, WMS, WCS, WFS, imageFetch, webMapTiler. The flag and the `experimental` /
  `experimentalOpsEnabled` API fields remain, with an empty set. The raw registry now counts 139 operations (150 before the removals); 108 are exposed by default, 128 with `CORE_RASTER_ENABLED`, all 139 with every flag on.
- **SMTP exemption limited to development**: sending to `localhost` or without TLS (alerts, `writer.email`, smtp secret validation) is only honoured under `CORE_ENV=development`; a production relay on `localhost` without TLS is now refused.
- Pipeline builder palette opens on **Essentials** (18 operations), full catalogue one click away.

### Added — copilot, benchmark, documentation (v0.6-J)

- Self-hosted **vLLM** copilot provider (D7b): `CORE_LLM_ALLOW_PRIVATE_ENDPOINT` (instance provider only),
  optional API key.
- **Agentic benchmark** (GEO-13): 40 end-to-end MCP tasks, scripted replay gated at 100 % in CI, live
  measurement on two providers (`agentic-bench` workflow; no live measurement published yet).
- **Documentation 1.0**: generated references (environment variables, pipeline operations, CEL, MCP
  catalogue), versioned MkDocs site (FR/EN), README/getting started/deployment/upgrade in English,
  GOVERNANCE, SUPPORT (no support commitment, D11), DCO for external pull requests (D12), `make test`
  and a dev container.

### Added — product (v0.6-K)

- **IGN reference layers** (SEC-19, UX-16): cadastral parcels and administrative boundaries (Géoplateforme
  WMTS) and the Plan IGN vector style in the basemap gallery; ADMIN EXPRESS communes of a département
  loadable as a collection from the Data space (`POST /v1/referentiels/communes`, own rate-limit budget,
  hidden and refused with 409 when external basemaps are disabled).
- **SLD import** (UX-24): `POST /v1/styles/sld/import` turns an SLD 1.0/1.1 style (exported by QGIS, for
  instance) into the declarative symbology of a layer. Importing a QGIS project (`.qgs`) is not supported.
- **GeoParquet and FlatGeobuf export** (GEO-09): `parquet` and `fgb` formats on collection, harvested-layer
  and asynchronous exports, and on the MCP `export_collection` tool.
- **Outbound webhook events** (GEO-22): `item.deleted`, `item.published`, `feature.changed`,
  `alert.fired`, delivered only to webhooks whose creator can read the object (active account,
  `can()` at emission and again at delivery: an event the creator can no longer read is dropped with
  status `forbidden`, never retried; a geo-limited creator gets no `feature.changed` for that table).
  Known limit: bulk writes (append import, `writer.collection`) emit no `feature.changed`.
- **MCP tools for agents** (GEO-15/16): `create_feature`, `update_feature` (see below), `create_collection`,
  `export_collection` (job id, no presigned link), `search_stac` and `render_map` (PNG of a map; a layer the
  caller cannot read is skipped and listed in `skippedLayers`). No `delete_feature` in 1.0.
- **MCP tools `create_feature` / `update_feature`** (GEO-15, scope `mcp:write`): same checks as
  `POST`/`PUT /collections/{id}/items`; `update_feature` requires `expectedEtag` (`*` = explicit overwrite).
- **Streamed copilot turn** (GEO-19): `POST /v1/copilot/turn/stream` (server-sent events) shows each step
  (tool call, result) before the answer; on disconnect the turn is cancelled, usage and audit are still
  written. Token-by-token streaming is not provided.
- **`@geostudio/sdk` package** (GEO-21): TypeScript types of the extension widget DOM contract v1, built and
  checked in CI (`npm pack --dry-run`), marked `private` and **not published to npm** (publication is a
  pending owner decision).
- **Pipeline operation `transform.assert`** (DATA-12): data quality checks on a run output (`nonNullColumns`,
  `uniqueColumns`, `minRows`/`maxRows`, freshness); a failed check fails the run.
- **Dataset presentation filter** (DATA-13): `filters` on a dataset (`field=value`, `__in`, `__gte`,
  `__lte`), applied with the dataset metrics by widgets, exports, ArcGIS datasets, alerts, MCP analytics and
  harvested-layer exports. It is a presentation filter, not an access boundary (RLS, geographic limits and
  sensitive fields are).
- **Operation limits in the pipeline catalogue** (DATA-15): `GET /v1/pipelines/ops` publishes each
  operation's execution limits, shown in the node inspector before a run.
- **Phone/tablet preview in the app builder** (UX-15): the canvas can be framed at 390 px and 820 px.
- **Compliance kit** (SEC-21): `docs/conformite/` (record of processing, DPIA template, article 28 clauses,
  data flows, RGS accreditation guide).

### Changed (v0.6-K)

- **New maps default to the Plan IGN basemap** (SEC-19) when external basemaps are enabled; sovereign mode
  (`externalBasemapsEnabled=false`) keeps the blank basemap. Templates keep their demo basemap.
- **WFS, OGC API Tiles, WMS and WMTS on by default** (GEO-11, ADR 0033), publication per collection
  (`owsEnabled`, off by default): see the upgrade note below.
- **The `/embed/` CSP is set by the shell's nginx** from `GET /v1/share-links/{token}/frame-policy` (SEC-17),
  no longer by the Traefik `csp-dynamic-embed` middleware on the `shell-embed` router.
- Autonomous app export now refuses a source whose query carries a scalar attribute filter, whether a dataset filter or a widget filter. The mini-server does not apply these filters; they used to be dropped silently.
- **Static app export applies source filters at freeze time**: the attribute filters of a source (and of its
  dataset) now filter the rows frozen into the export. Before, every row was frozen.
- **Creating a feature with a sensitive property now answers 422** (`unknown_property`) for an editor without
  `data.view_sensitive` who does not own the collection (`POST /collections/{id}/items`). It used to be
  accepted and written. API clients and offline queues built before the upgrade fail until they stop sending
  the field; the collection kit is not affected (computed per reader).

### Security (v0.6-K)

- **Allowed origins per embed link** (SEC-17, migration 0310): `allowedOrigins` on a share link becomes the
  `frame-ancestors` of its `/embed/` page (always enforced, even in report-only CSP mode); visible to the
  link's author only, never in the anonymous `GET /v1/share-links/{token}` response.
- **Copilot provider disclosure** (SEC-22): `GET /v1/me` exposes `copilotProviderHost` (tenant override,
  else instance provider) and the copilot shows where messages are sent.
- **Webhooks filtered by their creator's read right** (P5): see GEO-22 above; `alert.fired` carries no
  measured value.
- **Existing webhooks are now filtered too**: `item.created`, `item.updated`, `pipeline.run.finished` and
  `submission.pending` are dropped (`forbidden`) when the webhook's creator can no longer read the object,
  not only the four new events.
- **Costly MCP tools share the budget of their REST route** (P6): `create_collection` (`collections_empty`),
  `export_collection` (`jobs`) and `render_map` (`ogc-read`), same caller key, shared counter with the
  Postgres limiter backend.

### Changed (v0.6-L)

- **Default request-body cap of 32 MiB** on `/v1` writes (413 `request too large`, CORE-10); route-specific
  caps (all smaller) still apply first. Large files go through presigned S3 uploads, never the API body.
- **Worker liveness no longer queries the database** (OPS-14): the probe reads a heartbeat file refreshed
  every 10 s by the worker process, so a database outage no longer restarts every worker.
- **Third-party images are pinned by digest** (OPS-18): the nine third-party images of `docker-compose.yml`,
  the production overlay, the Tailscale ingress, the PITR image and the Helm chart; a test refuses a tag
  without digest. Dependabot groups `uv` updates weekly and no longer scans the frozen desktop sidecar.
- **Imports are read from the worker's disk in a stream** (DATA-17): the uploaded object is copied to a
  temporary file in 1 MiB blocks (bounded by the declared size) instead of being loaded in memory;
  `POST /v1/uploads/inspect` also works on a temporary file.
- **Lake compaction trashes merged files** (DATA-10): merged CDC files move to `cdc-trash/` and are deleted
  one hour later (`TRASH_GRACE_SECONDS = 3600`), so a reader that listed a partition before the merge no
  longer fails; a reader that still hits a vanished file retries once (aggregate, profile, SQL sandbox,
  snapshot, pipeline reader).
- **Orphan working directories are swept at startup** (API, `worker`, `etl-worker`): `ingest-*`, `inspect-*`
  and other temporary directories left by a killed process older than 24 h (or the pipeline run timeout) are
  removed.
- The synchronous job-queue pool is closed at API shutdown and in the child of an isolated pipeline run
  (`close_sync_pool`), and there is one pool per base URL.
- OpenAPI title is `GeoStudio API` (was `Builder Service`).
- Shell: every native form control (`<input>`, `<select>`, `<textarea>`) now goes through the UI kit
  (`Input`, `NativeSelect`, `Textarea`, `Checkbox`, `Slider`, `ColorField`, `FileInput`, `Radio`); sliders
  and checkboxes are Radix controls (keyboard: arrows, PageUp/PageDown, Home/End). A guard refuses new raw
  controls (`RAW_CONTROL_EXCEPTIONS` is empty).
- Shell: item thumbnails and image/gallery widgets load lazily; the raster and 3D-terrain upload buttons
  share one component.

### Fixed (v0.6-L)

- The kit `Radio` gave the same DOM id to radios sharing a value: clicking the label of one group could
  change another group's choice (e.g. the notification preference). Ids are now unique (`useId`).
- The `core` image did not ship `refresh_csp_dynamic_conf`, which the worker runs.
- A pipeline run no longer fails when a lake file is compacted away between listing and reading.
- Desktop sidecar: a join with `withCollectionId` (no core database there) now fails with a readable error instead of an internal one.

### Internal (v0.6-L)

- `create_app` is split into `app/bootstrap/` (middleware, OpenAPI, wiring); the route table is unchanged.
- One door to the job queue: `app.jobs.enqueue()` / `enqueue_after_commit()` (3 attempts, 503 or best
  effort); an AST test refuses any other `.defer()`.
- One clock: `app.clock` (`utcnow`, `naive_utcnow`); no local copy remains.
- mypy baseline down to 76 errors (ratchet: a stale baseline fails); `app/items`, `app/sharing`,
  `app/clock` and `app/jobs/enqueue` are checked with `--strict`; `app/pipelines` has no frozen error.
- The core suite runs on the shipped defaults (no permissive environment); permissiveness is an explicit
  fixture; a test boots the app with production defaults.
- SPDX headers are checked by a pre-commit hook and `test_license_headers.py`.
- Nightly mutation testing (`mutmut`) on five security modules; floors start at 0 (0.5 for
  `egress_guard`) until the first real nightly run.
- Shell: React Query keys through the `qk` factory (147 local literals remain, ratcheted), the form widget is
  split into modules, 19 files over 600 lines are frozen by a ratchet, E2E specs are type-checked
  (`npm run typecheck:e2e`) and mocks go through `fulfillTyped` against the generated OpenAPI.
- `CLAUDE.md` is shortened: the delivered-work log moved to `docs/superpowers/livre.md` (size guard
  `--entries`); feature-inventory domains are canonical; README screenshots are reproducible
  (`GS_SCREENSHOTS=1`).
- ADR 0036 (proposed): rebasing the Alembic chain on the v0.2.0 schema is postponed after 1.0; the v0.2.0
  snapshot (`core/alembic/baseline/`, revision 0163) is proven identical to the chain but not wired in.

### Upgrade notes

- **`/embed/` now depends on the core on every load** (SEC-17): the shell's nginx calls
  `GET /v1/share-links/{token}/frame-policy` (`auth_request`) before serving the page. **Upgrade the core
  BEFORE the shell**: a shell updated first, or one that cannot reach the core, answers 500 on every
  `/embed/` page. The shell reaches the core through `SHELL_CORE_INTERNAL_URL` (default: the compose
  `core` service); set it when the core is renamed, in a custom topology, or with a Helm `clusterDomain`
  other than `cluster.local`.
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

- **`.env.example` no longer sets `CORE_CSP_MODE`** (it was `report-only`, which overrode the `enforce`
  default of `docker-compose.prod.yml`: a standard production install served its CSP as report-only).
  New installs get `enforce` in production. **Existing instances** keep the line copied into their `.env`:
  remove it to switch to `enforce` (check the browser console for CSP violations first), or keep it on
  purpose as a rollback.
- The `worker` renders the dynamic Traefik CSP at startup (no longer only on the next 5-minute tick):
  `/sandbox/` works right after an upgrade.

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
  `code`. New code `retired_secret_kind` (HTTP 422) is returned when creating a secret of kind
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

### Removed

- Grafana rule `test-alert-always-firing`; workflow `desktop-etl-spike` (desktop-etl frozen, its
  remaining workflows are manual dispatch only).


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
  `docs/archive/v0/revue/2026-10-04-rapport-rejeu-stack-reelle.md`).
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
  `docs/archive/v0/superpowers/specs/2026-09-20-vague2-transformers-duckdb-design.md`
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

[Unreleased]: https://github.com/tlenenao/geostudio/compare/v0.6.4...HEAD
[0.6.4]: https://github.com/tlenenao/geostudio/releases/tag/v0.6.4
[0.6.3]: https://github.com/tlenenao/geostudio/releases/tag/v0.6.3
[0.6.2]: https://github.com/tlenenao/geostudio/releases/tag/v0.6.2
[0.6.1]: https://github.com/tlenenao/geostudio/releases/tag/v0.6.1
[0.6.0]: https://github.com/tlenenao/geostudio/releases/tag/v0.6.0
[0.2.0]: https://github.com/tlenenao/geostudio/releases/tag/v0.2.0
[0.1.0]: https://github.com/tlenenao/geostudio/releases/tag/v0.1.0

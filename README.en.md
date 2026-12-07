# GeoStudio

[Français](README.md)

**An open-source platform for geospatial applications**: catalogue your data,
build maps, build apps/dashboards/sites **without code**, and automate their
updates. The core is designed to be driven by an AI agent (native MCP server)
as much as by a human.

[![License](https://img.shields.io/badge/licence-Apache--2.0-blue.svg)](LICENSE)
[![CI](https://github.com/tlenenao/geostudio/actions/workflows/ci.yml/badge.svg)](https://github.com/tlenenao/geostudio/actions/workflows/ci.yml)
[![Version](https://img.shields.io/github/v/release/tlenenao/geostudio)](https://github.com/tlenenao/geostudio/releases)

---

## What GeoStudio does

Each point below describes a shipped capability, not a roadmap intention. The
actual state of each feature (measured health, proof in the code) is in the
generated report
[`docs/revue/bilan-fonctionnalites.md`](docs/revue/bilan-fonctionnalites.md) (in
French). Counts (pipeline operations, import formats, MCP tools) are deliberately
not frozen here: the source is the instance itself (`GET /v1/pipelines/ops`) or
the guides below.

- **Catalogue and share** your data and what you produce from it: hybrid
  search (full text + semantic), filters by type/scope, sharing by group or
  anonymous publication on a public site with its own URL, fine-grained
  permissions computed per item (read/write/delete/share).
- **Map without code**: vector layers (tiles served by the core) or external
  GeoJSON, declarative symbology (categorical, continuous, classed —
  quantile/equal interval/Jenks), data-driven outlines and icons, multi-field
  labels, click popups with a Markdown template and attachments, 3D terrain and
  hosted 3D tiles.
- **Build apps, dashboards and sites** in a no-code builder: responsive
  multi-breakpoint grid, about thirty widgets (map, form generated from a
  schema, table, chart, KPI, filter, cross-filter…), composed action bus, typed
  variables, themes, undo/redo, export as a Static/Connected/Standalone bundle.
- **Import and manage your data**: GeoJSON, CSV, GeoPackage, zipped Shapefile,
  KML, XLSX, GeoParquet… dropped into the app become a PostGIS collection with
  automatic multi-tenant RLS; an existing table can also be registered as a
  collection; forms with attachments (photos, documents) per entity.
- **Automate without code**: graph-based ETL pipelines (REST/Postgres/BigQuery/
  MSSQL/Oracle/object readers, spatial and tabular transformations — a catalogue
  of DuckDB/Shapely operations, writers), run on demand or on a schedule (cron),
  threshold alerts notified by email/webhook on state change, scheduled PDF
  reports of a saved view, in-app notification bell.
- **Analyse**: aggregations (grouping, nine measures including median and
  percentile, spatial/temporal filters) on collections or on a live harvested
  ArcGIS service, a visual query assistant (Filter → Join → Summarise) to build
  a new dataset without SQL, and a sandboxed read-only SQL Lab for analyst users.
- **Federate external sources**: harvest STAC, ArcGIS Feature Service,
  WMS/WMTS/WFS, CSW and CKAN (layers can be added straight to a map); expose
  your own catalogue through a native STAC API and a DCAT-AP export, for
  interoperability with other data infrastructures.
- **Be driven by an AI agent**: an authenticated MCP server (OAuth 2.1 + PKCE)
  exposing the catalogue, sharing, analytics and item creation to an external
  agent ([MCP guide](docs/guides/mcp.md), in French), and a copilot built into
  the builder that orchestrates the same tools live to edit an app while you
  watch.

## Overview

There are no frozen screenshots in this repository (they age faster than the
code): discover the interface by starting the local stack below, then the demo
seed, which creates a map, an app and a dashboard ready to open. A read-only demo
mode exists (`CORE_READ_ONLY_MODE=true`) to show an instance without risking
writes; see the variable in `.env.example`.

## Try it in five minutes

Prerequisites: Docker 24+. To contribute: Node 26 and [uv](https://docs.astral.sh/uv/) (see `CONTRIBUTING.md`).

```bash
./scripts/bootstrap-env.sh
docker compose up -d
```

`bootstrap-env.sh` generates `.env` with strong secrets (no-op if `.env` already
exists). `docker compose up -d` uses the published ghcr.io images (nothing is
compiled) and applies migrations automatically. `bootstrap-env.sh` also
generates `CORE_SECRETS_MASTER_KEY` (the AES-GCM key of the core's secret vault):
without it, the core refuses to start.

| Service | URL |
|---|---|
| Shell (front end) | http://localhost:8300 |
| Core (API) | http://localhost:8200 |
| Keycloak | http://localhost:8180 |
| MinIO console | http://localhost:9001 |

The shell (`:8300`) calls the core (`:8200`) on another origin: the core allows
that exact origin (`CORE_CORS_ALLOWED_ORIGINS`, default `http://localhost:8300`).
To open the shell under another host name (`127.0.0.1`, the workstation IP), add
that origin to the variable in `.env`. The API is browsable at http://localhost:8200/docs.

By default, the authentication mode is `mock` (`mockuser` is promoted to
administrator on the first request, no network access to Keycloak needed). To
load demo data (editable public collections, plus a map, an app and a dashboard
on the `incidents` collection when it exists — useful to explore without
importing your own data):

```bash
docker compose exec core python -m scripts.seed_demo
```

Guided first steps: [`docs/guides/demarrage.en.md`](docs/guides/demarrage.en.md).

## Deploy

Published images (no build on the host), `GEOSTUDIO_VERSION` always explicit:
guided installer `scripts/install.sh` with three network entry modes to choose
from (DNS + Let's Encrypt, behind an existing reverse proxy, or an optional
Tailscale Funnel tunnel), encrypted backups on by default, Proxmox, Oracle Cloud
arm64, Helm chart — everything is in
[`docs/guides/deploiement.en.md`](docs/guides/deploiement.en.md). Image
signatures are verified with cosign ([supply chain](docs/supply-chain.md), in
French). For development, see [`CONTRIBUTING.md`](CONTRIBUTING.md). For an
already deployed Keycloak instance, see
[`deploy/keycloak/README.md`](deploy/keycloak/README.md) and the runbooks under
[`docs/runbooks/`](docs/runbooks/) (in French) — including the
[version upgrade](docs/runbooks/2026-10-17-montee-de-version.md)
(backup, `GEOSTUDIO_VERSION`, verification, rollback).

**Deployment model**: one dedicated instance per organisation (no shared hosting
in 1.0), see [`SECURITY.md`](SECURITY.md).

## Architecture in brief

A **React shell** (TypeScript, Vite, MapLibre GL + deck.gl, ECharts) talks
exclusively to a **Python/FastAPI core** (modular monolith) through a single
client-side interface (`ItemClient`); the core exposes the same logic over REST,
the OGC Features API, and MCP tools for an agent — never duplicated logic between
these three surfaces. Business data lives in PostGIS with per-tenant RLS; files
in S3 (MinIO in dev); asynchronous jobs (ingestion, pipelines, exports, alerts,
reports) run on a Postgres queue (`procrastinate`, no separate broker); Postgres
logical replication feeds a GeoParquet lakehouse for analytics.

```
                     ┌──────────────┐
   Navigateur ──────▶│    shell     │  (React, builder no-code)
                     └──────┬───────┘
                            │ REST / OGC API Features / MCP
                     ┌──────▼───────┐        ┌─────────────┐
                     │     core     │───────▶│   worker    │ (jobs procrastinate)
                     │  (FastAPI)   │        │ cdc-worker  │ (CDC → GeoParquet)
                     └──┬────┬───┬──┘        └─────────────┘
                        │    │   │
             ┌──────────┘    │   └──────────┐
        ┌────▼────┐   ┌──────▼─────┐  ┌──────▼──────┐
        │ postgis  │   │   minio    │  │  keycloak   │
        │(pgbouncer)│  │   (S3)     │  │   (OIDC)    │
        └──────────┘   └────────────┘  └─────────────┘
```

The core serves vector tiles itself; TiTiler (raster/COG) is used internally,
behind Traefik. Additional services exist only behind an optional compose
profile: `export` (Playwright rendering of exports/reports), `appexport`
(building the Standalone bundle), `observability` (Grafana/Prometheus/Loki/Tempo).

## Project status

**Versions**: see the [releases](https://github.com/tlenenao/geostudio/releases)
and the [`CHANGELOG.md`](CHANGELOG.md) (Keep a Changelog format). The
`ghcr.io/tlenenao/geostudio-*` images can be pulled anonymously, are signed, and
are pinned by tag: the production compose refuses to start without
`GEOSTUDIO_VERSION`.

**What is stable**: the catalogue and sharing, the map editor and its symbology,
the app/dashboard builder and its runtime, geospatial file ingestion, OIDC
authentication, the privilege-based role model, CI (lint, types, tests, coverage,
E2E, vulnerability scan) and the tagged release. Each of these surfaces has a
test suite that covers it and is checked on every change to the repository.

**What is not yet**: image signing has not yet been verified on a real release;
replays on a real stack remain to be done. The Content-Security-Policy is
enforcing by default in production. This repository documents these gaps rather
than hiding them — see the
[feature report](docs/revue/bilan-fonctionnalites.md) and
[`docs/revue/2026-09-04-backlog.md`](docs/revue/2026-09-04-backlog.md).

This project is developed by one person assisted by Claude agents; there is no
team and no commercial support behind this repository today.

## Going further

| Document | Role |
|---|---|
| [`docs/guides/`](docs/guides/) | Guides (in French unless noted): getting started, import and map, no-code apps, pipelines, administration and roles, MCP, deployment, [webhook signing](docs/guides/webhooks-signature.md) |
| [`docs/revue/bilan-fonctionnalites.md`](docs/revue/bilan-fonctionnalites.md) | Generated report of features and their health |
| [`docs/supply-chain.md`](docs/supply-chain.md) | Signatures, SBOM, licences: guarantees and verification |
| [`docs/vision/2026-07-04-feuille-de-route-geostudio.md`](docs/vision/2026-07-04-feuille-de-route-geostudio.md) | The roadmap and product decisions |
| [`docs/`](docs/) | Dated specs, plans and reviews for each workstream |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Running tests, commit convention, pull request process |
| [`SECURITY.md`](SECURITY.md) | Vulnerability reporting policy and channel |
| [`docs/adr/`](docs/adr/) | Architecture Decision Records — architecture decisions that durably constrain the code |
| [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) | Project code of conduct |
| [`CHANGELOG.md`](CHANGELOG.md) | Version history |
| [`CLAUDE.md`](CLAUDE.md) | Working guide for development sessions (Claude) |

## Governance

One maintainer, AI agents under public safeguards, human PRs welcome with DCO: see
[GOVERNANCE.md](GOVERNANCE.md) and [SUPPORT.md](SUPPORT.md).

## License

[Apache-2.0](LICENSE).

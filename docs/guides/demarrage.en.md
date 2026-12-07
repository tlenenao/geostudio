# Getting started with GeoStudio

This guide takes you from an empty installation to a first visible result. It
assumes the local stack described in the [README](https://github.com/tlenenao/geostudio/blob/main/README.md) (`docker compose up -d`).

## 1. Sign in

- Locally, the authentication mode is `mock`: you are signed in as `mockuser`,
  an **administrator** from the first request (no password).
- In production, sign-in goes through Keycloak (OIDC). Accounts listed in
  `CORE_ADMIN_SUBS` become administrators; the others are created on first
  sign-in with the **Reader** role (adjustable with `CORE_DEFAULT_ROLE`:
  `reader`, `analyst` or `creator`) and promoted afterwards from
  *Administration → Users* (see [administration and roles](administration-et-roles.md)).

## 2. Load a demo instance

```bash
docker compose exec core python -m scripts.seed_demo
```

The command is idempotent. It creates two public collections ("Incidents",
"Points of interest") **and** demo objects ready to open: a styled map, an app
with a table and a map, a dashboard with a cross-filter and a pipeline. Open the
**Catalogue**: they appear there.

## 3. Find your way around

| I want to… | Where |
|---|---|
| Find an object, share it | **Catalogue** (full-text + semantic search, filters by type) |
| Import a file | **Import a file** button → [import guide](importer-et-cartographier.md) |
| Draw a map | **New → Map** |
| Build an app, a dashboard, a site | **New → App / Dashboard / Site** → [builder guide](applications-no-code.md) |
| Automate an update | **Automation → Pipelines** → [pipelines guide](pipelines.md) |
| Query in SQL (analyst) | **Analytics → SQL Lab** |
| Manage users, roles, collections | **Administration** |

The command palette (**Ctrl/⌘ + K**) opens any page and the contextual help; the
**Help** link in the top bar leads to these guides.

## 4. Going further

- Drive the platform from an AI agent: [MCP server](mcp.md).
- Deploy for real: [deployment](deploiement.en.md).
- A problem? `docker compose logs core` is the first reflex; the core also
  exposes `GET /health` and the API documentation at `/docs`.

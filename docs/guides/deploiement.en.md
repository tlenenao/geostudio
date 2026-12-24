# Deploying GeoStudio

Four targets, all based on the **published images** `ghcr.io/tlenenao/geostudio-*`
(no build on the host). The tag is always explicit: `GEOSTUDIO_VERSION` is
**mandatory** in `.env` (the production compose refuses to start without it;
there is no longer a fallback to `latest`).

| Target | Entry point | When |
|---|---|---|
| Docker Compose on a host | `scripts/install.sh` (guided installer) | one VM or server, the common case |
| Proxmox | [`deploy/proxmox/README.md`](https://github.com/tlenenao/geostudio/blob/main/deploy/proxmox/README.md) | VM provisioned by OpenTofu + Ansible |
| Oracle Cloud (Ampere A1, arm64, free tier) | [`deploy/oci/README.md`](https://github.com/tlenenao/geostudio/blob/main/deploy/oci/README.md) | cloud, arm64 |
| Kubernetes | [Helm runbook](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-12-deploiement-kubernetes-helm.md) (chart `deploy/helm/geostudio`) | existing cluster |

**One organisation = one instance** (one instance = one tenant, ADR 0037): every request
to an instance belongs to the `default` tenant, nothing selects another tenant. Isolation
between organisations is that of two separate deployments; serving a new organisation
means installing a new instance.

## Compose (general case)

```bash
git clone https://github.com/tlenenao/geostudio && cd geostudio
git checkout vX.Y.Z                 # the repository and the images must carry the same version
./scripts/install.sh                # generates .env and the secrets, sets GEOSTUDIO_VERSION, starts
```

The installer first asks for the **network entry mode** (`INSTALL_INGRESS`):

| Mode | For whom | What you need |
|---|---|---|
| `acme` (default) | exposed server, public DNS | a DNS record pointing to the host, ports 80/443, `INSTALL_ACME_EMAIL` |
| `proxy` | IT department with an existing reverse proxy (certificates…) | the proxy terminates TLS and forwards `Host`, `X-Forwarded-For`, `X-Forwarded-Proto: https` to `INSTALL_HTTP_BIND` (default `127.0.0.1:8080`); its IPs in `INSTALL_TRUSTED_PROXY_IPS` |
| `tailscale` | no port can be opened | a Tailscale account, `TS_AUTHKEY` (Funnel) |

It then generates the strong secrets (including the vault key), configures
Keycloak, enables the optional profiles (`raster`, `routing`, `export`,
`appexport`, `observability`, `antivirus`) and the **encrypted backups**, then writes
`COMPOSE_FILE` and `COMPOSE_PROFILES` to `.env`: a `docker compose …` without `-f`
afterwards targets the same configuration. Non-interactive variables:
`INSTALL_YES=1`, `INSTALL_INGRESS`, `INSTALL_ACME_EMAIL`, `INSTALL_HTTP_BIND`,
`INSTALL_TRUSTED_PROXY_IPS`, `INSTALL_PROFILES`, `INSTALL_SEED_DEMO`, `INSTALL_CORE_ETL_ENABLED`,
`INSTALL_LLM_PROVIDER` (`none`, `openai` = any OpenAI-compatible API, or `vllm` = self-hosted vLLM
on the private network, optional key, see the [MCP guide](mcp.md#fournisseur-llm-auto-hébergé-vllm)),
`INSTALL_LLM_API_URL`, `INSTALL_LLM_API_KEY`, `INSTALL_LLM_MODEL`,
`INSTALL_ADMIN_EMAIL`, `GEOSTUDIO_PUBLIC_HOST`, `GEOSTUDIO_S3_PUBLIC_HOST`, `GEOSTUDIO_VERSION`,
`TS_AUTHKEY` (`tailscale` mode only) and `BACKUP_S3_ENDPOINT`/`_ACCESS_KEY`/`_SECRET_KEY`/`_BUCKET`
(off-site backup, optional) — this is what the Proxmox/OCI Ansible playbook passes
(`geostudio_ingress`, `tailscale` by default for these two targets).

**Backups and alerts, with no silent bypass**:

- The installer generates an `age` key pair and only writes the public key to `.env`
  (`BACKUP_AGE_RECIPIENT`). The private key (`AGE-SECRET-KEY-…`) is **shown once** and stored
  nowhere: copy it off the machine, without it no backup can be restored. In non-interactive
  mode, keep the installer output in a vault.
- An **alert webhook** (Slack, Mattermost, ntfy…) receives the daily backup failure and the
  Grafana alerts (`observability` profile): `INSTALL_ALERT_WEBHOOK_URL`. It is **mandatory** in
  non-interactive mode; opting out requires `INSTALL_NO_ALERT_WEBHOOK=1` (a warning is shown,
  the choice is remembered in `.env`). The Ansible playbook reads it from `vault_alert_webhook_url`.

**Public submission (collection)**: proof of work is required by default
(`CORE_PUBLIC_SUBMIT_POW_DISABLED=0`, wired in the compose file and the Helm chart).
Only disable it (`1`) for tests or a closed demo: third-party clients otherwise
have to solve the challenge `GET /v1/public/submit/{token}/challenge` (see the
`CHANGELOG.md`).

**Updating an existing instance**: first read the breaking-change notes of the
[`CHANGELOG.md`](https://github.com/tlenenao/geostudio/blob/main/CHANGELOG.md) (secrets to recreate, Postgres settings, flags).

Verify the authenticity of the images before starting:
`INSTALL_VERIFY_SIGNATURES=1 ./scripts/install.sh` (requires `cosign`) — see
[the supply chain](https://github.com/tlenenao/geostudio/blob/main/docs/supply-chain.md).

## Sizing

Two presets, chosen by `GEOSTUDIO_SIZE` (single table: [`deploy/sizing/presets.env`](https://github.com/tlenenao/geostudio/blob/main/deploy/sizing/presets.env)):

| Preset | VM | postgis | core | worker (concurrency) | cdc-worker | Keycloak | MinIO | Reserved for `etl-worker` |
|---|---|---|---|---|---|---|---|---|
| `mini` (default) | 8 GB / 40 GB / 4 vCPU | 1280 MB | 1 GB | 1 GB (2) | 640 MB | 1 GB | 384 MB | 1.5 GB |
| `standard` | 16 GB / 100 GB / 8 vCPU | 3 GB | 1.5 GB | 2 GB (4) | 2 GB | 1.5 GB | 512 MB | 2.5 GB |

The ceilings cover the services started without a profile; each added profile
costs extra memory (`raster` +1 GB, `export` +1 GB, `observability` ~1.5 GB, `antivirus` ~1.5 GB,
`routing` depending on the OSM extract): in `mini`, at most one heavy profile.
The preset also sets `PG_SHARED_BUFFERS`, `PG_EFFECTIVE_CACHE_SIZE`,
`PG_MAX_SLOT_WAL_KEEP_SIZE`, `CORE_WORKER_CONCURRENCY` and the `*_CPUS`.

**Changing preset**: set `GEOSTUDIO_SIZE` to `standard` (or `mini`) in `.env`,
re-run `scripts/install.sh` (it rewrites all the preset's ceilings; non-interactive:
`GEOSTUDIO_SIZE=standard scripts/install.sh`), then `docker compose up -d`.
Re-running the installer with the same preset does not touch the ceilings: a
manual setting (`PG_MEM_LIMIT=…`) survives, but is overwritten when the preset
changes. Beyond 16 GB, first raise `PG_MEM_LIMIT` together with
`PG_SHARED_BUFFERS` (~25%) and `PG_EFFECTIVE_CACHE_SIZE`, then `WORKER_MEM_LIMIT`.

## After installation

- **Health**: `GET /health`; `docker compose ps` should show the services `healthy`.
- **Configuration validated at startup**: the core and the worker read all their
  variables once (`core/app/settings.py`) and refuse to start on a badly typed
  value (unknown boolean, negative integer…) or, outside `CORE_ENV=development`,
  on an example value `ChangezMoi…` from `.env.example`. The message names the
  variable, never its value.
- **Proprietary connectors** (SQL Server, Oracle, MongoDB, RabbitMQ and S3
  storage): their drivers are no longer in the default image (CORE-07). To use
  them, build the image with `--build-arg CORE_EXTRAS=connectors`. Without the
  driver, the run fails before any execution with a message naming the op.
  Snowflake, BigQuery, Databricks, Azure Blob, GCS, Slack and CKAN (op) have been
  removed; `reader.connector.blob` now only reads `s3://`.
- **Upgrading**: [guide](montee-de-version.en.md)
  (backup, new tag, verification, rollback).
- **Backup / restore**: [runbook](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-07-24-restauration-sauvegardes.md) (in French).
- **Operations alerts**: [on-call](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-17-astreinte-alertes.md) (in French).
- **A single core replica is supported in 1.0** (decision CORE-08). Several
  replicas work (shared limiter, locked migrations, stateless MCP) but remain an
  **unsupported preview**: proof-of-work anti-replay, SSE leases, pipeline
  checkpoints and several caches are per process. Supported HA is post-1.0;
  current state: [bounded HA runbook](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-12-haute-disponibilite-bornee.md) (in French).
- **Existing Keycloak**: [`deploy/keycloak/README.md`](https://github.com/tlenenao/geostudio/blob/main/deploy/keycloak/README.md).
- **Public demo mode** (read-only): `CORE_READ_ONLY_MODE=true`.
- **Sovereignty**: `CORE_EXTERNAL_BASEMAPS_ENABLED=false` removes third-party basemaps.

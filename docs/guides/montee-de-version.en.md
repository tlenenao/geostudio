# Upgrading

GeoStudio upgrades **from v0.2.0 at the earliest** (D14); an older version
(v0.0.x, v0.1.x) is refused by `scripts/upgrade.sh`. This guide targets a Docker
Compose instance installed by `scripts/install.sh`. For Kubernetes, see the
[Helm runbook](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-12-deploiement-kubernetes-helm.md) (in French).

An upgrade **interrupts the service** for a few tens of seconds to a few minutes:
the core applies the database migrations before serving. There is no
zero-downtime update.

## Before

1. Read the [`CHANGELOG.md`](https://github.com/tlenenao/geostudio/blob/main/CHANGELOG.md) between
   the installed version and the target: breaking changes, new environment
   variables (to copy into `.env` from `.env.example`), announced long migrations.
2. Note the installed version:

```bash
grep ^GEOSTUDIO_VERSION= .env
```

3. Have `jq` on the host: `upgrade.sh` checks for it before the backup.

## Upgrade

Run the script **from the checkout of the target version**:

```bash
git fetch --tags && git checkout vX.Y.Z
./scripts/upgrade.sh vX.Y.Z
```

The script chains:

1. a **forced backup** before any change. Exit code 75 means the local archive is
   written and the off-site upload is deferred: this is accepted. Any other error
   cancels the upgrade, nothing has changed;
2. pinning the images **by digest** (`docker-compose.digests.yml`) and a version
   guard (the first line of the file must be `# geostudio-version: vX.Y.Z`);
3. **cosign signature verification** (can be disabled with
   `GEOSTUDIO_VERIFY_SIGNATURES=0` persisted in `.env`);
4. `docker compose pull`, then `docker compose up -d --remove-orphans`;
5. waiting for the core (`GEOSTUDIO_WAIT_TRIES`, 60 tries of 5 s by default) and
   checking that migrations are at head;
6. hardening of the Keycloak realm (TLS required, password policy, admin OTP,
   sync client). At the next login, the administrators in `CORE_ADMIN_SUBS` must
   set up an OTP.

If the backup, the pinning, a signature or the `pull` fails, the script stops
after restoring `.env` and the pinned files. Exit codes: 0 upgrade verified, 1
failure, 2 usage.

Options, all environment variables except `--abandon`:

| Option | Effect |
|---|---|
| `GEOSTUDIO_ALLOW_UNPINNED=1` | version without a GitHub Release (`edge`): images pulled by tag, no digests |
| `GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS=1` | release after v0.6.0 whose pinned compose has no cosign bundle (refused otherwise: possible downgrade) |
| `GEOSTUDIO_ALLOW_DOWNGRADE=1` | allows a target version older than the installed one (refused by default: an applied migration cannot be undone) |
| `GEOSTUDIO_WAIT_TRIES` | number of 5 s tries while waiting for the core (60 by default) |
| `--abandon` | clears the marker of an interrupted upgrade, after a manual restore |

**Interrupted upgrade**: the script leaves a `.upgrade-in-progress` marker.
Re-running the same command resumes the upgrade without a new backup (the steps
are idempotent).

**Instance installed before v0.4**: same procedure, `upgrade.sh` alone. It writes
`COMPOSE_FILE` (Tailscale mode, the only mode back then) and infers
`COMPOSE_PROFILES` from `.env` and the containers. Never run a bare
`docker compose up -d`.

**Do not** run `pull && up -d` by hand: `docker-compose.digests.yml` takes
precedence over `GEOSTUDIO_VERSION`, the old images would stay in place without
an error and the realm would not be hardened.

## Verify

```bash
docker compose ps
docker compose exec core alembic current
docker compose logs --since 10m core worker | grep -iE 'error|traceback' || true
```

All services must be `healthy`, and `alembic current` must show `(head)`. Then in
the browser: sign in, catalogue, open a map and an app; the footer shows the new
version.

## If it fails

Images can be rolled back, **the database schema cannot**: the core has already
applied the target version's migrations. There is no automatic rollback after the
restart. Safe path:

1. `git checkout <old tag>`: the compose file must match the images;
2. put the old `GEOSTUDIO_VERSION` back in `.env`;
3. restore the backup taken by `upgrade.sh`
   ([restore runbook](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-07-24-restauration-sauvegardes.md), in French;
   writes made since the upgrade are lost);
4. from the upgrade checkout, clear the marker:

```bash
./scripts/upgrade.sh --abandon
```

For a return to v0.2 or v0.3, `--abandon` also drops the `keycloak` database
created by the upgrade (only if `gis` still holds the realm), otherwise the next
upgrade would start on stale accounts.

The full detail is in the
[upgrade runbook](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-17-montee-de-version.md) (in French).

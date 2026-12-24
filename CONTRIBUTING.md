# Contributing to GeoStudio

Thanks for your interest in GeoStudio! This document covers everything you
need to get a local environment running, run the test suites, and open a
pull request.

GeoStudio is developed under the Apache-2.0 license (see [`LICENSE`](LICENSE)).
By contributing, you agree that your contributions will be licensed under the
same terms.

## Prerequisites

- Docker 24+ and Docker Compose v2
- Node.js 26 (the CI version, `.github/workflows/ci.yml`; `engines` of `shell/package.json`,
  kept aligned with the workflows, images and this line by `scripts/check_versions.py`)
- Python 3.12, managed via [`uv`](https://docs.astral.sh/uv/)

## Running the project locally

```bash
./scripts/bootstrap-env.sh  # generates .env with strong random secrets
sed -i 's/^#COMPOSE_FILE=/COMPOSE_FILE=/' .env   # build GeoStudio images from source (docker-compose.build.yml)
docker compose up -d --build   # full stack (see README.md "Essayer en cinq minutes" for service URLs)
```

See the README's ["Essayer en cinq minutes"](README.md#essayer-en-cinq-minutes)
section for service URLs and how to verify the real `oidc` auth mode.

## Running the tests

One command: `make dev` installs the dependencies, starts the test PostGIS (port 5433), writes a
`.env` with strong secrets if missing and brings the stack up until every service is healthy (budget
30 minutes from a cold start, checked weekly by `contributor-cold-start`).

Quick path (the thirty-minute path of the README, `make help` lists every target): `make setup` once, `make test-db` (PostGIS on port 5433), then `make test` runs only the
tests of the modules you changed (`make test-core MOD=items`, `make test-shell` for the rest). The
full suites below are what CI runs; you do not need them locally. A ready-made dev container is in
`.devcontainer/`.

**Shell** (`shell/`, React/TypeScript):

```bash
cd shell
npm ci
npm run test    # Vitest unit tests
npm run e2e     # Playwright E2E specs (VITE_AUTH_MODE=mock, no external services needed)
npm run build   # tsc --noEmit + vite build
```

**Core** (`core/`, Python/FastAPI):

```bash
cd core
uv sync
uv run pytest        # tests marked `postgis` are skipped unless CORE_TEST_DATABASE_URL
                      # points at a disposable PostGIS (`make test-db`);
                      # CORE_REQUIRE_DB=1 (set by CI and the Makefile) fails them instead
uv run lint-imports   # enforces the module-boundary contracts in pyproject.toml
```

Local test pitfalls (`DATABASE_URL`, `--basetemp`, stale `gis_test`, missing `helm`):
see [`docs/runbooks/2026-10-19-environnement-de-test.md`](docs/runbooks/2026-10-19-environnement-de-test.md).
`test_baseline_schema` runs `pg_dump`, which must match the server's major version: set
`PG_DUMP` (e.g. `PG_DUMP="docker exec -i gs-test-db pg_dump"`); the test fails, never skips, without it.
Core tests need a PostGIS database (`CORE_TEST_DATABASE_URL`, `core_db` fixture); SQLite is no longer supported.

**Regenerate the API contract** whenever a core route or model changes (the bare command fails
with `ModuleNotFoundError: app`; use this exact invocation, the key is a throwaway test key):

```bash
cd core && PYTHONPATH=. \
  CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types   # -> src/api/generated/core-schema.d.ts
cd .. && python3 core/scripts/gen_python_client.py --write   # -> clients/python (X02)
```

Before opening a pull request, `make test` and `make lint` must be green locally; CI then runs
the full suites (`npm run test`, `npm run e2e`, `npm run build`, `uv run pytest`,
`uv run lint-imports`) and must be green before merge.

## Commit convention

This repo uses [Conventional Commits](https://www.conventionalcommits.org/):
`type(scope): summary`, imperative mood, one subject per commit. Examples
from this repo's actual history:

```
feat(shell): /admin/collections route, split Administration nav link into Extensions/Collections
fix(e2e): admin-collections delete state + edit DOM assertions (review fix)
test(e2e): admin collections lifecycle (register/edit/share/delete) + non-admin guard
docs: CLAUDE.md — SP-9 gestion des collections livré et clos
chore(api): regenerate openapi.json / core-schema.d.ts after Task 1
```

Common `type`s: `feat`, `fix`, `test`, `docs`, `chore`, `refactor`. Common
`scope`s: `shell`, `core`, `e2e`, `api`.

## Developer Certificate of Origin

Every commit in an external pull request must be signed off (DCO 1.1, <https://developercertificate.org>):

    git commit -s -m "feat(shell): …"

This adds `Signed-off-by: Your Name <you@example.org>`, certifying you wrote the change or have the right
to submit it under Apache-2.0. The `dco` CI check enforces it. See [GOVERNANCE.md](GOVERNANCE.md).

## Pull request process

1. Branch from `dev` (not `main` — `main` only receives stable, merged states).
2. Keep commits small and focused, one subject each.
3. Make sure the test commands above are green.
4. Open the PR against `dev` with a description of what changed and why.
5. Link the relevant spec/plan under `docs/superpowers/` (current) or
   `docs/archive/v0/superpowers/` (before 1.0) if the change follows one.

## Where to find context

- [`CLAUDE.md`](CLAUDE.md) — the project's working guide: architecture rules,
  frozen decisions, current state.
- [`docs/vision/`](docs/vision/) — roadmap and product vision documents.
- [`docs/guides/`](docs/guides/) and the documentation site — user and operator
  documentation.
- [`docs/adr/`](docs/adr/) — architecture decisions.

- [`docs/archive/v0/`](docs/archive/v0/README.md) — dated specs and plans before 1.0
  (historical, not authoritative).

`docs/superpowers/` holds the internal history of agent sessions (1.0 plans,
execution logs); you do not need it to contribute.

## Release freeze

Before a major release, `.github/release-freeze.json` declares a freeze (`rc`, `since`, `min_days`). While
it exists, the `release-freeze` CI job only accepts commit types `fix`, `perf`, `test`, `docs`, `ci`,
`build`, `revert`, `chore(deps…)` and `chore(release)`, refuses any new Alembic migration and any line in
`core/api-breaking-accepted.txt` (0 breaking change against the release candidate). A commit can be exempted
only by the maintainer, with a `Gel-Exception: <reason>` trailer in its body. The release workflow refuses a
major tag before `min_days` days of freeze (`scripts/release/check_freeze.py --require-elapsed`).

## Release process

Releases are manual and tag-driven — there is no automated versioning tool
(`release-please`, `changesets`, etc.) in this repo today, by explicit
choice (single human committer, cf. `docs/archive/v0/superpowers/specs/2026-07-15-sp9-
ci-publique-release-design.md`).

To cut a release:

1. Make sure `dev` is green (all CI jobs passing) and merged into `main`.
2. Bump the version everywhere to `X.Y.Z` (or `vX.Y.Z` for image tags):
   `.env.example` (`GEOSTUDIO_VERSION=vX.Y.Z`), `core/pyproject.toml` (then `uv lock`),
   `shell/package.json` (`npm version X.Y.Z --no-git-tag-version`),
   `desktop-etl/src-tauri/tauri.conf.json`, `Cargo.toml` and its `Cargo.lock` entry,
   `deploy/helm/geostudio/Chart.yaml` (`version`, `appVersion`), the `geostudio_version` of
   `deploy/{proxmox,oci}/ansible/group_vars/all.yml`; regenerate `core/openapi.json`
   (see "Regenerate the API contract" above). `python3 scripts/check_versions.py vX.Y.Z` must pass:
   CI runs it on every PR and the release workflow refuses a tag that disagrees.
3. In `CHANGELOG.md`, move the `## [Unreleased]` entries under a new
   `## [X.Y.Z] - YYYY-MM-DD` heading (create the entries if `Unreleased` was
   empty, by summarizing the commits since the previous tag; write the
   final wording by hand, not a raw commit list).
4. Commit (`chore(release): vX.Y.Z`), open the `dev` -> `main` pull request, merge it.
5. Tag the merge commit on `main` and push the tag: `git tag vX.Y.Z && git push origin vX.Y.Z`.
6. `.github/workflows/release.yml` checks the tag (versions, reachable from `main`, green CI),
   re-runs the tests, then builds and pushes the multi-arch images
   `ghcr.io/tlenenao/geostudio-*` listed in `core/scripts/check_published_images.py`, signed
   with cosign by digest (no `latest` tag is ever published).
7. Verify: `scripts/verify-images.sh vX.Y.Z` (pull + cosign signature of every image).

The release workflow only accepts strict `vX.Y.Z` tags: pre-release tags such as `v0.2.1-rc1` are refused.

If the tests fail on a tag that's already been pushed, the tag stays (tags
are not deleted automatically — that's a destructive action, out of scope
here) and no image is published. Fix the issue, then cut a new tag
(`vX.Y.Z+1` or a corrected `vX.Y.Z`, whichever fits) rather than force-moving
the existing one.

### Major release (1.0.0 and later `vN.0.0`)

A major tag is published only when, on the tagged commit:

1. a release freeze has been active for at least `min_days` days (see "Release freeze");
2. `python3 scripts/release/check_release_notes.py vN.0.0` passes: the `CHANGELOG.md` section and
   `docs/guides/notes-de-version-N.0.md` list every breaking change since 0.2.0, the assumed boundaries and
   everything still in preview;
3. `python3 scripts/release/check_gates.py --tag vN.0.0` reports **GO**: the 12 gates of the 1.0 roadmap
   (section 2), measured on real evidence (CI runs, 4 weekly restore drills, 7 nightly real-stack journeys,
   security alerts, persona scores recorded by the maintainer).

`release.yml` replays the three checks before building anything. Run them locally first (with your own
`gh` login) and commit the report under `docs/revue/portes-1.0/`.

Gate V7 reads code-scanning, Dependabot and secret-scanning alerts. The workflow `GITHUB_TOKEN` can only
read code scanning (`security-events: read`); define the optional repository secret `GATES_TOKEN`, a
fine-grained read-only token (Actions, Code scanning alerts, Dependabot alerts, Secret scanning alerts,
Metadata). Without it V7 is red/unowned, never green by default.

Note: the published `geostudio-shell` image renders its runtime configuration
(`VITE_CORE_URL`, `VITE_OIDC_*`) at container start (`shell/docker-entrypoint.d/`), so it needs no rebuild per environment.

## Reporting a bug or proposing a feature

Open a [GitHub issue](https://github.com/tlenenao/geostudio/issues). Include:

- **Bug report**: what you did, what you expected, what happened instead,
  steps to reproduce, and your environment (OS, browser if relevant, whether
  you're using `docker compose up` or a manual setup).
- **Feature request**: the problem you're trying to solve and, if you have
  one, a sketch of the solution. Check
  [`docs/vision/2026-07-04-feuille-de-route-geostudio.md`](docs/vision/2026-07-04-feuille-de-route-geostudio.md)
  first — your idea may already be scoped into a future phase.

## License headers

New source files under `core/app/`, `core/tests/`, or `shell/src/` (excluding
generated files under `shell/src/api/generated/`) must start with an SPDX
header:

- Python: `# SPDX-License-Identifier: Apache-2.0`
- TypeScript/TSX: `// SPDX-License-Identifier: Apache-2.0`

This is checked by the `spdx` pre-commit hook and CI;
`python3 scripts/add-license-headers.py` adds missing headers.

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By
participating, you're expected to uphold it.

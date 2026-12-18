# GeoStudio Repository Reviewer — multi-agent runtime

## Status

This document describes the first read-only multi-agent runtime introduced on
`agent/repo-reviewer-mvp`.

The runtime is implemented in `scripts/repo_orchestrator.py`, with role and
provider routing in `scripts/reviewer-agents.json`. It is intentionally not
the production workflow's default analysis engine yet.

The current CI runs compilation, unit tests, workflow contract checks, and a
provider-free `--dry-run` smoke test. The existing `scripts/analyze.py` path
and its workflow remain intact.

## Run modes

From the repository root:

```bash
# Plan specialist selection and context; no API keys or network calls.
python3 scripts/repo_orchestrator.py --dry-run --mission audit

# Broader planning, still without network calls.
python3 scripts/repo_orchestrator.py --dry-run --mission deep

# Live execution; requires configured provider credentials AND explicit prices.
python3 scripts/repo_orchestrator.py --mission audit --output multi-agent-report.json

# Deterministic unit tests; no provider credits.
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

Supported missions:

| Mission | Purpose | Default maximum calls | Default cost ceiling |
|---|---|---:|---:|
| `audit` | Small, targeted review | 6 | $0.15 |
| `deep` | Wider specialist review | 10 | $0.50 |
| `engineering` | Review plus proposal preparation | 12 | $0.75 |

These are configuration defaults, not provider prices or guaranteed quotas.
Adjust mission limits under `missions` in `scripts/reviewer-agents.json`.
Each mission also sets prompt/completion/total token ceilings, timeout and
maximum specialist count. Each role has its own completion-token ceiling.

## Role profiles and routing

The existing fail-closed `scripts/agent_registry.py` remains authoritative for
role identity and action capabilities. `reviewer-agents.json` supplies prompts,
scope hints, model routes and completion-token ceilings. Routing changes do not
require editing agent runtime code.

The primary planner selects a bounded subset. It does not launch every role.
The repository mapper is the baseline; code changes can select bug and test
analysis; sensitive paths, dependency manifests and documentation can add
specialists. Deep and engineering missions have larger specialist limits.

The independent critic is challenge-only. It is not launched as another generic
reviewer. For a challenge to count as independent, both the provider AND the
model must differ from the originating agent. Routes sharing either are skipped.
If no independent route is available, the challenge is recorded as unavailable
rather than treated as confirmation.

## Providers and secrets

Provider definitions and model routes are in `scripts/reviewer-agents.json`.
The configuration contains example model identifiers; verify the exact model
identifier and API compatibility with the provider before enabling a route.
Availability, pricing, quotas and free tiers are not assumed.

| Provider | Environment variable |
|---|---|
| OpenRouter | `OPENROUTER_API_KEY` |
| Gemini | `GEMINI_API_KEY` |
| NVIDIA NIM | `NVIDIA_API_KEY` |
| Cerebras | `CEREBRAS_API_KEY` |
| Groq | `GROQ_API_KEY` |
| Cloudflare Workers AI | `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_BASE_URL` |
| Kilo Gateway | `KILO_API_KEY` |

The repository already has the `OPENROUTER_API_KEY` GitHub Actions secret.
Create any additional secrets in GitHub Actions yourself; this runtime never
reads or prints secret values.

For every route, configure `input_usd_per_million` and
`output_usd_per_million` for that exact model. They are deliberately `null`
in the initial configuration. The gateway fails closed and skips unpriced
routes, so it cannot silently assume a model is free or make an unbudgeted call.
Update prices from the provider's current published pricing before live use.

Kilo anonymous access is disabled unless `ENABLE_KILO_FREE=true` is explicitly
set. This opt-in does not guarantee free service, model availability or quota.

Cloudflare's `CLOUDFLARE_BASE_URL` must be the account-specific OpenAI-compatible
AI endpoint, including the account identifier and API version.

## Evidence, confrontation and memory

Agent output must be strict JSON. Findings are only eligible for persistence
when they include repository evidence with a safe relative path and valid
one-based line ranges that exist in the checked-out tree. This verifies that
the cited location exists; it does not prove that the LLM's interpretation is
correct.

Findings are consolidated by category, normalized subject and evidence path.
The report retains supporting roles, independent provider/model pairs and
contradictory summaries. The independent critic adds its verdict, counter-
evidence and uncertainty to the observation.

The runtime extends the existing intelligence ledger compatibly with:
- `repository_map`: latest mapper result, commit and timestamp;
- `corroborations`: independently sourced provider/model pairs;
- `contradictions`: competing specialist summaries.

Observations remain in `observed` status. The runtime does not accept, reject or
triage its own findings. Existing human and primary decisions remain governed
by `engineering_intelligence.py`.

Prior repository maps and relevant observations/decisions are supplied to
specialists as bounded memory context. The memory is not a substitute for
re-reading current source files.

## Safety boundary

The current runtime is read-only with respect to source code and GitHub mutations; a live run may update the local intelligence ledger:

- no source file writes or patches;
- no test execution or static-analysis subprocess adapter;
- no external research adapter;
- no GitHub issue publication;
- no branch creation or push;
- no Pull Request creation;
- no merge, release or secret administration.

The role registry may describe capabilities that are not wired into this
runtime. A declared capability is not proof of an operational adapter. The
runtime currently validates and uses `repository_read` only.

`implementation_proposer` is selected only when prior observations are
triaged or accepted. It can prepare a proposal, not apply it. The
`branch_implementation_agent` remains disabled.

## CI and rollout

`.github/workflows/repo-reviewer-ci.yml` compiles the runtime, runs its
provider-free unit tests and executes a dry-run plan. This does not call a
provider and does not change the production reviewer workflow.

The production workflow `.github/workflows/repo-reviewer.yml` continues to run
the legacy `analyze.py` engine. Do not enable live orchestration by adding
provider credentials alone. First verify current provider model IDs and prices,
then add an explicit opt-in integration step with a separate dry-run/live
switch and review the job permissions.

GitHub scheduled workflows run from the repository's default branch. The
schedule configured in this feature branch does not become an active
production schedule merely because the branch contains the cron declaration.

## Known limitations and next engineering stages

1. **Primary synthesis is deterministic**, not a separate LLM planner/reviewer
   call. The primary chooses roles, budgets calls, reconciles reports and
   produces a structured summary.
2. **Execution tools are not yet connected.** Test analysis is source review
   only; the agent cannot claim it ran tests.
3. **External research is not connected.** Dependency and security agents must
   not invent current advisories or compatibility claims.
4. **Repository mapping is a bounded first version.** The persisted map is
   supplied by the mapper, but no incremental dependency graph builder exists.
5. **No automatic expiry/consolidation policy** for old intelligence entries
   has been enabled. Human decisions are preserved; ledger maintenance needs a
   separately tested retention policy.
6. **No production workflow integration** or schedule changes are made in this
   stage. The legacy reviewer remains the production path.
7. **No implementation or PR workflow** is enabled. That requires an isolated
   workspace, patch review, explicit human approval, branch protection checks,
   and tightly scoped GitHub write permissions.

The next safe milestone is to validate the configured routes against current
provider APIs and prices, then add a manual, opt-in live audit that writes only
the intelligence artifact. Production scheduling and implementation remain
separate later milestones.


## Runtime reliability foundation (P0/P1)

- Live CLI execution rejects staged, unstaged and untracked working-tree changes before provider calls.
- Persisted repository evidence carries the inspected commit SHA and SHA-256 of the complete file content.
- Common credential formats and secret assignments are redacted from provider-bound prompts. This is defense in depth, not a substitute for secret scanning and removal of committed credentials.
- Provider cost is reserved before dispatch using the maximum allowed completion tokens and configured prices.
- The mission checkpoint store uses SQLite WAL, FULL synchronous durability, transactional snapshots and an idempotent append-only event journal.
- The orchestrator checkpoints after each specialist. Use a stable mission ID from the start, then pass the same ID with the resume flag to restore completed specialists, completed challenges and accumulated usage. A completed mission cannot be resumed; start a new ID for a new run.

The default checkpoint database is under the local .git directory to avoid changing tracked files. A SQLite lease now prevents two live workers from running the same mission ID concurrently; the lease is released on normal Python exit and expires after one hour if the process is killed. This is a single-database coordination mechanism, not a distributed lease service across independent databases.

The checkpoint store supports consistent SQLite export/import for CI artifacts or another durable store. The CLI exposes `--checkpoint-db`, `--export-checkpoint` and `--import-checkpoint`; export the database after a run and restore it before using `--resume`. CI runner .git directories are ephemeral, so the caller must explicitly upload/download the exported database. An in-flight provider request interrupted by a hard process kill can remain ambiguous unless the provider supports idempotency keys.

Example resumable execution (choose and retain the same ID):

    python3 scripts/repo_orchestrator.py --mission audit --mission-id audit-2026-12-18-a
    python3 scripts/repo_orchestrator.py --mission audit --mission-id audit-2026-12-18-a --export-checkpoint checkpoint.sqlite3
    python3 scripts/repo_orchestrator.py --mission audit --mission-id audit-2026-12-18-a --resume --import-checkpoint checkpoint.sqlite3 --export-checkpoint checkpoint.sqlite3


### Reliability follow-up

- A mission ID is protected by a transactional SQLite lease. A second worker receives an explicit error instead of duplicating provider calls.
- Leases expire after one hour to recover from hard process termination; long-running missions should remain below this bound.
- `MissionStore.export_to()` uses SQLite's online backup API to create a consistent artifact. `import_from()` checks database integrity and required tables before replacing the destination.
- Portable checkpoints are opt-in. The production legacy workflow is not changed to run the multi-agent engine, and no CI job automatically uploads a live mission database yet.
- Smart provider retry/backoff and idempotent final ledger writes remain separate follow-up work; a killed in-flight request may still be billed even if its checkpoint is safely restored.


## Safety correction — dynamic provider catalog groundwork

The following status supersedes earlier provider-smoke-test instructions in this
document:

- `scripts/provider_catalog.py` normalizes OpenAI-compatible `/models`
  responses and Gemini `ListModels` responses. Catalog metadata is discovery
  evidence only; it does not prove free-tier eligibility, account access, or
  quota availability.
- Unknown capabilities remain unknown. Unknown, conditional, and undocumented
  free-tier status are not eligible for routing. Eligibility requires a
  timestamped HTTPS evidence record and separately verified account access.
- `scripts/check_providers.py` is now catalog-discovery-only. It performs no
  inference requests and reports zero free-tier-eligible models until the
  evidence and health-check stages are connected. This is intentional: a
  connectivity smoke test must not spend an account's inference quota on every
  configured route.
- Cloudflare discovery is explicitly unprobed until the account-specific
  authentication and catalog contract is verified. The required secret name is
  `CLOUDFLARE_API_KEY`; the account identifier is
  `CLOUDFLARE_ACCOUNT_ID`. Do not substitute `CLOUDFLARE_API_TOKEN`.
- The legacy orchestrator still contains static model routes and monetary
  accounting in this revision. It is not compliant with the strict zero-cost
  requirement and must not be used for live inference. The new catalog module
  is groundwork, not a completed dynamic router.
- Persistent provider quota reservations, account-level concurrency controls,
  dynamic candidate selection in the orchestrator, heartbeat lease renewal,
  and automatic checkpoint artifact transfer remain unimplemented.

Until the orchestrator is migrated to the catalog and quota scheduler, live
multi-agent inference must be considered disabled. Dry-run planning and
provider-free unit tests remain safe.

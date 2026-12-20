# GeoStudio Repository Reviewer — runtime architecture

## Current safety status

The multi-agent runtime is a read-only reviewer. Live provider inference remains
**disabled by default and blocked by the CLI** until a provider/model has
independently verified free-tier eligibility, account access, capability
evidence, current health and known quota limits. A configured API key or a
successful `/models` response is not proof that inference is free.

The production workflow continues to use the legacy `scripts/analyze.py`
path. This feature branch does not change `main`, production schedules, branch
protection, or merge/PR behavior.

## Mission planning and agent profiles

`scripts/reviewer-agents.json` contains:
- operational mission ceilings: calls, prompt tokens, completion tokens,
  total tokens, timeout and specialist count;
- provider connection metadata and environment-variable names;
- agent role prompts, functional requirements, preferences and priority.

Agent profiles must express requirements, never individual model IDs or
provider/model routes. The model catalogue is discovered at runtime. Missing
capability metadata remains unknown and cannot satisfy a required capability.

## Provider discovery and free-tier policy

`scripts/provider_catalog.py` normalizes OpenAI-compatible `/models`
catalogues and Gemini `ListModels`. It also provides a SQLite catalog cache
with TTL and explicit stale semantics. A stale catalogue is diagnostic data
only: its availability and successful health timestamps are cleared.

Free-tier eligibility evidence expires after 30 days and is separate from discovery:
- `verified_free` requires timestamped HTTPS evidence with an explicit scope;
- `conditional`, `not_free`, and `unknown` are never routable;
- account access is a separate state;
- successful catalogue authentication does not prove that inference is
  included in a free tier or that the account is not on a paid tier.

### Provider inventory

| Provider | Credential | Current evidence/status |
|---|---|---|
| OpenRouter | `OPENROUTER_API_KEY` | Discovery supported; per-model free eligibility not established |
| Gemini | `GEMINI_API_KEY` | ListModels supported; account/model free eligibility not established |
| NVIDIA NIM | `NVIDIA_API_KEY` | 33 models discovered in run #50591517510; zero eligible until endpoint and data-use consent are explicitly enabled |
| Groq | `GROQ_API_KEY` | 11 models discovered / 2 model policies matched in run #50591517510; runtime now requires `GROQ_FREE_PLAN_CONFIRMED=true` and `GROQ_FREE_DATA_USE_ACCEPTED=true` before any dispatch |
| Cloudflare Workers AI | `CLOUDFLARE_API_KEY` and `CLOUDFLARE_ACCOUNT_ID` | One model eligible in run #50591517510 after Free-plan verification; live TPM was exhausted by specialist calls before the critic could run |
| Kilo Gateway | — | Catalogue may be inspected diagnostically, but inference is hard-disabled pending verified account/free-tier/data-use evidence and explicit owner authorization |

Groq documents Free Plan and Developer Plan limits separately. The Developer
Plan is usage-billed; the API key alone does not identify which tier applies.
See https://console.groq.com/docs/rate-limits,
https://console.groq.com/docs/billing-faqs and
https://console.groq.com/docs/models.

The provider check is catalog-only and makes zero inference calls. It reports
configured providers, catalogue access and model counts without printing
credentials. It must not be changed to infer free eligibility from catalogue
presence or to probe every model with generation requests.

Gemini authentication uses the `x-goog-api-key` header (never a key in the URL).
Google error diagnostics retain only safe status/reason codes, not response
bodies or credentials. The latest validated run discovered 50 Gemini models;
the earlier 401 is therefore resolved by the header-based request path.

The P2 live run #50591517510 authenticated Groq discovery and found two
models matching the published Free Plan model policy. That did **not** prove
that the user's account was actually on the Free Plan. The runtime therefore
fails closed unless the repository variables `GROQ_FREE_PLAN_CONFIRMED` and
`GROQ_FREE_DATA_USE_ACCEPTED` are both explicitly set to `true` after the
owner verifies the account tier and data-use terms. A key or catalogue response
is not sufficient evidence. Never print or paste the key.

## Quota scheduler

`scripts/quota_scheduler.py` stores provider/account/model quota limits,
usage and expiring reservations in SQLite with WAL and FULL synchronous
durability. All reservation checks run under `BEGIN IMMEDIATE`, so concurrent
workers sharing the same database cannot reserve beyond a configured limit.
Unknown dimensions fail closed. Each configured limit records its source and
confidence (documented, response header or observed).

The store supports atomic reservation, settlement, release, expiry and
remaining-capacity inspection. `QuotaAwareRouter` is wired into live provider
dispatch and reserves known account/model scopes transactionally. It excludes
both the originating provider and model for an independent critic. However,
the current reviewer-capacity probe runs only after specialists and releases
its probe reservation immediately. It does not protect provider-level TPM/RPM
capacity from specialist calls. Run #50591517510 exhausted Cloudflare TPM
before the critic could run; reserving the mission's token budget alone does
not reserve provider quota. This remains a P0 implementation gap.
Quota state must also be stored durably across ephemeral CI runners before
repeated live missions are safe.

## Mission state and leases

`scripts/mission_state.py` stores mission snapshots and an idempotent event
journal in SQLite. WAL and FULL synchronous mode are enabled. A lease protects
a mission ID from concurrent workers; the orchestrator now renews its lease
with a heartbeat; loss of the lease stops subsequent provider dispatches and the lease is released on normal exit. An abruptly killed process
can leave a lease until its TTL expires.

Checkpoint export/import uses SQLite's backup API and validates integrity and
required tables. The current workflow does not yet automatically transfer
mission databases between CI runs. A provider request interrupted after
dispatch can remain ambiguous without provider-supported idempotency.

## Secrets and workflows

Required GitHub Actions secret names are exact:
- `GROQ_API_KEY` (the latest provider-check run reported Groq as
  `not_configured`; verify this exact repository secret is available to the workflow),
- `CLOUDFLARE_API_KEY` and `CLOUDFLARE_ACCOUNT_ID`;
- the other provider variables listed above.

`.github/workflows/provider-check.yml` performs provider catalogue discovery
only. `.github/workflows/repo-reviewer-ci.yml` compiles modules, runs mocked
unit tests, validates workflow contracts and performs a provider-free dry run.
No workflow should echo secret values or make unbounded inference calls.

## Independent critic fallback sizing (P0)

The independent critic now sizes its shared prompt to the smallest viable
provider TPM headroom rather than the largest available window. This preserves
lower-TPM free routes (notably Groq) as genuine cross-provider fallbacks instead
of allowing a Cloudflare-sized prompt to filter them out before dispatch.
Specialists continue to maximize useful context. Provider response failures
remain failures: an empty assistant message is never treated as a verdict, and
a campaign remains partial when no independent reviewer completes.

## Current implementation boundary

Implemented in this branch:
1. Removed monetary ceilings and per-token prices from the runtime and agent
   configuration. Operational call/token ceilings remain.
2. Removed hardcoded model IDs and static provider/model routes from all agent
   profiles; profiles now declare functional requirements.
3. Added normalized provider catalogue discovery, conservative eligibility
   checks and a persistent TTL cache.
4. Added a transactional persistent quota reservation store with concurrency
   tests.
5. Added mission lease heartbeat renewal.
6. Kept live inference behind the explicit `--live` CLI switch and provider
   eligibility gates. A live P2 attempt has run, but it did not complete an
   independent confrontation and is not production-qualified.

Still required before GO:
- owner-confirmed account free-plan and data-use evidence for every enabled provider;
- provider-level reviewer quota reservations before specialist dispatch;
- handling of truncated specialist responses that preserves a viable independent route;
- full `Retry-After` parsing, reset-window handling and bounded fallback tests;
- durable CI artifact transfer for quota and mission databases;
- multi-origin live qualification with complete accepted reviewer verdicts.

Do not remove the CLI live-execution guard until all of these conditions are
enforced by the same dispatch path. A working API key is not permission to
route to a potentially billable model.

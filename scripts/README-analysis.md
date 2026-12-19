# Automated repository analysis

The workflow runs one deterministic theme and one real source module per six-hour slot. It validates every proposed finding with a second provider before preparing an issue. A separate job publishes at most three confirmed findings and checks fingerprints against existing issues. A weekly run creates a coverage digest. The digest uses a dedicated, explicit publisher mode: it is not treated as a code finding and does not bypass the independent two-provider gate for technical findings.

## Free / trial OpenAI-compatible providers

| Provider | Secret(s) | Default model | Notes |
|---|---|---|---|
| Google Gemini | GEMINI_API_KEY | gemini-2.5-flash | Free tier subject to model/account limits |
| NVIDIA NIM | NVIDIA_API_KEY | meta/llama-3.3-70b-instruct | Free trial/prototyping availability varies |
| Cerebras | CEREBRAS_API_KEY | llama-3.3-70b | Free tier and rate limits apply |
| Groq | GROQ_API_KEY | llama-3.3-70b-versatile | Free developer tier and rate limits apply |
| Cloudflare Workers AI | CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID | @cf/openai/gpt-oss-20b | 10,000 Neurons/day free allocation |
| Kilo Gateway | KILO_API_KEY (optional) | minimax/minimax-m2.1:free | Requires explicit ENABLE_KILO_FREE=true opt-in; anonymous free routes are rate-limited per IP |
| OpenRouter | OPENROUTER_API_KEY (existing) | openrouter/free | Dynamic free-model router with structured-output filtering; availability and quotas vary |
| SambaNova Cloud | SAMBANOVA_API_KEY (optional) | gpt-oss-120b | Free tier when no payment method is linked: 20 RPM / 20 requests/day / 200k tokens/day per model (also gemma-4-31B-it); fallback only. Verify the free key works before relying on it: the portal Plans page also mentions purchased credits |
| AI Horde | none (anonymous) | koboldcpp/Llama-3.2-3B-Instruct | Requires explicit ENABLE_AI_HORDE_FREE=true opt-in; community volunteer workers, lowest queue priority, dynamic model catalogue, prompts visible to workers — public code only |

The router uses only providers with a currently advertised free tier, free model route, or free prototyping quota. GitHub Models was retired on 2026-07-30 and is intentionally excluded. Mistral is deliberately excluded: its Free API plan does not include API inference. Evaluated and excluded in December 2026 under the strict free-only rule: Cohere (trial keys are evaluation-only, production use is not permitted), SiliconFlow (international = $1 trial credit; China free models require Chinese identity verification), ModelScope (Alibaba Cloud China identity verification and daily manual credit claims), Pollinations gen API (finite Quest Pollen trial credit; the anonymous Classic API was returning HTTP 400 in December 2026), LLM7.io (free tier no longer documented, anonymous allowance exhausted with pay-as-you-go upsell), and Z.ai (GLM Flash models are free, but JSON mode is not documented on the free models and rate limits are unpublished — re-evaluate after a live smoke test with a free key). Other gateways may be added after their free access is verified.

Cloudflare requires both its account ID and an API token with Workers AI access. Kilo can be called anonymously for free model IDs; KILO_API_KEY is optional, but the route is disabled unless the repository variable ENABLE_KILO_FREE is explicitly set to true. This is deliberate: Kilo's free routing can send prompts to upstream providers with separate logging/data-use terms. Review those terms before enabling it for private source code. The existing OPENROUTER_API_KEY remains supported. The default uses OpenRouter's free-model router, which selects a free model compatible with the requested JSON response mode. Reasoning is disabled where supported, output is bounded to 1,800 tokens, and the result is validated locally. Free variants are rate-limited (currently 50 requests/day); upstream providers may have different data-use terms, so do not use this route for confidential source code. Override with OPENROUTER_MODEL when needed.

Model overrides: GEMINI_MODEL, NVIDIA_NIM_MODEL, CEREBRAS_MODEL, GROQ_MODEL, CLOUDFLARE_MODEL, KILO_MODEL, OPENROUTER_MODEL, SAMBANOVA_MODEL, and AI_HORDE_MODEL. Note that Groq's free limits were reduced in December 2026 (10 RPM / 100 requests/day / 8k TPM per model) and its Llama 3.1/3.3 models were retired for free tiers in August 2026; set GROQ_MODEL to a currently available free model such as openai/gpt-oss-120b. Free-tier eligibility and model IDs can change; set overrides only to currently available free models. The default Cloudflare model is GPT-OSS-20B to keep the workload more economical than the 120B variant.

## Secret setup

Already present: OPENROUTER_API_KEY.

Add the following repository Actions secrets when you have generated the credentials:
- GEMINI_API_KEY
- NVIDIA_API_KEY
- CEREBRAS_API_KEY
- GROQ_API_KEY
- CLOUDFLARE_API_TOKEN
- CLOUDFLARE_ACCOUNT_ID
- KILO_API_KEY (optional)
- SAMBANOVA_API_KEY (optional, free key without payment method)

Do not create placeholder secrets: GitHub Actions secrets must contain actual values. Missing optional credentials disable that provider (except Kilo's anonymous free route).

## Provider connectivity check

Run the manual workflow **GeoStudio Provider Connectivity Check** from the Actions tab, selecting branch agent/repo-reviewer-mvp. It runs the unit tests and sends one small smoke-test completion to each configured provider. It never prints API keys. This consumes a small amount of each provider's quota.

## Routing and resilience

There are no automatic retries. A provider returning 429, 5xx, a timeout, or another request error is marked exhausted for the rest of that run. Quick passes prefer Groq/Cerebras; large contexts prefer Gemini/NVIDIA; verification prefers NVIDIA/Gemini. Cloudflare and Kilo are additional fallbacks. The verifier excludes the exploration provider when another provider is configured. With only one provider, same-provider self-review is recorded as `needs-independent-review` in the persistent observation register; it cannot create an issue. Automatic publication requires a second, distinct provider.

## Themes and coverage

The eight themes rotate deterministically by six-hour UTC slot: bugs/robustness, missing tests, technical debt, dependencies/security, performance, documentation, DX/CI, and external geo/data watch. Each run selects one tracked source module, preferring changed files, then never-analyzed files, then the least recently analyzed file. The state records each module's blob SHA and analysis timestamp.

Coverage state is stored only on automation/reviewer-state in .github/analysis-state.json. The pre-existing automation/reviewer-memory branch remains separate.

## Issue policy

- Maximum three findings per run; no confirmed finding is a successful no-op.
- Findings need exact source line ranges and a commit-pinned permalink.
- Each finding has severity, confidence, effort, acceptance criteria, and a stable fingerprint.
- The publisher checks issue bodies across open and closed issues before creating anything.
- Analysis has read-only repository/issue permissions. A separate publisher job receives issues: write; the model process never does.

Labels: auto-analysis, sev:critical|high|medium|low, conf:high|medium|low, effort:small|medium|large, and theme:*.

## Current scope note

The geo-watch slot intentionally produces no finding until a verifiable external-source collector is configured. The weekly digest summarizes tracked coverage and open issues. This avoids inventing news or claiming external research that did not occur.

## Repository intelligence and engineering task ledger

The reviewer now has a deterministic, provider-free inventory and a separate resumable task ledger:

- `scripts/engineering_state.py` inventories Git-tracked paths only, grouped into source, tests, CI workflows, documentation and dependency manifests. Supported direct-dependency counts are extracted from `pyproject.toml`, `package.json` and `Cargo.toml`.
- The inventory is written to `repository-inventory.json` and uploaded as a seven-day Actions artifact. It contains paths and counts, not source contents. Classification is heuristic; it is not a coverage or quality score.
- The task ledger uses schema version 1 and is persisted separately on `automation/engineering-state` as `.github/engineering-tasks.json`. It is restored at the beginning of each audit and committed by a separate state-only job.
- Allowed transitions are queued → running → completed/failed/blocked and failed/blocked → queued. Completed tasks are terminal. Repeated creation with the same ID/title and repeated same-status transitions are idempotent.
- The ledger CLI supports `--create-task ID TITLE`, `--transition-task ID STATUS`, and optional `--evidence-json '{...}'`. Evidence must be structured JSON and must not contain credentials or raw secrets.
- The analysis job has read-only repository permissions. Only the isolated persistence job can write the dedicated state branch; it validates and commits exactly one JSON file.

This increment does not yet create model-generated tasks, execute implementation agents, or claim that repository tests passed. The ledger currently provides the deterministic persistence contract for subsequent planner work.


## Multi-agent engineering foundation (SP-AE-03)

The first capability contracts are now implemented, without enabling autonomous code writes:

- `scripts/agent_registry.py` defines distinct specialist roles: repository mapper, bug hunter, test analyst, security auditor, performance analyst, dependency researcher, architecture reviewer, independent critic, documentation auditor and implementation proposer.
- Each role declares its purpose, output types and action classes. The registry fails closed on unknown roles/actions and undeclared permissions.
- The future `branch_implementation_agent` is explicitly disabled. Merge/release and secrets administration are never agent actions.
- `scripts/engineering_intelligence.py` provides a separate versioned observation/evidence ledger. It distinguishes repository references, external research (URL + retrieval time) and test results (exact command + exit code).
- Observations are deduplicated and retain provenance, confidence, counter-evidence and uncertainty. Repeated sightings do not erase a primary-agent or human decision.
- Secondary agents may submit observations but cannot triage, accept or reject them. Accepted observations still do not become implementation tasks automatically.
- The reviewer restores and persists this ledger on the isolated `automation/intelligence-state` branch, containing exactly one file: `.github/intelligence-ledger.json`. Its persistence job receives write permission; the LLM analysis job remains read-only.

This is a set of contracts and durable state, not yet a running fleet of specialist agents. Provider/model routing per role, targeted delegation, event-driven scheduling, evaluation metrics and isolated branch implementation require subsequent specs and tests. The implementation role remains disabled until its sandbox and approval model are validated.

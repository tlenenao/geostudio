# GeoStudio free-provider routing

This runtime has a strict **$0 inference policy**. A catalog entry or API key is
not proof of free inference. Only model/provider combinations below can enter
the router, and all other routes fail closed.

## Enabled policies

| Provider | Eligibility rule | Quota enforcement |
|---|---|---|
| Groq | Exact GPT-OSS 20B/120B IDs on the published Free Plan | Published per-model limits (10 RPM, 100 RPD, 8,000 TPM, 200,000 TPD) |
| OpenRouter | Exact `:free` model variant, prompt and completion pricing both zero, and account key endpoint reports remaining free-model daily requests | 20 RPM and live remaining RPD from `GET /api/v1/key`; additional TPM/TPD values are explicitly local safety guardrails |
| NVIDIA NIM | Exact `nvidia/nemotron-3-ultra-550b-a55b` Free Endpoint allowlist | Conservative local guardrails only; these are not represented as NVIDIA's published quota |
| Gemini API | Exact models marked Free Tier by Google, plus explicit project-tier confirmation | Conservative local guardrails only; Google quotas are project/model-specific and must be checked in AI Studio |

## Consent and privacy gates

- Set repository variable `GEMINI_FREE_TIER_CONFIRMED=true` only after confirming
  the API project is on Google's Free tier in AI Studio. A key and a no-card
  signup do not independently prove the project's billing tier.
- Set `GEMINI_FREE_DATA_USE_ACCEPTED=true` only if you accept Google's stated
  Free-tier data-use terms (prompts may be used to improve Google products).
- Set `NVIDIA_FREE_DATA_USE_ACCEPTED=true` only if you accept the applicable
  NVIDIA free-endpoint/trial data-use terms.
- Kilo models are admitted only when the live catalog explicitly marks them
  free, prices input/output at zero, and explicitly says prompts are not used
  for training. Unknown data-use status is rejected.
- OpenRouter is discovery-only unless repository variable
  `OPENROUTER_FREE_DATA_USE_ACCEPTED=true` is set and the account privacy page
  permits Free-model training. When enabled, requests use
  `provider.data_collection=allow`. This is a real data-use trade-off, not a
  default. Only IDs ending in `:free` are considered; ordinary $0-priced model
  IDs are rejected because some can require a funded account.

## Guardrails are not upstream quotas

The quota database distinguishes provider-documented limits from
`local_guardrail` limits. Local guardrails are conservative ceilings chosen by
GeoStudio; they must never be reported as a provider's actual quota. Unknown
provider limits can still cause HTTP 429 responses, which are handled as
provider failures and never trigger a paid route.

## Cloudflare Workers AI

- The exact `@cf/zai-org/glm-4.7-flash` endpoint is admitted only after the
  live account catalog returns it and the account subscription API confirms no
  paid Workers subscription. The API token needs **Workers AI Read** and
  **Billing Read** permissions. If Billing Read is unavailable, repository
  variable `CLOUDFLARE_WORKERS_FREE_PLAN_CONFIRMED=true` is an explicit manual
  confirmation fallback. A 403 on model discovery also requires checking the
  token's Workers AI Read permission and account ID.
- The Free plan includes 10,000 Neurons/day. GLM-4.7-Flash costs 5,500
  neurons per million input tokens and 36,400 per million output tokens. The
  gateway reserves neurons
  before dispatch using the published model-specific input/output neuron rates
  and settles against actual token usage. The 10,000-neuron daily limit resets
  at 00:00 UTC.
- Optional repository variable `CLOUDFLARE_FREE_NEURONS_REMAINING` can set a
  lower starting allowance when other applications have already consumed part
  of the day's allocation.
- Models requiring Workers Paid or prepaid credits are excluded. The selected
  GLM-4.7-Flash model page declares zero data retention.
- Kilo Auto Free: dynamic routing may send prompts to providers that train on
  or log inputs; it is not admitted for repository source by default.
- Any provider/model absent from the explicit rules above remains discovery-only.

## CI controls

- `provider-check` performs discovery and account quota checks, but makes zero
  inference calls by default.
- A commit containing `[llm-smoke]` enables exactly one real inference.
- A commit containing `[orchestrator-smoke]` enables a bounded three-call
  multi-agent audit. Both remain subject to the same free-only router and local
  mission budget.
- No workflow path enables a paid model or a paid fallback.

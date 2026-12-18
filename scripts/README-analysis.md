# Automated repository analysis

The workflow runs one deterministic theme and one real source module per six-hour slot. It validates every proposed finding with a second provider before preparing an issue. A separate job publishes at most three confirmed findings and checks fingerprints against existing issues. A weekly run creates a coverage digest.

## Providers and secrets

GitHub Models is enabled with the workflow GITHUB_TOKEN and models: read. Other providers are silently skipped when their secret is absent:

| Provider | Secret | Default model |
|---|---|---|
| Gemini | GEMINI_API_KEY | gemini-2.5-flash |
| NVIDIA NIM | NVIDIA_API_KEY | meta/llama-3.3-70b-instruct |
| Cerebras | CEREBRAS_API_KEY | llama-3.3-70b |
| Groq | GROQ_API_KEY | llama-3.3-70b-versatile |
| OpenRouter (last fallback) | OPENROUTER_API_KEY | openrouter/free |

The existing OpenRouter secret remains supported. GitHub Models uses GITHUB_MODELS_MODEL; model overrides are GEMINI_MODEL, NVIDIA_NIM_MODEL, CEREBRAS_MODEL, GROQ_MODEL, and OPENROUTER_MODEL.

There are no automatic retries. A provider returning 429, 5xx, a timeout, or another request error is marked exhausted for the rest of that run. Quick passes prefer Groq/Cerebras; large contexts prefer Gemini/NVIDIA; verification prefers GitHub Models/NVIDIA/Gemini. The verifier excludes the exploration provider when another provider is configured.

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

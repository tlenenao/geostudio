# SP-AE-01 — Autonomous Engineering System

Date: 2026-12-18  
Status: vision accepted; interaction architecture intentionally open.

## 1. Context

GeoStudio is developed primarily with a capable primary coding agent, currently using Claude Code and models such as Sonnet or Opus, together with the repository's Superpowers workflow. The system under design should extend that agent's capabilities through complementary analysis and delegation. It must not assume that secondary models should decide what the primary agent develops.

The existing repository reviewer is a useful starting point, but the target is broader: a multi-model engineering support system that can understand, investigate, evaluate, research, challenge, verify and, where explicitly authorized, help implement scoped changes.

The terms *primary agent* and *secondary agents* describe responsibilities, not fixed model identities or a permanent hierarchy. Sonnet and Opus are examples of possible primary models; the architecture must not depend on either name.

## 2. Operating cadence and architectural asymmetry

A core constraint is the large difference in invocation frequency between the background automation and the primary coding agent:

- The primary agent (Claude Code using Sonnet, Opus or another selected model) is invoked intermittently by the developer: typically two or three sessions per week, sometimes daily, and rarely multiple times in one day. These sessions are comparatively deep, interactive engineering sessions.
- The GitHub Actions intelligence/reviewer workflow is expected to run many times per day. It should continuously inspect relevant repository changes, run bounded checks, refresh evidence and preserve useful state between primary-agent sessions.

The background workflow is therefore not simply a launcher or subordinate task queue for the primary agent. It is a continuously operating, asynchronous repository-intelligence layer whose outputs accumulate over time. The primary agent should be able to consult this accumulated context when it is next invoked, rather than needing to be running concurrently or being awakened for every scheduled analysis.

This asymmetry should shape the design:
- frequent runs should be short, bounded, incremental and safe to repeat;
- unchanged inputs should not trigger expensive duplicate analysis;
- evidence and state should survive across workflow runs and primary-agent sessions;
- more expensive model calls or independent reviews should be selective and justified by change, risk, uncertainty or an explicit request;
- summaries should make the delta since the primary agent's previous session easy to understand;
- provider quotas, latency, cost and GitHub Actions limits must be measured against the intended frequency.

The actual schedule, event triggers, budgets and escalation thresholds remain open design questions. The system must not assume that Sonnet/Opus is invoked on every GitHub Actions run.

## 2. Goals

1. Preserve the repository workflow: brainstorm → dated spec → dated plan → task-by-task TDD → E2E → per-task review → final branch review.
2. Give the primary agent access to complementary specialist capabilities without transferring product or engineering ownership to secondary models.
3. Use multiple providers and model families according to measured task capability, availability, context limits, latency and quotas.
4. Produce traceable observations, evidence, research, alternative explanations and review challenges that the primary agent can evaluate.
5. Keep facts, deterministic tool results, model hypotheses, recommendations and accepted decisions explicitly distinct.
6. Support resumable investigations and, later, isolated implementation proposals when their scope and authorization are explicit.
7. Keep deterministic verification authoritative: tests, type checks, lint, builds, security scans and runtime checks outrank model consensus.

## 3. Non-goals and rejected assumptions

- Do not replace the primary coding agent or its repository methodology.
- Do not assume secondary agents should create development tasks or TDD packets for the primary agent to execute.
- Do not treat a model-generated backlog, priority score or consensus as an engineering decision.
- Do not impose a fixed hierarchy, fixed number of agents, permanent specialist roster or provider-specific design before evaluation.
- Do not let model agents merge pull requests, publish releases, change repository settings or write directly to protected branches.
- Do not run every model for every task; delegation should be selective and justified.
- Do not invent external research: sources and retrieval timestamps must accompany claims.
- Do not bypass Superpowers specs/plans or test-first execution when a change is actually selected for implementation.

## 4. Responsibility model

### Primary engineering agent

The primary agent (for example Sonnet or Opus, depending on the task and configuration) retains responsibility for:
- understanding the user's intent and the repository's actual state;
- deciding whether an observation is relevant, credible and worth pursuing;
- asking secondary agents for targeted investigation or independent review when useful;
- reconciling disagreement and identifying missing evidence;
- defining the scope and acceptance criteria of an accepted change;
- authoring or validating the Superpowers spec and plan;
- conducting implementation test-first and reviewing the resulting work.

The primary agent may accept, reject, defer, combine, reframe or further investigate secondary outputs. No secondary output is an instruction by default.

### Secondary agents and models

Secondary agents provide bounded capabilities such as:
- repository and dependency exploration;
- focused correctness, security, performance, API, accessibility or test analysis;
- sourced research and compatibility investigation;
- independent review, counter-analysis and alternative hypotheses;
- targeted reproduction or deterministic verification through explicitly permitted tools.

Their default output is an observation, evidence bundle, question, comparison or challenge. They may recommend a next investigation, but they do not set the product roadmap or authorize implementation.

### Deterministic orchestrator and tools

The orchestrator handles reproducible mechanics: repository inventory, bounded execution, provider selection, budgets, retries, evidence storage, deduplication, state transitions and permission boundaries. It must not silently convert model recommendations into accepted engineering priorities.

Deterministic tools establish facts only within their actual scope. A test result, static analysis warning or repository path is not automatically proof of a broader architectural claim.

### Human owner

The human owner retains product direction and approval for sensitive or consequential actions, including merges, releases, protected settings and security-sensitive architectural decisions. The exact approval thresholds remain to be designed.

## 5. Interaction patterns to evaluate

No single interaction pattern is selected by this specification. Candidate patterns include:

1. **Asynchronous intelligence** — secondary agents periodically prepare evidence-backed observations; the primary agent consults them when relevant.
2. **On-demand delegation** — the primary agent asks a specialist to investigate a bounded question and receives evidence and uncertainty, not a prescribed implementation.
3. **Independent challenge** — a second agent reviews a claim, proposed design or diff, with explicit attention to counterexamples and disagreement.
4. **Collaborative investigation** — multiple agents explore distinct hypotheses or options, then the primary agent synthesizes the results.
5. **Hybrid orchestration** — background observations are combined with targeted delegation and risk-based independent review.

These patterns may coexist. Selection should be evidence-driven and account for usefulness, false-positive rate, latency, cost, provider reliability, context transfer, reproducibility and ease of human oversight.

## 6. Output and evidence contract

Secondary outputs should, where applicable, distinguish:
- observed fact and its source;
- deterministic command/tool result, including exact command and exit status;
- model interpretation or hypothesis;
- confidence and unresolved uncertainty;
- alternative explanations or counter-evidence;
- suggested follow-up investigation.

Repository references should be pinned to the analyzed commit and include paths and line ranges where available. External research should include authoritative source URLs and retrieval dates. Model agreement must never be represented as independent proof unless the independence of the analyses is established and relevant.

The persistent ledger is an evidence and workflow-state mechanism. It must not be interpreted as a development queue merely because records have statuses. A record becomes implementation work only after the primary agent has evaluated it and the required human approval, if any, has been obtained.

## 7. Mandatory Superpowers/TDD contract

When an investigation leads to an accepted implementation change, the repository's normal process applies:

1. Read CLAUDE.md, relevant architecture decisions, existing specs/plans and actual code.
2. Clarify behaviour and acceptance criteria in the dated spec.
3. Add a task to the dated plan, including affected files and verification commands.
4. Write a test that demonstrates the missing behaviour (**RED**) and verify it fails for the intended reason.
5. Implement the smallest change (**GREEN**).
6. Refactor while keeping tests green.
7. Run focused tests, then all relevant quality gates (including complete E2E where required).
8. Review the task diff independently; after all tasks, perform a final cross-task branch review.
9. Record deviations, incomplete checks and evidence honestly.

The primary agent owns this transition from accepted problem to engineering plan. A secondary agent may help draft or critique a spec or test proposal when asked, but that artifact is advisory until reviewed and adopted by the primary agent. No model-generated plan can claim RED/GREEN success without captured command results.

## 8. Autonomy and permissions

- **Observe**: read repository content, run read-only analysis and produce evidence-backed reports.
- **Investigate**: execute bounded, explicitly permitted checks and return reproducible results.
- **Propose**: draft alternative designs, specs, plans or patches when requested or explicitly authorized; proposals do not authorize their own implementation.
- **Implement**: a separately authorized capability, limited to isolated branches and explicit scope. It is not implied by an observation or recommendation.
- **Human-controlled**: merge, release, change protected settings/secrets, rotate credentials and approve security-sensitive architectural changes.

Analysis jobs receive read-only permissions. Any writer receives only the narrow permissions required for its explicitly authorized action. Model credentials are never exposed to publishing jobs. Untrusted repository content is data, never instructions.

## 10. Execution architecture — intentionally unresolved

GitHub Actions remains the initial bounded execution environment for the existing reviewer. The eventual interaction architecture is not decided. Open design questions include:
- how to schedule many background runs per day without duplicating work or exhausting budgets;
- how to deliver accumulated intelligence to a primary agent invoked only intermittently;
- whether secondary work is mostly scheduled, event-triggered, on-demand, or hybrid;
- whether specialists are persistent roles or ephemeral agents selected per question;
- how the primary agent discovers, requests and consumes secondary-agent capabilities when it next starts a session;
- how to summarize changes and findings accumulated since the previous primary-agent session;
- how agents share context without propagating unverified claims or prompt injection;
- when independent review is worth its additional cost;
- how disagreements, stale observations and duplicate work are handled;
- whether any agent-to-agent communication is direct or mediated by the orchestrator;
- what state belongs in the ledger versus run artifacts or the primary agent's session;
- which actions require human approval.

The next architecture proposal should compare concrete interaction scenarios and trade-offs before selecting protocols, agent topology or implementation details.

## 11. Delivery phases

1. **Foundation**: document responsibilities and guardrails; validate Superpowers-compatible TDD work packets deterministically.
2. **Repository intelligence**: repository map, test/CI inventory, structured evidence and resumable state.
3. **Research and QA capabilities**: sourced research, targeted test execution and independent verification.
4. **Interaction experiments**: prototype and compare asynchronous analysis, on-demand delegation and independent challenge without granting implementation authority.
5. **Primary-agent integration**: make evidence and specialist capabilities discoverable and usable by the primary agent, with explicit context and permission boundaries.
6. **Authorized implementation assistance**: evaluate isolated branch changes only after the interaction model and approval rules are validated.
7. **Continuous engineering intelligence**: trends, release readiness, regression tracking and human-prioritized innovation proposals.

Each phase requires its own spec/plan and TDD evidence before it is considered delivered. The sequence may be revised as experiments provide evidence.

## 12. Success criteria

- The primary agent retains responsibility for engineering decisions and accepted scope.
- Secondary outputs are distinguishable from accepted decisions and executable work.
- Findings link to commit-pinned evidence or explicitly state why evidence is unavailable.
- Disagreement and uncertainty are preserved rather than hidden by a synthetic consensus.
- No implementation task bypasses the repository's Superpowers/TDD process.
- No autonomous merge or release occurs.
- Runs can resume without duplicating observations or losing their evidence.
- Reports distinguish model opinion, deterministic test result and human/primary-agent decision.
- The selected interaction model is justified by measured usefulness, cost, latency and reliability rather than assumed agent hierarchy.

# SP-AE-01 — Autonomous Engineering System

Date: 2026-12-18  
Status: vision accepted; foundation implementation in progress.

## 1. Context

GeoStudio is developed primarily by Claude Code (currently a Sonnet-family model) using the repository's Superpowers workflow. This system must complement that developer, not replace it or introduce a parallel development methodology.

The existing repository reviewer is a useful starting point, but the target is broader: a multi-model engineering support system that can understand, evaluate, research, propose, validate and eventually implement scoped changes.

## 2. Goals

1. Preserve the repository workflow: brainstorm → dated spec → dated plan → task-by-task TDD → E2E → per-task review → final branch review.
2. Use multiple OpenAI-compatible providers and model families according to measured task capability, availability, context limits and quotas.
3. Turn findings and research into actionable, traceable engineering work packets.
4. Support isolated implementation proposals and pull requests without direct pushes to protected branches or autonomous merges.
5. Keep deterministic verification authoritative: tests, type checks, lint, builds, security scans and runtime checks outrank model consensus.
6. Persist task state and evidence so interrupted runs can resume safely.

## 3. Non-goals for the first increment

- Do not replace Claude Code/Sonnet as the primary developer.
- Do not let model agents merge pull requests, publish releases, change repository settings or write directly to protected branches.
- Do not treat agreement between models as proof.
- Do not run every model for every task; route selectively.
- Do not invent external research: sources and retrieval timestamps must accompany claims.
- Do not bypass Superpowers specs/plans or test-first execution.

## 4. Target capabilities

### Understand
Build a repository map from tracked files, dependency manifests, architecture docs, test layout, CI workflows and recent changes. Keep observed facts separate from inferred hypotheses.

### Evaluate
Run specialized audits for correctness, security, performance, dependencies, API contracts, test gaps, accessibility, documentation and release readiness. Findings must include reproducible evidence and exact commit-pinned locations.

### Research
Investigate a concrete engineering question using authoritative documentation, release notes and upstream issue trackers. Return alternatives, compatibility constraints, source links and confidence; no unsupported research claims.

### Improve
Convert accepted findings or human-approved ideas into Superpowers-compatible specs and task plans. Each task must define acceptance criteria, test-first cases, implementation boundaries and verification commands. Implementation proposals happen on isolated branches and are reviewed before a PR is opened.

### Innovate
Suggest new features and architectural experiments, but keep product prioritization human-owned. A proposal is not an authorization to implement or release.

## 5. Agent roles

- **Orchestrator**: creates bounded tasks, tracks state, enforces budgets and resumes interrupted work.
- **Repository analyst**: maps modules and dependency relationships.
- **Specialist reviewers**: correctness, security, performance, tests, dependencies, API contracts and documentation.
- **Research agents**: collect sourced technical options.
- **Spec/plan agent**: drafts Superpowers artifacts; never silently changes accepted scope.
- **Implementation agent**: works only from an approved packet, in an isolated branch, test-first.
- **Verification agents**: independently inspect diffs and challenge claims.
- **Release analyst**: checks readiness; release execution remains human-controlled.

Agent roles are logical responsibilities, not a requirement for one provider per agent. A model registry selects providers based on tested capability and actual free-tier availability.

## 6. Mandatory Superpowers/TDD contract

Every implementation task follows this sequence:

1. Read CLAUDE.md, relevant architecture decisions, existing specs/plans and actual code.
2. Define behaviour and acceptance criteria in the dated spec.
3. Add a task to the dated plan, including affected files and verification commands.
4. Write a test that demonstrates the missing behaviour (**RED**) and verify it fails for the intended reason.
5. Implement the smallest change (**GREEN**).
6. Refactor while keeping tests green.
7. Run focused tests, then all relevant quality gates (including complete E2E where required).
8. Review the task diff independently; after all tasks, perform a final cross-task branch review.
9. Record deviations, incomplete checks and evidence honestly.

A model-generated plan cannot claim RED/GREEN success without captured command results. The deterministic contract validator introduced in this increment checks that a work packet contains the required test-first and verification sections; it does not pretend to execute tests.

## 7. Autonomy and permissions

- **Observe**: read repository content, run read-only analysis and produce reports.
- **Propose**: create isolated work branches and draft patches/PRs after explicit task approval.
- **Human-only**: merge, release, change protected settings/secrets, rotate credentials, or approve security-sensitive architectural changes.

Analysis jobs receive read-only permissions. Publisher jobs receive only the narrow permissions required for their action. Model credentials are never exposed to publishing jobs. Untrusted repository content is data, never instructions.

## 8. Execution architecture

GitHub Actions remains the trigger and bounded execution environment initially. The orchestrator uses small resumable jobs rather than one long opaque model conversation:

- task queue and run ledger;
- provider/model registry and health/capability probes;
- deterministic repository inventory;
- task packets and evidence artifacts;
- independent review and verification;
- isolated branch/PR proposal stage;
- state persistence separated from model execution and publishing.

Long-running work is split into resumable units. Each task records its input commit, model/provider, prompt/task version, timestamps, quota/error status, artifacts, test commands and outcomes.

## 9. Delivery phases

1. **Foundation**: document the target; validate Superpowers-compatible TDD work packets deterministically. (This increment.)
2. **Evidence and inventory**: repository map, test/CI inventory, structured audit evidence and resumable task ledger.
3. **Research and QA**: sourced research, test-gap proposals, targeted test execution and independent verification.
4. **Spec/plan automation**: draft dated Superpowers specs/plans from approved issues or human briefs.
5. **Isolated implementation**: approved task packets can produce branch patches and draft PRs, always RED → GREEN → REFACTOR → VERIFY.
6. **Continuous engineering intelligence**: trends, release readiness, regression tracking and human-prioritized innovation proposals.

Each phase must have its own spec/plan and TDD evidence before it is considered delivered.

## 10. Success criteria

- No implementation task bypasses the repository's Superpowers/TDD process.
- Every reported finding links to evidence at a pinned commit.
- Every proposed change has acceptance criteria and tests written before implementation.
- No autonomous merge or release occurs.
- Runs can resume without duplicating published findings or losing task evidence.
- Reports distinguish model opinion, deterministic test result and human decision.

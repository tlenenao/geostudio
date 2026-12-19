# SP-AE-03 — Agent capability and evidence contracts

Date: 2026-12-18  
Status: initial foundation implemented on the reviewer branch; runtime delegation remains future work.  
Parent: SP-AE-01 Autonomous Engineering System.

## Context and intent

GeoStudio needs several complementary ways of looking at the repository, not a single general-purpose reviewer repeatedly asked to do everything. The primary coding agent remains responsible for intent, scope, engineering decisions and adoption of the repository's Superpowers/TDD workflow. Secondary agents are bounded specialists whose findings remain advisory.

The background process runs more frequently than the primary agent. Its outputs must therefore be durable, attributable, commit-pinned and useful across sessions.

## Agent role taxonomy

The initial catalogue defines distinct responsibilities:
- repository mapper — structure, dependency, test and workflow map;
- bug hunter — correctness defects and reproductions;
- test analyst — behavioural coverage and flaky-test analysis;
- security auditor — source and dependency risk, without reading secret values;
- performance analyst — performance hypotheses and reproducible measurement plans;
- dependency researcher — compatibility, deprecation and upgrade research;
- architecture reviewer — boundaries, coupling and alternatives;
- independent critic — adversarial review and counter-evidence;
- documentation auditor — drift, operational completeness and references;
- implementation proposer — test-first patch proposals, without repository writes;
- branch implementation agent — future isolated-branch writer, disabled by default.

Roles are responsibility profiles, not fixed model identities. The orchestrator may eventually select a provider/model per bounded task based on measured quality, context, latency, cost and availability.

## Action classes and permission model

Action classes are declarative and fail closed: repository read, test execution, external research, proposal, isolated branch write, issue publication, merge/release and secrets administration. The first implementation only exposes advisory/read-only profiles. The future branch writer is disabled. Merge/release and secrets administration are never agent actions.

The registry is a policy catalogue, not an assertion that all execution adapters already exist. Before enabling any action, the project must implement and test the corresponding adapter, sandbox, timeout/resource limits, audit record and least-privilege credential boundary.

## Observation/evidence ledger

A separate versioned JSON ledger stores observations, not development tasks. Every observation must include:
- role, category, subject, concise summary and full commit SHA;
- one or more typed evidence references;
- confidence, counter-evidence and uncertainties;
- status and timestamps.

Evidence types are repository path/line references, external URLs with retrieval timestamps, and test command/exit-code records. A test observation cannot claim success without a captured exit code. External research cannot be accepted without a URL and retrieval date.

Observations are deduplicated by stable fingerprint. Repeat sightings update latest evidence and occurrence metadata without erasing a primary/human decision.

## Decision boundary

Secondary agents can submit observations only. Only the primary agent or human owner can triage, accept or reject. Accepted observations are not automatically implementation tasks. An accepted change still needs a separate Superpowers spec/plan, TDD-first execution and the existing human approval rules.

No merge, release, protected-branch write or secrets administration is granted.

## Interaction scenarios still open

This contract deliberately does not choose between asynchronous intelligence, on-demand delegation, independent challenge or a hybrid. Those patterns require a separate design experiment. The ledger and registry provide stable contracts that those future patterns can share.

## Acceptance

- Agent roles and action classes are explicit and fail closed.
- Disabled write-capable roles cannot be invoked through the registry.
- Observation evidence is typed, validated and commit-pinned.
- Duplicate observations do not erase decisions.
- Secondary agents cannot approve their own observations.
- CI tests cover the contracts.
- Documentation distinguishes delivered contracts from unimplemented runtime adapters.

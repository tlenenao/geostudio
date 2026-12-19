# SP-AE-02 — Repository intelligence and resumable state ledger

Date: 2026-12-18  
Status: implementation in progress  
Parent vision: SP-AE-01 Autonomous Engineering System.

## Context

The expected operating cadence is asymmetric: GitHub Actions may run many times per day, while the primary coding agent (for example Claude Code with Sonnet or Opus) is invoked intermittently, typically a few times per week and only occasionally daily. The inventory and ledger should therefore support incremental, repeatable background work and durable handoff across sessions. A workflow run must not assume that the primary agent is active or launch it automatically.

The reviewer needs a deterministic repository map and a small persistent state mechanism so bounded analyses can be resumed and their evidence retained. The ledger is infrastructure for tracking workflow records; it is not, by itself, a prioritized development backlog and does not imply that secondary models decide what the primary engineering agent should implement.

## Goals

- Produce a deterministic, read-only inventory of tracked repository files, source modules, test files, CI workflows, documentation and dependency manifests.
- Keep the inventory independent of model output and avoid scanning ignored/untracked secrets or generated dependency trees.
- Persist versioned workflow records with explicit, validated state transitions.
- Make record creation idempotent and state writes atomic.
- Support frequent background runs without repeating expensive work on unchanged inputs.
- Preserve enough history and timestamps to summarize meaningful changes since the primary agent's previous session.
- Leave room for evidence references and metadata needed for resumability.
- Keep this capability provider-free so it can run before any model is called.

## Non-goals

- No LLM-generated architecture claims in the inventory.
- No automatic code modifications, branch creation, PRs or issue publication.
- No model-generated development priorities or automatic conversion of observations into implementation tasks.
- No database or external queue; the first ledger is a small JSON artifact/state file.
- No inference that file counts or path names prove test coverage or code quality.
- No decision about whether future records represent observations, investigations, delegated work or implementation tasks; that semantic model belongs to a later interaction-design increment.

## Repository inventory contract

The inventory is built from Git's tracked-file list. It records the input commit, counts and paths grouped into source, tests, CI workflows, documentation and dependency manifests. It reports recognized root-level manifests and their declared dependency counts where parsing is supported. It must not include file contents, secrets or untracked files.

## State ledger contract — current implementation

The current schema uses task-shaped records and statuses queued, running, completed, failed and blocked, with validated transitions and atomic persistence. This is a generic resumable state primitive used by the current workflow. The field names and status vocabulary are implementation details of this increment, not a settled semantic model for the future engineering-intelligence system.

In particular:
- a record in this ledger is not automatically an accepted engineering task;
- a status does not represent product priority or approval to implement;
- model output must not be promoted into an executable task solely by being persisted;
- future work may introduce a distinct observation/evidence model or migrate the schema once the interaction design is selected.

## Security and autonomy

The inventory is read-only. The ledger contains metadata and evidence references, not credentials or raw secrets. Repository text is untrusted data. No ledger record grants permission to bypass Superpowers/TDD, merge, release or write to protected branches. Persistence records state; it does not confer authority.

## Acceptance criteria

1. Inventory contains only paths supplied by Git and produces deterministic grouping/counts.
2. Inventory identifies tests and CI workflows without claiming that they passed.
3. Ledger rejects unsupported schema versions, invalid statuses and invalid transitions.
4. Repeated creation and same-status updates are idempotent.
5. Atomic save/load round-trips valid state and does not leave partial target files.
6. Unit tests cover the contracts and run in the repository reviewer workflow.
7. README-analysis documents actual delivered behavior and explicitly labels roadmap items.
8. Documentation clearly distinguishes the current generic state ledger from a future evidence/observation model and from any accepted development backlog.

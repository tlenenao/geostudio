# SP-AE-02 — Repository intelligence and resumable engineering ledger

Date: 2026-12-18  
Status: implementation in progress  
Parent vision: SP-AE-01 Autonomous Engineering System.

## Context

The reviewer currently has module-coverage state embedded in its analysis JSON, but there is no general task ledger and no structured repository map. Multi-step work cannot yet be reliably resumed or explained as a sequence of evidence-backed tasks.

## Goals

- Produce a deterministic, read-only inventory of tracked repository files, source modules, test files, CI workflows, documentation and dependency manifests.
- Keep the inventory independent of model output and avoid scanning ignored/untracked secrets or generated dependency trees.
- Persist engineering tasks in a versioned JSON ledger with explicit, validated state transitions.
- Make task creation idempotent and state writes atomic.
- Record timestamps and structured evidence/metadata needed for resumability.
- Keep this capability provider-free so it can run before any model is called.

## Non-goals

- No LLM-generated architecture claims in the inventory.
- No automatic code modifications, branch creation, PRs or issue publication.
- No replacement for the existing analysis coverage state in this increment.
- No database or external queue; the first ledger is a small JSON artifact/state file.
- No inference that file counts or path names prove test coverage or code quality.

## Repository inventory contract

The inventory is built from Git's tracked-file list. It records the input commit, counts and paths grouped into source, tests, CI workflows, documentation and dependency manifests. It reports recognized root-level manifests and their declared dependency counts where parsing is supported. It must not include file contents, secrets or untracked files.

## Task ledger contract

Schema version 1:
- top-level `schema_version`, `updated_at`, and `tasks`;
- each task has stable `id`, `title`, `status`, `created_at`, `updated_at`, and optional metadata/evidence;
- statuses: queued, running, completed, failed, blocked;
- allowed transitions: queued→running; running→completed|failed|blocked; failed|blocked→queued; same-state updates are idempotent;
- completed is terminal;
- duplicate creation with identical identity is idempotent; reusing an ID with a different title is rejected;
- writes use a same-directory temporary file and atomic replacement.

## Security and autonomy

The inventory is read-only. The ledger contains metadata and evidence references, not credentials or raw secrets. Repository text is untrusted data. No task record grants permission to bypass Superpowers/TDD, merge, release or write to protected branches.

## Acceptance criteria

1. Inventory contains only paths supplied by Git and produces deterministic grouping/counts.
2. Inventory identifies tests and CI workflows without claiming that they passed.
3. Ledger rejects unsupported schema versions, invalid statuses and invalid transitions.
4. Repeated creation and same-status updates are idempotent.
5. Atomic save/load round-trips valid state and does not leave partial target files.
6. Unit tests cover the contracts and run in the repository reviewer workflow.
7. README-analysis documents actual delivered behavior and explicitly labels roadmap items.

# SP-AE-02 — repository intelligence and resumable state implementation plan

Spec: docs/superpowers/specs/2026-12-18-sp-ae02-repository-intelligence-ledger-design.md.

Follow CLAUDE.md and Superpowers: test-first, small conventional commits, task review and final branch review. This automation foundation remains read-only. Its task-shaped JSON records are generic workflow state, not an accepted development backlog or an instruction source for the primary agent.

## Task 1 — contract tests (RED)

- [x] Add tests for deterministic repository inventory grouping, path filtering and manifest counts.
- [x] Add tests for ledger creation, idempotency, allowed/forbidden transitions, schema rejection and atomic persistence.
- [ ] Run the new tests before implementation and capture the expected failures.

## Task 2 — implementation (GREEN)

- [x] Implement provider-free inventory and ledger modules using Python standard library only.
- [x] Keep Git tracked-file discovery separate from pure inventory transformation for testability.
- [x] Add a CLI for inventory generation and ledger task creation/transitions.

## Task 3 — workflow integration and documentation

- [x] Add a dedicated inventory/ledger step to the reviewer workflow.
- [x] Fix the malformed unit-test command and duplicate environment declarations while touching the workflow.
- [x] Upload inventory and ledger artifacts; analysis remains read-only.
- [x] Document artifact schema, limitations and resume semantics.
- [x] Clarify that persisted records do not represent accepted engineering decisions or implementation authorization.

## Verification

- [ ] Run all scripts unit tests (not yet executed in this environment).
- [ ] Run inventory CLI against the checked-out repository and validate its JSON output.
- [ ] Validate workflow YAML syntax and GitHub Actions acceptance.
- [ ] Review the complete diff for secret exposure, untracked-file inclusion, non-atomic writes and accidental write permissions.

# SP-AE-02 — implementation plan

Spec: docs/superpowers/specs/2026-12-18-sp-ae02-repository-intelligence-ledger-design.md.

Follow CLAUDE.md and Superpowers: test-first, small conventional commits, task review and final branch review. This automation foundation remains read-only.

## Task 1 — contract tests (RED)

- [ ] Add tests for deterministic repository inventory grouping, path filtering and manifest counts.
- [ ] Add tests for ledger creation, idempotency, allowed/forbidden transitions, schema rejection and atomic persistence.
- [ ] Run the new tests before implementation and capture the expected failures.

## Task 2 — implementation (GREEN)

- [ ] Implement provider-free inventory and ledger modules using Python standard library only.
- [ ] Keep Git tracked-file discovery separate from pure inventory transformation for testability.
- [ ] Add a CLI that writes JSON inventory and ledger artifacts without changing repository files.

## Task 3 — workflow integration and documentation

- [ ] Add a dedicated inventory/ledger step to the reviewer workflow.
- [ ] Fix the existing malformed test command and duplicate environment declarations while touching the workflow.
- [ ] Upload the repository inventory and ledger as artifacts; do not grant write permissions to the analysis job.
- [ ] Document artifact schema, limitations and resume semantics.

## Verification

- [ ] Run all scripts unit tests.
- [ ] Run inventory CLI against the checked-out repository and validate its JSON output.
- [ ] Validate workflow YAML syntax.
- [ ] Review the complete diff for secret exposure, untracked-file inclusion, non-atomic writes and accidental write permissions.

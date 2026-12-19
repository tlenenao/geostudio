# SP-AE-03 — implementation plan

Spec: docs/superpowers/specs/2026-12-18-sp-ae03-agent-capability-and-evidence-contract.md.

## Task 1 — role and action registry
- [x] Define specialist roles with purpose, outputs, action classes and enabled state.
- [x] Enforce fail-closed action validation.
- [x] Keep branch-writing role disabled and merge/secrets actions prohibited.
- [x] Add deterministic unit tests.

## Task 2 — evidence ledger
- [x] Define a separate observation schema rather than overloading the task ledger.
- [x] Validate commit-pinned repository evidence, dated external research and exact test command/exit-code evidence.
- [x] Add stable deduplication and preserve primary/human decisions across repeat sightings.
- [x] Restrict triage/accept/reject transitions to primary agent or human.
- [x] Add deterministic persistence and transition tests.

## Task 3 — workflow integration
- [x] Initialize/validate and restore a dedicated intelligence ledger in the reviewer workflow.
- [x] Persist only the ledger file on its own automation branch.
- [x] Add CI compile/test coverage and documentation.

## Task 4 — runtime delegation (future spec required)
- [ ] Compare scheduled specialist passes, event-triggered analysis, on-demand delegation and hybrid orchestration.
- [ ] Implement provider/model routing by role and task budget.
- [ ] Add tool adapters only after their security boundaries and deterministic tests are specified.
- [ ] Evaluate precision, useful findings, counter-evidence rate, latency and cost.
- [ ] Do not enable implementation writes until branch isolation, sandboxing and approvals are tested.

## Verification
- Run all Python unit tests.
- Run the intelligence ledger CLI against a temporary path and validate the resulting JSON.
- Run workflow YAML and repository workflow contract checks.
- Review every new action permission and state-branch invariant.

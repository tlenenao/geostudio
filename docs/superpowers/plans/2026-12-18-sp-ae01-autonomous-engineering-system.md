# SP-AE-01 — execution plan

Spec: docs/superpowers/specs/2026-12-18-sp-ae01-autonomous-engineering-system-design.md.

The repository's normal workflow applies: one focused commit per task, TDD, task review and final branch review. This first increment deliberately implements only the deterministic work-packet contract; it does not yet grant agents code-writing authority.

## Task 1 — TDD work-packet contract

- [x] Add scripts/test_engineering_contract.py first.
- [x] Define tests for valid packets, missing test-first cases, phase ordering, autonomy boundaries and rendered safety instructions.
- [x] Implement scripts/engineering_contract.py using only the Python standard library.
- [ ] Run python3 -m unittest scripts.test_engineering_contract -v and record the actual result.
- [ ] Falsify the test-first guard by temporarily removing the test plan and confirm rejection (without committing the mutation).

## Task 2 — repository vision and contributor entry points

- [ ] Add the Autonomous Engineering System section to the root README.
- [ ] Link this spec and plan from the README.
- [ ] Clarify that the existing Claude/Superpowers workflow remains authoritative.

## Task 3 — next implementation slice (separate spec/plan required)

- [ ] Inventory actual CI commands, test suites, module boundaries and existing test coverage.
- [ ] Define a versioned task ledger with idempotent task transitions and resumability.
- [ ] Add tests before implementing ledger transitions.
- [ ] Add provider capability/health records without treating /v1/models as proof of completion capability.
- [ ] Produce a read-only engineering report artifact.

## Acceptance

- The contract tests pass in CI.
- Invalid or unsafe work packets fail closed.
- The README links to the vision and clearly distinguishes delivered functionality from roadmap.
- No model can merge, release or write to protected branches.
- Unexecuted tests and unverified capabilities remain explicitly marked as such.

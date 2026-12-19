# SP-AE-01 — execution plan

Spec: docs/superpowers/specs/2026-12-18-sp-ae01-autonomous-engineering-system-design.md.

The repository's normal workflow applies: one focused commit per task, TDD, task review and final branch review. This plan establishes guardrails and a deterministic work-packet contract; it does not prescribe a fixed hierarchy in which secondary models generate tasks for a primary model.

## Task 1 — TDD work-packet contract

- [x] Add tests for valid packets, missing test-first cases, phase ordering, autonomy boundaries and rendered safety instructions.
- [x] Implement scripts/engineering_contract.py using only the Python standard library.
- [ ] Run python3 -m unittest scripts.test_engineering_contract -v and record the actual result.
- [ ] Falsify the test-first guard by temporarily removing the test plan and confirm rejection (without committing the mutation).

## Task 2 — repository vision and contributor entry points

- [x] Add the Autonomous Engineering System section to the root README.
- [x] Link this spec and plan from the README.
- [x] Clarify that the existing Claude/Superpowers workflow remains authoritative.
- [x] Clarify that Sonnet/Opus are examples of primary agents, not fixed architectural identities.
- [x] Separate secondary-agent observations from primary-agent engineering decisions.
- [x] Add an explicit open reflection section for unresolved interaction patterns.

## Task 3 — next design increment (separate spec/plan required)

- [ ] Compare asynchronous intelligence, on-demand delegation, independent challenge and hybrid interaction.
- [ ] Define how the primary agent discovers, requests and consumes secondary-agent capabilities.
- [ ] Define evidence, uncertainty, disagreement, freshness and provenance handling.
- [ ] Decide whether the current generic state ledger needs a distinct observation/evidence schema.
- [ ] Define approval boundaries before any delegated implementation or branch-writing capability.
- [ ] Prototype the smallest interaction experiment and evaluate quality, latency, cost and false positives.

## Acceptance

- The contract tests pass in CI.
- Invalid or unsafe work packets fail closed.
- The README distinguishes delivered functionality from roadmap and ends its architecture section with open interaction questions.
- Secondary agents do not receive implicit authority to prioritize or create executable development work.
- No model can merge, release or write to protected branches.
- Unexecuted tests and unverified capabilities remain explicitly marked as such.

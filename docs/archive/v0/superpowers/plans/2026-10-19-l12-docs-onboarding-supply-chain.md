# Lot L12 : plan d'exécution

Spec : `docs/archive/v0/superpowers/specs/2026-10-19-l12-docs-onboarding-supply-chain-design.md`.
Un commit par tâche, TDD là où une logique existe.

1. AUD-123 : tests des budgets de limiteur et de `cdc.main.run` (5bc0d0c2).
2. AUD-125 : contrat de couches, types, cliquet mypy, CI (a884838d).
3. AUD-111/112/113 : lockfile export-worker, licences, Dependabot, compose prod, `mc` sha256, cosign (91ff48f8).
4. AUD-137 : trois E2E stabilisés (78b3a78d).
5. AUD-118/139 : README, guides, catalogue MCP généré, seed, lien Aide (1bbaf13c).
6. AUD-138 : contributeurs et marge du filet de bundle.
7. AUD-150 : bornes du terrain de carte (76a5a5e6).
8. Portes : pytest core complet (base propre, port 55480), ruff, mypy strict + cliquet, lint-imports,
   shell test/lint/format/build, E2E complet, pre-commit.
9. Inventaire des reliquats : `docs/revue/audit-2026-10-16/100-reliquats-partiels.md`.

# Audit des leviers CI (issue #276)

Date : 2026-12-22. Constat par lecture du dépôt (`grep` des workflows, `.pre-commit-config.yaml`,
`core/pyproject.toml`, `shell/package.json`, `scripts/`). **Aucun outil ajouté, aucun workflow modifié.**
Les chiffres de durée/coût ne sont pas mesurés ici. Ne ferme pas l'issue (`Refs #276`).

## 1. État réel (22 workflows)

| Contrôle | Où | Déclencheur | Bloquant ? |
|---|---|---|---|
| ruff (check, format), mypy `--strict` ciblé, import-linter (`lint-imports`) | `ci.yml` job `core`, pre-commit | PR/push | oui |
| ruff `select = E,F,I,UP,B` (`core/pyproject.toml:208`) : F401/F841 attrapent import/variable inutilisés | idem | idem | oui |
| `noUnusedLocals/Parameters` + règle ESLint `no-unused-vars` côté shell (`shell/tsconfig*.json:15`) ; `lint:i18n-unused` | `shell` | PR | oui |
| Tests core par shards + couverture ≥ seuil ; Vitest + couverture ; Playwright (mocké) | `ci.yml` | PR | oui |
| **Hypothesis** : 7 fichiers de tests à oracles (`core/tests/test_oracle_*.py`, `test_pipeline_units.py`) | `ci.yml` (dans les tests) | PR | oui |
| **Schemathesis 4.35.0** (`scripts/ci/dast.sh`, check `not_a_server_error`, liste `dast-known-failures.txt`) | `ci.yml` job `stack-smoke`, ligne 525 | PR | oui (hors échecs connus) |
| **mutmut 3.10** sur 5 modules de sécurité (`core/pyproject.toml:608`, `mutation.yml`) | nocturne 02:17 + manuel ; ouvre l'issue `mutation-nightly` | planifié | non (issue) ; **planchers `mutation_thresholds.json` à 0.0 pour 4 modules sur 5, 0.5 pour `egress_guard`** : le seuil ne garde presque rien |
| CodeQL (python, javascript-typescript), gitleaks (historique complet), Trivy (images), pip-audit `--strict`, `check-npm-audit` (accepted-risk épinglé), Dependabot (uv, npm, github-actions, docker, compose, helm) | `codeql.yml`, `gitleaks.yml`, `ci.yml`, `_build-and-push.yml`, `dependabot.yml` | PR / hebdo | oui sauf SARIF informatif |
| SBOM + cosign keyless, vérification d'images | `release.yml`, `publish-edge.yml`, `scripts/verify-images.sh` | release | oui |
| **actionlint** (hook pre-commit uniquement, `.pre-commit-config.yaml:94`) | pre-commit | commit | local ; pas de job CI dédié identifié |
| Actions épinglées par SHA, `permissions:` par workflow, `persist-credentials: false` | tous les workflows | n/a | par convention, **sans garde automatique** |
| axe-core (`a11y-audit.spec.ts`, ~17 pages), conformité OGC/STAC, `api-breaking`, `api-types-drift`, `feature-health`, `release-freeze`, `claude-md-size` | `ci.yml` | PR | oui |
| mkdocs `--strict` (`mkdocs.yml:7`) : liens **internes** et nav | `docs.yml` | doc | oui ; **liens externes non vérifiés** |
| Parcours nocturnes, cold-install, upgrade-test, restore-drill, connectors-real, tiles-bench, agentic-bench | workflows dédiés | cron/manuel | non/issue ; plusieurs jamais joués sur runner (cf. `docs/revue/2026-12-22-actions-proprietaire.md`) |

## 2. Candidats absents (vérifié par `grep -rIli` sur `.github`, `.pre-commit-config.yaml`, `core/pyproject.toml`, `shell/package.json`, `scripts`, `Makefile`)

| Outil | Présent ? | Valeur pour GeoStudio | Recouvrement | Bruit / coût | Verdict |
|---|---|---|---|---|---|
| **zizmor** (sécurité des workflows) | non | **forte** : 22 workflows, secrets Docker Hub, jetons, `workflow_run`, injections `${{ }}` ; la CI a déjà été durcie à la main (commits `476d4ee7e`, `2b9f6e138`) sans garde pour empêcher la régression | complète actionlint (syntaxe) ; recouvre CodeQL Actions s'il est activé (non : seuls python et js-ts) | faible (secondes, sans compte, binaire/`uvx`) ; quelques faux positifs à lister | **à intégrer** |
| **OpenSSF Scorecard** | non | moyenne : indicateur externe, vérifie SHA pinning, protection de branche, PVR, tokens | recouvre une partie de zizmor et de `SECURITY.md` | action officielle gratuite, mais publication de résultats = intégration externe optionnelle ; rapport SARIF possible sans compte | **tester** (SARIF seul, informatif) après zizmor |
| **lychee** (liens) | non | moyenne : docs bilingues, ADR, README ; mkdocs ne vérifie que l'interne | partiel avec `--strict` | liens externes instables → bruit, à planifier hebdomadaire non bloquant | **tester** (hebdo, non bloquant, liens externes seulement) |
| **vulture** | non | faible : ruff F401/F841 couvre imports/variables ; code mort de fonctions/routes mal vu à cause de FastAPI/pytest (décorateurs) | élevé | faux positifs nombreux | **écarter** |
| **deptry** (dépendances) | non | moyenne : détecte dépendances déclarées non importées et l'inverse ; utile pour l'extra `connectors` (`OPTIONAL_DRIVERS`) | `pip-audit` ne le fait pas | modéré (config pour imports optionnels) | **veille** |
| **Knip** (shell) | non | faible/moyenne : `noUnused*` + eslint couvrent le local ; Knip trouve fichiers/exports orphelins (le dépôt a déjà vécu des orphelins, ex. `ConfirmDialog.tsx`) | partiel | config plus lourde (entrées Vite, scripts) | **veille** |

Outils déjà présents mais **sous-exploités** : mutmut (planchers à 0), Hypothesis (7 fichiers, cantonnés aux
oracles de données ; aucune propriété sur le moteur d'autorisation, `app/sharing/`), Schemathesis
(un seul check, `not_a_server_error`, alors que l'OpenAPI permettrait `response_schema_conformance` ;
non évalué ici), actionlint (hook local seulement).

## 3. Angles morts réels (priorisés)

1. **Régression de durcissement des workflows** : aucune vérification automatique des permissions, des
   injections de contexte, ni du `persist-credentials`. → zizmor.
2. **Mutation sans dents** : 4 planchers à 0.0 ; un score qui s'effondre ne se verrait pas. → relever les
   planchers après un premier run réel (jamais joué sur runner, REV-407/#273), sans seuil arbitraire.
3. **Autorisation sans tests de propriétés** (`can()`, partages) : Hypothesis sur les invariants de
   `app/sharing/authorization.py`. Valeur forte, déjà dans les dépendances.
4. **Liens externes morts** dans la doc publiée. → lychee, non bloquant.
5. **Dérive de dépendances déclarées** (extras optionnels). → deptry, plus tard.

## 4. MVP recommandé (coût/valeur, séquencé)

Principe : zéro compte, zéro SaaS, zéro secret, exécution native Actions, rien de bloquant au début.

| Ordre | Action | Fichiers concernés | Déclencheur | Seuil initial | Coût |
|---|---|---|---|---|---|
| 1 | **zizmor** en mode audit sur `.github/workflows/**` et `.github/actions/**` | nouveau `.github/workflows/zizmor.yml` (permissions `contents: read`, `persist-credentials: false`, `uvx zizmor==<version épinglée>`), éventuel `.github/zizmor.yml` pour les exceptions justifiées | PR touchant `.github/**` + hebdo | **informatif** d'abord ; bloquant dès que le premier rapport est à zéro finding non justifié | très faible |
| 2 | Brancher **actionlint** en CI (déjà au hook) | `ci.yml` ou même workflow que zizmor | PR touchant `.github/**` | bloquant (le hook l'impose déjà) | très faible |
| 3 | **Relever les planchers mutmut** depuis le premier run réel | `core/scripts/mutation_thresholds.json` | existant (nocturne) | plancher = score mesuré − marge fixée une fois | nul (données) |
| 4 | **Hypothesis sur `app/sharing/authorization.py`** (invariants : un refus explicite l'emporte, pas de lecture transitive D13, monotonie des partages) | `core/tests/` | PR (suite normale) | bloquant (test) | moyen (écriture) |
| 5 | **lychee** sur `docs/` et `README.md`, liens externes seuls | nouveau workflow planifié | hebdo | non bloquant ; ouvre une issue comme `mutation-nightly` | faible |
| 6 | Scorecard (SARIF, informatif) ; élargir Schemathesis (`response_schema_conformance`) à évaluer | workflow dédié | hebdo | informatif | faible |

Hors MVP : deptry et Knip (veille), vulture (écarté). La montée en exigence se fait outil par outil :
informatif, puis bloquant seulement quand le rapport est propre, jamais avec un seuil fixé sans mesure.

## 5. Non vérifié

Durées réelles des jobs, taux de faux positifs de zizmor sur ce dépôt (non exécuté), activation effective
de Dependabot/PVR/Workflow permissions côté GitHub (réglages non lisibles depuis le code), score réel des
mutants (aucun run), conformité des réponses à l'OpenAPI sous Schemathesis.

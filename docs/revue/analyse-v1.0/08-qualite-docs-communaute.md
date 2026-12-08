# 08 — Stratégie de test, documentation, expérience contributeur, préparation open-source

Analyse du 2026-12-06 sur `analyse-v1.0` (= `v0.2.0`, `5bb44ab8`). Lecture seule, comptages par grep/wc,
durées CI lues dans le run `47581329137` (push `main`, 2026-12-05). Aucune suite lancée.

## 1. État des lieux mesuré

### Pyramide de tests

| Étage | Volume | Exécution | Remarque |
|---|---|---|---|
| Cœur pytest | 634 fichiers, ~5 505 `def test_` (+269 `parametrize`) | CI, 4 shards : 10,4 / 13,8 / 11,9 / 18,3 min (somme 54 min, mur ~18 min) | 150 fichiers / 228 marques `postgis` ; skip silencieux **local seulement**, échec en CI (`CORE_REQUIRE_DB=1`, `core/tests/conftest.py:91-98`, `.github/workflows/ci.yml:63`) |
| Shell Vitest | 374 fichiers, ~3 339 `it/test` | CI job `shell` 11,8 min (avec E2E + build) | seuils : lignes 89,8 / branches 81 / fonctions 80,6 (`shell/.coverage-threshold`) |
| E2E Playwright **mocké** | 120 specs, ~304 tests, 492 `page.route`, `e2e/mocks.ts` 1 083 l. | CI, `retries: 2` | 0 import des types OpenAPI générés dans `e2e/` hors journeys |
| E2E parcours **stack réelle** (`e2e/journeys`) | 102 specs, ~765 tests, 20 `bug()` (fixme) | **jamais en CI** (`playwright.config.ts:19` les exclut, aucun workflow ne lance `e2e:journeys`) | mode `AUDIT_VERIFY=1` (`e2e/journeys/_fixtures/verify.ts:8-9`) |
| E2E OIDC réel | 3 specs, 5 tests | CI 5 min | |
| Fumée stack composée | `scripts/ci/stack-smoke.sh` (123 l.) | CI 7,2 min | |
| Tests de propriété / mutation | **0** (`hypothesis`, `fast-check`, `mutmut`, `stryker` absents de `core/pyproject.toml` et `shell/package.json`) | — | seul audit par mutation : d31 manuel (~30 mutants) |

« ~47 min » du brief : **faux aujourd'hui** ; le cœur coûte 54 min-CPU mais 18 min de mur grâce au sharding (déséquilibre 1,8×).

### Documentation et communauté

| Élément | Mesure |
|---|---|
| `docs/` | 446 k lignes Markdown ; `docs/superpowers/` 409 fichiers / **412 k lignes** (176 specs + 232 plans ; aucune spec/plan modifié depuis le 2026-11-01) ; historique continu 8 268 l. ; `docs/revue/` 388 fichiers |
| Guides utilisateur `docs/guides/` | 10 fichiers, 618 l. (41 à 58 l. par guide hors widget) ; **français seul** ; catalogue MCP généré et testé (`core/tests/test_mcp_catalog_doc.py`) ; liens testés (`test_docs_links.py`) |
| ADR | 27 (0001-0029, 0023/0026 réservés) ; aucun ADR « politique de version / stabilité d'API » |
| Fichiers communautaires | README (202 l., FR), CONTRIBUTING (158, EN), CHANGELOG (671, EN, Keep a Changelog + SemVer), SECURITY (77, EN), CODE_OF_CONDUCT ; **absents** : GOVERNANCE, MAINTAINERS, SUPPORT, CODEOWNERS, devcontainer, Makefile/justfile |
| Site de doc / démo publique | aucun (pas de mkdocs/docusaurus) ; aucune URL de démo dans le README (`README.md:64-70`) |
| Communauté GitHub | 0 étoile, 0 fork, Discussions désactivées ; PR : 142 du propriétaire, 125 Dependabot, **0 externe** |
| Bilan de fonctionnalités | 346 fonctionnalités, médiane 98,7 ; rendu daté **2026-10-19** (`docs/revue/bilan-fonctionnalites.md:3`), 106 commits depuis |
| Processus | `CLAUDE.md` 894 l. / plafond 900 (`.claude-md-size-threshold`), ~79 Ko chargés à chaque session ; 4 562 commits, trailers Claude sur ~2 850 |
| Versions | tag `v0.2.0`, Helm `0.2.0` ; mais `core/pyproject.toml:3`, `shell/package.json:4`, `desktop-etl/src-tauri/tauri.conf.json:4` = **0.1.0** ; `core/openapi.json` `info.version` = 0.1.0 |

## 2. Forces à préserver

- Portes CI qui transforment la discipline en contrainte : inventaire des surfaces (`test_feature_inventory.py`), déployabilité, dérive OpenAPI (`api-types-drift`), taille de `CLAUDE.md`, liens de doc, catalogue MCP généré.
- Base réelle obligatoire en CI (P27.01) : le piège « postgis skippe en vert » est fermé côté CI.
- Fumée sur stack composée + OIDC réel en CI : le trou « vert en CI, cassé en vrai » (RC-1 à RC-4) a un filet.
- Tests de sécurité falsifiés (d31 : `decide()` 4/4, gardes d'egress, `safeReturnTo`) ; budgets de rate-limit désormais épinglés (`core/tests/test_ratelimit_budgets.py:29`, AUD-123 volet 1 **fermé**).
- Transparence : CHANGELOG avec notes de rupture consolidées, backlog REV chiffré, README qui liste ce qui n'est pas stable (`README.md:173-180`).

## 3. Constats

Classés par valeur/effort décroissant.

| id | type | constat | preuve | impact | effort | v1.0 |
|---|---|---|---|---|---|---|
| QDC-01 | améliorer | **Versions incohérentes** : release `v0.2.0` alors que cœur, shell, desktop et la spec OpenAPI publiée disent 0.1.0. La porte de release ne vérifie que `.env.example`. CONTRIBUTING exige pourtant le bump (étape non suivie pour 0.2.0). | `core/pyproject.toml:3`, `shell/package.json:4`, `core/openapi.json` (`info.version`), `core/app/main.py:206-213` (repli `_core_version()` = pyproject), `.github/workflows/release.yml:29`, `CONTRIBUTING.md:101`, commit `b6d4953f` (5 fichiers, aucun manifeste) | fort | S | bloquant |
| QDC-02 | améliorer | Docs contributeur **périmées vs code** : release « trois images … `latest` » (en réalité 9-10, sans `latest`), Node 22 (CI en Node 26), SECURITY « `v0.1.x` ». | `CONTRIBUTING.md:106-110`, `CONTRIBUTING.md:14` vs `ci.yml:323`, `README.md:74`, `SECURITY.md:5` | moyen | S | bloquant |
| QDC-03 | améliorer | **Aucun test de propriété ni d'oracle métier** : la justesse des chiffres (agrégats, tampons, aires, reprojections, cross-filter) n'est prouvée que par des exemples choisis. SP-L0 a dû corriger 12 défauts de « chiffres justes » restés verts. Pas de `hypothesis`, pas de comparaison systématique DuckDB↔PostGIS↔Shapely/pyproj. | `core/pyproject.toml` (aucune dépendance), grep `hypothesis` = 0 hors un commentaire (`core/tests/test_audit_findings.py`), CLAUDE.md § SP-L0 | critique | M | bloquant |
| QDC-04 | améliorer | **Le score « santé » ne mesure pas la justesse** : sous-score tests = % de lignes couvertes + présence d'une spec E2E qui cite la route. Une médiane de 98,7 coexiste avec des dizaines d'AUD ouverts. Risque de lecture trompeuse par un externe. | `core/scripts/feature_health/coverage_facts.py:184-213`, `docs/revue/bilan-fonctionnalites.md:5` | fort | S (doc) / M (pondérer par oracles) | bloquant (doc) |
| QDC-05 | améliorer | **Traité (couloir v0.4-E, plan `docs/superpowers/plans/2026-12-06-v04-e-etl-isole-reel-ci.md`, 2026-12-07)** : nocturne `nightly-journeys` de 32 parcours sur stack réelle OIDC (rapport, issue en cas d'échec), 17 `bug()` basculés en `test()` et 3 en quarantaine (REV-410/411/412) ; série de 7 nuits vertes non suivie automatiquement. Constat d'origine : **102 specs de parcours sur stack réelle (~765 tests) jamais exécutées en CI** ; 20 `bug()` en fixme. Le filet E2E en CI est mocké. | `shell/playwright.config.ts:19`, `shell/package.json:13`, grep `journeys` dans `.github/workflows` = 0, `shell/e2e/journeys/_fixtures/verify.ts:9` | fort | M | bloquant (sous-ensemble nocturne) |
| QDC-06 | améliorer | **Mocks E2E non typés** : 492 `page.route` + `mocks.ts` (1 083 l.) sans lien avec les types générés ; la dérive mock↔API est déjà arrivée (`pipeline-builder.spec.ts`, kind `app` servi à la place de `pipeline`). | `shell/e2e/mocks.ts`, 0 import de `generated/core-schema` dans `e2e/` hors journeys, CLAUDE.md § Comment on travaille | fort | M | souhaitable |
| QDC-07 | améliorer | **Traité (couloir v0.4-E, plan `docs/superpowers/plans/2026-12-06-v04-e-etl-isole-reel-ci.md`, 2026-12-07)** : `retries: 0`, quarantaine nominative datée (`shell/e2e/quarantine.json`, refusée par `npm run lint` après 14 jours). Constat d'origine : `retries: 2` en CI masque les instables ; aucune mesure de flakiness publiée. `analytics-context.spec.ts` signalé rouge depuis le 2026-10-17 et 2 tests cœur « intermittents » documentés. | `shell/playwright.config.ts:8`, CLAUDE.md § Comment on travaille / § Commandes | moyen | S | bloquant (retries 0 + quarantaine explicite) |
| QDC-08 | améliorer | La suite cœur tourne en **configuration permissive** : `CORE_ENV=development`, op expérimentales allumées, PoW éteinte, `If-Match: *` injecté. Les défauts livrés (flags éteints, prod) ne sont exercés que par quelques fichiers. AUD-008 (d31 n°8) **toujours vrai**. | `core/tests/conftest.py:37,40,43`, `:51-62` | moyen | S | souhaitable |
| QDC-09 | améliorer | Pas de **politique de stabilité d'API** : `/v1` a connu une rupture en 0.2.0 (If-Match obligatoire), sans règle écrite de dépréciation (en-têtes `Deprecation`/`Sunset`, délai, périmètre public : REST, MCP, `AppConfig`, manifeste SDK, variables d'env). Le SDK se dit lui-même instable « tant que la v1 n'est pas déclarée stable ». | `core/app/main.py:216-234` (conventions sans stabilité), `docs/guides/2026-07-13-ecrire-un-widget-web-component.md:34-35`, aucun ADR | critique | M | bloquant |
| QDC-10 | enrichir | Pas de **politique de support** (LTS, durée des correctifs de sécurité, fenêtre de migration). SECURITY : « dernier tag et `main` seulement, pas de backport ». | `SECURITY.md:5-10` | fort | S | bloquant |
| QDC-11 | améliorer | **Gouvernance et bus factor** non documentés : 1 humain, 0 PR externe, pas de GOVERNANCE/MAINTAINERS/CODEOWNERS ; le développement par agents n'est expliqué qu'en une phrase. Un externe ne sait ni qui décide, ni comment une PR humaine est revue, ni ce qui se passe si le mainteneur s'arrête. | `README.md:181-182`, `docs/adr/README.md:39`, `gh pr list` (0 externe) | fort | S | bloquant |
| QDC-12 | améliorer | **CONTRIBUTING fait porter au contributeur toute la suite** (5 commandes vertes dont `pytest` complet : 54 min-CPU, PostGIS construit, helm, Chromium, Docker). Aucun point d'entrée unique (`make test`, devcontainer), pas de recette « tester seulement mon module ». | `CONTRIBUTING.md:53-57`, `docs/runbooks/2026-10-19-environnement-de-test.md:9-12`, absence de Makefile/`.devcontainer` | fort | M | bloquant |
| QDC-13 | améliorer | **Docs FR seules** alors que l'app est bilingue (L11) et que CONTRIBUTING/SECURITY/CHANGELOG sont en anglais : mélange de langues, et guides inaccessibles au public non francophone. | `docs/guides/*.md`, `README.md` (FR), `CONTRIBUTING.md`/`CHANGELOG.md` (EN) | fort | M | souhaitable (README + démarrage EN bloquants si cible internationale, cf. Q1) |
| QDC-14 | enrichir | **Pas de site de documentation ni de référence d'API publiée** : l'OpenAPI n'est lisible qu'en lançant la stack (`/docs`). Pas de version de doc par release. | `README.md:97`, absence de mkdocs/docusaurus | moyen | M | souhaitable |
| QDC-15 | améliorer | Guides **trop minces** pour une 1.0 (41-58 l. chacun) : pas de référence CEL, pas de référence des ~91-121 op de pipeline générée, pas de référence des variables d'env (222 lignes dans `.env.example`), pas de guide de montée de version hors runbook daté. | `wc -l docs/guides/*`, `.env.example` | fort | L | bloquant (env + op + CEL générées) |
| QDC-16 | enrichir | Pas de **démo publique** ni de captures ; le premier contact exige `docker compose up` de 12 services. d29 n°4 (seed) **fermé** (carte, dataset, pipeline : `core/scripts/seed_demo.py:140,173,183`). | `README.md:64-70` | moyen | M | souhaitable |
| QDC-17 | optimiser | `docs/superpowers/` = 412 k lignes de specs/plans d'exécution, intouchés depuis 5 semaines, liés depuis CONTRIBUTING comme « contexte » : bruit pour un externe, recherche polluée. | `CONTRIBUTING.md` § Where to find context, `ls docs/superpowers/{specs,plans}` (408) | moyen | S | souhaitable |
| QDC-18 | améliorer | `CLAUDE.md` à **894/900 lignes**, mélange décisions figées, récit de livraison (~150 lignes « Livré ») et pièges ; c'est aussi le « guide de travail » pointé aux humains. Le plafond sera atteint à la prochaine clôture. | `CLAUDE.md`, `.claude-md-size-threshold` | moyen | S | souhaitable |
| QDC-19 | améliorer | Bilan de fonctionnalités **périmé de 7 semaines** (fraîcheur non bloquante par conception) ; taxonomie de domaines incohérente (« Carte » 28, « Cartes » 4, « Cartographie » 8). | `docs/revue/bilan-fonctionnalites.md:3,35-37`, `ci.yml:514` | faible | S | souhaitable |
| QDC-20 | améliorer | `cdc/main.run()` (alimente tout le lac) : d31 n°3 / AUD-123 volet 2 — 11 tests dans `test_cdc_main.py` ; couverture de `run()` non revérifiée ici. | `core/tests/test_cdc_main.py` (nv pour la couverture) | moyen | M | souhaitable |
| QDC-21 | enrichir | Pas de **test de mutation** même ciblé (autorisation, egress, sandbox SQL, quotas) ; d31 l'a fait une fois à la main. | absence de `mutmut`/`stryker` | moyen | M | souhaitable (nocturne sur 5 modules) |
| QDC-22 | améliorer | Sharding cœur déséquilibré (18,3 vs 10,4 min) : le mur CI dépend du shard 3. | run CI `47581329137` | faible | S | post-1.0 |
| QDC-23 | améliorer | 16 fichiers `core/app` sans en-tête SPDX ; convention « non automatisée » alors que `scripts/add-license-headers.py` existe. | `CONTRIBUTING.md` § License headers, grep SPDX | faible | S | souhaitable (hook pre-commit) |
| QDC-24 | améliorer | Titre OpenAPI hérité « GeoStudio Builder Service ». | `core/app/main.py:277` | faible | S | souhaitable |
| QDC-25 | améliorer | Pas de DCO/CLA ni de processus de revue d'une PR humaine (gabarit orienté specs/plans `docs/superpowers`). | `.github/PULL_REQUEST_TEMPLATE.md` | moyen | S | souhaitable |

Items d'audit revérifiés : AUD-123 (budgets) **fermé** ; AUD-124 noyau extrait dans `core/app/egress_guard.py:45` (hors domaine, à confirmer par le domaine sécurité) ; AUD-139 **fermé** (runbook) ; d29 n°1 (README périmé) **fermé** ; d29 n°2/3 (guides, MCP) **fermés mais minces** (QDC-15) ; d31 n°8 = AUD-008 **ouvert** (QDC-08).

## 4. Ce que « parfait en 1.0 » veut dire pour ce domaine

| # | Porte go/no-go | Mesure |
|---|---|---|
| P1 | Justesse prouvée | ≥ 1 test de propriété ou d'oracle indépendant (Shapely/pyproj/Postgres) par famille de calcul exposé : agrégats, temporels, géométrie, reprojection, tuiles ; zéro `bug()` restant dans `e2e/journeys` |
| P2 | Réel en CI | sous-ensemble ≥ 30 % des parcours `e2e/journeys` en job nocturne vert 7 nuits d'affilée ; `retries: 0` sur PR, quarantaine nominative et datée |
| P3 | Version unique | un seul numéro (tag = pyproject = package.json = tauri = Helm = `info.version`), vérifié par la porte de release |
| P4 | Contrat public écrit | ADR « stabilité et dépréciation » couvrant REST `/v1`, MCP, `AppConfig`, manifeste SDK, env ; politique de support dans SECURITY |
| P5 | Contributeur en 30 min | depuis un clone vierge, une commande lance la stack et une commande les tests du module touché (< 10 min), chronométré par un externe ou en CI (job « cold start ») |
| P6 | Doc suffisante | README + démarrage + déploiement en FR **et** EN ; références générées et testées (env, op, CEL, MCP) ; site de doc versionné par release |

## 5. Ce qu'il faut supprimer ou geler avant 1.0

- `docs/superpowers/specs` + `plans` + historique continu : déplacer sous `docs/archive/` (ou branche d'archive), retirer le lien de CONTRIBUTING.
- `docs/revue/2026-09-04-matrice-fonctionnalites.{md,html}` (gelée) et rapports de rejeu datés : archiver.
- Section « Livré » de `CLAUDE.md` : la sortir vers l'historique, ne garder que règles, décisions et pièges.
- Specs `bug()` dont le défaut est fermé : convertir en `test()` ou supprimer.
- Op expérimentales (flag éteint) : hors contrat 1.0, le dire explicitement dans l'ADR de stabilité.

## 6. Questions produit pour Tanguy

1. **Public cible de la 1.0** : francophone (collectivités FR) ou international ? Ça décide si la doc EN est bloquante.
2. **Politique de support** : une LTS (ex. 12 mois de correctifs de sécurité sur 1.0.x) ou « dernier mineur seulement » ?
3. **Gouvernance** : accepter des PR humaines externes en 1.0 (et alors : qui relit, DCO ?), ou annoncer « contributions par issues seulement » ?
4. **Démo publique** : hébergée (coût, modération) ou vidéo/captures seulement ?
5. **Développement par agents** : le revendiquer et documenter les garde-fous (revues, portes CI) dans un `docs/PROCESSUS.md` public, ou le garder dans `CLAUDE.md` ?

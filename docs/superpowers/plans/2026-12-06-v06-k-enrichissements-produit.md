# Couloir K « Enrichissements produit 1.0 » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** livrer avant 1.0 les constats produit de l'analyse v1.0 qu'aucun plan ne couvrait encore
(`_v1-constats-non-planifies.md`) : référentiels français, promesse par persona, interopérabilité,
parité MCP, copilote en flux, conformité, SDK distribué, qualité des runs ETL.

**Architecture :** aucun nouveau moteur. Chaque tâche branche une surface existante : fonds IGN
(`shell/src/map/basemaps.ts`), importeur (`run_import`), renderer WMS Pillow (`app/ows/render.py`),
outbox (`app/outbox/emit.py`), boucle du copilote (`app/copilot/routes.py::_run_turn`), registre
`OPERATIONS`, liens de partage. Une seule migration (0310), un seul ADR (0033).

**Tech Stack :** FastAPI, SQLAlchemy/Alembic, DuckDB spatial, geopandas/pyogrio, defusedxml, Pillow,
FastMCP, React 19 + Vitest + Playwright, MapLibre, Géoplateforme IGN (WMTS/WFS).

## Corrections du 2026-12-08 (relecture préalable, base `dev` `db8edf9a`)

Relecture : `.superpowers/sdd/v1-prod-plan-review.md` ; preuves fichier:ligne revérifiées dans le code avant correction.
Bloquants corrigés dans le texte des tâches :

1. Compteur de routes REST (`core/tests/test_feature_health_rest_surface.py:161`, 289) incrémenté par chaque tâche qui ajoute une route (T2, T5, T13, T15).
2. T3 : `nightly.txt` porte des chemins relatifs à `shell/` (`e2e/journeys/…`) ; `personas.json` et le script suivent cette forme.
3. T7 : OpenAPI + types TS régénérés après le changement de défaut ; `test_flagged_routes_are_indexed_although_absent_from_openapi` adapté aux drapeaux actifs par défaut (trouvé à la revérification, absent de la relecture).
4. T7 : `test_ogc_discovery.py:140` (Tiles absent) et `test_external_basemaps.py:12` (T1, défaut `https://`) ajoutés aux fichiers touchés.
5. T8 : test sur les fixtures réelles (`OutboundWebhook.secret_name`/`created_by` NOT NULL, FK `entity_history.collection_id`).
6. T8/T19 : `test_alert_jobs.py` (pas `test_alerts_jobs.py`), `test_routes.py` (pas `test_configs_routes.py`), `test_mcp_tools_run_analytics_query*.py`.
7. T9 : erreur de validation rendue à l'agent (`ValidationHTTPException.errors` → `McpToolError`), `ApiError(409, …)`.
8. T10 : `EmptyCollectionColumn.sqlType` (pas `type`) ; patch de `defer_resilient`.
9. T13 : `/v1/copilot/turn/stream` ajouté au groupe `llm` du limiteur (`limiter.py:30`).
10. T13 : harnais réel (`client` + `_make_copilot_app` de `test_copilot_routes.py`), plus de fixtures inventées.
11. T14 : lecteur SSE dans `api/domains/copilotStream.ts`, importé dynamiquement (marge de bundle 0,2 Ko).
12. T15/T5 : plus de contrôle natif hors kit (`Textarea` du kit ; `FileInput` créé dans `ui/kit`).
13. T16 : `copilotProviderHost` au premier niveau de `MeResponse` / `Me`, pas dans `MeCapabilities`.
14. T16 : hôte du fournisseur injecté dans `app.auth.routes` (pas d'arête `app.auth → app.copilot`).
15. T18 : `test_pipeline_catalog_v1.py:14` passe à 140.
16. T19 : `filters` ajouté à `ResolvedDataset`/`resolveDataset` (`base.ts`), à `DatasetConfig` et au chemin de rechargement (piège n°5).
17. T21 : portes de T17 conditionnées à son exécution.

Corrections transverses : `gen_mcp_catalog.py` prend le chemin de sortie en argument (pas de `--write`) ; commande mypy de `ci.yml:180`
+ cliquet ; `actionlint` via `pre-commit run actionlint --all-files` ; membre `ErrorCode` dédié de préférence à `code_for_status` ;
mesure de la charge initiale du bundle à chaque tâche shell. Preuves invalidées à la revérification : voir
`.superpowers/sdd/v1-prod-plan-fix-report.md`.

Décisions P1-P14 du contrôleur (option prudente et réversible), **à valider par Tanguy** :

- **P1** (T5) : `FileInput` créé dans `shell/src/ui/kit/` ; la baseline `rawControlBaseline.json` ne remonte jamais.
- **P2** (T2) : chargeur de référentiels masqué quand `externalBasemapsEnabled=false` ; budget de débit propre à la route (5/min) ; allowlist d'egress partagée avec le géocodage, limite documentée.
- **P3** (T1) : les gabarits du builder gardent leurs fonds actuels.
- **P4** (T3) : `e2e/journeys/j08/admin-ui.spec.ts` = parcours nocturne de l'admin système.
- **P5** (T8) : `alert.fired` sans `value` ; tout événement portant un id d'objet n'est émis vers un webhook que si son créateur peut lire l'objet (`can()` à l'émission).
- **P6** (T10/T11) : les outils MCP coûteux consomment le budget de la route REST jumelle (même limiteur, même clé `user:<id>`).
- **P7** (T11) : couche illisible ignorée dans `render_map`, signalée par son id de couche dans `skippedLayers`, sans révéler la collection. T11 reprend aussi les bornes du WMS (sémaphore de rendu, statement timeout) et la plage de zoom des couches.
- **P8** (T13) : à la déconnexion SSE, tour annulé mais quota consommé et audit toujours écrits (tour dans une tâche asyncio détachée à session propre, audit `outcome="cancelled"`, enregistrement d'usage sous `CancelScope(shield=True)`) ; jetons d'un appel LLM en cours perdus (limite écrite) ; flux sous le limiteur `llm`.
- **P9** (T16) : injection plutôt qu'exemption au contrat de couches ; `copilotProviderHost` au premier niveau de `MeResponse`.
- **P10** (T15) : `frame-ancestors` calculé côté serveur à partir de `allowedOrigins` et posé sur la réponse `/embed/:token` (nginx `auth_request` → route interne `GET /v1/share-links/{token}/frame-policy` dans `app.security` ; la CSP de `/embed/` quitte Traefik, dont `customResponseHeaders` écraserait l'en-tête) ; `allowedOrigins` absent de la réponse anonyme `GET /v1/share-links/{token}` ; la conception « contrôle par la page » (`frameOrigin.ts`) est abandonnée ; limite écrite dans `SECURITY.md`.
- **P11** (T17) : paquet construit et testé en CI, **sans publication npm** (ni `NPM_TOKEN`, ni job de publication) ; renverser L10 reste une décision de Tanguy. T17 après H T16 si possible, sinon en dernier.
- **P12** (T19) : filtre de dataset documenté comme **filtre de présentation** (la frontière d'accès reste RLS, limites géographiques, GAP-22) ; amendement A28 marqué « à valider par Tanguy ».
- **P13** (T9) : `expectedEtag` obligatoire sur `update_feature` (`*` = écrasement explicite, comme V11-1).
- **P14** (T18) : vocabulaire `nonNullColumns`/`uniqueColumns` de `transform.validateAttributes`.
- T12 réduit aux variantes non livrées par J (Ollama, Mistral, contenu en segments) ; T21 ne dépend pas des tests de T17 si T17 est reportée.

## Global Constraints

- Couloir **K**, vague v0.6, **en parallèle de H, I, J**, après la fusion de v0.5 (F, G) dans `dev`.
- Base de test : `gs_v1_prod` (conteneur `gs-v1-test`, port 5433). `SCRATCH=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad` (ou le scratchpad de la session).
- Commande cœur type : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-prod`.
- Commande shell type : `cd shell && npx vitest run src/<chemin>.test.ts` ; E2E : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`.
- Migrations réservées : **0310-0319** ; utilisée : **0310** seulement. `down_revision = "0281"` (tête de `dev` au démarrage, `0281_collection_indexes.py:13`) ;
  revérifier par `cd core && uv run alembic heads` et rechaîner si H (0270) ou DEPS fusionne avant.
- REV ouvertes par le couloir : numérotées à partir de **REV-540** (dernière existante : REV-497).
- ADR nouveaux à partir de **0033** ; utilisé : **0033**. Ne pas réutiliser 0030/0031 (H) ni 0032 (I).
- Toute variable d'environnement passe par `app.settings.Settings` (v0.3-B T1) ; toute erreur par `ApiError(status, code, detail)` (v0.3-B T7) — membre dédié d'`ErrorCode` d'abord (`UNPROCESSABLE_CONTENT`, `BAD_GATEWAY`, `NOT_FOUND`, `CONTENT_TOO_LARGE`, `FEATURE_CONFLICTS_WITH_AN_EXISTING_ROW`… : `grep -n " = \"" core/app/error_codes.py`) ; `code_for_status(status)` (`app/errors.py:76`) seulement à défaut.
- Tests cœur : sur PostGIS (fixture `core_db` de v0.3-B T9, ou les fixtures des fichiers de test existants qu'on complète). Jamais de SQLite.
- Toute route/modèle modifié → régénérer OpenAPI + types TS :
  `cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json && cd ../shell && npm run gen:api-types`
  (si H T1 a changé l'incantation — export « tous flags » —, utiliser la sienne). Aussi quand le **défaut d'un drapeau** de capacité change (T7) :
  l'export suit les défauts de `Settings`.
- Toute **route REST nouvelle** → incrémenter `assert len(ids) == 289` de `core/tests/test_feature_health_rest_surface.py:161`
  (valeur au démarrage du couloir) avec un commentaire `# +1 K (<route>)` ; compte attendu en fin de couloir : 293 (T2, T5, T13, T15).
  Si DEPS fusionne avant (retrait de `sharing/propagate`, −1), rechaîner le compte à la fusion.
- Toute surface nouvelle (route REST, outil MCP, route shell) → ligne dans `docs/revue/inventaire-fonctionnalites.jsonl`. Tout outil MCP nouveau →
  `cd core && PYTHONPATH=. uv run python scripts/gen_mcp_catalog.py ../docs/guides/mcp-outils.md` (le 1er argument est le chemin de sortie,
  `scripts/gen_mcp_catalog.py:52-53` ; forme vérifiée par `tests/test_mcp_catalog_doc.py:14` ; il n'y a pas d'option `--write`).
- Tâche shell (T1, T2, T4, T5, T14, T15, T16, T19, T20) : la charge initiale du bundle n'a que 0,2 Ko de marge (32,2 Ko pour 32 exigés).
  Tout code ajouté à un module chargé au démarrage (`api/domains/*`, `api/types.ts` hors types) passe par un `import()` dynamique s'il dépasse
  quelques lignes ; mesurer à chaque tâche : `cd shell && npm run build && node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold`.
  Les pages (`DataPage`, `AppBuilderPage`, éditeur de carte) sont déjà en `lazy()` (`shell/src/shell/routes.tsx:54`).
- Cliquet des contrôles natifs (`shell/src/test/rawControlGuard.test.ts:24,34`, baseline `src/test/rawControlBaseline.json`) : aucun
  `<input|select|textarea>` nouveau hors `shell/src/ui/kit/` (utiliser `Input`, `Textarea`, `NativeSelect`, `FileInput` créé par T5) ; la baseline ne remonte jamais.
- Portes statiques cœur : celles de `.github/workflows/ci.yml:180` (`mypy --strict` sur 22 cibles, dont `app/copilot`, `app/auth`, `app/ratelimit`,
  `app/settings.py`) et le cliquet `ci.yml:198` (`(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json`) ;
  tout code ajouté sous ces cibles est typé. `actionlint` n'est pas sur le PATH : `pre-commit run actionlint --all-files` (`.pre-commit-config.yaml:87-90`).
- Nouvelle méthode d'`ItemClient` : **optionnelle** (`méthode?(…)`) et appelée par `client.méthode?.(…)`, sauf si v0.5-G T8 a imposé le repli unique `unsupported` : suivre alors son patron.
- Textes du shell : toujours via `t()` ; clé ajoutée dans `shell/src/i18n/domains/<d>.ts` **et** `shell/src/i18n/en/<d>.ts`.
- Docs et messages en français ; code et identifiants en anglais. Commits conventionnels en français, `git add` ciblé, terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- RAM : pytest ciblé en foreground, vitest par fichier, aucune stack Docker, aucun build d'image.

## Fichiers partagés (insertions localisées seulement)

`core/app/main.py` (T2 : un `include_router` ; T10 : `bind_app_limiter` ; T15 : routeur `app.security` ; T16 : surcharge de
dépendance), `core/app/ratelimit/limiter.py` (T2 : groupe `referentiels` ; T10 : `consume_rest_budget` ; T13 : `_LLM_RE` ;
T15 : `_SHARE_LINK_RE`), `docker-compose.yml` et `docker-compose.prod.yml` (T7 ; T15 : service `shell`, routeur `shell-embed`),
`shell/nginx.conf` et `shell/Dockerfile` (T15), `.env.example` (T1, T2, T7, T15, T16), `deploy/helm/geostudio/` (T7, T15),
`core/pyproject.toml` (T2 : une couche), `CHANGELOG.md` (T21), `docs/revue/2026-09-04-backlog.md` (T21),
`docs/revue/inventaire-fonctionnalites.jsonl` (T2, T5, T9-T11, T13, T15), `core/tests/test_feature_health_rest_surface.py`
(T2, T5, T13, T15), `shell/src/api/types.ts` (T2, T5, T14-T16, T19, T20), `core/app/mcp/tools/__init__.py` (T9-T11),
`scripts/check_versions.py` (T17), `.github/workflows/ci.yml` (T17), `shell/package.json` (T3).
`shell/src/api/itemClient.ts` n'est **pas** touché (méthodes ajoutées dans des domaines existants).

## Dépendances vers les autres couloirs

| Couloir | Interface consommée | Tâches K concernées |
|---|---|---|
| v0.3-B (fusionné) | `get_settings()`, `ApiError`, `code_for_status`, fixture `core_db`, modules d'op renommés (T16 : `geom2`→`geometry`, `raster2`→`raster_processing`) | toutes |
| v0.4-E (fusionné) | `shell/e2e/journeys/nightly.txt`, `check-nightly-journeys.mjs` (T17) ; D8 (ETL par défaut, T8) | T3 |
| v0.5-F (fusionné) | `DataPage.tsx` (T4), parcours `journeys/j14/wow.spec.ts` (T21), surfaces copilote (T17-T19) | T2, T3, T13, T14 |
| v0.5-G (fusionné) | repli `unsupported` (T8), DTO tirés de l'OpenAPI (T9-T10) | T2, T5, T13-T15 |
| **H** (parallèle, non fusionné) | export OpenAPI tous flags (T1), `x-stability` (T2), `oasdiff` (T3, ADR 0030 : ajouts seulement), `sdk.d.ts` gelé (T16, ADR 0031), migration 0270 | **T17 après H T16 si possible, sinon en dernier** sur `examples/external-widget/sdk.d.ts` existant (L10) ; toutes les routes : ajouts seulement |
| **DEPS** (parallèle, non fusionné) | retrait de `POST /v1/items/{id}/sharing/propagate` (−1 route) | rechaîner le compte de routes (G1) à la fusion |
| **I** (fusionné) | registre de conformité `/conformance` (`main.py:644`, `features/routes.py:168`), ADR 0032, migrations 0280-0281 | T7 : dépendance satisfaite |
| **J** (fusionné) | clé LLM facultative + vLLM (`settings.py:153`, `test_copilot_vllm.py`), `ESSENTIAL_OPS`/`ops_catalog()`, `gen_reference_docs.py` | T12, T18, T20 : dépendances satisfaites ; régénérer les références après T7, T18 |

## Carte des fichiers

| Bloc | Fichiers principaux |
|---|---|
| A Référentiels français | `shell/src/map/{basemaps,referentiels}.ts`, `LayerPicker.tsx`, `core/app/ingestion/importer.py`, `core/app/referentiels/` (nouveau), `shell/src/pages/DataPage.tsx` |
| B Produit | `docs/vision/2026-12-06-feuille-de-route-v1.0.md`, `shell/e2e/journeys/personas.json`, `shell/scripts/check-persona-gates.mjs`, `shell/src/builder/grid.ts`, `shell/src/pages/AppBuilderPage.tsx`, `core/app/styles/sld_import.py`, `shell/src/map/LayersPanel.tsx` |
| C Interop | `core/app/analytics/export.py`, `core/app/features/routes.py`, `core/app/outbox/emit.py`, `core/app/history/service.py`, `docs/adr/0033-*.md` |
| D Agents/IA | `core/app/mcp/tools/{features_write,data_tools,render_map}.py`, `core/app/copilot/{llm_provider,routes}.py`, `shell/src/api/domains/apps.ts`, `shell/src/builder/copilot/CopilotChat.tsx` |
| E Sécurité | `core/alembic/versions/0310_share_link_allowed_origins.py`, `core/app/sharing/*`, `core/app/security/routes.py` (nouveau), `shell/nginx.conf`, `shell/src/shell/ShareForm.tsx`, `docs/conformite/` (nouveau) |
| F SDK | `sdk/` (nouveau, hors workspace npm), `.github/workflows/ci.yml` (build et `npm pack --dry-run`, sans publication) |
| G Données | `core/app/pipelines/ops/{quality,contracts,operation_contract}.py`, `core/app/configs/schemas.py`, `core/app/analytics/aggregate.py`, `shell/src/lib/datasetMetrics.ts` |

---

## Bloc A — Référentiels français et souveraineté (D2)

### Task 1 : fond par défaut Plan IGN, Plan IGN vecteur, couches de référence cadastre et limites administratives

**Constats :** SEC-19 (fonds tiers par défaut), UX-16 (partie fonds et couches de référence).

**Files :**
- Modify : `shell/src/map/basemaps.ts:24-56` (ordre des fonds, `IGN_PLAN_STYLE`, fond `ign-plan-vecteur`)
- Create : `shell/src/map/referentiels.ts`, `shell/src/map/referentiels.test.ts`
- Modify : `shell/src/map/basemaps.test.ts`, `shell/src/map/LayerPicker.tsx:53-185`, `shell/src/map/LayerPicker.test.tsx`
- Modify : `shell/src/i18n/domains/map.ts`, `shell/src/i18n/en/map.ts`
- Modify : `shell/src/pages/CatalogSpatialFilter.test.tsx:113` (le style initial n'est plus l'URL démo : `defaultBasemapStyle(true)` = `DEFAULT_BASEMAP.style`, `CatalogSpatialFilter.tsx:83,89`)
- Modify : `core/app/ingestion/importer.py:63-69`
- Create : `core/tests/test_default_basemap.py` ; Modify : `core/tests/test_external_basemaps.py:12` (affirme `startswith("https://")`, faux avec `xyz:https://…`)
- Modify : `.env.example` (commentaire AUD-122, l. 447-454)
- **Pas** de modification des gabarits du builder (`core/app/configs/builder_templates.json`, `shell/src/builder/templates.data.json`) : décision P3
  (à valider par Tanguy), ils gardent leurs fonds actuels (Carto pour le widget swipe) — choix d'auteur, pas de dépendance réseau nouvelle.

**Interfaces :**
- Produit (shell) : `IGN_PLAN_STYLE: string` ; `DEFAULT_BASEMAP.id === "ign-plan"` ;
  `FRENCH_REFERENCE_LAYERS: ReferenceLayerDef[]` ; `referenceTilesUrl(ref: ReferenceLayerDef): string` ;
  `referenceLayer(ref: ReferenceLayerDef, title: string): MapLayer` (kind `raster`, aucun champ nouveau : pas de piège `toFrontLayer`).
- Produit (cœur) : `app.ingestion.importer.IGN_PLAN_STYLE: str` ; `default_basemap_style()` renvoie `IGN_PLAN_STYLE` (fonds externes permis) ou `"/basemaps/blank.json"`.

- [ ] **Step 0 : préparer la base du couloir (idempotent)**

```bash
docker start gs-v1-test
docker exec gs-v1-test psql -U gis -d gis_test -tc "SELECT 1 FROM pg_database WHERE datname='gs_v1_prod'" | grep -q 1 \
  || docker exec gs-v1-test psql -U gis -d gis_test -c "CREATE DATABASE gs_v1_prod"
docker exec gs-v1-test psql -U gis -d gs_v1_prod -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pg_trgm"
```

- [ ] **Step 1 : vérifier les identifiants Géoplateforme (piège n°3)**

```bash
curl -s "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetCapabilities" -o $SCRATCH/wmts.xml
grep -o "<ows:Identifier>CADASTRALPARCELS.PARCELLAIRE_EXPRESS</ows:Identifier>\|<ows:Identifier>LIMITES_ADMINISTRATIVES_EXPRESS.LATEST</ows:Identifier>" $SCRATCH/wmts.xml | sort -u
curl -s -o /dev/null -w "%{http_code}\n" "https://data.geopf.fr/annexes/ressources/vectorTiles/styles/PLAN.IGN/standard.json"
```

Attendu : les deux identifiants, puis `200`. Relever dans `wmts.xml` le `<Style><ows:Identifier>` de chaque couche
(attendu : `PCI vecteur` pour le cadastre, `normal` pour les limites) et corriger `FRENCH_REFERENCE_LAYERS` si
différent. Si l'URL du style vecteur répond autre chose que 200, retirer le fond `ign-plan-vecteur` et le consigner.
`URLSearchParams` encode « PCI vecteur » en `PCI+vecteur` : vérifier qu'une tuile répond 200 avec `STYLE=PCI+vecteur`
(`curl -s -o /dev/null -w "%{http_code}" "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&TILEMATRIXSET=PM&TILEMATRIX=15&TILECOL=16597&TILEROW=11268&LAYER=CADASTRALPARCELS.PARCELLAIRE_EXPRESS&STYLE=PCI+vecteur&FORMAT=image/png"`) ;
sinon construire la requête avec `encodeURIComponent` (`%20`) dans `referenceTilesUrl`.

- [ ] **Step 2 : tests rouges (shell)** — `shell/src/map/referentiels.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { FRENCH_REFERENCE_LAYERS, referenceLayer, referenceTilesUrl } from "./referentiels";

test("UX-16 : cadastre et limites administratives servis par la Géoplateforme", () => {
  expect(FRENCH_REFERENCE_LAYERS.map((r) => r.id)).toEqual(["cadastre", "limites-admin"]);
  for (const ref of FRENCH_REFERENCE_LAYERS) {
    const url = referenceTilesUrl(ref);
    expect(url.startsWith("https://data.geopf.fr/wmts?")).toBe(true);
    expect(url).toContain("{z}");
    expect(url).toContain(`LAYER=${ref.layer}`);
  }
});

test("une couche de référence est une couche raster ordinaire", () => {
  const layer = referenceLayer(FRENCH_REFERENCE_LAYERS[0], "Parcelles (© IGN)");
  expect(layer).toMatchObject({ kind: "raster", title: "Parcelles (© IGN)", visible: true, opacity: 1 });
  expect(layer.kind === "raster" && layer.tilesUrl).toContain("CADASTRALPARCELS.PARCELLAIRE_EXPRESS");
});
```

Dans `shell/src/map/basemaps.test.ts`, ajouter dans le `describe` existant :

```ts
  it("SEC-19 / D2 : le fond par défaut est le Plan IGN, les fonds Carto et démo restent proposés", () => {
    expect(DEFAULT_BASEMAP.id).toBe("ign-plan");
    expect(DEFAULT_BASEMAP.style).toBe(IGN_PLAN_STYLE);
    expect(BASEMAPS.map((b) => b.id)).toEqual([
      "ign-plan",
      "ign-ortho",
      "ign-plan-vecteur",
      "clair",
      "positron",
      "voyager",
      "vierge",
    ]);
    expect(BASEMAPS.find((b) => b.id === "ign-plan-vecteur")?.external).toBe(true);
  });
```

(et ajouter `IGN_PLAN_STYLE` à l'import du fichier). Dans `shell/src/map/LayerPicker.test.tsx`, ajouter
`externalBasemapsEnabled` au mock (`getInstanceInfo: vi.fn().mockResolvedValue({ rasterEnabled, externalBasemapsEnabled })`,
nouveau paramètre `externalBasemapsEnabled = true` de `renderPicker`) et :

```tsx
test("UX-16 : les référentiels IGN s'ajoutent en un clic, et disparaissent en mode souverain", async () => {
  const onAdd = vi.fn();
  const { unmount } = renderPicker(onAdd);
  await userEvent.click(await screen.findByRole("button", { name: /Parcelles cadastrales/ }));
  const layer = onAdd.mock.calls[0][0] as MapLayer;
  expect(layer.kind).toBe("raster");
  unmount();
  renderPicker(vi.fn(), false, false);
  await screen.findByRole("button", { name: /Communes/ });
  expect(screen.queryByRole("button", { name: /Parcelles cadastrales/ })).toBeNull();
});
```

- [ ] **Step 3 : test rouge (cœur)** — `core/tests/test_default_basemap.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""SEC-19 / D2 : les nouvelles cartes partent du Plan IGN (souverain), plus de la démo MapLibre."""

from app.ingestion.importer import IGN_PLAN_STYLE, default_basemap_style

# Doit rester identique à IGN_PLAN_STYLE de shell/src/map/basemaps.ts (basemaps.test.ts le fige aussi).
EXPECTED = (
    "xyz:https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&STYLE=normal"
    "&TILEMATRIXSET=PM&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}"
    "&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&FORMAT=image/png"
)


def test_new_maps_default_to_ign_plan(monkeypatch):
    monkeypatch.delenv("CORE_EXTERNAL_BASEMAPS_ENABLED", raising=False)
    assert IGN_PLAN_STYLE == EXPECTED
    assert default_basemap_style() == EXPECTED


def test_sovereign_mode_keeps_the_blank_basemap(monkeypatch):
    monkeypatch.setenv("CORE_EXTERNAL_BASEMAPS_ENABLED", "false")
    assert default_basemap_style() == "/basemaps/blank.json"
```

- [ ] **Step 4 : constater l'échec**

Run : `cd shell && npx vitest run src/map/referentiels.test.ts src/map/basemaps.test.ts src/map/LayerPicker.test.tsx` → FAIL (module absent, ordre des fonds).
Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_default_basemap.py -q --basetemp=$SCRATCH/pt-prod` → FAIL (`ImportError: IGN_PLAN_STYLE`).

- [ ] **Step 5 : implémenter**

`shell/src/map/basemaps.ts` : après la constante `IGN_WMTS`, ajouter

```ts
/** SEC-19 / D2 : fond par défaut des nouvelles cartes (souverain, licence Etalab 2.0).
 * Doit rester identique à `IGN_PLAN_STYLE` de core/app/ingestion/importer.py. */
export const IGN_PLAN_STYLE = `xyz:${IGN_WMTS}&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&FORMAT=image/png`;
```

et remplacer le tableau `BASEMAPS` et `DEFAULT_BASEMAP` par :

```ts
export const BASEMAPS: Basemap[] = [
  { id: "ign-plan", label: "Plan IGN", style: IGN_PLAN_STYLE, external: true },
  {
    id: "ign-ortho",
    label: "Ortho IGN",
    style: `xyz:${IGN_WMTS}&LAYER=ORTHOIMAGERY.ORTHOPHOTOS&FORMAT=image/jpeg`,
    external: true,
  },
  {
    id: "ign-plan-vecteur",
    label: "Plan IGN (vecteur)",
    style: "https://data.geopf.fr/annexes/ressources/vectorTiles/styles/PLAN.IGN/standard.json",
    external: true,
  },
  { id: "clair", label: "Clair", style: "https://demotiles.maplibre.org/style.json", external: true },
  {
    id: "positron",
    label: "Positron",
    style: "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    external: true,
  },
  {
    id: "voyager",
    label: "Voyager",
    style: "https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json",
    external: true,
  },
  BLANK_BASEMAP,
];

export const DEFAULT_BASEMAP: Basemap = BASEMAPS[0];
```

Les libellés restent des noms propres non traduits (convention existante du fichier). L'ancien test
`ign.map((b) => b.id)` filtre `startsWith("ign-")` : le mettre à jour en `["ign-plan", "ign-ortho", "ign-plan-vecteur"]`
et limiter la vérification `xyz:` aux deux fonds raster (`ign.filter((b) => b.style.startsWith("xyz:"))`).

`shell/src/map/referentiels.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// UX-16 (D2) : couches de référence françaises (Géoplateforme IGN, licence Etalab 2.0), ajoutées
// comme des couches raster ordinaires : aucun champ de config nouveau, rechargement sans piège.
import type { MapLayer } from "../api/types";

const WMTS =
  "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&TILEMATRIXSET=PM" +
  "&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}";

export type ReferenceLayerId = "cadastre" | "limites-admin";
export type ReferenceLayerDef = { id: ReferenceLayerId; layer: string; style: string; format: string };

export const FRENCH_REFERENCE_LAYERS: ReferenceLayerDef[] = [
  { id: "cadastre", layer: "CADASTRALPARCELS.PARCELLAIRE_EXPRESS", style: "PCI vecteur", format: "image/png" },
  { id: "limites-admin", layer: "LIMITES_ADMINISTRATIVES_EXPRESS.LATEST", style: "normal", format: "image/png" },
];

export function referenceTilesUrl(ref: ReferenceLayerDef): string {
  const q = new URLSearchParams({ LAYER: ref.layer, STYLE: ref.style, FORMAT: ref.format });
  return `${WMTS}&${q.toString()}`;
}

export function referenceLayer(ref: ReferenceLayerDef, title: string): MapLayer {
  return {
    id: crypto.randomUUID(),
    title,
    visible: true,
    kind: "raster",
    tilesUrl: referenceTilesUrl(ref),
    opacity: 1,
  };
}
```

`shell/src/map/LayerPicker.tsx` : imports `import { FRENCH_REFERENCE_LAYERS, referenceLayer, type ReferenceLayerId } from "./referentiels";`, puis au niveau module :

```tsx
const REFERENCE_LABEL_KEYS = {
  cadastre: "referenceLayers.cadastre",
  "limites-admin": "referenceLayers.adminLimits",
} as const satisfies Record<ReferenceLayerId, MessageKey>;
```

Dans `LayerPicker`, à côté de `const rasterEnabled = …` :
`const externalEnabled = useInstanceInfo().data?.externalBasemapsEnabled !== false;`
et juste avant `{rasterEnabled && <RasterLayerForm onAdd={onAdd} />}` :

```tsx
      {externalEnabled && (
        <div className="border-t border-rule pt-2">
          <p className="mb-1 text-xs font-medium text-ink-2">{t("referenceLayers.heading")}</p>
          <div className="flex flex-wrap gap-2">
            {FRENCH_REFERENCE_LAYERS.map((ref) => (
              <Button
                key={ref.id}
                type="button"
                size="sm"
                variant="outline"
                onClick={() => onAdd(referenceLayer(ref, t(REFERENCE_LABEL_KEYS[ref.id])))}
              >
                {t(REFERENCE_LABEL_KEYS[ref.id])}
              </Button>
            ))}
          </div>
        </div>
      )}
```

i18n (`domains/map.ts` / `en/map.ts`) :

```ts
  "referenceLayers.heading": "Référentiels français (IGN)",
  "referenceLayers.cadastre": "Parcelles cadastrales (© IGN)",
  "referenceLayers.adminLimits": "Limites administratives (© IGN)",
```
```ts
  "referenceLayers.heading": "French reference data (IGN)",
  "referenceLayers.cadastre": "Cadastral parcels (© IGN)",
  "referenceLayers.adminLimits": "Administrative boundaries (© IGN)",
```

`core/app/ingestion/importer.py:63-69` :

```python
# Doit rester identique à IGN_PLAN_STYLE de shell/src/map/basemaps.ts (SEC-19, D2).
IGN_PLAN_STYLE = (
    "xyz:https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&STYLE=normal"
    "&TILEMATRIXSET=PM&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}"
    "&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&FORMAT=image/png"
)
BLANK_BASEMAP_STYLE = "/basemaps/blank.json"


def default_basemap_style() -> str:
    return IGN_PLAN_STYLE if is_external_basemaps_enabled() else BLANK_BASEMAP_STYLE
```

Chercher les autres assertions sur l'ancien défaut : `grep -rn "demotiles.maplibre.org/style.json\|_EXTERNAL_BASEMAP_STYLE\|default_basemap_style" core/app core/tests shell/src shell/e2e`
et remplacer celles qui décrivent le **défaut** d'une nouvelle carte (pas celles qui listent le fond « Clair », ni les configs de test
qui posent explicitement ce style). Deux sites connus (revérifiés le 2026-12-08) :
- `shell/src/pages/CatalogSpatialFilter.test.tsx:113` : remplacer `expect(map.opts.style).toBe("https://demotiles.maplibre.org/style.json")`
  par `expect(map.opts.style).toEqual(resolveBasemapStyle(DEFAULT_BASEMAP.style))` (import depuis `../map/basemaps`) — le style initial devient
  l'objet construit pour le gabarit `xyz:` IGN ;
- `core/tests/test_external_basemaps.py:12` : `assert default_basemap_style().startswith("https://")` → `assert default_basemap_style() == IGN_PLAN_STYLE`
  (import depuis `app.ingestion.importer`).
`PipelinePreviewMap.tsx:70-72` passe déjà par `resolveBasemapStyle` : rien à changer.
`.env.example`, commentaire AUD-122 (l. 447-454) : ajouter la ligne « Défaut des nouvelles cartes : Plan IGN (Géoplateforme, SEC-19) ; les fonds Carto et démo MapLibre restent proposés au choix. »
Les cartes existantes gardent leur fond enregistré (aucune migration de données : choix de l'auteur).

- [ ] **Step 6 : vert** — relancer les deux commandes du Step 4 (+ `src/pages/CatalogSpatialFilter.test.tsx` côté shell,
`tests/test_external_basemaps.py` côté cœur) : PASS. Mesurer la charge initiale du bundle (Global Constraints) : `basemaps.ts` est
chargé au démarrage ; `referentiels.ts` n'est importé que par `LayerPicker` (éditeur de carte, déjà en `lazy()`).

- [ ] **Step 7 : falsification** — remettre temporairement `DEFAULT_BASEMAP = BASEMAPS[3]` : `basemaps.test.ts` doit échouer ; annuler. Retirer `externalEnabled &&` : le test souverain de `LayerPicker.test.tsx` doit échouer ; annuler.

- [ ] **Step 8 : commit**

```bash
git add shell/src/map/basemaps.ts shell/src/map/basemaps.test.ts shell/src/map/referentiels.ts shell/src/map/referentiels.test.ts \
  shell/src/map/LayerPicker.tsx shell/src/map/LayerPicker.test.tsx shell/src/i18n/domains/map.ts shell/src/i18n/en/map.ts \
  shell/src/pages/CatalogSpatialFilter.test.tsx core/app/ingestion/importer.py core/tests/test_default_basemap.py \
  core/tests/test_external_basemaps.py .env.example
git commit -m "feat(carte): Plan IGN par défaut et référentiels cadastre/limites (SEC-19, UX-16)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 2 : communes ADMIN EXPRESS d'un département chargeables depuis l'espace Données

**Constats :** UX-16 (référentiels « d'office », partie données).

**Files :**
- Create : `core/app/referentiels/__init__.py`, `core/app/referentiels/service.py`, `core/app/referentiels/routes.py`
- Create : `core/tests/test_referentiels.py`
- Modify : `core/app/main.py` (un `include_router`, juste après `v1_router.include_router(geocoding_routes.router)`, l. 635)
- Modify : `core/pyproject.toml` (couche `"app.referentiels"` juste au-dessus de `"app.ingestion"`)
- Modify : `shell/src/api/types.ts` (méthode optionnelle `loadFrenchCommunes?`), `shell/src/api/domains/exportsIngestion.ts`
- Create : `shell/src/pages/ReferentielLoader.tsx`, `shell/src/pages/ReferentielLoader.test.tsx`
- Modify : `shell/src/pages/DataPage.tsx` (v0.5-F T4 : insérer `<ReferentielLoader />`), `shell/src/i18n/domains/misc.ts`, `shell/src/i18n/en/misc.ts`
- Modify : `core/app/ratelimit/limiter.py` (groupe `referentiels`, 5/min — décision P2), `core/tests/test_ratelimit_budgets.py`
- Modify : `core/tests/test_feature_health_rest_surface.py:161` (289 → 290), `docs/revue/inventaire-fonctionnalites.jsonl`
- Modify : `.env.example` (commentaire de `CORE_GEOCODING_EGRESS_ALLOWLIST` : l'allowlist sert aussi au chargeur de référentiels, P2)

**Interfaces :**
- Consomme : `run_import(session, *, tenant_id, created_by, filename, content, collection_title, lat_field, lon_field) -> ImportResult` (`collection_id`, `item_id`, `item_resource_type`, `importer.py:83-88`) ; `app.geocoding.egress.build_guarded_client(timeout) -> httpx.Client` (allowlist `CORE_GEOCODING_EGRESS_ALLOWLIST`, défaut `data.geopf.fr`) ; `app.geocoding.egress.EgressBlockedError` (`egress.py:17`, n'hérite **pas** de `httpx.HTTPError`).
- Produit : `communes_url(departement: str) -> str` ; `load_communes(session, *, tenant_id: str, user_id: str, departement: str, fetch: Callable[[str], bytes]) -> ImportResult` ;
  `POST /v1/referentiels/communes {departement}` → 201 `{collectionId, itemId, itemResourceType}` (privilège `data.manage`, audit `referentiel.load`, groupe de débit `referentiels` 5/min par appelant) ;
  `ItemClient.loadFrenchCommunes?(departement: string): Promise<{ collectionId: string; itemId: string | null; itemResourceType: string | null }>`.
- Décision P2 (à valider par Tanguy) : le chargeur appelle un service tiers comme les fonds de carte → masqué côté shell quand
  `externalBasemapsEnabled === false` (mode souverain) ; budget de débit propre (import synchrone de plusieurs Mo) ; allowlist d'egress
  **partagée** avec le géocodage (inchangée) : un exploitant qui la règle pour un autre géocodeur sans `data.geopf.fr` coupe ce chargeur —
  limite écrite dans `.env.example` et le guide.

- [ ] **Step 1 : vérifier le service WFS (piège n°3)**

```bash
curl -s "https://data.geopf.fr/wfs/ows?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=ADMINEXPRESS-COG-CARTO.LATEST:commune&OUTPUTFORMAT=application/json&SRSNAME=EPSG:4326&COUNT=2&CQL_FILTER=insee_dep='69'" | head -c 600
```

Attendu : un `FeatureCollection` dont les propriétés portent `insee_dep`, `nom`, `insee_com`. Si le nom de la couche ou
des champs diffère, corriger `TYPENAME` / le filtre ci-dessous et la fixture du test.

- [ ] **Step 2 : test rouge** — `core/tests/test_referentiels.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-16 : chargement des communes ADMIN EXPRESS d'un département (Géoplateforme)."""

import json

import pytest
from sqlalchemy import text

from app.db import make_engine, make_session_factory, request_scoped_session
from app.errors import ApiError
from app.referentiels.service import communes_url, load_communes
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis

FIXTURE = json.dumps(
    {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"insee_com": "69123", "nom": "Lyon", "insee_dep": "69"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[4.8, 45.7], [4.9, 45.7], [4.9, 45.8], [4.8, 45.7]]],
                },
            }
        ],
    }
).encode()


def test_communes_url_filters_on_the_departement():
    url = communes_url("2A")
    assert url.startswith("https://data.geopf.fr/wfs/ows?")
    assert "insee_dep%3D%272A%27" in url
    assert "ADMINEXPRESS-COG-CARTO.LATEST%3Acommune" in url


@pytest.mark.parametrize("bad", ["", "6", "999", "69' OR 1=1", "2C"])
def test_invalid_departement_is_refused_before_any_request(bad):
    called = []
    with pytest.raises(ApiError) as exc:
        load_communes(None, tenant_id="t", user_id="u", departement=bad, fetch=called.append)
    assert exc.value.status_code == 422
    assert called == []


def test_load_communes_creates_a_collection(core_db):
    factory = make_session_factory(make_engine(core_db))
    with request_scoped_session(factory) as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="s1", username="alice", email=None,
            first_name="", last_name="",
        )
        result = load_communes(
            s, tenant_id=tenant.id, user_id=user.id, departement="69", fetch=lambda url: FIXTURE
        )
        col_id = result.collection_id
    with factory() as s:
        title = s.execute(text("SELECT title FROM collections WHERE id = :i"), {"i": col_id}).scalar_one()
        assert "69" in title and "IGN" in title
        action = s.execute(
            text("SELECT action FROM audit_log WHERE action = 'referentiel.load'")
        ).scalar_one()
        assert action == "referentiel.load"


def test_empty_answer_is_a_clear_error(core_db):
    empty = json.dumps({"type": "FeatureCollection", "features": []}).encode()
    factory = make_session_factory(make_engine(core_db))
    with factory() as s, pytest.raises(ApiError) as exc:
        load_communes(s, tenant_id="t", user_id="u", departement="69", fetch=lambda url: empty)
    assert exc.value.status_code == 404
```

- [ ] **Step 3 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_referentiels.py -q --basetemp=$SCRATCH/pt-prod` → FAIL (`ModuleNotFoundError: app.referentiels`).

- [ ] **Step 4 : implémenter** — `core/app/referentiels/__init__.py` : `# SPDX-License-Identifier: Apache-2.0` seul.

`core/app/referentiels/service.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-16 (D2) : référentiels français chargeables. Les communes ADMIN EXPRESS (IGN, licence
Etalab 2.0) d'un département sont lues sur le WFS de la Géoplateforme puis importées par
l'importeur commun (`run_import` : même chemin qu'un import utilisateur, quotas compris).
Egress : garde du géocodage (même hôte data.geopf.fr, allowlist CORE_GEOCODING_EGRESS_ALLOWLIST).
ponytail: import synchrone dans la requête (≈ 300 à 700 communes, quelques Mo) ; passer en job
si un référentiel national est ajouté."""

import json
import re
from collections.abc import Callable
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.geocoding.egress import build_guarded_client
from app.ingestion.importer import ImportResult, run_import

WFS_URL = "https://data.geopf.fr/wfs/ows"
TYPENAME = "ADMINEXPRESS-COG-CARTO.LATEST:commune"
MAX_BYTES = 50 * 1024 * 1024
_DEPARTEMENT = re.compile(r"^(?:0[1-9]|[1-8]\d|9[0-5]|2A|2B|97[1-6])$")


def communes_url(departement: str) -> str:
    query = {
        "SERVICE": "WFS",
        "VERSION": "2.0.0",
        "REQUEST": "GetFeature",
        "TYPENAMES": TYPENAME,
        "OUTPUTFORMAT": "application/json",
        "SRSNAME": "EPSG:4326",
        "COUNT": "5000",
        "CQL_FILTER": f"insee_dep='{departement}'",
    }
    return f"{WFS_URL}?{urlencode(query)}"


def fetch_geojson(url: str) -> bytes:
    # Lecture en flux : le plafond s'applique AVANT d'avoir tout chargé en mémoire.
    with build_guarded_client(timeout=30.0) as client, client.stream("GET", url) as response:
        response.raise_for_status()
        buf = bytearray()
        for chunk in response.iter_bytes():
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ApiError(413, ErrorCode.CONTENT_TOO_LARGE, "référentiel trop volumineux")
        return bytes(buf)


def load_communes(
    session: Session,
    *,
    tenant_id: str,
    user_id: str,
    departement: str,
    fetch: Callable[[str], bytes],
) -> ImportResult:
    dep = departement.strip().upper()
    if not _DEPARTEMENT.match(dep):  # avant toute requête : le code entre dans un filtre CQL
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, f"code de département invalide : {departement!r}")
    content = fetch(communes_url(dep))
    try:
        features = json.loads(content).get("features") or []
    except (ValueError, AttributeError) as exc:
        raise ApiError(502, ErrorCode.BAD_GATEWAY, "réponse de la Géoplateforme illisible") from exc
    if not features:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"aucune commune pour le département {dep}")
    result = run_import(
        session,
        tenant_id=tenant_id,
        created_by=user_id,
        filename=f"communes-{dep}.geojson",
        content=content,
        collection_title=f"Communes du département {dep} (ADMIN EXPRESS, © IGN)",
        lat_field=None,
        lon_field=None,
    )
    write_audit(
        session,
        tenant_id=tenant_id,
        actor_id=user_id,
        actor_kind="user",
        action="referentiel.load",
        object_type="collection",
        object_id=result.collection_id,
        payload={"referentiel": "admin-express-communes", "departement": dep},
    )
    return result
```

(`write_audit` vit dans `app/audit/writer.py:8` — revérifié le 2026-12-08 ; la signature ci-dessus est conforme.)

`core/app/referentiels/routes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""POST /v1/referentiels/communes (UX-16)."""

from collections.abc import Callable

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.geocoding.egress import EgressBlockedError
from app.referentiels.service import fetch_geojson, load_communes
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.users.models import User

router = APIRouter(prefix="/referentiels", tags=["referentiels"])


class CommunesLoadBody(BaseModel):
    departement: str = Field(min_length=2, max_length=3)


class ReferentielLoaded(BaseModel):
    collectionId: str
    itemId: str | None
    itemResourceType: str | None = None  # "map" ou "dataset" : éditeur à ouvrir (REV-282b)


def get_communes_fetcher() -> Callable[[str], bytes]:  # surchargé en test
    return fetch_geojson


@router.post("/communes", response_model=ReferentielLoaded, status_code=201)
def load_communes_route(
    body: CommunesLoadBody,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    fetch: Callable[[str], bytes] = Depends(get_communes_fetcher),
) -> ReferentielLoaded:
    require_privilege(session, user, Privilege.DATA_MANAGE.value)
    try:
        result = load_communes(
            session, tenant_id=user.tenant_id, user_id=user.id, departement=body.departement, fetch=fetch
        )
    except (httpx.HTTPError, EgressBlockedError) as exc:  # un blocage d'egress n'est pas un HTTPError
        raise ApiError(502, ErrorCode.BAD_GATEWAY, "Géoplateforme injoignable") from exc
    return ReferentielLoaded(
        collectionId=result.collection_id,
        itemId=result.item_id,
        itemResourceType=result.item_resource_type,
    )
```

`core/app/ratelimit/limiter.py` (P2) : `_REFERENTIELS_RE = re.compile(r"^/v1/referentiels/")` (commentaire : « UX-16 : import synchrone
de plusieurs Mo depuis la Géoplateforme, budget propre ») ; `"referentiels": 5` dans `_BUDGETS` ; dans `route_group`, avant le groupe
`geocode` : `if method == "POST" and _REFERENTIELS_RE.match(path): return "referentiels"`. Test dans `core/tests/test_ratelimit_budgets.py`
(patron du fichier) : `route_group("/v1/referentiels/communes", "POST", …) == "referentiels"` et 6e appel de la minute refusé.

`core/app/main.py` : `from app.referentiels import routes as referentiels_routes` avec les autres imports de routes, puis
`v1_router.include_router(referentiels_routes.router)` juste après `v1_router.include_router(geocoding_routes.router)`.
`core/pyproject.toml` : insérer `"app.referentiels",` (commentaire : « UX-16 : référentiels IGN ; au-dessus d'app.ingestion et d'app.geocoding ») juste avant `"app.ingestion",`.

Ajouter au test un cas de route (même fichier) :

```python
def test_route_requires_data_manage(core_db, monkeypatch):
    from fastapi.testclient import TestClient

    from app import db
    from app.auth.dependency import get_current_user
    from app.main import create_app
    from app.referentiels.routes import get_communes_fetcher
    from app.roles.repository import ensure_built_in_roles

    factory = make_session_factory(make_engine(core_db))
    with request_scoped_session(factory) as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="s2", username="bob", email=None, first_name="", last_name=""
        )
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        user.role_id, user.is_admin = roles["reader"].id, False
    app = create_app()

    def session_override():
        with request_scoped_session(factory) as s:
            yield s

    app.dependency_overrides[db.get_session] = session_override
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_communes_fetcher] = lambda: (lambda url: FIXTURE)
    resp = TestClient(app).post("/v1/referentiels/communes", json={"departement": "69"})
    assert resp.status_code == 403


def test_egress_block_is_a_502_not_a_500(core_db, monkeypatch):
    """Un hôte hors allowlist lève EgressBlockedError (pas un httpx.HTTPError)."""
    from app.geocoding.egress import EgressBlockedError

    # même mise en place que test_route_requires_data_manage, utilisateur `creator`
    # (data.manage), et un fetcher qui lève : lambda url: (_ for _ in ()).throw(EgressBlockedError("x"))
    ...  # assert resp.status_code == 502 and resp.json()["code"] == "bad_gateway"
```

(Écrire ce second test en entier sur le patron du premier : factoriser la mise en place dans une petite fonction `_app(core_db, role, fetcher)`.)

`core/tests/test_feature_health_rest_surface.py:161` : `assert len(ids) == 290` avec le commentaire `# +1 K (referentiels/communes) ;`
au-dessus des commentaires existants.

- [ ] **Step 5 : vert** — commande du Step 3 (+ `tests/test_ratelimit_budgets.py tests/test_feature_health_rest_surface.py`) : PASS. Puis `cd core && uv run lint-imports` : PASS.

- [ ] **Step 6 : shell, test rouge** — `shell/src/pages/ReferentielLoader.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { ItemClient } from "../api/types";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { ReferentielLoader } from "./ReferentielLoader";

function renderLoader(client: Partial<ItemClient>) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <ReferentielLoader onLoaded={vi.fn()} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

test("UX-16 : charge les communes d'un département", async () => {
  const loadFrenchCommunes = vi.fn().mockResolvedValue({ collectionId: "c1", itemId: "m1" });
  renderLoader({ loadFrenchCommunes });
  await userEvent.type(screen.getByLabelText("Code du département"), "69");
  await userEvent.click(screen.getByRole("button", { name: "Charger les communes" }));
  expect(loadFrenchCommunes).toHaveBeenCalledWith("69");
  expect(await screen.findByRole("status")).toHaveTextContent("Communes chargées");
});

test("masqué quand le client ne sait pas charger de référentiel", () => {
  const { container } = renderLoader({});
  expect(container).toBeEmptyDOMElement();
});

test("P2 : masqué en mode souverain (fonds externes coupés)", async () => {
  const loadFrenchCommunes = vi.fn();
  const getInstanceInfo = vi.fn().mockResolvedValue({ externalBasemapsEnabled: false });
  const { container } = renderLoader({ loadFrenchCommunes, getInstanceInfo } as Partial<ItemClient>);
  await vi.waitFor(() => expect(getInstanceInfo).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});
```

(Le premier test fournit aussi `getInstanceInfo: vi.fn().mockResolvedValue({ externalBasemapsEnabled: true })`, et l'assertion
`onLoaded` reçoit le résultat entier ; recopier la forme du mock de `useInstanceInfo` de `LayerPicker.test.tsx`.)

Run : `cd shell && npx vitest run src/pages/ReferentielLoader.test.tsx` → FAIL.

- [ ] **Step 7 : shell, implémenter** — `shell/src/api/types.ts`, dans l'interface `ItemClient` près des méthodes d'import :

```ts
  /** UX-16 : communes ADMIN EXPRESS d'un département importées en collection (+ carte). */
  loadFrenchCommunes?(
    departement: string,
  ): Promise<{ collectionId: string; itemId: string | null; itemResourceType: string | null }>;
```

`shell/src/api/domains/exportsIngestion.ts` : ajouter `| "loadFrenchCommunes"` au `Pick<ItemClient, …>` d'`ExportsIngestionMethods`
(l. 36-51 ; sans cette entrée, l'objet littéral a une propriété en trop et `tsc` échoue), puis dans l'objet de méthodes retourné :

```ts
    async loadFrenchCommunes(departement: string) {
      return request<{ collectionId: string; itemId: string | null; itemResourceType: string | null }>(
        "POST",
        "/referentiels/communes",
        { departement },
      );
    },
```

`shell/src/pages/ReferentielLoader.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// UX-16 (D2) : référentiel « communes » chargeable en un geste depuis l'espace Données.
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useInstanceInfo } from "../api/hooks";
import { useItemClient } from "../api/ItemClientProvider";
import { Button } from "../ui/kit/Button";
import { Input } from "../ui/kit/Input";
import { t } from "../i18n";
import "../i18n/domains/misc";

type Loaded = { collectionId: string; itemId: string | null; itemResourceType: string | null };

export function ReferentielLoader({ onLoaded }: { onLoaded: (result: Loaded) => void }) {
  const client = useItemClient();
  const queryClient = useQueryClient();
  // P2 : service tiers, comme les fonds de carte → coupé en mode souverain.
  const externalEnabled = useInstanceInfo().data?.externalBasemapsEnabled === true;
  const [dep, setDep] = useState("");
  const load = useMutation({
    mutationFn: (code: string) => client.loadFrenchCommunes!(code),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      onLoaded(res);
    },
  });
  if (!client.loadFrenchCommunes || !externalEnabled) return null;
  return (
    <section className="flex flex-col gap-2 rounded-md border border-rule p-3">
      <h2 className="text-sm font-medium text-ink">{t("referentiels.title")}</h2>
      <p className="text-xs text-ink-2">{t("referentiels.communesHelp")}</p>
      <div className="flex items-end gap-2">
        <label className="flex flex-col gap-1 text-xs text-ink">
          {t("referentiels.departementLabel")}
          <Input value={dep} maxLength={3} onChange={(e) => setDep(e.target.value)} className="w-20" />
        </label>
        <Button
          type="button"
          size="sm"
          disabled={!dep.trim() || load.isPending}
          onClick={() => load.mutate(dep.trim())}
        >
          {t("referentiels.loadCommunes")}
        </Button>
      </div>
      {load.isSuccess && <p role="status" className="text-xs text-ink">{t("referentiels.loaded")}</p>}
      {load.isError && <p role="alert" className="text-xs text-danger">{t("referentiels.failed")}</p>}
    </section>
  );
}
```

i18n `domains/misc.ts` / `en/misc.ts` :

```ts
  "referentiels.title": "Référentiels français",
  "referentiels.communesHelp": "Communes ADMIN EXPRESS (IGN, licence Etalab 2.0) d'un département, importées comme une collection.",
  "referentiels.departementLabel": "Code du département",
  "referentiels.loadCommunes": "Charger les communes",
  "referentiels.loaded": "Communes chargées : la collection et sa carte sont dans le catalogue.",
  "referentiels.failed": "Chargement impossible (code invalide ou Géoplateforme injoignable).",
```
```ts
  "referentiels.title": "French reference data",
  "referentiels.communesHelp": "ADMIN EXPRESS municipalities (IGN, Etalab 2.0 licence) of one département, imported as a collection.",
  "referentiels.departementLabel": "Département code",
  "referentiels.loadCommunes": "Load municipalities",
  "referentiels.loaded": "Municipalities loaded: the collection and its map are in the catalog.",
  "referentiels.failed": "Loading failed (invalid code or Géoplateforme unreachable).",
```

(Le test cherche les libellés français : l'environnement de test est en `fr-FR`.)

`shell/src/pages/DataPage.tsx` : sous les actions de l'onglet `datasets`, sous la garde existante `manage`
(`const manage = privileges.includes("data.manage")`, `DataPage.tsx:28`), insérer

```tsx
<ReferentielLoader
  onLoaded={(r) => r.itemId && onOpenItem(r.itemId, (r.itemResourceType ?? "map") as ResourceType)}
/>
```

en réutilisant `onOpenItem` déjà destructuré de `useOpenItem()` (`DataPage.tsx:27` ; signature `onOpenItem(pk, type, item?)`,
`useOpenItem.ts:92-97` — il n'existe pas d'`openItem(itemId)`). Importer `ResourceType` depuis `../api/types` si absent.

`docs/revue/inventaire-fonctionnalites.jsonl` (une ligne) :

```json
{"id": "donnees-referentiels-communes-admin-express", "domaine": "Données", "fonctionnalite": "Référentiel communes ADMIN EXPRESS chargeable", "description": "Communes d'un département lues sur le WFS de la Géoplateforme IGN et importées en collection + carte depuis l'espace Données. UX-16.", "preuve": ["core/tests/test_referentiels.py", "shell/src/pages/ReferentielLoader.test.tsx"], "surfaces": {"rest": ["POST /v1/referentiels/communes"], "mcp": [], "shell": [], "autre": []}, "publiques": [], "priorite": "moyenne", "priorite_source": "manuel-couloir-k", "note_sp42": "Entrée créée par le couloir K (v0.6).", "note_sp42_date": "2026-12-06"}
```

`.env.example`, commentaire de `CORE_GEOCODING_EGRESS_ALLOWLIST` : « Sert aussi au chargeur de référentiels IGN (UX-16) : retirer
data.geopf.fr coupe ce chargeur. »

- [ ] **Step 8 : vert** — `cd shell && npx vitest run src/pages/ReferentielLoader.test.tsx src/pages/DataPage.test.tsx` : PASS. Régénérer OpenAPI + types TS (Global Constraints).
Mesurer la charge initiale du bundle : `exportsIngestion.ts` est dans le client chargé au démarrage ; si la marge saute, déplacer le corps
de `loadFrenchCommunes` dans un module importé dynamiquement (patron `items.lazyTemplates.test.ts`).

- [ ] **Step 9 : falsification** — retirer la regex `_DEPARTEMENT` (accepter tout) : `test_invalid_departement_is_refused_before_any_request` doit échouer ; annuler.
Retirer `EgressBlockedError` du `except` : `test_egress_block_is_a_502_not_a_500` doit échouer (500) ; annuler.

- [ ] **Step 10 : commit**

```bash
git add core/app/referentiels core/tests/test_referentiels.py core/app/main.py core/pyproject.toml \
  core/app/ratelimit/limiter.py core/tests/test_ratelimit_budgets.py core/tests/test_feature_health_rest_surface.py .env.example \
  shell/src/api/types.ts shell/src/api/domains/exportsIngestion.ts shell/src/pages/ReferentielLoader.tsx \
  shell/src/pages/ReferentielLoader.test.tsx shell/src/pages/DataPage.tsx shell/src/i18n/domains/misc.ts \
  shell/src/i18n/en/misc.ts docs/revue/inventaire-fonctionnalites.jsonl core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(données): communes ADMIN EXPRESS chargeables depuis l'espace Données (UX-16)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc B — Promesse et produit

### Task 3 : promesse 1.0 réécrite par persona, porte V13 « parcours par persona » outillée

**Constats :** UX-19 (promesse d'infrastructure sans persona), UX-20 (portes de lancement toutes techniques).

**Files :**
- Modify : `docs/vision/2026-12-06-feuille-de-route-v1.0.md` (§ 2 : promesse, ajout de la porte V13 ; « 12 portes » → « 13 portes »)
- Modify : `docs/vision/2026-07-15-vision-geostudio.md:199-205` (section « v1.0 Enterprise Platform » marquée remplacée)
- Modify : `docs/revue/2026-10-23-plan-lancement-grand-public.md` (bandeau : portes G1-G9 = v0.2.0, historiques)
- Create : `shell/e2e/journeys/personas.json`, `shell/scripts/check-persona-gates.mjs`, `shell/scripts/check-persona-gates.test.mjs`
- Modify : `shell/package.json:19` (script `lint`, après `node scripts/check-dto-parity.mjs`), `.github/workflows/ci.yml:325` (ligne `node --test …`, en fin de ligne),
  `shell/e2e/journeys/nightly.txt` (ajout de `e2e/journeys/j08/admin-ui.spec.ts`, décision P4)

**Interfaces :**
- Consomme : `shell/e2e/journeys/nightly.txt` (v0.4-E T17 : un chemin de spec par ligne, **relatif à `shell/`**, forme `e2e/journeys/jNN/x.spec.ts` — en-tête du fichier).
- Forme retenue : `personas.json` porte les mêmes chemins relatifs à `shell/` (`e2e/journeys/jNN/x.spec.ts`), `exists` est résolu depuis `shell/`.
- Produit : `personaViolations({ personas, nightly, exists }): string[]` ; `PERSONAS = ["decideur", "analyste-sig", "data-engineer", "admin-systeme", "dev-tiers", "auditeur-securite"]`.

- [ ] **Step 1 : test rouge** — `shell/scripts/check-persona-gates.test.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { test } from "node:test";
import { PERSONAS, personaViolations } from "./check-persona-gates.mjs";

const full = Object.fromEntries(
  PERSONAS.map((p) => [p, { promise: `promesse ${p}`, journeys: [`e2e/journeys/${p}/a.spec.ts`] }]),
);
const nightly = PERSONAS.map((p) => `e2e/journeys/${p}/a.spec.ts`);

test("six personas, chacun avec une promesse et un parcours nocturne existant : vert", () => {
  assert.deepEqual(personaViolations({ personas: full, nightly, exists: () => true }), []);
});

test("un persona manquant, sans promesse, ou sans parcours nocturne : rouge", () => {
  const { decideur, ...rest } = full;
  assert.match(personaViolations({ personas: rest, nightly, exists: () => true })[0], /decideur/);
  const noPromise = { ...full, decideur: { promise: "", journeys: ["e2e/journeys/decideur/a.spec.ts"] } };
  assert.match(personaViolations({ personas: noPromise, nightly, exists: () => true })[0], /promesse/);
  const notNightly = nightly.filter((n) => !n.startsWith("e2e/journeys/dev-tiers"));
  assert.match(personaViolations({ personas: full, nightly: notNightly, exists: () => true })[0], /dev-tiers/);
  assert.match(personaViolations({ personas: full, nightly, exists: () => false })[0], /introuvable/);
});
```

Run : `cd shell && node --test scripts/check-persona-gates.test.mjs` → FAIL (module absent).

- [ ] **Step 2 : implémenter** — `shell/scripts/check-persona-gates.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
// UX-19/20, porte V13 : chaque persona de la promesse 1.0 a une phrase de promesse et au moins
// un parcours réel joué chaque nuit (nightly.txt, v0.4-E). Appelé par `npm run lint`.
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const PERSONAS = [
  "decideur",
  "analyste-sig",
  "data-engineer",
  "admin-systeme",
  "dev-tiers",
  "auditeur-securite",
];

export function personaViolations({ personas, nightly, exists }) {
  const out = [];
  const listed = new Set(nightly);
  for (const p of PERSONAS) {
    const entry = personas[p];
    if (!entry) {
      out.push(`persona ${p} absent de personas.json`);
      continue;
    }
    if (!entry.promise?.trim()) out.push(`persona ${p} : promesse vide`);
    for (const j of entry.journeys ?? []) if (!exists(j)) out.push(`persona ${p} : ${j} introuvable`);
    if (!(entry.journeys ?? []).some((j) => listed.has(j))) {
      out.push(`persona ${p} : aucun parcours dans nightly.txt (porte V13)`);
    }
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  // Chemins relatifs à shell/, comme nightly.txt (« Chemins relatifs à shell/ », en-tête du fichier).
  const shellDir = join(dirname(fileURLToPath(import.meta.url)), "..");
  const journeysDir = join(shellDir, "e2e", "journeys");
  const personas = JSON.parse(readFileSync(join(journeysDir, "personas.json"), "utf-8"));
  const nightly = readFileSync(join(journeysDir, "nightly.txt"), "utf-8")
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"));
  const errors = personaViolations({ personas, nightly, exists: (j) => existsSync(join(shellDir, j)) });
  for (const e of errors) console.error(e);
  process.exit(errors.length ? 1 : 0);
}
```

`shell/e2e/journeys/personas.json` (les parcours existent : `ls shell/e2e/journeys/j*/`) :

```json
{
  "decideur": {
    "promise": "J'ouvre sur mon téléphone le tableau de bord partagé par mon service et je lis des chiffres justes, sans formation.",
    "journeys": ["e2e/journeys/j14/wow.spec.ts", "e2e/journeys/j02/reader-data.spec.ts", "e2e/journeys/j12/map-touch.spec.ts"]
  },
  "analyste-sig": {
    "promise": "J'importe mon fichier, je le croise avec les référentiels IGN et je publie une carte et ses agrégats en une session.",
    "journeys": ["e2e/journeys/j03/map-ui.spec.ts", "e2e/journeys/j05/aggregate-api.spec.ts"]
  },
  "data-engineer": {
    "promise": "J'automatise une chaîne de données planifiée, testée et isolée, sans écrire de code serveur.",
    "journeys": ["e2e/journeys/j06b/run-api.spec.ts", "e2e/journeys/j07/harvest-api.spec.ts"]
  },
  "admin-systeme": {
    "promise": "J'installe l'instance de mon organisation en une commande, je la sauvegarde, la restaure et la mets à jour sans perte.",
    "journeys": ["e2e/journeys/j08/admin-ui.spec.ts", "e2e/journeys/j09b/recovery.spec.ts"]
  },
  "dev-tiers": {
    "promise": "J'intègre une app dans mon site et je pilote la plateforme par API ou par agent IA, sous les droits de l'utilisateur.",
    "journeys": ["e2e/journeys/j11/mcp-api.spec.ts", "e2e/journeys/j01/embed-share-link.spec.ts"]
  },
  "auditeur-securite": {
    "promise": "Je vérifie qui a vu et modifié quoi, que chaque partage est borné, et je trouve le dossier de conformité prêt.",
    "journeys": ["e2e/journeys/j08/compliance-usage-api.spec.ts", "e2e/journeys/j13/sharing-api.spec.ts"]
  }
}
```

Run : `cd shell && node scripts/check-persona-gates.mjs`. État revérifié le 2026-12-08 : 5 personas sur 6 ont déjà un parcours
dans `nightly.txt` (`j02/reader-data`, `j03/map-ui`, `j06b/run-api`, `j01/embed-share-link`, `j13/sharing-api`) ; `admin-systeme` n'en a
aucun. Décision P4 (à valider par Tanguy) : ajouter à `shell/e2e/journeys/nightly.txt` la ligne `e2e/journeys/j08/admin-ui.spec.ts`
(pas `j09b/recovery.spec.ts` : `test.setTimeout(1_200_000)` et lignes posées par `psql` dans la stack) ; son vert sur stack réelle reste
à constater à la première nocturne (consigner en Écarts du rapport). Puis relancer `node scripts/check-nightly-journeys.mjs`
(ratio ≥ 30 % de v0.4-E inchangé).

`shell/package.json`, script `lint` : ajouter ` && node scripts/check-persona-gates.mjs` en fin de chaîne.
`.github/workflows/ci.yml:325` : en fin de la ligne `node --test scripts/check-e2e-quarantine.test.mjs … scripts/check-bundle-size.test.mjs scripts/check-dto-parity.test.mjs`, ajouter ` scripts/check-persona-gates.test.mjs`.

- [ ] **Step 3 : documents** — `docs/vision/2026-12-06-feuille-de-route-v1.0.md` § 2 : remplacer le paragraphe « Promesse 1.0 *(défaut proposé)* » par :

```markdown
**Promesse 1.0 (par persona, UX-19 ; source : `shell/e2e/journeys/personas.json`) :** une plateforme
géospatiale open-source, auto-hébergée par chaque organisation, francophone d'abord, où :

- **le décideur** ouvre sur son téléphone le tableau de bord partagé par son service et lit des chiffres justes, sans formation ;
- **l'analyste SIG** importe son fichier, le croise avec les référentiels IGN et publie carte et agrégats en une session ;
- **le data engineer** automatise une chaîne de données planifiée, testée et isolée, sans code serveur ;
- **l'administrateur** installe en une commande, sauvegarde, restaure et met à jour sans perte ;
- **le développeur tiers** intègre une app dans son site et pilote la plateforme par API ou par agent IA, sous les droits de l'utilisateur ;
- **l'auditeur** vérifie qui a vu et modifié quoi, que chaque partage est borné, et trouve le dossier de conformité prêt.

Posture : **une instance dédiée par organisation** (pas de SaaS mutualisé en 1.0).
```

Remplacer « 12 portes » par « 13 portes » dans le titre du § 2 (l. 35) et la phrase qui suit (l. 37), et ajouter la ligne :

```markdown
| **V13** | **Parcours par persona** | Chacun des 6 personas de la promesse a ≥ 1 parcours `e2e/journeys` listé dans `nightly.txt` (`check-persona-gates.mjs`, bloquant au lint) et vert 7 nuits d'affilée sur stack réelle ; le rejeu humain des 6 parcours (V11) note chaque persona ≥ 7/10. | UX-19, UX-20 |
```

`docs/vision/2026-07-15-vision-geostudio.md` : sous le titre « v1.0 Enterprise Platform », insérer
`> **Remplacé (2026-12-06, UX-19)** : la promesse 1.0 est désormais formulée par persona dans `2026-12-06-feuille-de-route-v1.0.md` § 2. Multi-tenant mutualisé et marketplace sont post-1.0 (D1, § 4).`
`docs/revue/2026-10-23-plan-lancement-grand-public.md` : sous le titre, insérer
`> **Historique** : portes G1-G9 de la release v0.2.0. Les portes de la 1.0 sont V1-V13 (`docs/vision/2026-12-06-feuille-de-route-v1.0.md` § 2), dont V11 et V13 portent les parcours (UX-20).`

- [ ] **Step 4 : vert** — `cd shell && node --test scripts/check-persona-gates.test.mjs && node scripts/check-persona-gates.mjs && node scripts/check-nightly-journeys.mjs` : PASS.

- [ ] **Step 5 : falsification** — retirer `"auditeur-securite"` de `personas.json` : `node scripts/check-persona-gates.mjs` sort en 1 ; annuler.

- [ ] **Step 6 : commit**

```bash
git add shell/scripts/check-persona-gates.mjs shell/scripts/check-persona-gates.test.mjs shell/e2e/journeys/personas.json \
  shell/e2e/journeys/nightly.txt shell/package.json .github/workflows/ci.yml docs/vision/2026-12-06-feuille-de-route-v1.0.md \
  docs/vision/2026-07-15-vision-geostudio.md docs/revue/2026-10-23-plan-lancement-grand-public.md
git commit -m "docs(produit): promesse 1.0 par persona et porte V13 outillée (UX-19, UX-20)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 4 : aperçu par appareil dans le builder (cadre téléphone/tablette)

**Constats :** UX-15. **Déjà vrai** (piège n°12) : le builder édite déjà 3 dispositions `sm/md/lg`
(`AppBuilderPage.tsx:465-479`, `grid.ts:positionsFor`). Manque réel : le canevas garde la pleine largeur,
l'auteur ne voit donc jamais le rendu à la largeur d'un téléphone.

**Files :**
- Modify : `shell/src/builder/grid.ts` (fin de fichier), `shell/src/builder/grid.test.ts`
- Modify : `shell/src/pages/AppBuilderPage.tsx:495-505` (import l. 41)
- Modify : `shell/e2e/app-builder.spec.ts`

**Interfaces :**
- Produit : `DEVICE_FRAME_WIDTH: Record<Breakpoint, number | null>` (`sm: 390`, `md: 820`, `lg: null`) ; `deviceFrameStyle(bp: Breakpoint): CSSProperties`.

- [ ] **Step 1 : test rouge** — `shell/src/builder/grid.test.ts`, ajouter :

```ts
import { DEVICE_FRAME_WIDTH, breakpointForWidth, deviceFrameStyle } from "./grid";

test("UX-15 : le cadre d'aperçu a la largeur d'un téléphone et d'une tablette", () => {
  expect(DEVICE_FRAME_WIDTH).toEqual({ sm: 390, md: 820, lg: null });
  expect(deviceFrameStyle("sm")).toEqual({ maxWidth: 390, marginInline: "auto" });
  expect(deviceFrameStyle("lg")).toEqual({});
  // La largeur du cadre retombe bien dans le palier qu'il prétend montrer.
  expect(breakpointForWidth(DEVICE_FRAME_WIDTH.sm!)).toBe("sm");
  expect(breakpointForWidth(DEVICE_FRAME_WIDTH.md!)).toBe("md");
});
```

(fusionner l'import avec celui déjà présent en tête de fichier). Run : `cd shell && npx vitest run src/builder/grid.test.ts` → FAIL.

- [ ] **Step 2 : implémenter** — fin de `shell/src/builder/grid.ts` :

```ts
// UX-15 : largeur du cadre d'aperçu du canevas par palier (iPhone 14 ≈ 390 px, iPad Air ≈ 820 px).
export const DEVICE_FRAME_WIDTH: Record<Breakpoint, number | null> = { sm: 390, md: 820, lg: null };

export function deviceFrameStyle(bp: Breakpoint): CSSProperties {
  const width = DEVICE_FRAME_WIDTH[bp];
  return width === null ? {} : { maxWidth: width, marginInline: "auto" };
}
```

`shell/src/pages/AppBuilderPage.tsx` : importer `deviceFrameStyle` depuis `../builder/grid` (même import que `BREAKPOINTS`), puis
envelopper l'`AppRenderer` du canevas :

```tsx
                <div ref={mainRef} data-testid="app-canvas" className="flex-1 overflow-auto p-2">
                  {/* h-full : la racine d'AppRenderer est `flex h-full w-full flex-col` (AppRenderer.tsx:202),
                      un enveloppant sans hauteur annulerait son h-full. */}
                  <div data-testid="device-frame" className="h-full" style={deviceFrameStyle(breakpoint)}>
                    <AppRenderer
                      config={draft}
                      mode={mode}
                      onChange={setDraft}
                      selectedId={selectedId}
                      onSelect={setSelectedId}
                      breakpoint={breakpoint}
                      pageId={activePage}
                      onNavigate={setActivePageId}
                    />
                  </div>
                </div>
```

Vérifier que la capture de vignette (`captureThumbnail`) vise toujours `mainRef` et non le cadre (inchangé ici).

- [ ] **Step 3 : E2E** — `shell/e2e/app-builder.spec.ts`, ajouter un test dont la mise en place recopie celle du premier test
du fichier (`e2e/app-builder.spec.ts:4-15`, revérifiée le 2026-12-08) :

```ts
test("UX-15 : le palier mobile réduit le canevas à la largeur d'un téléphone", async ({ page }) => {
  await mockCore(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("app");
  await page.getByLabel("Titre", { exact: true }).fill("Mon app");
  await page.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/apps\/9\/edit$/);

  const frame = page.getByTestId("device-frame");
  await page.getByRole("button", { name: /mobile/i }).first().click();
  const box = await frame.boundingBox();
  expect(box!.width).toBeLessThanOrEqual(390);
});
```

(Nom accessible : « Éditer la disposition Mobile » — `appBuilder.editBreakpointAria` + `appBuilder.breakpointSm`, `i18n/domains/widgets.ts:21-22` ; `/mobile/i` convient.)

- [ ] **Step 4 : vert** — `cd shell && npx vitest run src/builder/grid.test.ts && npx playwright test e2e/app-builder.spec.ts --project=chromium` : PASS.
Mesurer la charge initiale du bundle (Global Constraints ; `AppBuilderPage` est en `lazy()`, `grid.ts` peut être dans le chunk initial).

- [ ] **Step 5 : falsification** — `DEVICE_FRAME_WIDTH.sm = 700` : le test vitest (palier `sm`) et l'E2E échouent ; annuler.

- [ ] **Step 6 : commit**

```bash
git add shell/src/builder/grid.ts shell/src/builder/grid.test.ts shell/src/pages/AppBuilderPage.tsx shell/e2e/app-builder.spec.ts
git commit -m "feat(builder): cadre d'aperçu téléphone et tablette sur le canevas (UX-15)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 5 : import d'un style SLD sur une couche (sous-ensemble GeoServer/QGIS)

**Constats :** UX-24 (partie SLD ; l'import de projet QGIS est reporté, cf. Écarts).

**Files :**
- Create : `core/app/styles/sld_import.py`, `core/tests/test_sld_import.py`
- Modify : `core/app/styles/routes.py` (route `POST /styles/sld/import`)
- Modify : `shell/src/api/types.ts` (méthode optionnelle `importSldPaint?`), `shell/src/api/domains/layers.ts`
- Modify : `shell/src/map/LayersPanel.tsx:326-374` (`LayerPaintAdvancedEditor`), `shell/src/map/LayersPanel.test.tsx`
- Create : `shell/src/ui/kit/FileInput.tsx`, `shell/src/ui/kit/FileInput.test.tsx` ; Modify : `shell/src/ui/kit/index.ts` (décision P1 : le cliquet
  `rawControlGuard` exempte `src/ui/kit/` ; `rawControlBaseline.json` ne remonte pas, `LayersPanel.tsx` reste à 10)
- Modify : `shell/src/i18n/domains/map.ts`, `shell/src/i18n/en/map.ts`, `docs/revue/inventaire-fonctionnalites.jsonl` (ligne 322)
- Modify : `core/tests/test_feature_health_rest_surface.py:161` (+1)

**Interfaces :**
- Produit : `sld_to_paint(xml: str, geometry_kind: Literal["point","line","polygon"]) -> tuple[dict, list[str]]` (paint MapLibre, règles ignorées) ;
  `POST /v1/styles/sld/import {sld, geometryKind}` → `{paint: object, skipped: string[]}` (authentifié, 422 sur XML invalide) ;
  `ItemClient.importSldPaint?(sld: string, geometryKind: "point"|"line"|"polygon"): Promise<{ paint: Record<string, unknown>; skipped: string[] }>`.
- Effet shell : `paint` posé **et** `symbology` retiré (`symbology` l'emporte sur `paint` au rendu, `mapLayerBuild.ts:101-131`).

- [ ] **Step 1 : test rouge** — `core/tests/test_sld_import.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-24 : import d'un SLD (1.0 CssParameter ou 1.1 SvgParameter) en paint MapLibre."""

import pytest

from app.styles.model import style_from_symbology
from app.styles.sld import style_to_sld
from app.styles.sld_import import SldImportError, sld_to_paint

SLD10_CATEGORIES = """<?xml version="1.0"?>
<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld"
  xmlns:ogc="http://www.opengis.net/ogc"><NamedLayer><Name>l</Name><UserStyle><FeatureTypeStyle>
  <Rule><ogc:Filter><ogc:PropertyIsEqualTo><ogc:PropertyName>type</ogc:PropertyName>
    <ogc:Literal>forêt</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter>
    <PolygonSymbolizer><Fill><CssParameter name="fill">#00aa00</CssParameter>
    <CssParameter name="fill-opacity">0.5</CssParameter></Fill>
    <Stroke><CssParameter name="stroke">#003300</CssParameter></Stroke></PolygonSymbolizer></Rule>
  <Rule><ogc:Filter><ogc:PropertyIsEqualTo><ogc:PropertyName>type</ogc:PropertyName>
    <ogc:Literal>eau</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter>
    <PolygonSymbolizer><Fill><CssParameter name="fill">#0000ff</CssParameter></Fill></PolygonSymbolizer></Rule>
</FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>"""


def test_categorized_polygons_become_a_match_expression():
    paint, skipped = sld_to_paint(SLD10_CATEGORIES, "polygon")
    assert paint["fill-color"] == [
        "match", ["to-string", ["get", "type"]], "forêt", "#00aa00", "eau", "#0000ff", "#00aa00",
    ]
    assert paint["fill-opacity"] == 0.5
    assert paint["fill-outline-color"] == "#003300"
    assert skipped == []


def test_round_trip_of_our_own_graduated_export():
    symbology = {
        "color": {"field": "pop", "mode": "numeric", "palette": "sequential-blue",
                  "domain": {"kind": "numeric-classed", "breaks": [0, 10, 20, 30]}},
    }
    xml = style_to_sld(style_from_symbology(symbology, "point"), layer_name="l")
    paint, _ = sld_to_paint(xml, "point")
    expr = paint["circle-color"]
    assert expr[0] == "step" and expr[1] == ["to-number", ["get", "pop"]]
    assert expr[3] == 10 and expr[5] == 20  # bornes intermédiaires conservées


def test_single_line_symbol():
    xml = (
        '<StyledLayerDescriptor xmlns="http://www.opengis.net/sld" xmlns:se="http://www.opengis.net/se">'
        "<NamedLayer><UserStyle><se:FeatureTypeStyle><se:Rule><se:LineSymbolizer><se:Stroke>"
        '<se:SvgParameter name="stroke">#ff0000</se:SvgParameter>'
        '<se:SvgParameter name="stroke-width">3</se:SvgParameter>'
        "</se:Stroke></se:LineSymbolizer></se:Rule></se:FeatureTypeStyle></UserStyle></NamedLayer>"
        "</StyledLayerDescriptor>"
    )
    assert sld_to_paint(xml, "line")[0] == {"line-color": "#ff0000", "line-width": 3.0}


def test_hostile_or_broken_xml_is_refused():
    bomb = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><x>&b;</x>'
    with pytest.raises(SldImportError):
        sld_to_paint(bomb, "polygon")
    with pytest.raises(SldImportError):
        sld_to_paint("<not-closed", "polygon")
```

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_sld_import.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/styles/sld_import.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Import SLD 1.0/1.1 -> paint MapLibre (UX-24). Sous-ensemble assumé, celui qu'exportent
QGIS, GeoServer et `app.styles.sld` : règles à filtre d'égalité sur UN champ (catégories),
à bornes >= / < sur UN champ (classes), ou sans filtre (symbole unique), + ElseFilter.
Le reste (icônes, étiquettes, échelles, filtres composés) est listé dans `skipped`.
XML non fiable : defusedxml (pas d'entités, pas de DTD)."""

from typing import Any, Literal

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

MAX_SLD_CHARS = 1_000_000
MAX_RULES = 200
_PREFIX = {"point": "circle", "line": "line", "polygon": "fill"}


class SldImportError(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find_all(node, name: str) -> list:
    return [e for e in node.iter() if _local(e.tag) == name]


def _params(node) -> dict[str, str]:
    """CssParameter (1.0) et SvgParameter (1.1) d'un Fill/Stroke."""
    out: dict[str, str] = {}
    for e in node.iter():
        if _local(e.tag) in ("CssParameter", "SvgParameter") and e.get("name"):
            out[e.get("name")] = (e.text or "").strip()
    return out


def _num(v: str | None) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def _filter_of(rule) -> tuple:
    """("none",) | ("else",) | ("eq", champ, valeur) | ("range", champ, lo, hi) | ("other",)."""
    if _find_all(rule, "ElseFilter"):
        return ("else",)
    filters = [e for e in rule if _local(e.tag) == "Filter"]
    if not filters:
        return ("none",)
    eq = _find_all(filters[0], "PropertyIsEqualTo")
    if len(eq) == 1 and not _find_all(filters[0], "Or"):
        names, lits = _find_all(eq[0], "PropertyName"), _find_all(eq[0], "Literal")
        if names and lits:
            return ("eq", (names[0].text or "").strip(), (lits[0].text or "").strip())
    lo_nodes = _find_all(filters[0], "PropertyIsGreaterThanOrEqualTo")
    hi_nodes = _find_all(filters[0], "PropertyIsLessThan")
    if lo_nodes or hi_nodes:
        node = (lo_nodes or hi_nodes)[0]
        field = (_find_all(node, "PropertyName")[0].text or "").strip()
        lo = _num(_find_all(lo_nodes[0], "Literal")[0].text) if lo_nodes else None
        hi = _num(_find_all(hi_nodes[0], "Literal")[0].text) if hi_nodes else None
        return ("range", field, lo, hi)
    return ("other",)


def _symbol(rule, kind: str) -> dict[str, Any] | None:
    sym_name = {"point": "PointSymbolizer", "line": "LineSymbolizer", "polygon": "PolygonSymbolizer"}[kind]
    syms = _find_all(rule, sym_name)
    if not syms:
        return None
    fill = _find_all(syms[0], "Fill")
    stroke = _find_all(syms[0], "Stroke")
    fp = _params(fill[0]) if fill else {}
    sp = _params(stroke[0]) if stroke else {}
    size = _find_all(syms[0], "Size")
    return {
        "color": fp.get("fill") or sp.get("stroke"),
        "opacity": _num(fp.get("fill-opacity")),
        "stroke": sp.get("stroke"),
        "width": _num(sp.get("stroke-width")),
        "size": _num(size[0].text) if size else None,
    }


def sld_to_paint(
    xml: str, geometry_kind: Literal["point", "line", "polygon"]
) -> tuple[dict[str, Any], list[str]]:
    if len(xml) > MAX_SLD_CHARS:
        raise SldImportError("SLD trop volumineux")
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, DefusedXmlException) as exc:
        raise SldImportError(f"SLD illisible : {exc}") from exc
    rules = _find_all(root, "Rule")[:MAX_RULES]
    skipped: list[str] = []
    parsed: list[tuple[tuple, dict[str, Any]]] = []
    for i, rule in enumerate(rules):
        test, sym = _filter_of(rule), _symbol(rule, geometry_kind)
        if sym is None or not sym["color"] or test == ("other",):
            skipped.append(f"règle {i + 1}")
            continue
        parsed.append((test, sym))
    if not parsed:
        raise SldImportError("aucune règle exploitable pour ce type de géométrie")
    prefix = _PREFIX[geometry_kind]
    first = parsed[0][1]
    color: Any = first["color"]
    keyed = [(t, s) for t, s in parsed if t[0] in ("eq", "range")]
    fields = {t[1] for t, _ in keyed}
    if keyed and len(fields) == 1:
        field = fields.pop()
        fallback = next((s["color"] for t, s in parsed if t[0] == "else"), keyed[0][1]["color"])
        if all(t[0] == "eq" for t, _ in keyed):
            pairs: list[Any] = []
            for t, s in keyed:
                pairs += [t[2], s["color"]]
            color = ["match", ["to-string", ["get", field]], *pairs, fallback]
        elif all(t[0] == "range" for t, _ in keyed):
            ordered = sorted(keyed, key=lambda ts: float("-inf") if ts[0][2] is None else ts[0][2])
            color = ["step", ["to-number", ["get", field]], ordered[0][1]["color"]]
            for t, s in ordered[1:]:
                color += [t[2], s["color"]]
        else:
            skipped.append("filtres mixtes : couleur de la première règle")
    elif len(parsed) > 1:
        skipped.append("filtres sur plusieurs champs : couleur de la première règle")
    paint: dict[str, Any] = {f"{prefix}-color": color}
    if geometry_kind == "polygon":
        if first["opacity"] is not None:
            paint["fill-opacity"] = first["opacity"]
        if first["stroke"]:
            paint["fill-outline-color"] = first["stroke"]
    elif geometry_kind == "line":
        if first["width"] is not None:
            paint["line-width"] = first["width"]
    else:
        if first["size"] is not None:
            paint["circle-radius"] = first["size"] / 2
        if first["stroke"]:
            paint["circle-stroke-color"] = first["stroke"]
    return paint, skipped
```

Note : pour une couche `line`, `_symbol` lit la couleur dans `Stroke` (repli `sp.get("stroke")`), ce que fige `test_single_line_symbol`.

`core/app/styles/routes.py`, ajouter :

```python
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.styles.sld_import import MAX_SLD_CHARS, SldImportError, sld_to_paint


class SldImportBody(BaseModel):
    sld: str = Field(min_length=1, max_length=MAX_SLD_CHARS)
    geometryKind: Literal["point", "line", "polygon"] = "polygon"


class SldImportResult(BaseModel):
    paint: dict
    skipped: list[str]


@router.post("/sld/import", response_model=SldImportResult)
def import_sld(body: SldImportBody, _user: User = Depends(get_current_user)) -> SldImportResult:
    """UX-24 : SLD -> paint MapLibre (fonction pure, aucune écriture)."""
    try:
        paint, skipped = sld_to_paint(body.sld, body.geometryKind)
    except SldImportError as exc:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, str(exc)) from exc
    return SldImportResult(paint=paint, skipped=skipped)
```

`core/tests/test_feature_health_rest_surface.py:161` : +1 (`# +1 K (styles/sld/import)`), soit 291 si T2 est passée.

- [ ] **Step 3 : vert (cœur)** — commande du Step 1 (+ `tests/test_feature_health_rest_surface.py`) : PASS. Régénérer OpenAPI + types TS.

- [ ] **Step 4 : shell** — `shell/src/api/types.ts` (interface `ItemClient`, près des méthodes de couches) :

```ts
  /** UX-24 : SLD 1.0/1.1 -> paint MapLibre (sous-ensemble ; `skipped` liste les règles ignorées). */
  importSldPaint?(
    sld: string,
    geometryKind: "point" | "line" | "polygon",
  ): Promise<{ paint: Record<string, unknown>; skipped: string[] }>;
```

`shell/src/api/domains/layers.ts`, dans l'objet retourné :

```ts
    async importSldPaint(sld: string, geometryKind: "point" | "line" | "polygon") {
      return request<{ paint: Record<string, unknown>; skipped: string[] }>(
        "POST",
        "/styles/sld/import",
        { sld, geometryKind },
      );
    },
```

`shell/src/map/LayersPanel.tsx`, dans `LayerPaintAdvancedEditor` : ajouter `const client = useOptionalItemClient();`
(import depuis `../api/ItemClientProvider` ; `FileInput` depuis `../ui/kit`), un état `const [sldMessage, setSldMessage] = useState<string | null>(null);` et

```tsx
  async function importSld(file: File) {
    if (!client?.importSldPaint) return;
    try {
      // La clé de paint d'une couche `feature` suit `renderAs`, pas `geometryKind` (mapLayerBuild.ts:99-126).
      const kind =
        layer.kind === "feature"
          ? ({ circle: "point", line: "line", fill: "polygon" } as const)[layer.renderAs ?? "fill"]
          : (layer.geometryKind ?? "polygon");
      const { paint, skipped } = await client.importSldPaint(await file.text(), kind);
      setDraft(JSON.stringify(paint, null, 2));
      // `symbology` l'emporte sur `paint` au rendu : on le retire pour que le style importé s'affiche.
      onChangeLayer({ ...layer, paint, symbology: undefined });
      setSldMessage(t("layersPanel.sldImported", { skipped: skipped.length }));
    } catch {
      setSldMessage(t("layersPanel.sldInvalid"));
    }
  }
```

`shell/src/ui/kit/FileInput.tsx` (P1 ; seul `<input>` natif ajouté par la tâche, dans le kit, donc hors cliquet) :

```tsx
// SPDX-License-Identifier: Apache-2.0
// Champ fichier du kit (P1, couloir K) : un fichier à la fois, valeur remise à zéro après lecture
// pour pouvoir réimporter le même fichier.
import { cn } from "../../lib/utils";

export function FileInput({
  label,
  accept,
  onFile,
  className,
}: {
  label: string;
  accept?: string;
  onFile: (file: File) => void;
  className?: string;
}) {
  return (
    <label className={cn("flex items-center gap-1 text-xs text-ink", className)}>
      {label}
      <input
        type="file"
        accept={accept}
        className="text-xs"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) onFile(f);
        }}
      />
    </label>
  );
}
```

`FileInput.test.tsx` : `userEvent.upload(screen.getByLabelText("Fichier"), file)` appelle `onFile(file)` une fois.
`ui/kit/index.ts` : `export { FileInput } from "./FileInput";`.

Dans `LayerPaintAdvancedEditor`, bloc `{open && (…)}`, sous le `textarea` existant :

```tsx
          {client?.importSldPaint && (
            <FileInput
              className="mt-1"
              label={t("layersPanel.sldImport")}
              accept=".sld,.xml,application/xml"
              onFile={(f) => void importSld(f)}
            />
          )}
          {sldMessage && <p role="status" className="text-xs text-ink-2">{sldMessage}</p>}
```

i18n `map` :
```ts
  "layersPanel.sldImport": "Importer un style SLD (QGIS, GeoServer)",
  "layersPanel.sldImported": "Style SLD appliqué ({skipped} règle(s) ignorée(s)).",
  "layersPanel.sldInvalid": "SLD illisible ou sans règle exploitable.",
```
```ts
  "layersPanel.sldImport": "Import an SLD style (QGIS, GeoServer)",
  "layersPanel.sldImported": "SLD style applied ({skipped} rule(s) skipped).",
  "layersPanel.sldInvalid": "Unreadable SLD or no usable rule.",
```

(Si le pluriel grammatical est imposé par le détecteur i18n, utiliser `plural()` comme `ShareForm.tsx`.)

Test `shell/src/map/LayersPanel.test.tsx` (réutiliser le harnais du fichier, client mock avec `importSldPaint`) :

```tsx
test("UX-24 : un SLD importé pose le paint et retire la symbologie", async () => {
  const importSldPaint = vi.fn().mockResolvedValue({ paint: { "fill-color": "#00aa00" }, skipped: [] });
  const onChange = vi.fn();
  // rendre LayersPanel avec une couche vector polygon portant une `symbology`, client { importSldPaint }
  // Nom exact : « Avancé (gabarit) » du popup (map.ts:338) existe à côté de celui-ci (map.ts:182).
  await userEvent.click(screen.getByRole("button", { name: "Avancé : peinture MapLibre" }));
  const file = new File(["<StyledLayerDescriptor/>"], "s.sld", { type: "application/xml" });
  await userEvent.upload(screen.getByLabelText(/Importer un style SLD/), file);
  await waitFor(() => expect(onChange).toHaveBeenCalled());
  const next = onChange.mock.calls.at(-1)![0][0];
  expect(next.paint).toEqual({ "fill-color": "#00aa00" });
  expect(next.symbology).toBeUndefined();
});
```

Inventaire : ajouter `"POST /v1/styles/sld/import"` aux `surfaces.rest` de l'entrée de la ligne 322
(`cartes-export-sld-1-1-d-une-symbologie-et-import-export-de-style-maplibre`), et `core/tests/test_sld_import.py` à ses preuves.

- [ ] **Step 5 : vert** — `cd shell && npx vitest run src/map/LayersPanel.test.tsx src/ui/kit/FileInput.test.tsx src/test/rawControlGuard.test.ts` : PASS ;
mesurer la charge initiale du bundle (`layers.ts` est dans le client chargé au démarrage ; déplacer le corps d'`importSldPaint` dans un
module importé dynamiquement si la marge saute).

- [ ] **Step 6 : falsification** — supprimer `symbology: undefined` : le test shell échoue ; annuler. Remplacer `defusedxml` par `xml.etree` : `test_hostile_or_broken_xml_is_refused` échoue ; annuler.

- [ ] **Step 7 : commit**

```bash
git add core/app/styles/sld_import.py core/app/styles/routes.py core/tests/test_sld_import.py core/tests/test_feature_health_rest_surface.py \
  shell/src/api/types.ts shell/src/api/domains/layers.ts shell/src/map/LayersPanel.tsx shell/src/map/LayersPanel.test.tsx \
  shell/src/ui/kit/FileInput.tsx shell/src/ui/kit/FileInput.test.tsx shell/src/ui/kit/index.ts shell/src/i18n/domains/map.ts \
  shell/src/i18n/en/map.ts docs/revue/inventaire-fonctionnalites.jsonl core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(styles): import d'un style SLD sur une couche (UX-24)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc C — Interopérabilité

### Task 6 : export GeoParquet et FlatGeobuf

**Constats :** GEO-09. À exécuter **avant T10** (la docstring d'`export_collection` cite `parquet` et `fgb`).

**Files :**
- Modify : `core/app/analytics/export.py:32-46,138-215` (types de média, deux sérialiseurs, aiguillage)
- Modify : `core/app/features/routes.py:742` (`EXPORT_FORMATS_ITEMS`), `core/app/harvest/routes.py:615` (`_EXPORT_FORMATS_ITEMS`),
  `core/app/dataexport/jobs.py:124` (commentaire « gpkg/xlsx en mémoire » → « gpkg/xlsx/parquet/fgb en mémoire »)
- Create : `core/tests/test_export_geoparquet_fgb.py`
- Modify : `shell/src/builder/widgets/ExplorerMenu.tsx:14,146`, `shell/src/pages/DatasetEditPage.tsx:157`, `shell/src/builder/widgets/ExplorerMenu.test.tsx`,
  (libellés « GeoParquet » / « FlatGeobuf » : sinon `format.toUpperCase()` affiche « Exporter en PARQUET » / « Exporter en FGB »)

**Interfaces :**
- Produit : `features_to_geoparquet(features: list[dict]) -> bytes` (GeoParquet 1.x, métadonnée `geo`, EPSG:4326) ; `features_to_flatgeobuf(features: list[dict]) -> bytes` ;
  formats `parquet` et `fgb` acceptés par `GET /v1/collections/{id}/export/items?format=…` (synchrone et job) ; plafond des formats en mémoire (200 000) inchangé.

- [ ] **Step 1 : test rouge** — `core/tests/test_export_geoparquet_fgb.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-09 : export GeoParquet et FlatGeobuf (relus par pyarrow et pyogrio)."""

import io
import json

import geopandas as gpd
import pyarrow.parquet as pq
import pytest

from app.analytics.export import (
    EXPORT_MEDIA_TYPES,
    export_job_max,
    features_to_flatgeobuf,
    features_to_format,
    features_to_geoparquet,
)
from app.features.routes import EXPORT_FORMATS_ITEMS

FEATURES = [
    {"type": "Feature", "properties": {"nom": "A", "n": 1}, "geometry": {"type": "Point", "coordinates": [2.35, 48.85]}},
    {"type": "Feature", "properties": {"nom": "B", "n": 2}, "geometry": {"type": "Point", "coordinates": [4.83, 45.76]}},
]


def test_geoparquet_carries_geo_metadata_and_rows():
    data = features_to_geoparquet(FEATURES)
    table = pq.read_table(io.BytesIO(data))
    geo = json.loads(table.schema.metadata[b"geo"])
    assert geo["primary_column"] in table.column_names
    assert table.num_rows == 2
    assert sorted(table.column("nom").to_pylist()) == ["A", "B"]


def test_flatgeobuf_reads_back(tmp_path):
    path = tmp_path / "out.fgb"
    path.write_bytes(features_to_flatgeobuf(FEATURES))
    frame = gpd.read_file(path, engine="pyogrio")
    assert len(frame) == 2 and frame.crs.to_epsg() == 4326


@pytest.mark.parametrize("fmt", ["parquet", "fgb"])
def test_formats_are_routed_and_bounded(fmt):
    assert fmt in EXPORT_FORMATS_ITEMS and fmt in EXPORT_MEDIA_TYPES
    assert features_to_format(FEATURES, format=fmt)
    assert export_job_max(fmt) == 200_000  # en mémoire, comme gpkg/xlsx


@pytest.mark.parametrize("fmt", ["parquet", "fgb"])
def test_formats_without_geometry_are_refused_not_500(fmt):
    rows = [{"type": "Feature", "properties": {"nom": "A"}, "geometry": None}]
    with pytest.raises(ValueError, match="géométrie"):
        features_to_format(rows, format=fmt)
```

et un test de route (fixture d'export de `tests/test_features_export*.py`, `ls core/tests | grep -i export`) : une collection **sans**
colonne géométrique exportée en `fgb` répond 422 (`unsupported_format`), pas 500.

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_export_geoparquet_fgb.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/analytics/export.py` : compléter `EXPORT_MEDIA_TYPES` :

```python
    "parquet": "application/vnd.apache.parquet",
    "fgb": "application/flatgeobuf",
```

après `features_to_gpkg`, ajouter :

```python
def _frame(features: list[dict[str, Any]]):
    import geopandas as gpd

    if not any(f.get("geometry") for f in features):
        # Formats géographiques : refus explicite (la route le rend en 422), jamais un 500 geopandas.
        raise ValueError("parquet/fgb : la collection n'a pas de géométrie")
    clean = json.loads(json.dumps(features, default=_json_default))  # dates/Decimal -> JSON
    return gpd.GeoDataFrame.from_features(clean, crs="EPSG:4326")


def features_to_geoparquet(features: list[dict[str, Any]]) -> bytes:
    """GEO-09 : même sérialiseur que le lac (geopandas -> métadonnée GeoParquet `geo`)."""
    buf = BytesIO()
    _frame(features).to_parquet(buf, index=False)
    return buf.getvalue()


def features_to_flatgeobuf(features: list[dict[str, Any]]) -> bytes:
    with tempfile.TemporaryDirectory() as scratch_dir:
        out = Path(scratch_dir) / "out.fgb"
        _frame(features).to_file(out, driver="FlatGeobuf", engine="pyogrio")
        return out.read_bytes()
```

(`BytesIO`, `tempfile` et `Path` sont déjà importés, `analytics/export.py:9,14,15` : pas d'`import io`), et dans `features_to_format`, avant le `raise` final :

```python
    if format == "parquet":
        return features_to_geoparquet(features)
    if format == "fgb":
        return features_to_flatgeobuf(features)
```

`core/app/features/routes.py:742` : `EXPORT_FORMATS_ITEMS = {"csv", "xlsx", "geojson", "gpkg", "parquet", "fgb"}` ;
`core/app/harvest/routes.py:615` : même ensemble. Dans la route d'export (`features/routes.py`, après le contrôle de format) :
si `format in ("parquet", "fgb")` et que la collection n'a pas de colonne géométrique (`info.geometry_column is None`), lever la même
`ValidationHTTPException` 422 `unsupported_format` que pour un format inconnu (message « format géographique sur une collection sans
géométrie ») ; le `ValueError` de `_frame` reste le filet du chemin job. `export_job_max` : code inchangé (défaut 200 000 hors csv/geojson) ;
docstring (l. 35) : « gpkg/xlsx/parquet/fgb restent en mémoire (200 000) ».
`dataexport/jobs.py` passe déjà par `features_to_format` pour tout format en mémoire autre que `gpkg` : vérifier
(`sed -n 120,135p core/app/dataexport/jobs.py`) qu'aucun ensemble de formats n'y est codé en dur.

Shell : `ExplorerMenu.tsx:14` → `const ITEMS_FORMATS_WITH_GEOMETRY = ["csv", "xlsx", "geojson", "gpkg", "parquet", "fgb"];` ;
libellé (`ExplorerMenu.tsx:146`) : table `FORMAT_LABELS = { parquet: "GeoParquet", fgb: "FlatGeobuf" }` (noms propres, non traduits), repli
`format.toUpperCase()` ;
`DatasetEditPage.tsx:157` → `hasGeometry ? ["csv", "xlsx", "geojson", "gpkg", "parquet", "fgb"] : ["csv", "xlsx"]`.
Dans `ExplorerMenu.test.tsx`, ajouter l'assertion que `parquet` et `fgb` sont proposés quand `hasGeometry` est vrai et absents sinon
(calquer le test existant de `gpkg`).

- [ ] **Step 3 : vert** — commande du Step 1 : PASS ; `cd shell && npx vitest run src/builder/widgets/ExplorerMenu.test.tsx` : PASS.

- [ ] **Step 4 : falsification** — retirer `"fgb"` de `EXPORT_FORMATS_ITEMS` : le test paramétré échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/analytics/export.py core/app/features/routes.py core/app/harvest/routes.py core/app/dataexport/jobs.py \
  core/tests/test_export_geoparquet_fgb.py \
  shell/src/builder/widgets/ExplorerMenu.tsx shell/src/builder/widgets/ExplorerMenu.test.tsx shell/src/pages/DatasetEditPage.tsx
git commit -m "feat(export): GeoParquet et FlatGeobuf (GEO-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 7 : WFS, OGC API Tiles, WMS et WMTS en lecture allumés par défaut (ADR 0033)

**Constats :** GEO-11 ; tranche la question « allumage par défaut de WFS/Tiles/WMS en lecture » de la feuille de route § 6.
Dépendance à I T1 **satisfaite** (registre `/conformance` qui annonce Tiles selon le drapeau : `main.py:644`, `features/routes.py:168` ;
CI OGC drapeaux allumés : `ci.yml` job `ogc-conformance`, ADR 0032). Il reste le changement de défaut, l'ADR 0033 et les tests.

**Décision (Tanguy, 2026-12-07) :** WFS, OGC API Tiles, WMS **et** WMTS actifs par défaut en lecture, **défaut porté par `Settings`**
(pas seulement par le compose). 4 services = 2 drapeaux : `CORE_OWS_ENABLED` (WFS 2.0 + OGC API Tiles) et `CORE_OWS_WMS_ENABLED`
(WMS 1.3.0 + WMTS 1.0.0), tous deux à `true` par défaut ; ils restent dans `_TRUE_ONLY` (`settings.py:46-47` : « yes »/« 1 » valent
toujours faux, compatible avec `test_settings.py:378`). La publication reste
**par collection** (`owsEnabled`, défaut `false`) et la lecture passe toujours par la porte des Features (`can()`, RLS,
masquage, limites géographiques). Le raster (`CORE_RASTER_ENABLED`) reste éteint (dépend de TiTiler et d'un bucket).

**Files :**
- Modify : `core/app/settings.py:141-142` (défauts `core_ows_enabled`, `core_ows_wms_enabled`), `core/tests/test_settings.py`
- Modify : `core/app/ows/routes.py:51-54`, `core/app/ows/wms_routes.py:56-58` (docstrings)
- Modify : `docker-compose.yml:392-393`, `.env.example:397,402` (et leurs commentaires), `deploy/helm/geostudio/values.yaml:100-101`
- Modify : `core/tests/test_deployability.py:756-768` (renommer `test_ows_flag_is_wired_to_core_and_off_by_default` → `…_and_on_by_default`, idem WMS),
  `core/tests/test_ows_wfs.py:125,321`, `core/tests/test_ows_wms.py:83`
- Modify : `core/tests/test_ogc_discovery.py:140` (affirme Tiles absent « CORE_OWS_ENABLED éteint ici » — faux une fois le défaut à `true`)
- Modify : `core/tests/test_feature_health_rest_surface.py:72-86` (`test_flagged_routes_are_indexed_although_absent_from_openapi` : les routes
  derrière `is_ows_enabled`/`is_wms_enabled` entrent dans `openapi.json` — trouvé à la revérification du 2026-12-08)
- Modify : `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts` (régénérés : `create_app()` monte désormais `/ows/*`,
  `/tileMatrixSets*`, `/collections/{id}/tiles*`, WMS/WMTS — `main.py:644-648` ; sans régénération, le job `api-types-drift` casse)
- Create : `docs/adr/0033-standards-ogc-en-lecture-par-defaut.md` ; Modify : `docs/adr/README.md`, `docs/guides/deploiement.md`,
  `docs/vision/2026-12-06-feuille-de-route-v1.0.md:210-211` (phrase « Restent à trancher », réécrite une seule fois ici)

**Interfaces :**
- Produit : `Settings().core_ows_enabled is True`, `Settings().core_ows_wms_enabled is True` sans variable posée ; compose et Helm rendent `true`.
- Sécurité (revérifiée) : la lecture passe par `get_collection_for_read` + `ows_enabled` (`ows/routes.py:64-76`, `wms_routes.py:176-183`) ;
  `Collection.ows_enabled` vaut faux par défaut (`collections/models.py:50`) : allumer le service n'expose aucune collection.

- [ ] **Step 1 : tests rouges** — `core/tests/test_settings.py` :

```python
def test_ogc_read_services_are_on_by_default(monkeypatch):
    """GEO-11 / ADR 0033 : défaut interopérable en lecture ; publication par collection."""
    from app.settings import Settings

    monkeypatch.delenv("CORE_OWS_ENABLED", raising=False)
    monkeypatch.delenv("CORE_OWS_WMS_ENABLED", raising=False)
    s = Settings()
    assert s.core_ows_enabled is True
    assert s.core_ows_wms_enabled is True
```

`core/tests/test_deployability.py:761,768` : remplacer `== "false"` par `== "true"`, renommer les deux tests (`…_on_by_default`) et la
docstring par « … valeur effective par défaut `true` (ADR 0033) ».
`core/tests/test_ows_wfs.py:125,321` et `core/tests/test_ows_wms.py:83` : `monkeypatch.delenv(…)` → `monkeypatch.setenv("CORE_OWS_ENABLED", "false")`
(resp. `CORE_OWS_WMS_ENABLED`), puisque l'absence de variable signifie désormais « allumé ».
`core/tests/test_ogc_discovery.py` : dans la fixture `env` (l. 67), poser `monkeypatch.setenv("CORE_OWS_ENABLED", "false")` pour garder
l'assertion « features seul » de `test_conformance` (l. 140, commentaire inchangé), **et** ajouter un test sans la variable qui affirme
`set(served) == set(announced("features")) | set(announced("tiles"))` (vérifier le nom réel des groupes dans le registre d'I : `core/app/features/conformance.py:89`, `def announced(surface: Surface)`) : le défaut annonce Tiles.
`core/tests/test_feature_health_rest_surface.py::test_flagged_routes_are_indexed_although_absent_from_openapi` : distinguer les drapeaux
actifs par défaut :

```python
    # ADR 0033 : WFS/Tiles et WMS/WMTS sont actifs par défaut, donc présents dans openapi.json.
    default_on = {"is_ows_enabled", "is_wms_enabled"}
    behind_flag = {(f.method, f.path) for f in facts if f.flag and f.flag not in default_on}
    assert behind_flag
    assert behind_flag <= set(flagged)
    on_by_default = {(f.method, f.path) for f in facts if f.flag in default_on and f.method != "HEAD"}
    assert on_by_default and on_by_default <= _openapi_operations()
```

(vérifier le nom exact du drapeau tel que l'index le résout — `test_capability_flag_is_resolved_from_main` montre la forme `"is_etl_enabled"` ;
mettre à jour la docstring : « les 5 routeurs conditionnels éteints par défaut »). Si H a fusionné avec un export « tous flags », ce test
relève de H : reprendre sa forme.

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_settings.py tests/test_deployability.py tests/test_ogc_discovery.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/settings.py:141-142` :

```python
    core_ows_enabled: bool = True       # GEO-11 / ADR 0033 : WFS 2.0 + OGC API Tiles en lecture
    core_ows_wms_enabled: bool = True   # GEO-11 / ADR 0033 : WMS 1.3.0 + WMTS 1.0.0
```

Docstrings de `is_ows_enabled` / `is_wms_enabled` : « Défaut vrai (ADR 0033) ; publication par collection (`owsEnabled`). »
`docker-compose.yml` : `CORE_OWS_ENABLED: ${CORE_OWS_ENABLED:-true}`, `CORE_OWS_WMS_ENABLED: ${CORE_OWS_WMS_ENABLED:-true}`.
`.env.example` : `CORE_OWS_ENABLED=true`, `CORE_OWS_WMS_ENABLED=true`, et dans les deux commentaires remplacer « "false" (défaut) ne monte aucune
route » par « "true" (défaut, ADR 0033) ; "false" ne monte aucune route ».
`deploy/helm/geostudio/values.yaml:100-101` : `"true"`. Vérifier par valeur (piège n°2) :
`docker compose config 2>/dev/null | grep -n "CORE_OWS"` → `"true"` sur `core`.

`docs/adr/0033-standards-ogc-en-lecture-par-defaut.md` :

```markdown
# ADR 0033 : standards OGC en lecture actifs par défaut

- Statut : acceptée (décision de Tanguy du 2026-12-07)
- Date : 2026-12-07
- Constat : GEO-11 (analyse v1.0) ; question ouverte de la feuille de route v1.0 § 6

## Contexte

WFS 2.0, OGC API Tiles, WMS 1.3.0 et WMTS 1.0.0 (ADR 0018, 0020) étaient éteints par défaut : une
instance standard n'était pas interrogeable depuis QGIS ou ArcGIS Pro sans modifier `.env`.

## Décision

1. `CORE_OWS_ENABLED=true` et `CORE_OWS_WMS_ENABLED=true` par défaut, **défaut porté par `Settings`** (et repris par le compose,
   `.env.example`, Helm). 4 services = 2 drapeaux : `CORE_OWS_ENABLED` couvre WFS 2.0 et OGC API Tiles, `CORE_OWS_WMS_ENABLED`
   couvre WMS 1.3.0 et WMTS 1.0.0. Seule la valeur littérale `true` allume (« yes », « 1 » éteignent).
2. La **publication reste une décision par collection** (`owsEnabled`, défaut `false`) : allumer le service
   n'expose aucune donnée.
3. Toute lecture passe par la porte des Features : `can()`, RLS, masquage de champs, limites géographiques, plafonds.
4. Le raster (`CORE_RASTER_ENABLED`) reste éteint : il dépend de TiTiler et d'un bucket dédié.
5. Les frontières de l'ADR 0032 (WFS lecture seule, pas de WFS-T) sont inchangées.

## Conséquences

- `/conformance` annonce les classes Tiles dès l'installation (registre de l'ADR 0032).
- Un exploitant qui veut l'ancien comportement pose `CORE_OWS_ENABLED=false` / `CORE_OWS_WMS_ENABLED=false`.
- Notes de version : changement de défaut, sans rupture d'API.
```

`docs/adr/README.md` : ajouter la ligne `| [0033](0033-standards-ogc-en-lecture-par-defaut.md) | Standards OGC en lecture actifs par défaut | acceptée | GEO-11 |`
(même format que les lignes voisines). `docs/guides/deploiement.md` : une phrase dans la section des capacités optionnelles.
`docs/vision/2026-12-06-feuille-de-route-v1.0.md:210-211`, remplacer la phrase « Restent à trancher … » par :
« Restent à trancher dans la spec de leur chantier : React Compiler, DuckLake. Tranchés le 2026-12-07 (Tanguy) : WFS/Tiles/WMS/WMTS
actifs par défaut en lecture (ADR 0033), Helm « supporté ». A28 (modèle dataset) : amendement DATA-13 proposé par le couloir K
(T19), à valider par Tanguy. » (T19 ne retouche pas cette phrase.)
Note de version : la ligne « Changed » est posée par T21 (CHANGELOG).

- [ ] **Step 3 : vert** — régénérer d'abord OpenAPI + types TS (Global Constraints ; diff **non vide** attendu : routes OWS/WMS ajoutées),
puis `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_settings.py tests/test_deployability.py tests/test_ows_wfs.py tests/test_ows_wms.py tests/test_ogc_discovery.py tests/test_feature_health_rest_surface.py tests/test_ratelimit.py tests/test_ci_workflows.py tests/test_features_tiles_cache_postgis.py -q --basetemp=$SCRATCH/pt-prod` : PASS.
Régénérer la référence des variables (J T15) : `cd core && PYTHONPATH=. uv run python scripts/gen_reference_docs.py --write`.
Si le document OpenAPI 3.0 dérivé d'I (`GET /v1/api`) est figé par un test ou un fichier, le régénérer aussi (`grep -rn "openapi30\|/v1/api" core/tests | head`).

- [ ] **Step 4 : falsification** — remettre `${CORE_OWS_ENABLED:-false}` dans le compose : `test_deployability.py` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/settings.py core/tests/test_settings.py core/app/ows/routes.py core/app/ows/wms_routes.py docker-compose.yml .env.example \
  deploy/helm/geostudio/values.yaml core/tests/test_deployability.py core/tests/test_ows_wfs.py core/tests/test_ows_wms.py \
  core/tests/test_ogc_discovery.py core/tests/test_feature_health_rest_surface.py core/openapi.json shell/src/api/generated/core-schema.d.ts \
  docs/adr/0033-standards-ogc-en-lecture-par-defaut.md docs/adr/README.md docs/guides/deploiement.md docs/reference/variables-environnement.md \
  docs/vision/2026-12-06-feuille-de-route-v1.0.md
git commit -m "feat(ows): standards OGC en lecture actifs par défaut, publication par collection (GEO-11, ADR 0033)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 8 : webhooks sortants — `item.deleted`, `item.published`, `feature.changed`, `alert.fired`

**Constats :** GEO-22.

**Décision P5 (à valider par Tanguy) :** les payloads ne portent que des identifiants (ADR 0027, `outbox/emit.py:6-7`) — `alert.fired`
**sans** `value` ; tout événement qui porte l'identifiant d'un objet (item, collection, pipeline) n'est émis vers un webhook que si le
**créateur du webhook** (`OutboundWebhook.created_by`) peut lire cet objet (`can(..., action="read")` évalué **à l'émission**, dans la
transaction de l'écriture). Aujourd'hui `item.created`/`item.updated` sont émis à tout webhook du tenant : la même règle leur est
appliquée (même mécanisme, mêmes sites d'émission), ainsi qu'à `pipeline.run.finished` (pipeline lisible) et `submission.pending`
(collection lisible).

**Files :**
- Modify : `core/app/outbox/emit.py:18-23` (catalogue + paramètre `can_read`), `core/app/webhooks/routes.py:33` (`EventType`)
- Create : `core/app/items/webhook_scope.py` (`item_reader`) et `core/app/collections/webhook_scope.py` (`collection_reader`) : prédicats de
  lecture par créateur de webhook. Couches (`pyproject.toml`, ordre revérifié) : `app.collections` et `app.items` sont au-dessus
  d'`app.sharing` (`can()`) et d'`app.users`, et sous leurs appelants (`app.history`, `app.configs`, `app.alerts`, `app.pipelines`,
  `app.public_submit`) ; `app.sharing` ne peut **pas** importer `app.items`/`app.collections`, d'où deux modules et non un seul.
- Modify : `core/app/configs/routes.py:128-138` (`_delete_config_and_item` : point unique des 3 routes de suppression, l. 403, 560, 602)
- Modify : `core/app/items/repository.py:244` (`item.created`), `:763-766` + `:783` (`update_item` : `item.updated`, `item.published`)
- Modify : `core/app/history/service.py:46-66` (`record_change`), `core/app/alerts/jobs.py:451-457` (après `mark_evaluated`)
- Modify : `core/app/pipelines/repository.py:298` (`pipeline.run.finished`), `core/app/public_submit/service.py:229` (`submission.pending`)
- Create : `core/tests/test_webhooks_events_k.py` ; Modify : `core/tests/test_alert_jobs.py` (transition l. 160), `core/tests/test_routes.py` (fixture `client`, l. 23)
- Modify : `docs/guides/webhooks-signature.md` (liste des événements, règle de visibilité)
- Modify : `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts` (le `Literal` est dans le schéma)

**Interfaces :**
- Produit : `EVENT_TYPES` = les 4 existants + `"item.deleted"`, `"item.published"`, `"feature.changed"`, `"alert.fired"` ;
  payloads (identifiants seulement, ADR 0027) : `item.deleted {itemId}`, `item.published {itemId, resourceType}`,
  `feature.changed {collectionId, fid, op}` (`op ∈ create|update|restore|delete`), `alert.fired {itemId}`.
- Produit : `emit(session, *, tenant_id, event_type, payload, can_read: Callable[[str], bool] | None = None) -> int` — `can_read(user_id)`
  est appelé avec `hook.created_by` ; `None` = pas d'objet (inchangé). `app.items.webhook_scope.item_reader(session, *, tenant_id, item_id)`
  et `app.collections.webhook_scope.collection_reader(session, *, collection_id)` renvoient ce prédicat (utilisateur chargé par id, `is_admin` passé à `can()`, mémo par
  utilisateur le temps d'un appel ; utilisateur absent ou désactivé → faux).
- Limites assumées (écrites dans le guide) : les écritures en masse (`writer.collection`, import) ne passent pas par `record_change` et
  n'émettent pas `feature.changed` ; la purge de moissonnage (`harvest/repository.py:116`) et la purge RGPD n'émettent pas `item.deleted` ;
  la visibilité est évaluée à l'émission (un partage retiré entre l'émission et la livraison ne rappelle pas l'événement déjà en file).

- [ ] **Step 1 : test rouge** — `core/tests/test_webhooks_events_k.py` (fixtures réelles : `db` et `_seed` de `tests/test_webhooks_outbox.py:34-80`
— `OutboundWebhook.secret_name`/`created_by` sont NOT NULL avec FK vers `users`, `outbox/models.py:28,36` ; `entity_history.collection_id`
a une FK vers `collections`, `history/models.py:31-32` : une vraie collection est créée) :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-22 : nouveaux événements de webhook, émis dans la transaction de l'écriture ;
P5 : un webhook ne reçoit que les événements d'objets que son créateur peut lire."""

import pytest
from sqlalchemy import select

from app.collections.models import Collection
from app.history.service import record_change
from app.outbox.emit import EVENT_TYPES
from app.outbox.models import OutboundWebhook, OutboxEvent
from app.users.repository import get_or_create_user
from app.webhooks.routes import EventType
from tests.test_webhooks_outbox import _secret, _seed, db  # noqa: F401

pytestmark = pytest.mark.postgis


def test_event_catalogue_is_extended_and_in_sync():
    for ev in ("item.deleted", "item.published", "feature.changed", "alert.fired"):
        assert ev in EVENT_TYPES
    assert set(EventType.__args__) == set(EVENT_TYPES)


def _collection(s, tenant_id, owner_id, cid="c1"):
    # Recopier les champs NOT NULL de Collection depuis un test voisin
    # (grep -n "Collection(" core/tests/test_collections_repository.py | head -3).
    s.add(Collection(id=cid, tenant_id=tenant_id, owner_id=owner_id, title="C", table_name=f"t_{cid}"))
    s.flush()


def _outsider_hook(s, tenant_id):
    """Webhook créé par un utilisateur NON admin sans aucun droit sur la collection."""
    bob = get_or_create_user(
        s, tenant_id=tenant_id, oidc_sub="bob", username="bob", email=None, first_name="", last_name=""
    )
    _secret(s, tenant_id, bob.id, "sig-bob", ...)  # même charge que _seed (BearerTokenPayload)
    s.add(OutboundWebhook(id="h-bob", tenant_id=tenant_id, url="https://hook.example.test/bob",
                          event_types=["feature.changed"], secret_name="sig-bob", created_by=bob.id))
    s.flush()


def test_feature_change_reaches_only_hooks_whose_creator_can_read(db):  # noqa: F811
    tenant_id, owner_id = _seed(db, events=("feature.changed",))  # h1, créateur propriétaire
    with db() as s:
        _collection(s, tenant_id, owner_id)
        _outsider_hook(s, tenant_id)
        record_change(
            s, tenant_id=tenant_id, collection_id="c1", fid="7", op="update",
            before={"properties": {}}, after={"properties": {}}, actor_id=owner_id,
        )
        s.commit()
    with db() as s:
        events = s.scalars(select(OutboxEvent)).all()
    assert [e.webhook_id for e in events] == ["h1"]  # h-bob n'apprend même pas que c1 existe
    assert {k: events[0].payload[k] for k in ("collectionId", "fid", "op")} == {
        "collectionId": "c1", "fid": "7", "op": "update",
    }
```

(`_seed` crée l'utilisateur en `bootstrap_admin=True` : pour la règle P5 sur les **items**, créer le propriétaire du webhook non admin.)
Ajouter un test par autre événement en appelant le site d'émission réel :
- `items_repo.update_item(..., is_published=True)` sur un item non publié → `item.published` (et **rien** si l'item l'était déjà) ;
- `DELETE /v1/items/{id}` via la fixture `client` de `tests/test_routes.py:23` → `item.deleted` ; idem `DELETE /v1/configs/{id}` et
  `DELETE /v1/configs/by-item/{id}` (les 3 routes passent par `_delete_config_and_item`) ;
- P5 sur les items : un webhook `item.updated` dont le créateur n'a pas accès à l'item privé ne reçoit rien ; après un partage en lecture, il reçoit ;
- `alert.fired` : compléter le test de transition `test_evaluate_alert_task_transitions_ok_to_firing_and_notifies`
  (`tests/test_alert_jobs.py:160`) avec un webhook abonné (créateur propriétaire de la règle) et l'assertion d'une ligne `alert.fired`
  dont le payload n'a **pas** de clé `value`.

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_webhooks_events_k.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/outbox/emit.py` :

```python
EVENT_TYPES = (
    "item.created",
    "item.updated",
    "item.deleted",
    "item.published",
    "feature.changed",
    "alert.fired",
    "pipeline.run.finished",
    "submission.pending",
)


def emit(
    session: Session,
    *,
    tenant_id: str,
    event_type: str,
    payload: dict,
    can_read: Callable[[str], bool] | None = None,
) -> int:
    """... (docstring existante) `can_read(created_by)` : P5, l'objet de l'événement doit être
    lisible par le créateur du webhook ; None = événement sans objet."""
    ...
    for hook in hooks:
        if event_type in hook.event_types and (can_read is None or can_read(hook.created_by)):
            ...
```

`core/app/webhooks/routes.py:33` :

```python
EventType = Literal[
    "item.created",
    "item.updated",
    "item.deleted",
    "item.published",
    "feature.changed",
    "alert.fired",
    "pipeline.run.finished",
    "submission.pending",
]
```

`core/app/items/webhook_scope.py` : `item_reader(session, *, tenant_id, item_id)` (faits d'accès via
`app.items.repository.get_access_facts(session, tenant_id=…, item_id=…)`, `items/repository.py:276` ; item absent → prédicat toujours faux) ;
`core/app/collections/webhook_scope.py` : `collection_reader(session, *, collection_id)` (`app.collections.repository.get_access_facts(col)`,
`collections/repository.py:56`, `kind="collection"`) ; chacun renvoie
`lambda user_id: can(session, user_id=user_id, action="read", item=facts, kind=…, actor_is_admin=<is_admin du user>)`, utilisateur
introuvable ou désactivé → `False`. ponytail: un `can()` par webhook abonné et par écriture ; mettre en cache par (tenant, utilisateur)
si l'écriture unitaire devient un goulot.

`core/app/history/service.py`, dans `record_change` après `session.flush()` :

```python
    # GEO-22 : une ligne d'outbox par webhook abonné et autorisé, dans la même transaction (ADR 0027, P5).
    emit(
        session,
        tenant_id=tenant_id,
        event_type="feature.changed",
        payload={"collectionId": collection_id, "fid": str(fid), "op": op},
        can_read=collection_reader(session, collection_id=collection_id),
    )
```

(+ imports ; `uv run lint-imports` le confirme.)

`core/app/items/repository.py`, dans `update_item` : avant `if is_published is not None:` (l. 763), poser
`was_published = item.is_published`, puis passer `can_read=item_reader(session, tenant_id=tenant_id, item_id=item.id)` à l'`emit`
existant de `item.updated` (l. 783) et ajouter après lui :

```python
    if is_published is True and not was_published:
        emit(
            session,
            tenant_id=tenant_id,
            event_type="item.published",
            payload={"itemId": item.id, "resourceType": item.resource_type},
            can_read=item_reader(session, tenant_id=tenant_id, item_id=item.id),
        )
```

Même `can_read` sur l'`emit` d'`item.created` (`items/repository.py:244`), de `pipeline.run.finished` (`pipelines/repository.py:298`,
`item_reader` sur `run.pipeline_item_id`) et de `submission.pending` (`public_submit/service.py:229`, `collection_reader` sur
`token.collection_id`).

`core/app/configs/routes.py::_delete_config_and_item` (l. 128 ; point unique des suppressions d'item, l. 403, 560, 602 — piège n°14) :
**avant** les `delete(...)` (l'item doit encore exister pour évaluer `can()`) :

```python
    emit(
        session,
        tenant_id=tenant_id,
        event_type="item.deleted",
        payload={"itemId": item_id},
        can_read=item_reader(session, tenant_id=tenant_id, item_id=item_id),
    )
```

(l'émission est annulée avec la transaction si la suppression échoue : ADR 0027).

`core/app/alerts/jobs.py`, après `alerts_repo.mark_evaluated(... state=new_state, transitioned=transitioned)` (l. 451-457, branche nominale) :

```python
            if transitioned and new_state == "firing":
                emit(
                    session,
                    tenant_id=tenant_id,
                    event_type="alert.fired",
                    payload={"itemId": item_id},  # P5 : pas de `value` (ADR 0027 : identifiants seulement)
                    can_read=item_reader(session, tenant_id=tenant_id, item_id=item_id),
                )
```

`docs/guides/webhooks-signature.md` : tableau « Événements » avec les 8 types et leurs champs, règle de visibilité P5 et limites ci-dessus.

- [ ] **Step 3 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_webhooks_events_k.py tests/test_webhooks_outbox.py tests/test_webhooks_routes.py tests/test_webhooks_review_fixes.py tests/test_alert_jobs.py tests/test_routes.py -q --basetemp=$SCRATCH/pt-prod && uv run lint-imports` : PASS. Régénérer OpenAPI + types TS (le `Literal` est dans le schéma).

- [ ] **Step 4 : falsification** — retirer `and not was_published` : le test « déjà publié → rien » échoue ; annuler. Remplacer
`can_read=collection_reader(...)` par `None` dans `record_change` : `test_feature_change_reaches_only_hooks_whose_creator_can_read` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/outbox/emit.py core/app/webhooks/routes.py core/app/items/webhook_scope.py core/app/collections/webhook_scope.py \
  core/app/history/service.py \
  core/app/items/repository.py core/app/configs/routes.py core/app/alerts/jobs.py core/app/pipelines/repository.py \
  core/app/public_submit/service.py core/tests/test_webhooks_events_k.py core/tests/test_alert_jobs.py core/tests/test_routes.py \
  docs/guides/webhooks-signature.md core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(webhooks): événements item.deleted, item.published, feature.changed et alert.fired (GEO-22)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc D — Agents et IA

### Task 9 : MCP — créer et modifier des entités (`create_feature`, `update_feature`)

**Constats :** GEO-15 (écriture d'entités ; `delete_feature` reporté, cf. Écarts).

**Files :**
- Modify : `core/app/features/routes.py:1072-1174` (route `create_feature` : extraction de `insert_feature_core`), `:1210` (renommage
  `_replace` → `replace_feature_core` ; **2** appelants : `put_feature` l. 1193, `restore_feature_version` l. 1340)
- Create : `core/app/mcp/tools/features_write.py`, `core/tests/test_mcp_tools_features_write.py`
- Modify : `core/app/mcp/tools/__init__.py`, `core/app/mcp/tools/write_tools.py:46` (`DESTRUCTIVE_TOOL_NAMES` + `update_feature`), `core/tests/test_mcp_read_only_mode.py:148-163`
- Modify : `docs/guides/mcp-outils.md` (généré), `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Produit : `insert_feature_core(session, user, col, payload: dict, *, introspect, repo, rls, relations, response: Response | None = None, audit_extra: dict | None = None) -> int | str` (validation, règles de relation, insertion sous RLS, journal ARC-15, `feature_count`, audit `feature.create`) ;
  `replace_feature_core(col, fid, payload, response, if_match, user, session, introspect, repo, rls, masked, op, relations) -> None` (ex-`_replace`, signature inchangée).
- Produit (MCP) : `create_feature(collectionId: str, feature: dict) -> {"id": fid, "etag": str}` ;
  `update_feature(collectionId: str, fid: str, feature: dict, expectedEtag: str) -> {"id": fid, "etag": str}` ; tous deux `@write_tool`,
  refusés en mode lecture seule.
- Décision P13 (à valider par Tanguy) : `expectedEtag` **obligatoire** sur `update_feature` (cohérence V11-1 : `update_item.expectedUpdatedAt`,
  `save_app_config.expectedVersion`) ; passé comme `if_match` à `replace_feature_core` → 412 si périmé (`_enforce_if_match`,
  `features/routes.py:1006-1021`) ; `"*"` = écrasement explicite (`if_match_satisfied`, `features/etag.py:17-20`). L'agent obtient l'ETag par
  la réponse de `create_feature`/`update_feature` ; pour une entité qu'il n'a pas écrite, il passe `"*"` en connaissance de cause
  (`query_features` ne rend pas l'ETag : reliquat REV en clôture).

- [ ] **Step 1 : test rouge** — `core/tests/test_mcp_tools_features_write.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : un agent crée et modifie des entités avec les mêmes gardes que l'API Part 4."""

import pytest
from sqlalchemy import text

from tests.test_mcp_tools_create import call_tool, call_tool_expecting_error  # noqa: F401
from tests.test_mcp_tools_query_features import _register_incidents_collection, app_client  # noqa: F401

pytestmark = pytest.mark.postgis

POINT = {"type": "Point", "coordinates": [2.35, 48.85]}


def test_create_then_update_feature(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        created = call_tool(
            app_client, "create_feature",
            {"collectionId": cid, "feature": {"type": "Feature", "properties": {"titre": "Arbre tombé"}, "geometry": POINT}},
        )
        fid = str(created["id"])
        call_tool(
            app_client, "update_feature",
            {"collectionId": cid, "fid": fid, "expectedEtag": created["etag"],
             "feature": {"type": "Feature", "properties": {"titre": "Arbre dégagé"}, "geometry": POINT}},
        )
    with app_client.session_factory() as s:
        titre = s.execute(text("SELECT titre FROM incidents WHERE id = :i"), {"i": int(fid)}).scalar_one()
        assert titre == "Arbre dégagé"
        ops = s.execute(text("SELECT op FROM entity_history ORDER BY id")).scalars().all()
        assert ops[-2:] == ["create", "update"]


def test_unknown_property_is_rejected_like_rest(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        err = call_tool_expecting_error(
            app_client, "create_feature",
            {"collectionId": cid, "feature": {"type": "Feature", "properties": {"inconnu": 1}, "geometry": POINT}},
        )
    # `ValidationHTTPException.detail` vaut « validation failed » (errors.py:30-32) : l'outil rend les messages de `.errors`.
    assert "[400]" in err and "inconnu" in err


def test_update_requires_a_fresh_etag(app_client):  # noqa: F811
    """P13 : expectedEtag obligatoire ; périmé -> 412 ; "*" = écrasement explicite."""
    with app_client:
        cid = _register_incidents_collection(app_client)
        feat = {"type": "Feature", "properties": {"titre": "a"}, "geometry": POINT}
        created = call_tool(app_client, "create_feature", {"collectionId": cid, "feature": feat})
        fid, etag = str(created["id"]), created["etag"]
        missing = call_tool_expecting_error(app_client, "update_feature", {"collectionId": cid, "fid": fid, "feature": feat})
        assert "expectedEtag" in missing
        updated = call_tool(app_client, "update_feature", {"collectionId": cid, "fid": fid, "feature": feat, "expectedEtag": etag})
        stale = call_tool_expecting_error(
            app_client, "update_feature", {"collectionId": cid, "fid": fid, "feature": feat, "expectedEtag": etag}
        )
        assert "[412]" in stale and updated["etag"] != etag
        call_tool(app_client, "update_feature", {"collectionId": cid, "fid": fid, "feature": feat, "expectedEtag": "*"})


def test_write_tools_refused_in_read_only_mode(app_client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    with app_client:
        cid = _register_incidents_collection(app_client)
        err = call_tool_expecting_error(
            app_client, "create_feature", {"collectionId": cid, "feature": {"type": "Feature", "properties": {}}}
        )
    assert "lecture seule" in err
```

(Le nom de la table du journal ARC-15 : `grep -n "__tablename__" core/app/history/models.py`. La validation d'écriture répond 400 :
`_validated` appelle `_validation_error(errors)` dont le statut par défaut est 400, `features/routes.py:323,1068`.)
`core/tests/test_mcp_read_only_mode.py:148-163` : ajouter `"create_feature"` et `"update_feature"` à l'ensemble attendu `READ_ONLY_TOOLS`.

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_mcp_tools_features_write.py tests/test_mcp_read_only_mode.py -q --basetemp=$SCRATCH/pt-prod` → FAIL (outil inconnu).

- [ ] **Step 2 : extraire le cœur de l'écriture** — `core/app/features/routes.py` : ajouter, juste avant `@router.post("/collections/{collection_id}/items", …)` :

```python
def insert_feature_core(
    session,
    user,
    col,
    payload: dict,
    *,
    introspect,
    repo,
    rls,
    relations,
    response: Response | None = None,
    audit_extra: dict | None = None,
):
    """Écriture d'une entité partagée REST <-> MCP (GEO-15) : validation, relations, insertion
    sous RLS, journal ARC-15, compteur, audit. L'idempotence (L8) et les en-têtes restent à la route."""
    info = _validated(introspect, session, col, payload)
    relations.check_write(session, user, col, payload.get("properties") or {}, None, rls)
    try:
        with rls(session, col.tenant_id):
            fid = repo.insert_feature(
                session,
                info,
                properties=payload.get("properties") or {},
                geometry=payload.get("geometry"),
            )
            if response is not None:
                _set_etag(response, session, repo, info, fid)
        after = _snapshot(session, repo, info, fid)
    except IntegrityError as exc:
        raise ApiError(
            409, ErrorCode.FEATURE_CONFLICTS_WITH_AN_EXISTING_ROW, "feature conflicts with an existing row"
        ) from exc
    except DBAPIError as exc:
        _raise_if_outside_geo_limit(exc)
        raise
    history.record_change(
        session,
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=str(fid),
        op="create",
        before=None,
        after=after,
        actor_id=user.id,
    )
    session.execute(
        text("UPDATE collections SET feature_count = feature_count + 1 WHERE id = :id"),
        {"id": col.id},
    )
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="feature.create",
        object_type="feature",
        object_id=str(fid),
        payload={"collection": col.id, "fid": str(fid), **(audit_extra or {})},
    )
    return fid
```

Dans `create_feature` (la route), remplacer le bloc qui va de `info = _validated(...)` jusqu'au `write_audit(...)` inclus par :

```python
    audit_extra: dict = {}
    if op_key:
        audit_extra["clientOpId"] = op_key
    if x_gs_offline_created_at:  # informatif, jamais fiable (horodatage client)
        audit_extra["offline"] = {"createdAt": x_gs_offline_created_at[:40]}
    fid = insert_feature_core(
        session, user, col, payload,
        introspect=introspect, repo=repo, rls=rls, relations=relations,
        response=response, audit_extra=audit_extra,
    )
    if claimed is not None:
        collect_ops.record_result(session, claimed, {"fid": fid})
```

(garder la pose de l'en-tête `Location` et le `return {"id": fid}` ; recopier le bloc de la route tel qu'il est dans le code — le 409
y est déjà un `ApiError` ou le devient ici). Renommer `_replace` en `replace_feature_core` (définition l. 1210 + 2 appels : `put_feature`
l. 1193, `restore_feature_version` l. 1340).
Garde de non-régression : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_features_routes_write.py tests/test_collect_client_ops.py -q --basetemp=$SCRATCH/pt-prod` : PASS.

- [ ] **Step 3 : outils MCP** — `core/app/mcp/tools/features_write.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : écriture d'entités par un agent — jumeaux de POST/PUT /collections/{id}/items
(OGC API Features Part 4) : mêmes fonctions (`insert_feature_core`, `replace_feature_core`),
donc mêmes droits, RLS, validation, règles de relation, journal et audit. Pas de suppression
en 1.0 (outil destructif sans annulation simple pour un agent)."""

import functools

from fastapi import HTTPException, Response
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP

from app.auth.dependency import is_read_only_mode
from app.errors import ValidationHTTPException
from app.collections.introspection_pg import introspect_table
from app.collections.sensitive import may_read_sensitive
from app.db import request_scoped_session
from app.features import repository as features_repository
from app.features.rls import rls_scope
from app.features.routes import _get_writable, insert_feature_core, replace_feature_core
from app.mcp.tools.identity import (
    McpToolError,
    http_exception_to_value_error,
    resolve_actor,
    user_geo_limits,
)
from app.mcp.tools.write_tools import write_tool
from app.relations.service import RelationHooks

_READ_ONLY = "Mode démo : lecture seule, écritures désactivées."


def _tool_error(exc: HTTPException) -> ValueError:
    """`ValidationHTTPException.detail` vaut « validation failed » et `http_exception_to_value_error`
    ne rend pas `.errors` à l'agent : le message porte ici chaque erreur de champ (`unknown property 'x'`…)."""
    if isinstance(exc, ValidationHTTPException):
        return McpToolError(exc.status_code, "; ".join(e["message"] for e in exc.errors), exc.errors)
    return http_exception_to_value_error(exc)


def register(server: FastMCP, session_factory) -> None:
    def _deps(session, user) -> dict:
        return {
            "introspect": introspect_table,
            "repo": features_repository,
            "rls": functools.partial(rls_scope, geo_limits=user_geo_limits(session, user)),
            "relations": RelationHooks(),
        }

    @server.tool()
    @write_tool
    async def create_feature(ctx: Context, collectionId: str, feature: dict) -> dict:
        """Create one feature (GeoJSON Feature: properties + geometry in the collection's
        CRS, WGS84 by default) — mirrors POST /collections/{id}/items, same permissions,
        validation and audit. Returns {"id"}. Read the schema with search_collections first."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            response = Response()
            try:
                col = _get_writable(session, user, collectionId)
                fid = insert_feature_core(
                    session, user, col, feature, response=response, **_deps(session, user)
                )
            except HTTPException as exc:
                raise _tool_error(exc) from exc
            return {"id": fid, "etag": response.headers.get("ETag")}

    @server.tool()
    @write_tool
    async def update_feature(
        ctx: Context, collectionId: str, fid: str, feature: dict, expectedEtag: str
    ) -> dict:
        """Replace one feature (full replacement, like PUT /collections/{id}/items/{fid}):
        properties absent from `feature` are set to NULL, except sensitive ones you cannot see.
        expectedEtag (required): the etag returned by create_feature/update_feature; a stale one
        fails with 412; "*" explicitly overwrites whatever is stored. Same permissions,
        validation, history and audit as the REST route."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            response = Response()
            try:
                col = _get_writable(session, user, collectionId)
                deps = _deps(session, user)
                replace_feature_core(
                    col, fid, feature, response, expectedEtag, user, session,
                    deps["introspect"], deps["repo"], deps["rls"],
                    not may_read_sensitive(session, user, col), "update", deps["relations"],
                )
            except HTTPException as exc:
                raise _tool_error(exc) from exc
            return {"id": fid, "etag": response.headers.get("ETag")}
```

`core/app/mcp/tools/__init__.py` : importer `features_write` et l'ajouter au tuple de `register_tools` après `catalog`.
`core/app/mcp/tools/write_tools.py` : `DESTRUCTIVE_TOOL_NAMES` reçoit `"update_feature"`.
Vérifier que `app.mcp` peut importer `app.relations` et `app.features` (`uv run lint-imports`).

(Vérifier que `replace_feature_core` pose l'ETag sur `response` comme la route PUT ; sinon appeler `_set_etag` après l'écriture.)

- [ ] **Step 4 : vert** — commande du Step 1 + `tests/test_mcp_annotations.py tests/test_mcp_catalog_doc.py` : PASS après
`cd core && PYTHONPATH=. uv run python scripts/gen_mcp_catalog.py ../docs/guides/mcp-outils.md`.
Inventaire : nouvelle entrée `"id": "mcp-ecriture-donnees"` (domaine « IA / MCP », `surfaces.mcp` = `["create_feature", "update_feature"]`,
preuve `core/tests/test_mcp_tools_features_write.py`), même gabarit que la ligne de la tâche 2.

- [ ] **Step 5 : falsification** — dans `update_feature`, passer `masked=False` en dur : écrire un test temporaire avec une colonne
sensible et un utilisateur non propriétaire, constater qu'elle serait remise à NULL (rouge) ; annuler le test et la modification.

- [ ] **Step 6 : commit**

```bash
git add core/app/features/routes.py core/app/mcp/tools/features_write.py core/app/mcp/tools/__init__.py core/app/mcp/tools/write_tools.py \
  core/tests/test_mcp_tools_features_write.py core/tests/test_mcp_read_only_mode.py docs/guides/mcp-outils.md docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(mcp): création et modification d'entités par un agent (GEO-15)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 10 : MCP — `create_collection`, `export_collection`, `search_stac`

**Constats :** GEO-15 (import/création de collection, export, recherche STAC). Après T6 (formats `parquet`/`fgb` cités par la docstring).

**Décision P6 (à valider par Tanguy) :** un outil MCP coûteux consomme **le même budget** que sa route REST jumelle : même instance de
limiteur, même groupe, même clé d'appelant `user:<users.id>` (clé posée par `get_current_user` via `remember_verified_caller(…, user.id)`,
`auth/dependency.py:248`). Aujourd'hui l'outil passerait par `/mcp` (groupe `llm`, 120/min) et contournerait la garde GAP-58 de
`/collections/empty` (5/min, `limiter.py:48,108`). Jumelles : `create_collection` → `collections_empty` (5/min) ;
`export_collection` → `jobs` (15/min, `_EXPORT_PATH_RE`, `main.py:126-129`) ; `render_map` (T11) → `ogc-read` (600/min, WMS GetMap).

**Files :**
- Create : `core/app/mcp/tools/data_tools.py`, `core/tests/test_mcp_tools_data.py`
- Modify : `core/app/mcp/tools/__init__.py`, `core/tests/test_mcp_read_only_mode.py`, `docs/guides/mcp-outils.md`, `docs/revue/inventaire-fonctionnalites.jsonl`
- Modify : `core/app/ratelimit/limiter.py` (`bind_app_limiter`, `consume_rest_budget`), `core/app/main.py:518` (lier l'instance créée par `create_app`),
  `core/tests/test_ratelimit_budgets.py`

**Interfaces :**
- Consomme : `create_empty_collection(session, *, tenant_id, owner_id, title, columns, geometry_type, srid, introspect, apply_ddl)` ;
  `EmptyCollectionCreate` ; `app.dataexport.routes.start_export(session, *, tenant_id, collection_id, user_id, fmt, masked, query) -> str` ;
  `app.stac.routes._run_search(request, session, user, *, bbox, intersects, datetime_param, collections, ids, limit, token, introspect, repo, rls, masked)`.
- Produit (MCP) : `create_collection(title, columns=[], geometryType=None) -> {"id", "title"}` (`data.manage`) ;
  `export_collection(collectionId, format) -> {"jobId", "statusPath"}` ; `search_stac(bbox=None, collections=None, datetime=None, limit=10) -> FeatureCollection` ;
  `app.ratelimit.limiter.bind_app_limiter(limiter: RateLimiter) -> None` et `consume_rest_budget(group: str, user_id: str) -> bool`
  (vrai si le budget le permet ; sans limiteur lié — scripts, tests sans `create_app` — vrai).

- [ ] **Step 1 : test rouge** — `core/tests/test_mcp_tools_data.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : boucle agent « données » — créer une collection, l'exporter, chercher en STAC."""

import pytest

from tests.test_mcp_tools_create import call_tool, call_tool_expecting_error  # noqa: F401
from tests.test_mcp_tools_query_features import _register_incidents_collection, app_client  # noqa: F401

pytestmark = pytest.mark.postgis


def _make_creator(app_client):  # noqa: F811
    from app.roles.repository import ensure_built_in_roles

    with app_client.session_factory() as s:
        user = s.merge(app_client.mock_user)
        roles = ensure_built_in_roles(s, tenant_id=user.tenant_id)
        user.role_id, user.is_admin = roles["creator"].id, False
        s.commit()


def test_create_collection_then_write_into_it(app_client):  # noqa: F811
    _make_creator(app_client)
    with app_client:
        col = call_tool(
            app_client, "create_collection",
            {"title": "Signalements", "columns": [{"name": "titre", "sqlType": "text"}], "geometryType": "Point"},
        )
        created = call_tool(
            app_client, "create_feature",
            {"collectionId": col["id"], "feature": {"type": "Feature", "properties": {"titre": "x"},
                                                    "geometry": {"type": "Point", "coordinates": [2, 48]}}},
        )
    assert col["title"] == "Signalements" and created["id"]


def test_reader_cannot_create_a_collection(app_client):  # noqa: F811
    from app.roles.repository import ensure_built_in_roles

    with app_client.session_factory() as s:
        user = s.merge(app_client.mock_user)
        user.role_id, user.is_admin = ensure_built_in_roles(s, tenant_id=user.tenant_id)["reader"].id, False
        s.commit()
    with app_client:
        err = call_tool_expecting_error(app_client, "create_collection", {"title": "X"})
    assert "data.manage" in err


def test_export_collection_returns_a_job(app_client, monkeypatch):  # noqa: F811
    from app.dataexport import routes as dataexport_routes

    # `defer=defer_export` est lié à la définition de start_export (dataexport/routes.py:45) :
    # patcher defer_export serait sans effet ; defer_resilient (l. 33) est résolu à l'appel.
    monkeypatch.setattr(dataexport_routes, "defer_resilient", lambda fn: None)
    with app_client:
        cid = _register_incidents_collection(app_client)
        res = call_tool(app_client, "export_collection", {"collectionId": cid, "format": "geojson"})
    assert res["jobId"] and res["statusPath"].endswith(res["jobId"])


def test_search_stac_finds_the_public_collection_items(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        res = call_tool(app_client, "search_stac", {"collections": [cid], "limit": 5})
    assert res["type"] == "FeatureCollection" and len(res["features"]) == 1


def test_search_stac_validates_like_rest(app_client):  # noqa: F811
    with app_client:
        err = call_tool_expecting_error(app_client, "search_stac", {"bbox": [1, 2, 3], "limit": 5})
    assert "bbox" in err


def test_create_collection_shares_the_rest_budget(app_client):  # noqa: F811
    """P6 : l'outil consomme le budget `collections_empty` (5/min) de POST /collections/empty,
    même instance de limiteur, même clé user:<id> — il ne le contourne pas via /mcp."""
    from app.ratelimit.limiter import remember_verified_caller

    _make_creator(app_client)
    # En mode mock, get_current_user ne mémorise pas le jeton (auth/dependency.py:245-248) :
    # on reproduit ce que fait le mode OIDC — le jeton REST vaut user:<users.id>.
    remember_verified_caller("Bearer rest-token", app_client.mock_user.id)
    with app_client:
        for i in range(5):
            call_tool(app_client, "create_collection", {"title": f"C{i}"})
        err = call_tool_expecting_error(app_client, "create_collection", {"title": "C5"})
        assert "429" in err
        rest = app_client.post(
            "/v1/collections/empty", json={"title": "C6", "columns": []},
            headers={"Authorization": "Bearer rest-token"},
        )
    assert rest.status_code == 429
```

(Champ `columns` : `EmptyCollectionColumn` porte `name` et `sqlType` — `collections/schemas.py:263-268`, revérifié le 2026-12-08 —, pas `type`.)
`core/tests/test_mcp_read_only_mode.py` : ajouter `"create_collection"` et `"export_collection"` à l'ensemble attendu.
`core/tests/test_ratelimit_budgets.py` : `consume_rest_budget("collections_empty", "u1")` vrai 5 fois puis faux sur un limiteur lié en
mémoire ; sans limiteur lié, toujours vrai.

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_mcp_tools_data.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/mcp/tools/data_tools.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : outils « données » d'un agent — jumeaux de POST /collections/empty,
GET /collections/{id}/export/items (mode job) et GET /stac/search ; mêmes fonctions de
service, mêmes privilèges, même RLS et même masquage."""

import functools
from types import SimpleNamespace

from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP

from app.auth.dependency import is_read_only_mode
from app.collections.ddl import apply_collection_ddl
from app.collections.introspection_pg import introspect_table
from app.collections.provisioning import create_empty_collection
from app.collections.routes import get_collection_for_read
from app.collections.schemas import EmptyCollectionCreate
from app.collections.sensitive import may_read_sensitive
from app.dataexport.routes import start_export
from app.db import request_scoped_session
from app.features import repository as features_repository
from app.features.routes import EXPORT_FORMATS_ITEMS, get_masked_for_user
from app.features.rls import rls_scope
from app.mcp.tools.identity import (
    McpToolError,
    http_exception_to_value_error,
    resolve_actor,
    user_geo_limits,
)
from app.mcp.tools.write_tools import write_tool
from app.ratelimit.limiter import consume_rest_budget
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.stac.routes import _check_search, _parse_bbox, _parse_limit, _run_search

_READ_ONLY = "Mode démo : lecture seule, écritures désactivées."


def _charge(group: str, user) -> None:
    """P6 : même budget que la route REST jumelle (même limiteur, même clé user:<id>)."""
    if not consume_rest_budget(group, user.id):
        raise McpToolError(429, f"rate limit exceeded for {group}")


def register(server: FastMCP, session_factory) -> None:
    @server.tool()
    @write_tool
    async def create_collection(
        ctx: Context, title: str, columns: list[dict] | None = None, geometryType: str | None = None
    ) -> dict:
        """Create an empty collection (PostGIS table) — mirrors POST /collections/empty.
        columns: [{"name", "sqlType"}] (sqlType: text, integer, bigint, double precision…); geometryType: Point, LineString, Polygon (or Multi*), or
        null for a table without geometry. Requires the data.manage privilege."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        body = EmptyCollectionCreate.model_validate(
            {"title": title, "columns": columns or [], "geometryType": geometryType}
        )
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            try:
                require_privilege(session, user, Privilege.DATA_MANAGE.value)
                _charge("collections_empty", user)
                col = create_empty_collection(
                    session,
                    tenant_id=user.tenant_id,
                    owner_id=user.id,
                    title=body.title,
                    columns=body.columns,
                    geometry_type=body.geometryType,
                    srid=body.srid,
                    introspect=introspect_table,
                    apply_ddl=apply_collection_ddl,
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"id": col.id, "title": col.title}

    @server.tool()
    @write_tool
    async def export_collection(ctx: Context, collectionId: str, format: str = "geojson") -> dict:
        """Start an asynchronous export of a whole collection (csv, xlsx, geojson, gpkg,
        parquet, fgb) — same job as the REST export. Returns {"jobId", "statusPath"}; the
        file is downloaded by a human or an HTTP client from statusPath."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        if format not in EXPORT_FORMATS_ITEMS:
            raise ValueError(f"unsupported format '{format}'")
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            try:
                col = get_collection_for_read(session, user, collectionId)
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            _charge("jobs", user)
            job_id = start_export(
                session,
                tenant_id=col.tenant_id,
                collection_id=col.id,
                user_id=user.id,
                fmt=format,
                masked=not may_read_sensitive(session, user, col),
                query={},
            )
            return {"jobId": job_id, "statusPath": f"/v1/collections/{col.id}/export/jobs/{job_id}"}

    @server.tool()
    async def search_stac(
        ctx: Context,
        bbox: list[float] | None = None,
        collections: list[str] | None = None,
        datetime: str | None = None,
        limit: int = 10,
    ) -> dict:
        """STAC item search over the collections you can read — mirrors GET /stac/search
        (bbox [minx,miny,maxx,maxy] WGS84, RFC 3339 datetime or interval). Read-only."""
        base = (get_settings().core_base_url or "http://localhost").rstrip("/")
        request = SimpleNamespace(base_url=f"{base}/", url=f"{base}/v1/stac/search")
        raw_bbox = ",".join(str(v) for v in bbox) if bbox else None
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            try:
                # Mêmes validations que GET /stac/search (stac/routes.py:652-661) : forme de bbox,
                # bornes, limit 1..100 (_parse_limit).
                _check_search(raw_bbox, None, None)
                return _run_search(
                    request,
                    session,
                    user,
                    bbox=_parse_bbox(raw_bbox),
                    intersects=None,
                    datetime_param=datetime,
                    collections=collections,
                    ids=None,
                    limit=_parse_limit(limit),
                    token=None,
                    introspect=introspect_table,
                    repo=features_repository,
                    rls=functools.partial(rls_scope, geo_limits=user_geo_limits(session, user)),
                    masked=get_masked_for_user(user=user, session=session),
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
```

`core/app/ratelimit/limiter.py` (P6) :

```python
# P6 (couloir K) : instance de limiteur de create_app(), pour qu'un outil MCP coûteux consomme le budget
# de sa route REST jumelle. Re-liée à chaque create_app() (la suite de tests en crée plusieurs).
_APP_LIMITER: RateLimiter | None = None


def bind_app_limiter(limiter: RateLimiter) -> None:
    global _APP_LIMITER
    _APP_LIMITER = limiter


def consume_rest_budget(group: str, user_id: str) -> bool:
    return True if _APP_LIMITER is None else _APP_LIMITER.allow(f"user:{user_id}", group)
```

`core/app/main.py`, juste après `rate_limiter = make_rate_limiter(database_url)` (l. 518) : `bind_app_limiter(rate_limiter)`.
`PgRateLimiter.allow` fait une I/O bloquante : l'outil l'appelle depuis le même contexte que ses requêtes SQL synchrones (aucun
changement de modèle d'exécution).

Points à vérifier dans le code fusionné : `core_base_url` existe (`settings.py:84`, revérifié) ; `get_masked_for_user` appelable
directement (paramètres explicites, aucune dépendance surchargée) ; forme de retour de `_run_search` (objet sérialisable : si c'est
une `GeoJSONResponse`, renvoyer `json.loads(resp.body)`). `start_export` commit avant de déférer (comportement de la route, voulu).
`__init__.py` : importer `data_tools` et l'ajouter au tuple après `features_write`.

- [ ] **Step 3 : vert** — commande du Step 1 + `tests/test_mcp_read_only_mode.py tests/test_ratelimit_budgets.py tests/test_ratelimit.py` : PASS.
`cd core && PYTHONPATH=. uv run python scripts/gen_mcp_catalog.py ../docs/guides/mcp-outils.md`, inventaire :
ajouter `"create_collection", "export_collection", "search_stac"` à `surfaces.mcp` de l'entrée `mcp-ecriture-donnees`.

- [ ] **Step 4 : falsification** — retirer `require_privilege(...)` : `test_reader_cannot_create_a_collection` échoue ; annuler.
Retirer `_charge("collections_empty", user)` : `test_create_collection_shares_the_rest_budget` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/mcp/tools/data_tools.py core/app/mcp/tools/__init__.py core/tests/test_mcp_tools_data.py core/tests/test_mcp_read_only_mode.py \
  core/app/ratelimit/limiter.py core/app/main.py core/tests/test_ratelimit_budgets.py docs/guides/mcp-outils.md docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(mcp): création de collection, export et recherche STAC pour les agents (GEO-15)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 11 : MCP — `render_map` (PNG d'une carte, boucle de vérification visuelle)

**Constats :** GEO-16.

**Décision P7 (à valider par Tanguy) :** une couche dont la collection est illisible par l'appelant (partage D13 strict) est **ignorée**,
jamais une erreur : le résultat porte, en plus de l'image, un bloc texte `skippedLayers` listant l'`id` **de couche de la carte** (déjà
visible de qui lit la carte) — jamais l'id, le titre ni l'existence de la collection. Même traitement pour une collection supprimée
(indistinguable). **Décision P6 :** l'outil consomme le budget `ogc-read` (600/min, celui de GetMap) de l'appelant, cf. T10.
**Bornes reprises du WMS (`wms_routes.py`, revérifiées le 2026-12-08) :** sémaphore `_RENDER_SLOTS` (`BoundedSemaphore(4)`, l. 52) avec
attente `_RENDER_WAIT_S` (l. 53), comme `_render` (l. 199-208) ; `apply_tile_statement_timeout(session, STATEMENT_TIMEOUT_MS)` dans la
portée RLS et `sqlstate == "57014"` → erreur « rendering timed out », comme `_read` (l. 143-161). **Plage de zoom (AUD-051) :** une couche
dont `minZoom`/`maxZoom` (`configs/schemas.py:179-180`) exclut `view.zoom` n'est pas dessinée (comme MapLibre). `layer.filter`
(l. 182) **n'est pas appliqué** par ce rendu (limite écrite dans la docstring et dans `mcp-outils.md`), comme le WMS.

**Files :**
- Create : `core/app/mcp/tools/render_map.py`, `core/tests/test_mcp_tools_render_map.py`
- Modify : `core/app/mcp/tools/__init__.py`, `docs/guides/mcp-outils.md`, `docs/revue/inventaire-fonctionnalites.jsonl`
  (`consume_rest_budget` vient de T10 : T11 s'exécute après T10)

**Interfaces :**
- Consomme : `app.ows.render.new_canvas(bbox, w, h)`, `draw_features(canvas, features, style)`, `to_png(canvas, bg) -> bytes` ;
  `style_from_symbology(symbology, kind)`, `kind_of_geometry_type(t)` ; `select_features(session, info, limit, offset, count_mode, bbox, bbox_srid, out_srid)`.
- Produit : `view_bbox_3857(center: tuple[float, float], zoom: float, width: int, height: int) -> tuple[float, float, float, float]` ;
  outil `render_map(itemId: str, width: int = 800, height: int = 600) -> [Image(png), str]` (`structured_output=False`, patron de
  `mcp/tools/raster.py:27`) — couches `collectionId` visibles et dans leur plage de zoom (8 au plus, 2 000 entités par couche), fond blanc
  (pas de fond tiers), lecture sous `can()` + RLS + masquage + limites géographiques ; le bloc texte est un JSON `{"skippedLayers": [...]}`.

- [ ] **Step 1 : test rouge** — `core/tests/test_mcp_tools_render_map.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-16 : rendu PNG d'une carte pour un agent multimodal."""

import base64

import pytest

from app.mcp.tools.render_map import view_bbox_3857
from tests.test_mcp_tools_create import call_tool_raw, call_tool_expecting_error
from tests.test_mcp_tools_query_features import _register_incidents_collection, app_client  # noqa: F401


def test_view_bbox_matches_maplibre_world_at_zoom_zero():
    minx, miny, maxx, maxy = view_bbox_3857((0.0, 0.0), 0, 512, 512)
    assert minx == pytest.approx(-20037508.34, rel=1e-6)
    assert maxy == pytest.approx(20037508.34, rel=1e-6)


@pytest.mark.postgis
def test_render_map_returns_a_png_with_the_feature(app_client):  # noqa: F811
    from app.configs import repository as configs_repo
    from app.configs.schemas import BuilderConfig
    from app.items import repository as items_repo

    with app_client:
        cid = _register_incidents_collection(app_client)
        with app_client.session_factory() as s:
            item = items_repo.create_item(
                s, tenant_id=app_client.tenant.id, owner_id=app_client.mock_user.id,
                resource_type="map", title="Carte",
            )
            config = BuilderConfig.model_validate({
                "version": 1, "kind": "map",
                "map": {"basemap": {"style": "/basemaps/blank.json"},
                        "view": {"center": [2.3, 48.8], "zoom": 12},
                        "layers": [{"id": "l1", "title": "Incidents", "kind": "vector",
                                    "collectionId": cid, "geometryKind": "point"}]},
            })
            configs_repo.create_config(s, config, tenant_id=app_client.tenant.id, item_id=item.id)
            s.commit()
            item_id = item.id
        result = call_tool_raw(app_client, "render_map", {"itemId": item_id, "width": 256, "height": 256})
    block = result["content"][0]
    assert block["type"] == "image" and block["mimeType"] == "image/png"
    png = base64.b64decode(block["data"])
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    from io import BytesIO

    from PIL import Image

    pixels = Image.open(BytesIO(png)).convert("RGB").getdata()
    assert any(p != (255, 255, 255) for p in pixels)  # le point est dessiné
    assert json.loads(result["content"][1]["text"]) == {"skippedLayers": []}


def _map_with_layers(app_client, layers, zoom=12):
    from app.configs import repository as configs_repo
    from app.configs.schemas import BuilderConfig
    from app.items import repository as items_repo

    with app_client.session_factory() as s:
        item = items_repo.create_item(
            s, tenant_id=app_client.tenant.id, owner_id=app_client.mock_user.id,
            resource_type="map", title="Carte",
        )
        config = BuilderConfig.model_validate({
            "version": 1, "kind": "map",
            "map": {"basemap": {"style": "/basemaps/blank.json"},
                    "view": {"center": [2.3, 48.8], "zoom": zoom}, "layers": layers},
        })
        configs_repo.create_config(s, config, tenant_id=app_client.tenant.id, item_id=item.id)
        s.commit()
        return item.id


@pytest.mark.postgis
def test_unreadable_layer_is_skipped_without_revealing_the_collection(app_client):  # noqa: F811
    """P7 : couche sur une collection illisible (inexistante pour l'appelant) -> ignorée,
    signalée par l'id de couche seulement ; ni erreur, ni id/titre de collection."""
    with app_client:
        item_id = _map_with_layers(app_client, [
            {"id": "secret-layer", "title": "Couche", "kind": "vector",
             "collectionId": "col-hidden-0001", "geometryKind": "point"},
        ])
        result = call_tool_raw(app_client, "render_map", {"itemId": item_id, "width": 128, "height": 128})
    assert not result.get("isError")
    text = result["content"][1]["text"]
    assert json.loads(text) == {"skippedLayers": ["secret-layer"]}
    assert "col-hidden-0001" not in text


@pytest.mark.postgis
def test_layer_outside_its_zoom_range_is_not_drawn(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        item_id = _map_with_layers(app_client, [
            {"id": "l1", "title": "Incidents", "kind": "vector", "collectionId": cid,
             "geometryKind": "point", "minZoom": 14},
        ], zoom=12)
        result = call_tool_raw(app_client, "render_map", {"itemId": item_id, "width": 128, "height": 128})
    from io import BytesIO

    from PIL import Image

    png = base64.b64decode(result["content"][0]["data"])
    assert all(p == (255, 255, 255) for p in Image.open(BytesIO(png)).convert("RGB").getdata())


@pytest.mark.postgis
def test_render_map_shares_the_ogc_read_budget(app_client, monkeypatch):  # noqa: F811
    from app.mcp.tools import render_map as render_map_module

    monkeypatch.setattr(render_map_module, "consume_rest_budget", lambda group, uid: group != "ogc-read")
    with app_client:
        item_id = _map_with_layers(app_client, [])
        err = call_tool_expecting_error(app_client, "render_map", {"itemId": item_id})
    assert "429" in err
```

(`import json` en tête du fichier de test.)

(`configs_repo.create_config(session, config, item_id, *, tenant_id)` — `configs/repository.py:62-64`, revérifié : l'appel ci-dessus est conforme.)

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_mcp_tools_render_map.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/mcp/tools/render_map.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-16 : `render_map` — PNG d'une carte (couches de collections, symbologie déclarative)
par le renderer Pillow du WMS (ADR 0020), sans fond tiers. Même lecture que l'API Features :
`can()` sur la carte et sur chaque collection, RLS, masquage, limites géographiques.
Ne dépend pas de CORE_OWS_WMS_ENABLED ni de `owsEnabled` (aucune route OGC exposée).
Bornes du WMS (AUD-155) : même sémaphore de rendu, même statement timeout.
P7 : une couche illisible est ignorée et signalée par son id de couche (`skippedLayers`).
Limite : `layer.filter` (AUD-051) n'est pas appliqué, comme pour GetMap."""

import json
import math

from fastapi import HTTPException
from sqlalchemy.exc import DBAPIError
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP, Image

from app.collections.introspection import hide_sensitive_columns
from app.collections.introspection_pg import introspect_table
from app.collections.routes import get_collection_for_read
from app.collections.sensitive import may_read_sensitive
from app.configs import repository as configs_repo
from app.db import request_scoped_session
from app.features.repository import select_features
from app.features.rls import rls_scope
from app.features.tiles import apply_tile_statement_timeout
from app.mcp.tools.identity import McpToolError, require_access, resolve_actor, user_geo_limits
from app.ows import render
from app.ows.wms_routes import _RENDER_SLOTS, _RENDER_WAIT_S, STATEMENT_TIMEOUT_MS
from app.ratelimit.limiter import consume_rest_budget
from app.styles.model import kind_of_geometry_type, style_from_symbology

MAX_LAYERS = 8
MAX_FEATURES_PER_LAYER = 2000
_HALF_WORLD = 20037508.342789244
_RES_Z0 = 2 * _HALF_WORLD / 512  # MapLibre : tuiles de 512 px


def view_bbox_3857(
    center: tuple[float, float], zoom: float, width: int, height: int
) -> tuple[float, float, float, float]:
    lon, lat = center
    lat = max(min(lat, 85.0511), -85.0511)
    x = lon * _HALF_WORLD / 180
    y = math.log(math.tan((90 + lat) * math.pi / 360)) * _HALF_WORLD / math.pi
    res = _RES_Z0 / (2**zoom)
    return (x - width * res / 2, y - height * res / 2, x + width * res / 2, y + height * res / 2)


def _in_zoom_range(layer, zoom: float) -> bool:
    return (layer.minZoom is None or zoom >= layer.minZoom) and (
        layer.maxZoom is None or zoom <= layer.maxZoom
    )


def register(server: FastMCP, session_factory) -> None:
    @server.tool(structured_output=False)
    async def render_map(ctx: Context, itemId: str, width: int = 800, height: int = 600) -> list:
        """Render a saved map item to a PNG (its collection layers with their symbology, white
        background, no third-party basemap) so you can check the result visually. Read-only.
        Layers you cannot read, or outside their zoom range, are not drawn; unreadable ones are
        listed by layer id in the JSON text block {"skippedLayers": [...]}. Layer filters are
        not applied."""
        width, height = max(64, min(width, 1600)), max(64, min(height, 1600))
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            if not consume_rest_budget("ogc-read", user.id):  # P6 : budget de GetMap
                raise McpToolError(429, "rate limit exceeded for ogc-read")
            require_access(session, user=user, item_id=itemId, action="read")
            cfg = configs_repo.get_config_by_item(session, itemId)
            if cfg is None or cfg.kind != "map" or cfg.config.map is None:
                raise ValueError("not a map item")
            view = cfg.config.map.view
            bbox = view_bbox_3857(tuple(view.center), view.zoom, width, height)
            canvas = render.new_canvas(bbox, width, height)
            geo_limits = user_geo_limits(session, user)
            layers = [
                ly for ly in cfg.config.map.layers
                if ly.visible and ly.collectionId and _in_zoom_range(ly, view.zoom)
            ]
            skipped: list[str] = []
            if not _RENDER_SLOTS.acquire(timeout=_RENDER_WAIT_S):
                raise McpToolError(503, "server busy")
            try:
                for layer in layers[:MAX_LAYERS]:
                    try:
                        col = get_collection_for_read(session, user, layer.collectionId)
                    except HTTPException:  # 404 = illisible ou inexistante : indistinguables (P7)
                        skipped.append(layer.id)
                        continue
                    _draw_layer(session, user, canvas, layer, col, bbox, geo_limits)
            finally:
                _RENDER_SLOTS.release()
            png = render.to_png(canvas, (255, 255, 255))
        return [Image(data=png, format="png"), json.dumps({"skippedLayers": skipped})]


def _draw_layer(session, user, canvas, layer, col, bbox, geo_limits) -> None:
    info = introspect_table(session, col.table_name)
    if info.geometry_column is None:
        return
    masked = not may_read_sensitive(session, user, col)
    if masked:
        info = hide_sensitive_columns(info, col.sensitive_fields)
    kind = layer.geometryKind or kind_of_geometry_type(col.geometry_type)
    with rls_scope(session, col.tenant_id, masked=masked, geo_limits=geo_limits):
        apply_tile_statement_timeout(session, STATEMENT_TIMEOUT_MS)
        try:
            page = select_features(
                session, info, limit=MAX_FEATURES_PER_LAYER, offset=0, count_mode="none",
                bbox=bbox, bbox_srid=3857, out_srid=3857,
            )
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "57014":  # query_canceled
                raise McpToolError(503, "rendering timed out") from exc
            raise
    render.draw_features(canvas, page.features, style_from_symbology(layer.symbology, kind))
```

(`app.mcp` est au-dessus d'`app.ows` dans le contrat de couches : importer les bornes
de `wms_routes` est permis. Si `ruff` refuse l'import de noms privés, les rendre publics dans `wms_routes.py` plutôt que de les dupliquer.)

(Vérifier la forme attendue par `new_canvas` — emprise dans le SRID des coordonnées dessinées — en relisant `app/ows/render.py:104-135`
et `_render_locked` de `wms_routes.py`, qui passe la même emprise que celle de lecture.)
`__init__.py` : importer `render_map` (module) et l'ajouter au tuple ; outil en lecture (non décoré `@write_tool`, rien à faire dans
`test_mcp_read_only_mode.py`).

- [ ] **Step 3 : vert** — commande du Step 1 + `tests/test_geo_limits_paths.py` (garde AST, l. 101 — la docstring de `features/rls.py:45` cite un nom périmé, `test_geo_limits_coverage.py` : tout `rls_scope` de `app/` passe
`geo_limits`) : PASS. `cd core && PYTHONPATH=. uv run python scripts/gen_mcp_catalog.py ../docs/guides/mcp-outils.md` (ajouter à la main,
dans la section de l'outil, la limite « filtre de couche non appliqué ») ; inventaire : `"render_map"` dans `surfaces.mcp` de `mcp-ecriture-donnees`.

- [ ] **Step 4 : falsification** — remplacer `out_srid=3857` par `4326` : le point tombe hors image, l'assertion « pixel non blanc » échoue ; annuler.
Remplacer `skipped.append(layer.id); continue` par `raise` : `test_unreadable_layer_is_skipped_without_revealing_the_collection` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/mcp/tools/render_map.py core/app/mcp/tools/__init__.py core/tests/test_mcp_tools_render_map.py docs/guides/mcp-outils.md docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(mcp): outil render_map, rendu PNG d'une carte pour les agents (GEO-16)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 12 : client LLM tolérant aux variantes OpenAI-compatibles non couvertes par J (Ollama, Mistral, contenu en segments)

**Constats :** GEO-18. **Dépendance à J T11 satisfaite** (J fusionné : `core_llm_allow_private_endpoint`, `settings.py:153` ;
clé facultative, `llm_provider.py:114` ; `tests/test_copilot_vllm.py`). **Périmètre réduit (décision du contrôleur, 2026-12-08) :** vLLM
est livré par J ; T12 ne traite que les variantes de réponse non couvertes — `arguments` déjà objet (Ollama), `id` d'appel d'outil absent
(Mistral), `content` en liste de segments. Pas de client natif par fournisseur (cf. Écarts) ; Anthropic retiré du titre (aucun test ne
fige sa couche de compatibilité).

**Files :**
- Modify : `core/app/copilot/llm_provider.py:122-139` (analyse de la réponse dans `chat`, lignes revérifiées le 2026-12-08)
- Modify : `core/app/copilot/routes.py:404-407` (message assistant réinjecté : `content` à `None` quand vide)
- Modify : `core/tests/test_copilot_llm_provider.py` (compléter ; pas de nouveau fichier — T21 cite ce nom)
- Modify : `docs/guides/mcp.md` (compléter la section « Fournisseur LLM auto-hébergé (vLLM) », l. 63, sans la dupliquer)

**Interfaces :**
- Produit : `parse_chat_message(message: dict[str, Any]) -> tuple[str, list[ToolCall]]` (accepte `arguments` en objet ou en chaîne,
  `id` absent, `content` liste de segments ou `null` ; lève `ValueError` si `arguments` ne décode pas en objet JSON — `routes.py:381-389`
  en fait déjà un 502 via `_llm_failure`).

- [ ] **Step 1 : test rouge** — ajouter à `core/tests/test_copilot_llm_provider.py` (la fixture `anyio_backend` l. 15 et le helper
`_provider_on(handler)` l. 19 y existent déjà ; il n'y a pas d'`asyncio_mode` : marquer chaque test asynchrone `@pytest.mark.anyio`) :

```python
from app.copilot.llm_provider import parse_chat_message  # à fusionner dans l'import existant

COMPAT_CASES = {
    "openai": {"content": None, "tool_calls": [{"id": "c1", "type": "function",
               "function": {"name": "whoami", "arguments": "{}"}}]},
    "ollama-arguments-objet": {"content": "", "tool_calls": [{"id": "c1", "function": {
               "name": "search_catalog", "arguments": {"q": "eau"}}}]},
    "mistral-sans-id": {"content": "", "tool_calls": [{"function": {"name": "whoami", "arguments": "{}"}}]},
    "segments": {"content": [{"type": "text", "text": "Bon"}, {"type": "text", "text": "jour"}]},
}


@pytest.mark.parametrize("name", COMPAT_CASES)
def test_parse_compatible_variants(name):
    text, calls = parse_chat_message(COMPAT_CASES[name])
    assert isinstance(text, str)
    for c in calls:
        assert c.id and c.name and isinstance(c.arguments, dict)
    if name == "segments":
        assert text == "Bonjour"
    if name == "ollama-arguments-objet":
        assert calls[0].arguments == {"q": "eau"}
    if name == "mistral-sans-id":
        assert calls[0].id == "call_0"


@pytest.mark.parametrize("raw", ["[1, 2]", "\"texte\"", "{non json"])
def test_parse_rejects_arguments_that_are_not_an_object(raw):
    with pytest.raises(ValueError):
        parse_chat_message({"tool_calls": [{"id": "c", "function": {"name": "whoami", "arguments": raw}}]})


@pytest.mark.anyio
async def test_provider_handles_object_arguments_end_to_end():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": COMPAT_CASES["ollama-arguments-objet"]}],
                                         "usage": {"prompt_tokens": 3, "completion_tokens": 2}})

    turn = await _provider_on(handler).chat([{"role": "user", "content": "x"}], [])
    assert turn.tool_calls[0].arguments == {"q": "eau"} and turn.prompt_tokens == 3
```

(Vérifier la signature de `_provider_on` à la l. 19 du fichier avant d'écrire l'appel ; l'adapter si elle diffère.)

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_copilot_llm_provider.py -q --basetemp=$SCRATCH/pt-prod` → FAIL (`ImportError: parse_chat_message`).

- [ ] **Step 2 : implémenter** — `core/app/copilot/llm_provider.py`, au niveau module :

```python
def parse_chat_message(message: dict[str, Any]) -> tuple[str, list[ToolCall]]:
    """GEO-18 : tolère les variantes des serveurs « compatibles » — `arguments` déjà objet
    (Ollama), `id` absent (certaines versions de Mistral), `content` en liste de segments ou null.
    Lève ValueError si `arguments` n'est pas un objet JSON (502 côté route)."""
    content = message.get("content")
    if isinstance(content, list):
        text = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    else:
        text = content or ""
    calls: list[ToolCall] = []
    for i, tc in enumerate(message.get("tool_calls") or []):
        fn = tc.get("function") or {}
        raw = fn.get("arguments")
        args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
        if not isinstance(args, dict):
            raise ValueError("tool call arguments must be a JSON object")
        calls.append(ToolCall(id=tc.get("id") or f"call_{i}", name=fn["name"], arguments=args))
    return text, calls
```

et dans `chat`, remplacer le bloc `choice = …` → `return LLMTurn(…)` (l. 122-139) par :

```python
        body = response.json()
        text, tool_calls = parse_chat_message(body["choices"][0]["message"])
        usage = body.get("usage") or {}
        return LLMTurn(
            text=text,
            tool_calls=tool_calls,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            model=self._model,
        )
```

`core/app/copilot/routes.py::_run_turn`, message assistant réinjecté (l. 404-407) : `"content": turn.text or None,` (un `content: ""`
à côté de `tool_calls` est refusé par certains serveurs compatibles). Vérifier que le `FakeLLMProvider` et les tests de
`test_copilot_routes.py` qui comparent les messages réinjectés n'attendent pas `""` (sinon mettre à jour l'attendu).

`docs/guides/mcp.md` : à la fin de la section « Fournisseur LLM auto-hébergé (vLLM) » (l. 63), un paragraphe court « Autres serveurs
compatibles » — Ollama (`http://<hôte>:11434/v1/chat/completions`, même `CORE_LLM_ALLOW_PRIVATE_ENDPOINT=true`), Mistral
(`https://api.mistral.ai/v1/chat/completions`) ; variantes de réponse tolérées (arguments objet, id absent, segments) figées par
`test_copilot_llm_provider.py`. Ne pas recopier les étapes vLLM. Vérifier chaque URL dans la documentation officielle du fournisseur au
moment de l'écrire (piège n°3) ; aucun appel à un LLM externe payant.

- [ ] **Step 3 : vert** — `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_copilot_llm_provider.py tests/test_copilot_vllm.py tests/test_copilot_routes.py -q --basetemp=$SCRATCH/pt-prod` : PASS ; `uv run mypy --strict app/copilot` : 0 erreur.

- [ ] **Step 4 : falsification** — remettre `json.loads(raw or "{}")` sans test `isinstance(raw, dict)` : le cas Ollama échoue ; annuler.
Retirer le `raise ValueError` : `test_parse_rejects_arguments_that_are_not_an_object` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/copilot/llm_provider.py core/app/copilot/routes.py core/tests/test_copilot_llm_provider.py docs/guides/mcp.md
git commit -m "fix(copilote): client LLM tolérant aux variantes Ollama, Mistral et segments (GEO-18)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 13 : copilote en flux — route SSE `POST /v1/copilot/turn/stream` (cœur)

**Constats :** GEO-19 (partie cœur : étapes visibles pendant les allers-retours ; le flux de jetons est reporté, cf. Écarts).

**Bloquant 9 corrigé :** le flux passe par le limiteur `llm` (120/min) comme `/copilot/turn` — `_LLM_RE` (`limiter.py:30`) devient
`^/mcp$|^/v1/copilot/turn(/stream)?$`, sinon la route SSE ne serait soumise à aucun budget. **Bloquant 10 corrigé :** le test réutilise le
harnais réel `client` de `tests/test_copilot_routes.py:77` (mode mock, `FakeLLMProvider` posé par `monkeypatch.setattr(routes_module,
"get_llm_provider", …)`, loopback MCP en ASGI) — aucune fixture inventée.

**Décision P8 (à valider par Tanguy) :** à la déconnexion du client, le tour LLM est **annulé**, mais le quota déjà consommé et l'audit
sont **toujours** écrits. Mécanique retenue (revérifiée dans le code le 2026-12-08) :
- l'usage est enregistré après chaque appel `chat` abouti (`routes.py:391-399`) — mais une annulation qui tombe pendant
  `run_sync(record_usage)` laisse la ligne non commitée (l'annulation est relivrée au `run_sync(session.commit)` suivant) : on protège
  le couple `record_usage` + `commit` par `anyio.CancelScope(shield=True)` ;
- le tour diffusé tourne dans une **tâche asyncio détachée** (référence forte dans un ensemble de module), sur une **session propre**
  (`Session(bind=session.get_bind())`, fermée par la tâche) : la session de requête se ferme quand la réponse se termine, la tâche n'en
  dépend pas ;
- à la déconnexion, `events()` annule la tâche (annulation asyncio, délivrée une seule fois) : `_execute_turn` capte
  `asyncio.CancelledError`, pose `outcome="cancelled"` et son `finally` écrit l'audit `copilot.turn` sur la session de la tâche ;
- limite documentée : les jetons d'un appel `chat` **en cours** au moment de la déconnexion sont perdus (le fournisseur ne les a pas
  encore renvoyés) ; aucune estimation n'est inventée.

**Files :**
- Modify : `core/app/copilot/routes.py` — `_run_turn` (l. 323-466 : paramètre `on_step`, insertion avant `tools_called.append(tc.name)`
  l. 442 ; bouclier sur l'usage l. 391-399), `copilot_turn` (l. 545-615 : factorisation `_execute_turn`), nouvelle route
- Modify : `core/app/ratelimit/limiter.py:30` (`_LLM_RE`), `core/tests/test_ratelimit.py` (tests de `route_group`, l. 135)
- Create : `core/tests/test_copilot_stream.py`
- Modify : `core/tests/test_feature_health_rest_surface.py` (compte de routes +1, cf. Global Constraints G1)
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl`, `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts`

**Interfaces :**
- Produit : `_run_turn(..., on_step: Callable[[str], Awaitable[None]] | None = None)` appelé avec le nom de chaque outil MCP **avant** son
  exécution ; `_execute_turn(body, user, session, on_step=None) -> CopilotTurnResponse` ;
  `POST /v1/copilot/turn/stream` (même corps que `/copilot/turn`) → `text/event-stream` :
  `event: step` / `data: {"tool": "<nom>"}`, puis `event: result` / `data: <CopilotTurnResponse>` **ou** `event: error` /
  `data: {"status": int, "code": str, "detail": str}` (`code` stable, CORE-03 : celui de l'`ApiError`, sinon `code_for_status`).
  Jeton MCP vérifié **avant** l'ouverture du flux : 401/403 restent de vrais statuts HTTP. Audit `copilot.turn` identique à la route
  non diffusée, `outcome` ∈ {`ok`, `error`, `timeout`, `cancelled`}.

- [ ] **Step 1 : test rouge** — `core/tests/test_copilot_stream.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-19 : le tour du copilote est diffusé en SSE (étapes, puis résultat) ; P8 : quota et
audit écrits même si le client se déconnecte."""

import asyncio
import json

import pytest
from sqlalchemy import text

from app.copilot.llm_provider import FakeLLMProvider, LLMNotConfiguredError, LLMTurn, ToolCall
from tests.test_copilot_routes import _make_copilot_app, anyio_backend, client  # noqa: F401

BODY = {"message": "liste mes items", "history": [], "mcpToken": "x", "currentConfig": {}}


def _events(raw: str) -> list[tuple[str, dict]]:
    out = []
    for frame in raw.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in frame.splitlines() if ": " in line)
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def _provider(monkeypatch, provider):
    import app.copilot.routes as routes_module

    monkeypatch.setattr(routes_module, "get_llm_provider", lambda: provider)


def test_stream_emits_a_step_per_tool_then_the_result(client, monkeypatch):  # noqa: F811
    # Premier tour d'un compte neuf (l'utilisateur alice n'est pas semé) : même garantie D1 que
    # test_first_turn_of_a_new_user_with_a_tool_call_does_not_deadlock.
    _provider(monkeypatch, FakeLLMProvider(responses=[
        LLMTurn(text="", tool_calls=[ToolCall(id="1", name="list_items", arguments={})]),
        LLMTurn(text="Voici tes items."),
    ]))
    resp = client.post("/v1/copilot/turn/stream", json=BODY)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = _events(resp.text)
    assert events[0] == ("step", {"tool": "list_items"})
    assert events[-1] == ("result", {"reply": "Voici tes items.", "clientOps": []})


def test_stream_reports_errors_as_an_event_with_a_stable_code(client, monkeypatch):  # noqa: F811
    import app.copilot.routes as routes_module

    def _unconfigured():
        raise LLMNotConfiguredError("non configuré")  # llm_provider.py:20, ValueError -> 503 (routes.py:366)

    monkeypatch.setattr(routes_module, "get_llm_provider", _unconfigured)
    resp = client.post("/v1/copilot/turn/stream", json=BODY)
    kind, data = _events(resp.text)[-1]
    assert kind == "error" and data["status"] == 503 and data["code"] and data["detail"]


def test_stream_rejects_a_foreign_mcp_token_before_streaming(client, monkeypatch):  # noqa: F811
    """Le jeton MCP est vérifié avant l'ouverture du flux : vrai 403 HTTP, pas une trame."""
    # recopier la mise en place de test_turn_rejects_an_mcp_token_belonging_to_another_user (l. 473)
    ...
    resp = client.post("/v1/copilot/turn/stream", json={**BODY, "mcpToken": "jeton-de-bob"})
    assert resp.status_code == 403


def test_stream_writes_the_turn_audit(client, monkeypatch):  # noqa: F811
    _provider(monkeypatch, FakeLLMProvider(responses=[LLMTurn(text="ok")]))
    client.post("/v1/copilot/turn/stream", json=BODY)
    # lire audit_log via la fabrique de session du harnais (exposer `Session` sur le client
    # dans _make_copilot_app si nécessaire, sans changer le comportement des autres tests)
    assert _audit_outcomes(client) == ["ok"]


@pytest.mark.anyio
async def test_disconnect_cancels_the_turn_but_keeps_quota_and_audit(core_db, monkeypatch):
    """P8 : on annule la tâche du tour après la première étape (= déconnexion) ; la ligne
    d'usage du premier appel LLM et l'audit `copilot.turn` (outcome=cancelled) sont écrits."""
    # Appeler directement _start_stream_task(body, user, session) (cf. Step 2) avec un
    # FakeLLMProvider dont le 2e appel attend indéfiniment (asyncio.Event jamais posé) ; attendre
    # la première trame `step` sur la file, annuler la tâche, attendre sa fin (wait_for 10 s),
    # puis vérifier en base : 1 ligne dans la table d'usage LLM (governance.record_usage) et
    # SELECT payload->>'outcome' FROM audit_log WHERE action = 'copilot.turn' == ['cancelled'].
    ...
```

Les `...` sont à écrire en **recopiant** la mise en place des tests nommés de `test_copilot_routes.py` (même harnais, même
`McpLoopbackSession` en ASGI) — ne pas inventer d'autre mécanisme. Le test de déconnexion n'utilise pas le `TestClient` (il ne sait pas
couper un flux en cours de façon déterministe) mais la fonction de lancement de tâche exposée par le Step 2.

Ajouter dans `core/tests/test_ratelimit.py` (à côté des assertions `route_group` de la l. 135) :

```python
def test_copilot_stream_is_in_the_llm_budget():
    assert route_group("/v1/copilot/turn/stream", "POST", _EXPORT_PATH_RE) == "llm"
```

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_copilot_stream.py -q --basetemp=$SCRATCH/pt-prod` → FAIL (404).

- [ ] **Step 2 : implémenter** — `core/app/copilot/routes.py` :

1. Signature de `_run_turn` : ajouter `on_step: Callable[[str], Awaitable[None]] | None = None,` ; dans la boucle, juste avant
   `tools_called.append(tc.name)` (l. 442) :

```python
            if on_step is not None:
                await on_step(tc.name)
```

   et protéger l'enregistrement d'usage (l. 391-399) :

```python
        if session is not None:
            # P8 : une annulation (déconnexion SSE) ne doit pas perdre une consommation déjà due.
            with anyio.CancelScope(shield=True):
                try:  # trace de consommation best-effort (AUD-106)
                    ...  # bloc actuel inchangé (record_usage, commit, rollback sur échec)
```

2. Extraire le corps de `copilot_turn` **après** la vérification du jeton MCP (du `session.commit` D1 jusqu'au `finally` d'audit
   inclus) dans `_execute_turn(body, user, session, on_step=None)`, en ajoutant avant `except Exception` :

```python
    except asyncio.CancelledError:  # P8 : déconnexion du flux
        outcome = "cancelled"
        raise
```

   Extraire aussi la vérification du jeton en `async def _check_mcp_token(body, user) -> None` (l. 552-563 telles quelles) ;
   `copilot_turn` devient `await _check_mcp_token(body, user)` puis `return await _execute_turn(body, user, session)`.

3. Nouvelle route :

```python
_STREAM_TASKS: set[asyncio.Task[None]] = set()  # références fortes : une tâche non référencée peut être collectée


def _frame(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _start_stream_task(
    body: CopilotTurnRequest, user: User, bind: Any, queue: "asyncio.Queue[str | None]"
) -> "asyncio.Task[None]":
    async def on_step(tool: str) -> None:
        await queue.put(_frame("step", {"tool": tool}))

    async def run() -> None:
        # Session propre : la session de requête se ferme avec la réponse, la tâche peut lui survivre
        # le temps d'écrire usage et audit après une déconnexion (P8).
        task_session = Session(bind=bind)
        try:
            result = await _execute_turn(body, user, task_session, on_step=on_step)
            await queue.put(_frame("result", result.model_dump()))
        except HTTPException as exc:
            code = exc.code if isinstance(exc, ApiError) else code_for_status(exc.status_code)
            await queue.put(
                _frame("error", {"status": exc.status_code, "code": code.value, "detail": str(exc.detail)})
            )
        except Exception:
            logger.exception("copilot stream failed")
            await queue.put(_frame("error", {"status": 500, "code": code_for_status(500).value, "detail": "erreur interne"}))
        finally:
            await anyio.to_thread.run_sync(task_session.close)
            await queue.put(None)

    task = asyncio.create_task(run())
    _STREAM_TASKS.add(task)
    task.add_done_callback(_STREAM_TASKS.discard)
    return task


@router.post("/copilot/turn/stream", response_class=StreamingResponse)
async def copilot_turn_stream(
    body: CopilotTurnRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> StreamingResponse:
    """GEO-19 : mêmes gardes que /copilot/turn ; chaque appel d'outil est annoncé avant
    exécution (`step`), puis le résultat (`result`) ou l'erreur (`error`)."""
    await _check_mcp_token(body, user)  # vrai 401/403 avant d'ouvrir le flux
    await anyio.to_thread.run_sync(session.commit)  # D1 : l'utilisateur JIT est visible de la tâche
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    task = _start_stream_task(body, user, session.get_bind(), queue)

    async def events() -> AsyncIterator[str]:
        try:
            while (item := await queue.get()) is not None:
                yield item
        finally:
            if not task.done():
                task.cancel()  # déconnexion : la tâche écrit usage/audit puis se termine seule

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
```

(imports : `from collections.abc import AsyncIterator, Awaitable, Callable`, `from fastapi.responses import StreamingResponse`,
`from app.errors import code_for_status` (`errors.py:76`) ; `asyncio`, `json`, `logger`, `anyio`, `Any` existent déjà (l. 2-33,
revérifié). `user` est un objet ORM chargé par la session de requête : la tâche ne lit que `id`, `tenant_id`, `oidc_sub` — attributs
déjà chargés ; si `expire_on_commit` les expire au commit D1, passer à la tâche un `SimpleNamespace` de ces trois champs plutôt que
l'objet ORM, et le documenter. `ApiError.code` est un `ErrorCode` (`StrEnum`, `errors.py:49`, revérifié).)

`core/app/ratelimit/limiter.py:30` : `_LLM_RE = re.compile(r"^/mcp$|^/v1/copilot/turn(/stream)?$")`.

Compte de routes : `core/tests/test_feature_health_rest_surface.py` +1 (Global Constraints G1).
Inventaire : ajouter `"POST /v1/copilot/turn/stream"` aux `surfaces.rest` **et** à `garde_auto_scopee` de l'entrée
`administration-copilote-ia-dans-le-builder-d-app-orchestrant-des-outils-mcp-reel` (même garde que `/copilot/turn`).

- [ ] **Step 3 : vert** — `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_copilot_stream.py tests/test_copilot_routes.py tests/test_ratelimit.py tests/test_feature_health_rest_surface.py -q --basetemp=$SCRATCH/pt-prod` : PASS ;
`uv run mypy --strict app/copilot` : 0 erreur. Régénérer OpenAPI + types TS (incantation de `CLAUDE.md` § Commandes).

- [ ] **Step 4 : falsification** — (a) retirer le `CancelScope(shield=True)` : le test de déconnexion perd la ligne d'usage si
l'annulation tombe pendant l'enregistrement (rendre la falsification déterministe en annulant depuis un `record_usage` patché qui
appelle `task.cancel()` sur lui-même) ; annuler. (b) retirer la branche `except asyncio.CancelledError` : l'audit porte `ok`, le test
échoue ; annuler. (c) remettre `_LLM_RE` d'origine : `test_copilot_stream_is_in_the_llm_budget` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/copilot/routes.py core/app/ratelimit/limiter.py core/tests/test_copilot_stream.py core/tests/test_ratelimit.py \
  core/tests/test_feature_health_rest_surface.py docs/revue/inventaire-fonctionnalites.jsonl core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(copilote): tour diffusé en SSE, étapes visibles avant la réponse (GEO-19)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 14 : copilote en flux — consommation par le shell

**Constats :** GEO-19 (partie shell). Après T13.

**Bloquant 11 corrigé (charge initiale) :** la marge de charge initiale est quasi nulle (Global Constraints, règle de bundle) : le lecteur
SSE vit dans un module à part, `shell/src/api/domains/copilotStream.ts`, chargé par `await import("./copilotStream")` au premier tour
diffusé (patron : `items.ts:147`). Les erreurs sont des `ApiError` (`shell/src/api/ApiError.ts:10`, constructeur
`new ApiError(status, { detail, code })`), pas un `Error` sur lequel on colle `status`. Le repli des clients sans cœur
(`StaticItemClient`/`DesktopItemClient`) passe par `partialItemClient.ts:56` (`copilotTurn: "method"`) : rien à y changer.

**Files :**
- Create : `shell/src/api/domains/copilotStream.ts`, `shell/src/api/domains/copilotStream.test.ts`
- Modify : `shell/src/api/types.ts:979` (`copilotTurn` : 3e paramètre optionnel), `shell/src/api/domains/apps.ts:135-142`
- Modify : `shell/src/builder/copilot/CopilotChat.tsx` (`send`, l. 110 : étape affichée), `shell/src/builder/copilot/CopilotChat.test.tsx`
- Modify : `shell/src/i18n/domains/automation.ts`, `shell/src/i18n/en/automation.ts` (clés `copilot.*` déjà dans ce domaine, l. 144)

**Interfaces :**
- Produit : `copilotTurn(itemId, payload, onStep?: (tool: string) => void): Promise<CopilotTurnResult>` — avec `onStep`, appel de
  `/copilot/turn/stream` et lecture SSE ; sans, comportement inchangé (`VisibleWhenGenerator.tsx:58` et le 2e appel de
  `CopilotChat.tsx:153` — confirmation d'écriture — restent non diffusés). Trame `error` → `ApiError(status, { detail, code })`.
  `streamCopilotTurn(base: ItemClientBase, body: object, onStep, timeoutMs): Promise<CopilotTurnResult>` (module paresseux).

- [ ] **Step 1 : test rouge** — `shell/src/api/domains/copilotStream.test.ts` (patron réel de `notifications.stream.test.ts:8-34` :
`ItemClientBase` simulé avec `authFetch` qui renvoie une `Response` sur un `ReadableStream` ; pas de MSW) :

```ts
// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it, vi } from "vitest";
import type { ItemClientBase } from "../base";
import { ApiError } from "../ApiError";
import { streamCopilotTurn } from "./copilotStream";

function baseReturning(chunks: string[]): ItemClientBase {
  const enc = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      chunks.forEach((s) => c.enqueue(enc.encode(s)));
      c.close();
    },
  });
  return {
    coreUrl: "http://core/v1",
    authFetch: vi.fn().mockResolvedValue(new Response(body, { status: 200 })),
  } as unknown as ItemClientBase;
}

const BODY = { message: "x", history: [], mcpToken: "m", currentConfig: {}, clientTools: [] };

describe("streamCopilotTurn", () => {
  it("GEO-19 : les étapes arrivent avant le résultat, trames découpées n'importe où", async () => {
    const base = baseReturning([
      'event: step\ndata: {"tool": "search_cat',
      'alog"}\n\nevent: result\ndata: {"reply": "Trouvé", "clientOps": []}\n\n',
    ]);
    const onStep = vi.fn();
    const result = await streamCopilotTurn(base, BODY, onStep, 1000);
    expect(onStep).toHaveBeenCalledWith("search_catalog");
    expect(result.reply).toBe("Trouvé");
    expect(base.authFetch).toHaveBeenCalledWith(
      "http://core/v1/copilot/turn/stream", expect.objectContaining({ method: "POST" }), 1000,
    );
  });

  it("une trame error devient une ApiError avec son statut et son code", async () => {
    const base = baseReturning([
      'event: error\ndata: {"status": 503, "code": "le_fournisseur_llm_n_est_pas_configur", "detail": "non configuré"}\n\n',
    ]);
    const err = await streamCopilotTurn(base, BODY, vi.fn(), 1000).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 503, code: "le_fournisseur_llm_n_est_pas_configur", detail: "non configuré" });
  });

  it("un flux terminé sans résultat est une erreur", async () => {
    await expect(streamCopilotTurn(baseReturning([]), BODY, vi.fn(), 1000)).rejects.toThrow();
  });
});
```

Run : `cd shell && npx vitest run src/api/domains/copilotStream.test.ts` → FAIL.

- [ ] **Step 2 : implémenter** — `shell/src/api/domains/copilotStream.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// GEO-19 : tour du copilote diffusé (POST + flux SSE : EventSource ne sait pas faire de POST).
// Module chargé à la demande par apps.ts (charge initiale du bundle).
import { ApiError } from "../ApiError";
import { ensureOk, type ItemClientBase } from "../base";
import type { CopilotTurnResult } from "../types";

export async function streamCopilotTurn(
  base: ItemClientBase,
  body: object,
  onStep: (tool: string) => void,
  timeoutMs: number,
): Promise<CopilotTurnResult> {
  const res = await base.authFetch(
    `${base.coreUrl}/copilot/turn/stream`,
    {
      method: "POST",
      headers: { Accept: "text/event-stream", "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
    timeoutMs,
  );
  await ensureOk(res); // 401/403 du jeton MCP : vrais statuts HTTP (T13)
  if (!res.body) throw new ApiError(502, { detail: "copilot stream without body" });
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += value;
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      const event = /^event: (.*)$/m.exec(frame)?.[1];
      const data = /^data: (.*)$/m.exec(frame)?.[1];
      if (!event || data === undefined) continue;
      const parsed = JSON.parse(data) as Record<string, unknown>;
      if (event === "step") onStep(String(parsed.tool));
      else if (event === "result") return parsed as unknown as CopilotTurnResult;
      else if (event === "error") {
        throw new ApiError(Number(parsed.status), {
          detail: String(parsed.detail),
          code: typeof parsed.code === "string" ? parsed.code : undefined,
        });
      }
    }
  }
  throw new ApiError(502, { detail: "copilot stream ended without result" });
}
```

(Le parseur de trames reprend celui de `notifications.ts:66-80` ; ne pas factoriser `notifications.ts` : il est dans la charge initiale.)

`shell/src/api/types.ts:979` : ajouter `onStep?: (tool: string) => void,` après `payload`.
`shell/src/api/domains/apps.ts:135-142` :

```ts
    async copilotTurn(itemId, payload, onStep): Promise<CopilotTurnResult> {
      if (!onStep) {
        return request<CopilotTurnResult>(
          "POST",
          "/copilot/turn",
          { itemId, ...payload },
          COPILOT_TURN_TIMEOUT_MS,
        );
      }
      const { streamCopilotTurn } = await import("./copilotStream");
      return streamCopilotTurn(base, { itemId, ...payload }, onStep, COPILOT_TURN_TIMEOUT_MS);
    },
```

`CopilotChat.tsx` : état `const [step, setStep] = useState<string | null>(null);` ; dans `send` (appel de la l. 110 seulement), passer
`(tool) => setStep(tool)` en 3e argument de `client.copilotTurn(...)` et `setStep(null)` dans le `finally` ; dans le rendu, sous le bouton :

```tsx
      {sending && step && (
        <p aria-live="polite" className="text-xs text-ink-2">
          {t("copilot.stepRunning", { tool: step })}
        </p>
      )}
```

(Vérifier le nom réel de l'état d'envoi — `sending` ou autre — et le jeton de couleur de texte secondaire utilisé à côté dans le fichier.)
i18n : `"copilot.stepRunning": "Outil en cours : {tool}…"` (fr) / `"copilot.stepRunning": "Running tool: {tool}…"` (en).
`CopilotChat.test.tsx` : le mock `copilotTurn` appelle `onStep("search_catalog")` puis attend une promesse contrôlée par le test ;
vérifier que « Outil en cours : search_catalog » s'affiche pendant l'attente, puis disparaît à la résolution.

- [ ] **Step 3 : vert** — `cd shell && npx vitest run src/api/domains/copilotStream.test.ts src/builder/copilot/CopilotChat.test.tsx` : PASS ;
`npm run build` puis `node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold` : vert, charge initiale
inchangée à ±0,1 Ko près (`copilotStream` doit apparaître comme chunk séparé dans le manifeste) ; `npm run lint` : vert (détecteur i18n).

- [ ] **Step 4 : falsification** — ignorer l'événement `step` dans la boucle : le premier test échoue ; annuler.
Remplacer l'import dynamique par un import statique : la charge initiale augmente dans `check-bundle-size` ; annuler.

- [ ] **Step 5 : commit**

```bash
git add shell/src/api/types.ts shell/src/api/domains/apps.ts shell/src/api/domains/copilotStream.ts shell/src/api/domains/copilotStream.test.ts \
  shell/src/builder/copilot/CopilotChat.tsx shell/src/builder/copilot/CopilotChat.test.tsx shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts
git commit -m "feat(copilote): étapes du tour affichées en direct dans le shell (GEO-19)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc E — Sécurité et conformité

### Task 15 : liens d'intégration à origines autorisées (migration 0310)

**Constats :** SEC-17.

**Décision P10 (à valider par Tanguy) — remplace la conception « contrôle par la page » (`frameOrigin.ts`, retirée) :**
`frame-ancestors` est **calculé côté serveur** depuis `allowedOrigins` et posé sur la réponse HTTP de `/embed/:token` ;
`allowedOrigins` n'apparaît **pas** dans la réponse anonyme de `GET /v1/share-links/{token}` (`ResolvedShareLink` inchangé,
`sharing/schemas.py:37-41`) ; il reste visible de l'auteur (création, liste). Limite écrite dans `SECURITY.md` : `frame-ancestors`
empêche l'**encadrement** par un site non autorisé, pas la **lecture** — quiconque détient le jeton lit les données par l'API.

**Mécanique (revérifiée sur l'image et le code le 2026-12-08) :**
- `/embed/:token` est un fichier statique servi par le nginx du shell (`shell/nginx.conf`, `location /embed/`). nginx appelle le cœur en
  sous-requête `auth_request` (module présent dans l'image : `nginx -V` → `--with-http_auth_request_module`, vérifié sur
  `geostudio-shell:latest`) vers une **nouvelle route publique** `GET /v1/share-links/{token}/frame-policy`, qui répond toujours 204 avec :
  `X-Embed-Csp` (CSP complète de la page d'intégration) et `X-Embed-Csp-Mode` (`enforce` | `report-only`, `core_csp_mode`,
  `settings.py:98`). nginx la recopie via `auth_request_set` + `add_header`.
- **Pourquoi la CSP complète et pas un en-tête `frame-ancestors` seul :** en compose, Traefik pose la CSP de `/embed/` par le middleware
  `csp-dynamic-embed@file`, rendu en `customResponseHeaders` (`core/app/security/traefik_render.py:61-73`) — or `customResponseHeaders`
  **remplace** l'en-tête de même nom renvoyé par l'amont : un `Content-Security-Policy` posé par nginx serait écrasé (à confirmer sur
  l'image Traefik du compose, piège n°3 ; si Traefik ajoutait au lieu de remplacer, garder malgré tout la conception ci-dessous, qui ne
  dépend pas de ce détail). Le routeur `shell-embed` perd donc `csp-dynamic-embed@file` (compose de base et prod) et la CSP de
  `/embed/` vient du cœur via nginx : `_build_csp_value(compute_csp_allowlist(session), frame_ancestors=False)` (même valeur que
  l'actuel middleware) + `; frame-ancestors <origines>` quand la liste n'est pas vide. Jeton inconnu, expiré ou révoqué :
  `frame-ancestors 'none'` (la page affichera de toute façon l'erreur de lien).
- Helm (sans Traefik) : le snippet `security-headers-embed.conf` de `deploy/helm/geostudio/templates/shell-headers.yaml` cesse de poser
  la CSP (sinon deux politiques) ; la CSP vient du même mécanisme.
- URL interne du cœur pour nginx : nouvelle variable `SHELL_CORE_INTERNAL_URL` (compose : `http://core:8200` ; Helm :
  `http://<fullname>-core:8200`, comme `EXPORT_CORE_INTERNAL_URL` dans `templates/configmap.yaml:4`). Rendue par le mécanisme
  `envsubst` de l'image officielle (`/docker-entrypoint.d/20-envsubst-on-templates.sh`, présent ; `/etc/nginx/templates` absent et
  `/etc/nginx/conf.d` appartenant à root dans l'image actuelle, vérifié) : `nginx.conf` est copié en
  `/etc/nginx/templates/default.conf.template` et `/etc/nginx/conf.d` rejoint le `chown` du `Dockerfile` (l'image tourne en
  `USER nginx`). `proxy_pass` à variable + `resolver` (sinon nginx refuse de démarrer si le cœur n'est pas encore résolu) :
  `NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1` active `15-local-resolvers.envsh` (présent) qui exporte `NGINX_LOCAL_RESOLVERS`.
- Débit : la sous-requête transmet `X-Forwarded-For` (`$proxy_add_x_forwarded_for`) ; le conteneur shell est dans les
  `CORE_TRUSTED_PROXIES` par défaut (plages privées, `settings.py:89`) : le groupe `share-link` (60/min par IP, `limiter.py:107`) reste
  indexé sur l'IP réelle. `_SHARE_LINK_RE` (`limiter.py:69`) devient `^/v1/share-links/[^/]+(/frame-policy)?$`.
- Coût : `compute_csp_allowlist` lit les configs de carte ; la route met sa valeur en cache 60 s par process
  (`# ponytail: cache par process, partagé si la charge le justifie`).

**Files :**
- Create : `core/alembic/versions/0310_share_link_allowed_origins.py`, `core/tests/test_migration_0310_share_link_allowed_origins.py`
- Modify : `core/app/sharing/models.py:98-112`, `core/app/sharing/schemas.py:12-41`, `core/app/sharing/repository.py:269-283`,
  `core/app/items/routes.py` (création et liste des liens)
- Create : `core/app/security/routes.py` (route `frame-policy`) ; Modify : `core/app/main.py` (montage sous `/v1`, comme les autres
  routeurs). **Couches (revérifié, `core/pyproject.toml:270,339`) :** `app.security` est **au-dessus** d'`app.items` — la route ne peut
  pas vivre dans `items/routes.py` (qui n'a pas le droit d'importer `app.security`) ; elle vit dans `app.security`, qui importe
  `app.sharing` (jeton + lien actif) et son propre `traefik_render`.
- Modify : `core/app/ratelimit/limiter.py:69`, `core/tests/test_share_links_routes.py`, `core/tests/test_ratelimit_share_link.py`
- Modify : `core/tests/test_feature_health_rest_surface.py` (+1 route, Global Constraints G1),
  `core/tests/test_deployability.py:1876-1894` (règle `shell-embed`), `core/tests/test_model_alembic_parity.py` si une exclusion est requise
- Modify : `shell/nginx.conf`, `shell/Dockerfile`, `docker-compose.yml` (service `shell` l. ~1187 : `SHELL_CORE_INTERNAL_URL`,
  `NGINX_ENTRYPOINT_LOCAL_RESOLVERS` ; routeur `shell-embed` l. 1251), `docker-compose.prod.yml:296`,
  `deploy/helm/geostudio/templates/shell-headers.yaml`, gabarit de déploiement du shell (Helm) + `values.yaml`, `.env.example`
- Modify : `shell/src/api/types.ts:510` (`ShareLinkInfo`), `:1028` (`createShareLink`), `shell/src/api/domains/items.ts:283`,
  `shell/src/api/domains/items.hooks.ts:295-303`, `shell/src/shell/ShareForm.tsx` (hook consommé l. 89), `shell/src/shell/ShareForm.test.tsx`,
  i18n (domaine des clés `shareForm.*`)
- Modify : `SECURITY.md`, `docs/revue/inventaire-fonctionnalites.jsonl`, `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts`

**Interfaces :**
- Produit : colonne `share_link.allowed_origins JSON NOT NULL DEFAULT '[]'` ; `CreateShareLinkRequest.allowedOrigins: list[str]`
  (≤ 10, forme `https?://hôte[:port]`, normalisée en minuscules, port par défaut retiré : `https://a.fr:443` → `https://a.fr`,
  `http://a.fr:80` → `http://a.fr`) ; `ShareLinkListItem.allowedOrigins` ; **pas** dans `ResolvedShareLink` ;
  `GET /v1/share-links/{token}/frame-policy` → 204 + `X-Embed-Csp`, `X-Embed-Csp-Mode` (publique, `include_in_schema=False` : contrat
  interne nginx↔cœur — vérifier qu'une route hors schéma est bien comptée par le test de compte de routes AST et inventoriée) ;
  `createShareLink(itemId, ttlDays, allowedOrigins?: string[])` ; `useCreateShareLink(itemId).mutateAsync({ ttlDays, allowedOrigins })`.

- [ ] **Step 1 : tests rouges (cœur)** — `core/tests/test_migration_0310_share_link_allowed_origins.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Migration 0310 (SEC-17) sur base NON vide, aller-retour (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis

throwaway_database_url = _throwaway
PREVIOUS = "0281"  # tête de dev (0281_collection_indexes.py:13) ; rechaîner si H (0270) ou DEPS fusionne avant


def test_0310_existing_link_gets_empty_origins_and_round_trips(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), PREVIOUS)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
        conn.execute(sa.text(
            "INSERT INTO items (id, tenant_id, owner_id, resource_type, title, keywords, created_at, updated_at) "
            "VALUES ('i1', 't1', 'u1', 'app', 'App 1', '[]', now(), now())"
        ))
        conn.execute(sa.text(
            "INSERT INTO share_link (id, tenant_id, item_id, created_by, expires_at, created_at) "
            "VALUES ('l1', 't1', 'i1', 'u1', now() + interval '1 day', now())"
        ))
    eng.dispose()
    command.upgrade(_cfg(), "0310")
    assert _scalar(url, "SELECT allowed_origins::text FROM share_link WHERE id='l1'") == "[]"
    command.downgrade(_cfg(), PREVIOUS)
    assert _scalar(url, "SELECT count(*) FROM share_link") == 1
    command.upgrade(_cfg(), "0310")
    assert _scalar(url, "SELECT allowed_origins::text FROM share_link WHERE id='l1'") == "[]"
```

(Recopier les colonnes NOT NULL réelles d'`items` depuis un test de migration voisin si l'INSERT échoue.)

`core/tests/test_share_links_routes.py` (fixture `client` du fichier, l. 27, avec `client.item_id`) :

```python
ORIGINS = ["https://Mairie.example.fr:443", "http://intra.local:8080"]
NORMALIZED = ["https://mairie.example.fr", "http://intra.local:8080"]


def test_author_sees_allowed_origins_but_anonymous_resolution_does_not(client):
    resp = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": ORIGINS})
    assert resp.status_code == 201
    token = resp.json()["token"]
    listed = client.get(f"/v1/items/{client.item_id}/share-links").json()
    assert listed[0]["allowedOrigins"] == NORMALIZED
    resolved = client.get(f"/v1/share-links/{token}").json()
    assert "allowedOrigins" not in resolved  # P10 : jamais exposé en anonyme


def test_frame_policy_carries_frame_ancestors(client):
    token = client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": ORIGINS}
    ).json()["token"]
    resp = client.get(f"/v1/share-links/{token}/frame-policy")
    assert resp.status_code == 204
    csp = resp.headers["X-Embed-Csp"]
    assert csp.endswith("; frame-ancestors https://mairie.example.fr http://intra.local:8080")
    assert "default-src 'self'" in csp
    assert resp.headers["X-Embed-Csp-Mode"] in {"enforce", "report-only"}


def test_frame_policy_without_origins_has_no_frame_ancestors(client):
    token = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1}).json()["token"]
    csp = client.get(f"/v1/share-links/{token}/frame-policy").headers["X-Embed-Csp"]
    assert "frame-ancestors" not in csp  # comportement actuel : intégrable partout


def test_frame_policy_of_an_unknown_token_forbids_framing(client):
    resp = client.get("/v1/share-links/not-a-token/frame-policy")
    assert resp.status_code == 204
    assert resp.headers["X-Embed-Csp"].endswith("; frame-ancestors 'none'")


@pytest.mark.parametrize(
    "bad", ["javascript:alert(1)", "https://a.fr/path", "https://*.fr", "ftp://a.fr", "https://a.fr; frame-ancestors *", "https://a.fr:99999"]
)
def test_malformed_origin_is_refused(client, bad):
    resp = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": [bad]})
    assert resp.status_code == 422
```

`core/tests/test_ratelimit_share_link.py` : `route_group("/v1/share-links/x/frame-policy", "GET", _EXPORT_PATH_RE) == "share-link"`.
`core/tests/test_deployability.py:1876-1894` : la règle devient « le routeur `shell-embed` ne porte **aucun** middleware `csp-dynamic*`
(CSP fournie par le cœur via nginx, P10) ; aucun autre routeur ne porte `csp-dynamic-embed@file` » ; nouvelle règle statique :
`shell/nginx.conf` contient, dans le `location` de `/embed/`, `auth_request` vers la route `frame-policy` et les deux `add_header`
(`Content-Security-Policy`, `Content-Security-Policy-Report-Only`) alimentés par `auth_request_set` ; le service `shell` des deux compose
porte `SHELL_CORE_INTERNAL_URL` (piège n°2 : vérifier par valeur).

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_migration_0310_share_link_allowed_origins.py tests/test_share_links_routes.py tests/test_ratelimit_share_link.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter (cœur)** — `core/alembic/versions/0310_share_link_allowed_origins.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""share_link.allowed_origins : origines autorisées à encadrer un lien (SEC-17)

Revision ID: 0310
Revises: 0281
Create Date: 2026-12-08
"""

import sqlalchemy as sa

from alembic import op

revision = "0310"
down_revision = "0281"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "share_link",
        sa.Column("allowed_origins", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade() -> None:
    op.drop_column("share_link", "allowed_origins")
```

(`tenant_id` et l'audit existent déjà sur `share_link` : colonne ajoutée à une table existante. Postgres-test non tracké par Alembic :
`ALTER TABLE share_link ADD COLUMN allowed_origins json NOT NULL DEFAULT '[]'` sur la base de test partagée si nécessaire.)
`core/app/sharing/models.py`, classe `ShareLink` (+ `import sqlalchemy as sa` et `JSON` dans l'import `from sqlalchemy import (…)`) :

```python
    # SEC-17 : origines (scheme://hôte[:port]) autorisées à encadrer /embed/:token ; [] = partout.
    allowed_origins: Mapped[list] = mapped_column(
        JSON, default=list, nullable=False, server_default=sa.text("'[]'")
    )
```

`core/app/sharing/schemas.py` :

```python
import re

_ORIGIN = re.compile(r"^(https?)://([a-z0-9.-]+)(?::(\d{1,5}))?$")
_DEFAULT_PORTS = {"https": 443, "http": 80}
MAX_ALLOWED_ORIGINS = 10


def _normalize_origin(raw: str) -> str:
    m = _ORIGIN.match(raw.strip().lower().rstrip("/"))
    if m is None:
        raise ValueError(f"invalid origin: {raw!r}")
    scheme, host, port = m.group(1), m.group(2), m.group(3)
    if port is not None and not 0 < int(port) < 65536:
        raise ValueError(f"invalid port: {raw!r}")
    if port is None or int(port) == _DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{int(port)}"


class CreateShareLinkRequest(BaseModel):
    ttlDays: int
    allowedOrigins: list[str] = []

    # ... validateur ttlDays existant inchangé ...

    @field_validator("allowedOrigins")
    @classmethod
    def origins_are_plain_origins(cls, origins: list[str]) -> list[str]:
        """SEC-17 : origines exactes seulement (ni chemin, ni joker, ni directive)."""
        if len(origins) > MAX_ALLOWED_ORIGINS:
            raise ValueError(f"at most {MAX_ALLOWED_ORIGINS} allowed origins")
        return list(dict.fromkeys(_normalize_origin(o) for o in origins))
```

Ajouter `allowedOrigins: list[str] = []` à `ShareLinkListItem` **seulement** (pas à `ResolvedShareLink`).
`core/app/sharing/repository.py::create_share_link` (l. 269) : paramètre `allowed_origins: list[str] | None = None` →
`allowed_origins=list(allowed_origins or [])`.
`core/app/items/routes.py` :
- création : passer `allowed_origins=body.allowedOrigins`, ajouter `"allowedOrigins": body.allowedOrigins` au payload d'audit ;
- liste : `allowedOrigins=list(link.allowed_origins or [])` ;
- `resolve_share_link_route` (l. 356) : inchangée (ne renvoie pas `allowedOrigins`).

`core/app/security/routes.py` (nouveau, `router = APIRouter(tags=["share-links"])`, monté dans `main.py` sous `/v1` comme les
autres routeurs) :

```python
_EMBED_CSP_CACHE: tuple[float, str] | None = None  # ponytail: cache par process (60 s), partagé si la charge le justifie


def _embed_base_csp(session: Session) -> str:
    global _EMBED_CSP_CACHE
    now = time.monotonic()
    if _EMBED_CSP_CACHE is None or _EMBED_CSP_CACHE[0] < now:
        value = build_csp_value(compute_csp_allowlist(session), frame_ancestors=False)
        _EMBED_CSP_CACHE = (now + 60, value)
    return _EMBED_CSP_CACHE[1]


@router.get("/share-links/{token}/frame-policy", status_code=204, include_in_schema=False)
def share_link_frame_policy(token: str, session: Session = Depends(get_session, scope="function")) -> Response:
    """P10 / SEC-17 : CSP de /embed/:token, lue par nginx en `auth_request`. Publique (comme la
    résolution du lien) ; ne révèle rien qu'un `frame-ancestors` ne publie déjà au navigateur."""
    # Même recherche que resolve_share_link_route (items/routes.py:366-377) : jeton décodé, lien actif.
    try:
        claims = decode_share_link_token(token)  # app/sharing/share_links.py:63
        link = sharing_repo.get_active_share_link(  # app/sharing/repository.py:313
            session, tenant_id=claims.tenant_id, link_id=claims.share_link_id
        )
    except ShareLinkTokenError:
        link = None
    if link is None:
        ancestors = "'none'"
    else:
        ancestors = " ".join(link.allowed_origins or [])
    csp = _embed_base_csp(session) + (f"; frame-ancestors {ancestors}" if ancestors else "")
    return Response(
        status_code=204,
        headers={"X-Embed-Csp": csp, "X-Embed-Csp-Mode": get_settings().core_csp_mode},
    )
```

(`_build_csp_value` de `traefik_render.py:24` devient public — `build_csp_value` — pour être importé sans nom privé ;
`compute_csp_allowlist` : `app/security/service.py:67`. Lancer `uv run lint-imports` après l'ajout.)

`core/app/ratelimit/limiter.py:69` : `_SHARE_LINK_RE = re.compile(r"^/v1/share-links/[^/]+(/frame-policy)?$")`.
Comparateur modèle↔Alembic : `core/tests/test_model_alembic_parity.py`. Compte de routes +1 (G1). Inventaire : ajouter
`"GET /v1/share-links/{token}/frame-policy"` aux `surfaces.rest` **et** aux `publiques` de l'entrée qui porte
`"GET /v1/share-links/{token}"` (mettre à jour le compte de routes publiques s'il est figé par un test : 28 au départ).

`shell/nginx.conf` (devient le gabarit `/etc/nginx/templates/default.conf.template`) — remplacer `location /embed/` :

```nginx
# P10 / SEC-17 : CSP de la page d'intégration calculée par le cœur pour CE lien (frame-ancestors
# = origines autorisées). Traefik ne pose plus de CSP sur /embed/ (sinon il écraserait celle-ci).
map $gs_embed_csp_mode $gs_csp_enforce { enforce $gs_embed_csp; default ""; }
map $gs_embed_csp_mode $gs_csp_report { report-only $gs_embed_csp; default ""; }

server {
  ...
  resolver ${NGINX_LOCAL_RESOLVERS} valid=10s;
  set $gs_core ${SHELL_CORE_INTERNAL_URL};

  location ~ ^/embed/(?<gs_embed_token>[A-Za-z0-9._~-]+)/?$ {
    include /etc/nginx/snippets/security-headers-embed.conf;
    auth_request /_gs_frame_policy;
    auth_request_set $gs_embed_csp $upstream_http_x_embed_csp;
    auth_request_set $gs_embed_csp_mode $upstream_http_x_embed_csp_mode;
    add_header Content-Security-Policy $gs_csp_enforce always;
    add_header Content-Security-Policy-Report-Only $gs_csp_report always;
    add_header Cache-Control "no-cache" always;
    try_files $uri /index.html =404;
  }

  location = /_gs_frame_policy {
    internal;
    proxy_pass $gs_core/v1/share-links/$gs_embed_token/frame-policy;
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
  }
  ...
}
```

(Les `map` vont hors du bloc `server` : le fichier de `conf.d` est inclus dans le contexte `http`. `envsubst` ne remplace que les
variables d'environnement définies : `$uri`, `$gs_*` restent intacts tant qu'aucune variable d'environnement de ce nom n'existe.
Recopier l'alphabet réel du jeton de lien (`app/sharing/share_links.py`) dans la regex du `location`. Un `add_header` à valeur vide
n'émet pas l'en-tête. La regex du `location` capte aussi `/embed/<jeton>` sans barre finale ; tout autre chemin sous `/embed/`
retombe sur `location /` (X-Frame-Options DENY) — vérifier que le routeur SPA n'en sert pas d'autre.)
`shell/Dockerfile` : `COPY nginx.conf /etc/nginx/templates/default.conf.template` (au lieu de `conf.d/default.conf`), ajouter
`/etc/nginx/conf.d` au `chown` existant. Compose (service `shell`) : `SHELL_CORE_INTERNAL_URL: ${SHELL_CORE_INTERNAL_URL:-http://core:8200}`,
`NGINX_ENTRYPOINT_LOCAL_RESOLVERS: "1"` ; routeur `shell-embed` (`docker-compose.yml:1251`, `docker-compose.prod.yml:296`) : retirer
`csp-dynamic-embed@file`. `traefik_render.py` cesse de rendre `csp-dynamic-embed` (et `test_security_jobs.py:141,162` est adapté) —
ou le garde inutilisé si un test d'idempotence l'exige ; trancher en lisant les tests, le consigner. Helm : variable dans le gabarit du
shell (défaut `http://<fullname>-core:8200`), `security-headers-embed.conf` sans `add_header {{ $cspHeader }}`. `.env.example` :
documenter `SHELL_CORE_INTERNAL_URL`.

Vérification réelle de nginx (pas de `docker compose up`) : `docker build -t gs-shell-k15 shell` puis
`docker run --rm -e SHELL_CORE_INTERNAL_URL=http://127.0.0.1:8200 -e NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 gs-shell-k15 sh -c '/docker-entrypoint.sh nginx -t'`
→ `syntax is ok` / `test is successful` (piège n°3 : la config n'est prouvée que par le vrai binaire).

- [ ] **Step 3 : vert (cœur)** — commande du Step 1 + `tests/test_model_alembic_parity.py tests/test_security_jobs.py tests/test_feature_health_rest_surface.py` : PASS.
Régénérer OpenAPI + types TS (`allowedOrigins` dans la création et la liste ; la route `frame-policy` est hors schéma).

- [ ] **Step 4 : tests rouges (shell)** — `shell/src/shell/ShareForm.test.tsx` : saisir deux origines (une par ligne) dans le champ
« Sites autorisés à intégrer ce lien », créer le lien → le mock de `createShareLink` reçoit `(itemId, ttlDays, ["https://a.fr", "https://b.fr"])` ;
un lien listé avec `allowedOrigins: ["https://a.fr"]` affiche « https://a.fr ».
Run : `cd shell && npx vitest run src/shell/ShareForm.test.tsx` → FAIL.

- [ ] **Step 5 : implémenter (shell)** — `types.ts:510` → `ShareLinkInfo.allowedOrigins?: string[]` ; `types.ts:1028` →
`createShareLink(itemId: string, ttlDays: number, allowedOrigins?: string[])` ; `items.ts:283` → corps
`{ ttlDays, allowedOrigins: allowedOrigins ?? [] }` ; `items.hooks.ts:299` →
`mutationFn: (v: { ttlDays: number; allowedOrigins?: string[] }) => client.createShareLink(itemId, v.ttlDays, v.allowedOrigins)`
(mettre à jour tous les appelants de `mutateAsync(ttlDays)` : `grep -rn "useCreateShareLink\|createLink.mutate" shell/src`).
`ShareForm.tsx` : état `const [origins, setOrigins] = useState("");`, appel
`createLink.mutateAsync({ ttlDays, allowedOrigins: origins.split(/\s+/).filter(Boolean) })`, et sous le sélecteur de durée, le
`Textarea` du kit (`shell/src/ui/kit/Textarea.tsx`, bloquant 12 : pas de `<textarea>` brut, cliquet `rawControlGuard`) :

```tsx
      <label className="flex flex-col gap-1 text-xs text-ink">
        {t("shareForm.allowedOriginsLabel")}
        <Textarea
          className="min-h-12 text-xs"
          placeholder="https://www.ma-commune.fr"
          value={origins}
          onChange={(e) => setOrigins(e.target.value)}
        />
        <span className="text-ink-2">{t("shareForm.allowedOriginsHelp")}</span>
      </label>
```

i18n : `"shareForm.allowedOriginsLabel": "Sites autorisés à intégrer ce lien (un par ligne)"`,
`"shareForm.allowedOriginsHelp": "Vide : le lien peut être intégré sur n'importe quel site. Ce réglage n'empêche pas la lecture des données par qui détient le lien."`
(+ anglais). Dans `renderLink`, afficher `link.allowedOrigins?.join(", ")` quand la liste n'est pas vide.
`SECURITY.md` (section partage) : contrôle d'encadrement posé par le serveur (`frame-ancestors` par lien, P10), limite : l'API reste
lisible avec le jeton.

- [ ] **Step 6 : vert** — `cd shell && npx vitest run src/shell/ShareForm.test.tsx` : PASS ; `npx playwright test e2e/embed.spec.ts --project=chromium` : PASS
(le serveur de dev n'a pas nginx : le E2E prouve seulement que la page d'intégration fonctionne toujours) ; `npm run build` +
`node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold` : vert (`ShareForm` est hors charge initiale — le vérifier).

- [ ] **Step 7 : falsification** — (a) ajouter `allowedOrigins` à `ResolvedShareLink` : `test_author_sees_allowed_origins_but_anonymous_resolution_does_not`
échoue ; annuler. (b) supprimer la branche `link is None` → `'none'` : `test_frame_policy_of_an_unknown_token_forbids_framing` échoue ; annuler.
(c) remettre `csp-dynamic-embed@file` sur `shell-embed` : la règle de `test_deployability` échoue ; annuler.

- [ ] **Step 8 : commit**

```bash
git add core/alembic/versions/0310_share_link_allowed_origins.py core/tests/test_migration_0310_share_link_allowed_origins.py \
  core/app/sharing/models.py core/app/sharing/schemas.py core/app/sharing/repository.py core/app/items/routes.py core/app/security/traefik_render.py \
  core/app/security/routes.py core/app/main.py \
  core/app/ratelimit/limiter.py core/tests/test_share_links_routes.py core/tests/test_ratelimit_share_link.py core/tests/test_deployability.py \
  core/tests/test_security_jobs.py core/tests/test_feature_health_rest_surface.py \
  shell/nginx.conf shell/Dockerfile docker-compose.yml docker-compose.prod.yml deploy/helm/geostudio .env.example \
  shell/src/api/types.ts shell/src/api/domains/items.ts shell/src/api/domains/items.hooks.ts shell/src/shell/ShareForm.tsx \
  shell/src/shell/ShareForm.test.tsx shell/src/i18n SECURITY.md docs/revue/inventaire-fonctionnalites.jsonl \
  core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(partage): origines autorisées par lien d'intégration (SEC-17, migration 0310)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 16 : kit de conformité (registre, AIPD, art. 28, homologation, flux) et transparence du copilote

**Constats :** SEC-21 (kit absent), SEC-22 (transfert possible hors UE sans mention ; **déjà vrai** : le verrou d'instance existe,
`CORE_LLM_EGRESS_ALLOWLIST` s'applique au fournisseur d'instance **et** à celui d'un tenant, refusé à l'écriture en 422 —
`copilot/admin_routes.py:95-97`. Manque : la mention dans l'UI et sa documentation comme « mode souverain »).

**Bloquant 13 corrigé :** `copilotProviderHost` est au **premier niveau** de `MeResponse` (`auth/routes.py:77`), pas dans
`MeCapabilities` : `test_auth_me_capabilities.py:66-81` impose des capacités exactement égales à `CAPABILITY_KEYS`, toutes booléennes,
et égales à `GET /v1/instance`. **Décision P9 (à valider par Tanguy) — bloquant 14 :** `app.auth` est sous `app.copilot` dans le contrat
de couches : pas d'exemption nommée, une **injection** sur le patron de `get_export_job_starter` (`features/routes.py:750`, surchargé
dans `main.py:687`).

**Files :**
- Create : `docs/conformite/README.md`, `registre-traitements.md`, `aipd-modele.md`, `clauses-sous-traitance-art28.md`, `homologation-rgs.md`, `flux-de-donnees.md`
- Create : `core/tests/test_compliance_kit.py`
- Modify : `core/app/auth/routes.py:77-110` (`MeResponse.copilotProviderHost`, dépendance `get_provider_host_resolver`),
  `core/app/copilot/governance.py` (fonction `effective_provider_host`), `core/app/main.py` (surcharge de la dépendance, à côté de l. 687)
- Modify : `shell/src/api/types.ts:133` (`Me`), `shell/src/api/meSchemaParity.types.ts` (si la parité l'exige),
  `shell/src/builder/copilot/CopilotChat.tsx`, `shell/src/builder/copilot/CopilotChat.test.tsx`, i18n `automation`
- Modify : `.env.example` (commentaire `CORE_LLM_EGRESS_ALLOWLIST` : « mode souverain »)

**Interfaces :**
- Produit : `effective_provider_host(session, tenant_id: str) -> str | None` — reproduit `resolve_provider` (`governance.py:60-87`) :
  (1) surcharge du tenant si `row.api_url and row.key_ciphertext and row.key_nonce` (même quand le fournisseur d'instance est vide) ;
  (2) sinon l'instance si `core_llm_provider == "openai"` ; (3) sinon `None` (copilote éteint, fournisseur factice) ;
  `app.auth.routes.get_provider_host_resolver() -> Callable[[Session, str], str | None]` (défaut : toujours `None`) ;
  `GET /v1/me` → `copilotProviderHost: string | null` au premier niveau.

- [ ] **Step 1 : test rouge** — `core/tests/test_compliance_kit.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""SEC-21 : le kit de conformité existe et la carte des flux nomme chaque sortie de données."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "docs" / "conformite"
DOCS = [
    "README.md",
    "registre-traitements.md",
    "aipd-modele.md",
    "clauses-sous-traitance-art28.md",
    "homologation-rgs.md",
    "flux-de-donnees.md",
]
# Chaque variable qui fait sortir des données de l'instance, et son interrupteur.
EGRESS = [
    "CORE_LLM_API_URL",
    "CORE_LLM_EGRESS_ALLOWLIST",
    "CORE_EMBEDDING_API_URL",
    "CORE_EMBEDDING_EGRESS_ALLOWLIST",
    "CORE_GEOCODING_URL",
    "CORE_GEOCODING_EGRESS_ALLOWLIST",
    "CORE_EXPORT_EGRESS_ALLOWLIST",
    "CORE_ROUTING_URL",
    "CORE_EXTERNAL_BASEMAPS_ENABLED",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "CORE_HARVEST_EGRESS_ALLOWLIST",
    "CORE_ALERTS_EGRESS_ALLOWLIST",
    "CORE_PIPELINES_EGRESS_ALLOWLIST",
]


@pytest.mark.parametrize("name", DOCS)
def test_kit_document_exists_and_is_filled(name):
    text = (KIT / name).read_text()
    assert (len(text) > 800 and "À compléter par l'exploitant" in text) or name == "README.md"


@pytest.mark.parametrize("var", EGRESS)
def test_every_egress_is_mapped(var):
    assert var in (KIT / "flux-de-donnees.md").read_text()
    assert var in (ROOT / ".env.example").read_text()  # la carte ne cite pas de variable fantôme


def test_builtin_basemap_hosts_are_mapped():
    from app.security.service import BUILTIN_BASEMAP_ORIGINS

    flows = (KIT / "flux-de-donnees.md").read_text()
    for origin in BUILTIN_BASEMAP_ORIGINS:
        assert origin.replace("https://*.", "").replace("https://", "") in flows
```

et, pour SEC-22, dans le fichier de test de `/me` existant (`core/tests/test_auth_me_capabilities.py`) :

```python
def test_me_exposes_the_copilot_provider_host_at_top_level(client, monkeypatch):
    from app.settings import reset_settings

    monkeypatch.setenv("CORE_LLM_PROVIDER", "openai")
    monkeypatch.setenv("CORE_LLM_API_URL", "https://api.mistral.ai/v1/chat/completions")
    reset_settings()  # get_settings est mis en cache (settings.py:293)
    body = client.get("/v1/me").json()
    assert body["copilotProviderHost"] == "api.mistral.ai"
    assert "copilotProviderHost" not in body["capabilities"]  # capacités : booléens seulement
    monkeypatch.setenv("CORE_LLM_PROVIDER", "")
    reset_settings()
    assert client.get("/v1/me").json()["copilotProviderHost"] is None
```

et, dans `core/tests/test_copilot_governance.py`, le cas (1) :
une ligne `TenantLlmSettings` avec `api_url="https://llm.tenant.eu/v1/chat"` + clé chiffrée, fournisseur d'instance vide →
`effective_provider_host(session, tenant_id) == "llm.tenant.eu"` ; sans clé chiffrée → `None`.

Run : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_compliance_kit.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : code** — `core/app/copilot/governance.py` :

```python
def effective_provider_host(session: Session, tenant_id: str) -> str | None:
    """SEC-22 : hôte auquel partent les messages du copilote pour ce tenant (affiché à
    l'utilisateur). Même choix que resolve_provider : surcharge du tenant, sinon instance."""
    from urllib.parse import urlparse

    row = get_settings(session, tenant_id)
    if row is not None and row.api_url and row.key_ciphertext and row.key_nonce:
        return urlparse(row.api_url).hostname
    app_settings = get_app_settings()  # alias déjà importé (governance.py:16)
    if app_settings.core_llm_provider == "openai":
        return urlparse(app_settings.core_llm_api_url or "").hostname
    return None
```

`core/app/auth/routes.py` :

```python
def get_provider_host_resolver() -> Callable[[Session, str], str | None]:
    """SEC-22 : câblé dans main.py (app.copilot.governance) — app.auth est sous app.copilot
    dans le contrat de couches : pas d'arête vers le haut (patron de get_export_job_starter)."""
    return lambda _session, _tenant_id: None
```

`MeResponse.copilotProviderHost: str | None = None` ; `get_me` reçoit
`provider_host: Callable[[Session, str], str | None] = Depends(get_provider_host_resolver)` et passe
`copilotProviderHost=provider_host(session, user.tenant_id),`. `core/app/main.py`, à côté de la surcharge de `get_export_job_starter`
(l. 687) : `app.dependency_overrides[auth_routes.get_provider_host_resolver] = lambda: governance.effective_provider_host`
(sans condition : `effective_provider_host` renvoie `None` quand aucun fournisseur n'est configuré). Vérifier `uv run lint-imports` :
`app.main` importe déjà `app.copilot`.

Shell : `types.ts:133` → `copilotProviderHost?: string | null;` dans `Me` (premier niveau) ; mettre à jour
`meSchemaParity.types.ts` si la parité DTO↔OpenAPI le demande ; `CopilotChat.tsx` : `const host = useMe().data?.copilotProviderHost;`
(hook `useMe`, `shell/src/api/domains/identity.hooks.ts:6`, via le barrel `../../api/hooks`) et, en tête du rendu :

```tsx
      {host && (
        <p className="text-xs text-ink-2">{t("copilot.dataNotice", { host })}</p>
      )}
```

i18n : `"copilot.dataNotice": "Vos messages et les données consultées par le copilote sont envoyés à {host}. Voir la politique de l'organisation."` /
`"Your messages and the data the copilot reads are sent to {host}. See your organisation's policy."`.
`CopilotChat.test.tsx` : avec `useMe` simulé portant `copilotProviderHost: "api.mistral.ai"`, la mention s'affiche ; sans hôte, rien.
`.env.example`, commentaire de `CORE_LLM_EGRESS_ALLOWLIST` : ajouter « Mode souverain (SEC-22) : n'y lister que des hôtes hébergés dans l'UE
ou sur votre réseau ; tout fournisseur d'organisation hors liste est refusé à l'enregistrement. »

- [ ] **Step 3 : documents** — chaque document du kit commence par un bandeau « Modèle fourni par GeoStudio — À compléter par l'exploitant ;
ne constitue pas un avis juridique » et porte des sections remplies avec ce que le **logiciel** fait (preuves `chemin`), puis des cases
« À compléter par l'exploitant ». Contenu minimal :

- `README.md` : objet du kit, partage des responsabilités (logiciel / hébergeur / exploitant, D12), liens vers les 5 documents, `SECURITY.md`, ADR 0015 (tombstone), ADR 0029 (collecte).
- `registre-traitements.md` (art. 30 RGPD) : un tableau par traitement — comptes (OIDC : identifiant, nom, e-mail, langue), journal d'audit
  (`audit_log` scellé, rétention), contenus et données métier, collecte publique (soumissions, preuve de travail), copilote (messages,
  extraits de données), notifications/e-mails ; colonnes : finalité, base légale (à compléter), catégories, destinataires, durée, mesures.
- `aipd-modele.md` : trame CNIL (description, nécessité/proportionnalité, risques accès illégitime / modification / disparition) pré-remplie
  avec les mesures logicielles : RLS PostGIS, `can()`, masquage de champs (GAP-22), limites géographiques, coffre AES-GCM, sauvegardes chiffrées `age`, audit append-only.
- `clauses-sous-traitance-art28.md` : clauses types art. 28 § 3 (objet, durée, nature, obligations, sous-traitants ultérieurs = fournisseurs
  LLM/géocodage/fonds listés dans `flux-de-donnees.md`, assistance AIPD, suppression en fin de contrat = `purge_tenant` + reçu, audits).
- `homologation-rgs.md` : EBIOS RM léger — valeurs métier, événements redoutés, sources de risque, scénarios ; mesures **fournies par le logiciel**
  (journalisation, chiffrement des secrets, MFA administrateur du realm durci v0.4-D, moindre privilège base v0.4-D, CSP, DAST/ASVS v0.4-D) vs
  **à la charge de l'hébergeur** (RGS/SecNumCloud, D12) ; renvoi au modèle de menace et à la matrice ASVS de v0.4-D.
- `flux-de-donnees.md` : tableau « destination | variable | données envoyées | par défaut | comment couper » pour chaque entrée de `EGRESS`
  du test (LLM, embeddings, géocodage BAN `data.geopf.fr`, routage Valhalla, fonds `data.geopf.fr`/`basemaps.cartocdn.com`/`demotiles.maplibre.org`,
  OTel, moissonnage, alertes/webhooks, connecteurs de pipeline), plus les e-mails (secret SMTP de canal d'alerte) ; section « Mode souverain »
  (`CORE_EXTERNAL_BASEMAPS_ENABLED=false`, `CORE_LLM_EGRESS_ALLOWLIST`, vLLM de J T11, géocodage auto-hébergé).

- [ ] **Step 4 : vert** — commande du Step 1 + `tests/test_auth_me_capabilities.py` (les deux tests existants restent verts : clés de
capacités inchangées) + le test de `governance` : PASS ; `uv run lint-imports` : vert ; `cd shell && npx vitest run src/builder/copilot/CopilotChat.test.tsx` : PASS. Régénérer OpenAPI + types TS.

- [ ] **Step 5 : falsification** — retirer la ligne `CORE_ROUTING_URL` de `flux-de-donnees.md` : le test paramétré échoue ; annuler.
Retirer la branche « surcharge du tenant » d'`effective_provider_host` : le test de `governance` échoue ; annuler.

- [ ] **Step 6 : commit**

```bash
git add docs/conformite core/tests/test_compliance_kit.py core/app/copilot/governance.py core/app/auth/routes.py core/app/main.py \
  core/tests/test_auth_me_capabilities.py core/tests/test_copilot_governance.py shell/src/api/types.ts shell/src/api/meSchemaParity.types.ts shell/src/builder/copilot/CopilotChat.tsx shell/src/builder/copilot/CopilotChat.test.tsx \
  shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts .env.example core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "docs(conformité): kit RGPD/RGS et mention du fournisseur du copilote (SEC-21, SEC-22)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc F — SDK distribué

### Task 17 : paquet `@geostudio/sdk` (types du contrat DOM v1), construit et testé en CI — sans publication

**Constats :** GEO-21. **Décision P11 (à valider par Tanguy) :** T17 produit le paquet et son build/test en CI, **sans publication npm**
(pas de job `publish-sdk`, pas de secret `NPM_TOKEN`, aucun workflow de publication actif) : publier renverserait la préversion du SDK
décidée en L10 (D5), ce qui relève de Tanguy. **Ordre :** après H T16 (gel du contrat DOM v1, ADR 0031) si H est fusionné ; sinon en
**dernière** tâche du couloir, sur le `examples/external-widget/sdk.d.ts` existant (L10, `GeoStudioWidgetElement` l. 15) — la copie au
`prepack` suivra le gel sans modification de T17. **Hors workspace npm** (piège n°13) : `sdk/` est un dossier autonome, sans dépendance,
qui recopie le fichier au `prepack`.

**Files :**
- Create : `sdk/package.json`, `sdk/README.md`, `sdk/build.mjs`, `sdk/build.test.mjs`, `sdk/.gitignore`
- Modify : `scripts/check_versions.py:23-40` (source `sdk/package.json` dans `collect`), `.github/workflows/ci.yml:325` (job `shell`)
- Create : `core/tests/test_sdk_package.py`

**Interfaces :**
- Produit : paquet `@geostudio/sdk@<version du dépôt>` = `index.d.ts` (copie de `examples/external-widget/sdk.d.ts`) + `README.md`,
  vérifié par `npm pack --dry-run` en CI ; **aucune** publication.

- [ ] **Step 1 : tests rouges** — `sdk/build.test.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { build } from "./build.mjs";

test("GEO-21 : le paquet expose le contrat DOM du widget", () => {
  build();
  const shipped = readFileSync(new URL("./index.d.ts", import.meta.url), "utf-8");
  assert.match(shipped, /export interface GeoStudioWidgetElement/);
});

test("version alignée sur le dépôt (V3), contenu et licence", () => {
  const sdk = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf-8"));
  const shell = JSON.parse(readFileSync(new URL("../shell/package.json", import.meta.url), "utf-8"));
  assert.equal(sdk.name, "@geostudio/sdk");
  assert.equal(sdk.version, shell.version);
  assert.deepEqual(sdk.files, ["index.d.ts", "README.md"]);
  assert.equal(sdk.license, "Apache-2.0");
});
```

(Pas de test d'égalité fichier/copie : il comparerait `build()` à sa propre source et ne prouverait rien.)

`core/tests/test_sdk_package.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-21 / P11 : le SDK est construit et vérifié en CI, jamais publié par un workflow."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"


def test_no_workflow_publishes_to_npm():
    for wf in WORKFLOWS.glob("*.yml"):
        text = wf.read_text()
        assert "npm publish" not in text, wf.name
        assert "NPM_TOKEN" not in text, wf.name


def test_ci_builds_and_packs_the_sdk():
    ci = (WORKFLOWS / "ci.yml").read_text()
    assert "node --test ../sdk/build.test.mjs" in ci
    assert "npm pack --dry-run" in ci


def test_version_gate_covers_the_sdk():
    assert "sdk/package.json" in (ROOT / "scripts/check_versions.py").read_text()
```

Run : `node --test sdk/build.test.mjs` et `cd core && uv run pytest tests/test_sdk_package.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `sdk/package.json` (version = celle de `shell/package.json` au moment de la tâche) :

```json
{
  "name": "@geostudio/sdk",
  "version": "0.2.0",
  "description": "Types du contrat DOM v1 des widgets d'extension GeoStudio (Web Components).",
  "license": "Apache-2.0",
  "types": "index.d.ts",
  "files": ["index.d.ts", "README.md"],
  "repository": { "type": "git", "url": "https://github.com/tlenenao/geostudio.git", "directory": "sdk" },
  "scripts": { "prepack": "node build.mjs" }
}
```

(Pas de `publishConfig` : rien ne publie. Remplacer `0.2.0` par la version réelle de `shell/package.json`.)

`sdk/build.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
// GEO-21 : une seule source de vérité, le contrat du SDK (ADR 0031) ; le paquet en est une copie.
import { copyFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export function build() {
  copyFileSync(
    fileURLToPath(new URL("../examples/external-widget/sdk.d.ts", import.meta.url)),
    fileURLToPath(new URL("./index.d.ts", import.meta.url)),
  );
}

if (process.argv[1] === fileURLToPath(import.meta.url)) build();
```

`sdk/.gitignore` : `index.d.ts`. `sdk/README.md` : statut **préversion, non publié sur npm** (installation depuis le dépôt :
`npm pack` dans `sdk/` puis `npm i -D ./geostudio-sdk-<version>.tgz`), exemple
`import type { GeoStudioWidgetElement } from "@geostudio/sdk";`, lien vers le guide SDK et l'ADR 0031, politique de version
(= version de GeoStudio, contrat v1 additif).

`scripts/check_versions.py::collect` (l. 27-40), ajouter :

```python
        "sdk/package.json": json.loads((root / "sdk/package.json").read_text())["version"],
```

`.github/workflows/ci.yml`, job `shell` (`working-directory: shell` par défaut, Node 26, checkout/setup-node déjà épinglés
`3d3c42e5…`/`949feb24…`, l. 318-321) — après la ligne `node --test scripts/…` (l. 325) :

```yaml
      - run: node --test ../sdk/build.test.mjs
      - run: npm pack --dry-run
        working-directory: sdk
```

- [ ] **Step 3 : vert** — `node --test sdk/build.test.mjs && python3 scripts/check_versions.py && pre-commit run actionlint --all-files && (cd core && uv run pytest tests/test_sdk_package.py -q --basetemp=$SCRATCH/pt-prod)` : PASS.
`cd sdk && npm pack --dry-run` liste exactement `index.d.ts`, `README.md`, `package.json`.

- [ ] **Step 4 : falsification** — passer `sdk/package.json` en `0.0.1` : `check_versions.py` et `build.test.mjs` échouent ; annuler.
Ajouter une étape `npm publish` dans `ci.yml` : `test_no_workflow_publishes_to_npm` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add sdk scripts/check_versions.py .github/workflows/ci.yml core/tests/test_sdk_package.py
git commit -m "feat(sdk): paquet @geostudio/sdk construit et vérifié en CI, sans publication (GEO-21)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc G — Données et ETL

### Task 18 : `transform.assert` — tests de qualité sur la sortie d'un run

**Constats :** DATA-12. J est fusionné : `ESSENTIAL_OPS` existe (`core/app/pipelines/ops/contracts.py:720`) et l'op naît non
expérimentale. **Décision P14 (à valider par Tanguy) :** vocabulaire aligné sur `transform.validateAttributes`
(`ops/schemas.py:598-609` : `nonNullColumns`, `uniqueColumns`) — pas de `notNull`/`unique`.
**Bloquant 15 corrigé :** le registre brut passe de 139 à 140 op : `core/tests/test_pipeline_catalog_v1.py:14` (`== 139`) et le
commentaire « 139 op » de `contracts.py:719` sont mis à jour. **Ordre des lignes :** `transform.assert` rejoint
`ORDER_PRESERVING_OPS` (`contracts.py:758`) — la vue de sortie est `SELECT * FROM src` : sinon l'ordre d'un `transform.sort` amont est
perdu (couloir A, `pipelines/ordering.py`).

**Files :**
- Modify : `core/app/pipelines/ops/quality.py` (paramètres, exécution, contrat ; `_c` l. 245, `CONTRACTS.extend` l. 256)
- Modify : `core/app/pipelines/ops/contracts.py:719` (commentaire), `:758` (`ORDER_PRESERVING_OPS`)
- Modify : `core/tests/test_pipeline_ops_quality.py`, `core/tests/test_pipeline_catalog_v1.py:14` (139 → 140 ; commentaire « 108 exposées »
  → 109)
- Modify : `docs/reference/operations-pipeline.md` (régénéré par J T15), FME : rien (op GeoStudio, pas de ligne FME)

**Interfaces :**
- Produit : op `transform.assert` (transform, entrée unique, `execute`) ; paramètres `TransformAssertParams` :
  `nonNullColumns: list[str] = []`, `uniqueColumns: list[str] = []`, `minRows: int | None`, `maxRows: int | None`, `freshness: {column: str, maxAgeHours: float} | None`.
  Sortie = l'entrée inchangée ; tout contrôle en échec lève `PipelineRuntimeError` qui nomme le contrôle et le nombre de lignes fautives (le run échoue).

- [ ] **Step 1 : test rouge** — `core/tests/test_pipeline_ops_quality.py`, ajouter :

```python
def test_assert_passes_rows_through(conn):
    conn.execute("CREATE TABLE src AS SELECT * FROM (VALUES (1, 'a'), (2, 'b')) t(id, nom)")
    quality.execute_assert(
        conn, input_view="src", view_name="out",
        params={"nonNullColumns": ["nom"], "uniqueColumns": ["id"], "minRows": 1, "maxRows": 10},
    )
    assert conn.execute("SELECT count(*) FROM out").fetchone()[0] == 2


@pytest.mark.parametrize(
    "params, message",
    [
        ({"nonNullColumns": ["nom"]}, "nonNull(nom) : 1 ligne"),
        ({"uniqueColumns": ["id"]}, "unique(id) : 1 valeur"),
        ({"minRows": 5}, "minRows=5"),
        ({"maxRows": 1}, "maxRows=1"),
    ],
)
def test_assert_failures_name_the_check(conn, params, message):
    conn.execute("CREATE TABLE src AS SELECT * FROM (VALUES (1, 'a'), (1, NULL)) t(id, nom)")
    with pytest.raises(PipelineRuntimeError, match=re.escape(message)):
        quality.execute_assert(conn, input_view="src", view_name="out", params=params)


def test_assert_freshness(conn):
    conn.execute("CREATE TABLE src AS SELECT now() - INTERVAL 3 DAY AS maj")
    with pytest.raises(PipelineRuntimeError, match="freshness"):
        quality.execute_assert(
            conn, input_view="src", view_name="out", params={"freshness": {"column": "maj", "maxAgeHours": 24}}
        )


def test_assert_is_registered_not_experimental_and_order_preserving():
    from app.pipelines.ops.contracts import ORDER_PRESERVING_OPS

    assert "transform.assert" in OPERATIONS and not OPERATIONS["transform.assert"].experimental
    assert "transform.assert" in ORDER_PRESERVING_OPS


def test_assert_unique_ignores_nulls(conn):
    conn.execute("CREATE TABLE src AS SELECT * FROM (VALUES (NULL), (NULL), (1)) t(id)")
    quality.execute_assert(conn, input_view="src", view_name="out", params={"uniqueColumns": ["id"]})
```

(+ `import re` en tête.) Run : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_pipeline_ops_quality.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/pipelines/ops/quality.py`, avant `def _c(` :

```python
# --------------------------------------------------------------------------- assert (DATA-12)


class AssertFreshness(BaseModel):
    column: str
    maxAgeHours: float = Field(gt=0)


class TransformAssertParams(BaseModel):
    """Contrôles de qualité de la sortie (à la dbt) : le run échoue au premier contrôle en
    défaut, avec le nom du contrôle et le nombre de lignes fautives. Les lignes passent
    inchangées : à placer juste avant le writer."""

    nonNullColumns: list[str] = Field(default_factory=list)
    uniqueColumns: list[str] = Field(default_factory=list)
    minRows: int | None = Field(default=None, ge=0)
    maxRows: int | None = Field(default=None, ge=0)
    freshness: AssertFreshness | None = None


def execute_assert(conn, *, input_view: str, view_name: str, params: dict) -> None:
    p = TransformAssertParams.model_validate(params)
    have = _columns(conn, input_view)
    wanted = [*p.nonNullColumns, *p.uniqueColumns, *([p.freshness.column] if p.freshness else [])]
    missing = [c for c in wanted if c not in have]
    if missing:
        raise PipelineRuntimeError(f"transform.assert: colonne(s) introuvable(s) : {missing}")
    src = _qi(input_view)
    failures: list[str] = []
    for col in p.nonNullColumns:
        n = conn.execute(f"SELECT count(*) FROM {src} WHERE {_qi(col)} IS NULL").fetchone()[0]
        if n:
            failures.append(f"nonNull({col}) : {n} ligne(s)")
    for col in p.uniqueColumns:
        n = conn.execute(
            f"SELECT count(*) FROM (SELECT {_qi(col)} FROM {src} WHERE {_qi(col)} IS NOT NULL "
            f"GROUP BY 1 HAVING count(*) > 1)"
        ).fetchone()[0]
        if n:
            failures.append(f"unique({col}) : {n} valeur(s) en double")
    rows = conn.execute(f"SELECT count(*) FROM {src}").fetchone()[0]
    if p.minRows is not None and rows < p.minRows:
        failures.append(f"minRows={p.minRows} : {rows} ligne(s)")
    if p.maxRows is not None and rows > p.maxRows:
        failures.append(f"maxRows={p.maxRows} : {rows} ligne(s)")
    if p.freshness:
        latest_ok = conn.execute(
            f"SELECT max({_qi(p.freshness.column)}) >= now() - to_hours(CAST(? AS BIGINT)) FROM {src}",
            [int(p.freshness.maxAgeHours)],
        ).fetchone()[0]
        if not latest_ok:
            failures.append(f"freshness({p.freshness.column}) > {p.freshness.maxAgeHours} h")
    if failures:
        raise PipelineRuntimeError("transform.assert: " + " ; ".join(failures))
    _create_view(conn, view_name, f"SELECT * FROM {src}")
```

(`Field`, `BaseModel`, `_columns`, `_create_view`, `_qi`, `PipelineRuntimeError` sont déjà importés, `quality.py:12-27`, revérifié.)
Dans `CONTRACTS.extend([...])` (l. 256), ajouter `_c("assert", TransformAssertParams, execute=execute_assert),` — vérifier la
signature réelle de `_c` (l. 245) et le nom du paramètre d'exécution qu'utilisent ses voisins. `contracts.py:758` : ajouter
`"transform.assert"` à `ORDER_PRESERVING_OPS` ; `contracts.py:719` : « 139 op » → « 140 op ». `test_pipeline_catalog_v1.py:14` : `== 140`.
`maxAgeHours` fractionnaire est tronqué à l'heure : documenté dans la docstring si l'implémenteur garde `int`, ou utiliser `to_seconds`.
Régénérer la référence des op : `cd core && PYTHONPATH=. uv run python scripts/gen_reference_docs.py --write`.
**Ne pas** l'ajouter à `ESSENTIAL_OPS` (liste fixée par J) — la palette la trouve par recherche.

- [ ] **Step 3 : vert** — commande du Step 1 + `tests/test_pipeline_ops_contracts.py tests/test_reference_docs.py tests/test_pipeline_catalog_v1.py` : PASS ;
`cd core && PYTHONPATH=. uv run python scripts/gen_reference_docs.py --check` : vert.

- [ ] **Step 4 : falsification** — retirer `WHERE {_qi(col)} IS NOT NULL` du contrôle d'unicité : `test_assert_unique_ignores_nulls` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/pipelines/ops/quality.py core/app/pipelines/ops/contracts.py core/tests/test_pipeline_ops_quality.py \
  core/tests/test_pipeline_catalog_v1.py docs/reference/operations-pipeline.md
git commit -m "feat(pipelines): op transform.assert, tests de qualité sur la sortie d'un run (DATA-12)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 19 : filtre de dataset appliqué partout où ses métriques le sont ; amendement explicite d'A28

**Constats :** DATA-13 (partie filtre ; dimensions et métriques dérivées reportées, cf. Écarts).

**Décision P12 (à valider par Tanguy) :** le filtre du dataset est un **filtre de présentation** (il définit ce que le dataset
« compte » : les ouverts, l'année en cours…), **pas une frontière d'accès** — la frontière d'accès reste la RLS, les limites
géographiques et le masquage de champs (GAP-22). Quiconque lit la collection source peut lire les lignes hors filtre par
`/collections/{id}/items`. Écrit dans le guide, dans l'aide de l'éditeur et dans l'amendement A28 ; aucune promesse de sécurité.
L'amendement A28 est consigné « à valider par Tanguy ».

**Bloquant 16 corrigé (chemin de lecture, piège n°5) :** `ResolvedDataset`/`resolveDataset` recopient les champs un par un
(`shell/src/api/base.ts:242-253, 482-511`) : sans ajout, `filters` est perdu et `cachedDataset?.filters` ne compile pas. Même chose
pour `getDatasetConfig` (`datasets.ts:260`, deux branches) et le cache de `saveDatasetConfig` (`datasets.ts:288`).

**Grammaire (revérifiée) :** clés restreintes à l'intersection de ce qu'acceptent `/items` et l'agrégat : égalité, `__in`, `__gte`,
`__lte` (`features/repository.py:105-115`) ; refus des clés réservées — paramètres de requête OGC (`RESERVED_QUERY_PARAMS`,
`features/routes.py:121-137`) et clés statistiques du shell (`STAT_KEYS`, `datasets.ts:30-41`). `app.configs` est sous `app.features`
dans le contrat de couches : la liste est recopiée dans `configs/schemas.py`, et un test vérifie qu'elle couvre `RESERVED_QUERY_PARAMS`.

**Files :**
- Modify : `core/app/configs/schemas.py:283-312` (`DatasetPayload.filters`), `core/app/analytics/aggregate.py:290` (`apply_dataset`)
- Modify : `core/app/alerts/jobs.py:172`, `core/app/mcp/tools/analytics.py:107` (`run_analytics_query`) et `:241`
  (`explain_dataset` rend `filters`), `core/app/harvest/routes.py:99`, `core/app/mcp/tools/dataset.py:35` (`create_dataset` accepte `filters`)
- Create : `core/tests/test_dataset_filters.py`
- Modify : `shell/src/api/types.ts:1547-1566` (`DatasetConfig`, deux branches), `shell/src/api/base.ts:242-253, 482-511`
  (`ResolvedDataset`, `resolveDataset`), `shell/src/lib/datasetMetrics.ts`, `shell/src/lib/datasetMetrics.test.ts`
- Modify : `shell/src/api/domains/datasets.ts` — `resolveMetricMeasures` (l. 176, 200), `getDatasetConfig` (l. 260), cache de
  `saveDatasetConfig` (l. 288), `featuresUrl` (l. 312), `exportDataSource` (l. 351), `buildArcgisItemsUrl` (l. 128) ;
  `shell/src/api/domains/datasets.hooks.test.tsx` (corps d'`aggregate`)
- Modify : `shell/src/pages/DatasetEditPage.tsx`, `shell/src/pages/DatasetEditPage.test.tsx`, i18n `shell/src/i18n/domains/admin.ts`
  (clés `datasetEdit.*`, l. 265) et `shell/src/i18n/en/admin.ts`
- Modify : `docs/vision/2026-07-04-feuille-de-route-geostudio.md` (section `### A28`, l. 1184 : amendement inséré après la l. 1192),
  `docs/guides/applications-no-code.md` (section dataset ; à défaut, la page du guide qui décrit les datasets)
- **Ne pas** modifier `docs/vision/2026-12-06-feuille-de-route-v1.0.md` : sa phrase « Restent à trancher » est réécrite une seule fois en T7.

**Interfaces :**
- Produit : `DatasetPayload.filters: dict[str, str]` (≤ 20 clés, grammaire ci-dessus) ;
  `apply_dataset(request: AggregateRequestBody, dataset) -> AggregateRequestBody` = `resolve_metrics` puis fusion des filtres (**le filtre
  du dataset l'emporte** sur celui de la requête pour une même clé) ; shell `applyDatasetFilters(query, filters): Record<string, unknown>`.

- [ ] **Step 1 : test rouge** — `core/tests/test_dataset_filters.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-13 : un dataset porte un filtre de présentation, appliqué avec ses métriques."""

import pytest
from pydantic import ValidationError

from app.analytics.aggregate import AggregateMeasure, AggregateRequestBody, apply_dataset
from app.configs.schemas import DATASET_FILTER_RESERVED_KEYS, DatasetPayload
from app.features.routes import RESERVED_QUERY_PARAMS


def _ds(**kw):
    return DatasetPayload.model_validate({"source": "collection", "collectionId": "c1", **kw})


def test_dataset_filter_is_merged_and_wins():
    ds = _ds(filters={"statut": "ouvert"}, metrics={"n": {"agg": "count"}})
    req = AggregateRequestBody(measures=[AggregateMeasure(metric="n")], filters={"statut": "clos", "zone": "A"})
    out = apply_dataset(req, ds)
    assert out.filters == {"statut": "ouvert", "zone": "A"}
    assert out.measures[0].agg == "count" and out.measures[0].label == "n"


def test_too_many_filters_are_refused():
    with pytest.raises(ValidationError):
        _ds(filters={f"c{i}": "x" for i in range(21)})


@pytest.mark.parametrize("key", ["limit", "bbox", "groupBy", "nom__contains", "nom__ne", "a b", "sortby"])
def test_reserved_or_unsupported_keys_are_refused(key):
    with pytest.raises(ValidationError):
        _ds(filters={key: "x"})


@pytest.mark.parametrize("key", ["statut", "code__in", "annee__gte", "annee__lte"])
def test_supported_keys_are_accepted(key):
    assert _ds(filters={key: "1"}).filters == {key: "1"}


def test_reserved_list_covers_the_ogc_query_params():
    assert RESERVED_QUERY_PARAMS <= DATASET_FILTER_RESERVED_KEYS


def test_no_filter_keeps_the_request():
    req = AggregateRequestBody(filters={"zone": "A"})
    assert apply_dataset(req, _ds()).filters == {"zone": "A"}
```

Ajouter aux tests existants : `test_mcp_tools_dataset_create.py` (`create_dataset(..., filters={"statut": "ouvert"})` persiste le filtre),
`test_mcp_tools_run_analytics_query.py` (`explain_dataset` rend `filters` ; `run_analytics_query` applique le filtre du dataset),
`test_alert_jobs.py` (une règle sur dataset filtré compte seulement les lignes filtrées).

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_dataset_filters.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter (cœur)** — `core/app/configs/schemas.py`, à côté de `MAX_DATASET_METRICS` :

```python
MAX_DATASET_FILTERS = 20
# DATA-13 : clés interdites dans le filtre d'un dataset — paramètres de requête OGC
# (app.features.routes.RESERVED_QUERY_PARAMS, couche supérieure : recopiés, test de couverture)
# et clés statistiques du shell (STAT_KEYS, shell/src/api/domains/datasets.ts).
DATASET_FILTER_RESERVED_KEYS = frozenset({
    "limit", "offset", "cursor", "bbox", "geom_intersects", "f", "format", "sortby", "datetime",
    "datetime_field", "crs", "bbox-crs", "filter", "filter-lang", "filter-crs",
    "groupBy", "split", "agg", "field", "measures", "bucket", "bins", "sample", "p",
})
_DATASET_FILTER_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*?)(__in|__gte|__lte)?$")
```

`DatasetPayload` (après `metrics`) :

```python
    # DATA-13 (A28 amendé 2026-12-08, à valider) : filtre de PRÉSENTATION du dataset (pas une
    # frontière d'accès : RLS, limites géographiques et GAP-22 le restent), appliqué partout
    # où ses métriques le sont. Égalité, __in, __gte, __lte.
    filters: dict[str, str] = Field(default_factory=dict)

    @field_validator("filters")
    @classmethod
    def _check_filters(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > MAX_DATASET_FILTERS:
            raise ValueError(f"at most {MAX_DATASET_FILTERS} filters")
        for key in v:
            m = _DATASET_FILTER_KEY.match(key)
            # « __ » restant dans le nom = opérateur non pris en charge (__contains, __ne…).
            if m is None or "__" in m.group(1) or m.group(1) in DATASET_FILTER_RESERVED_KEYS:
                raise ValueError(f"unsupported dataset filter key: {key!r}")
        return v
```

(Vérifier que `re` et `field_validator` sont importés dans `configs/schemas.py`.)
`core/app/analytics/aggregate.py`, après `resolve_metrics` (l. 290) :

```python
def apply_dataset(request: AggregateRequestBody, dataset: Any) -> AggregateRequestBody:
    """DATA-13 : métriques nommées puis filtre du dataset (prioritaire sur la requête).
    Duck-typé (`dataset` vient d'app.configs, plus haut dans le contrat de couches)."""
    request = resolve_metrics(request, getattr(dataset, "metrics", None) or {})
    filters = getattr(dataset, "filters", None) or {}
    if not filters:
        return request
    return request.model_copy(update={"filters": {**request.filters, **filters}})
```

Remplacer `resolve_metrics(...)` aux trois sites — `alerts/jobs.py:172`, `mcp/tools/analytics.py:107`, `harvest/routes.py:99` — par
`apply_dataset(<requête>, <payload du dataset>)` (harvest : `apply_dataset(body, dataset) if dataset else body`) ; relire chaque site
pour la variable qui porte le `DatasetPayload`. `mcp/tools/dataset.py:35` : paramètre `filters: dict[str, str] | None = None` passé à
`DatasetPayload(filters=filters or {})` ; `explain_dataset` (`analytics.py:241`) : ajouter `"filters": dict(payload.filters)` au
dictionnaire `base`. Régénérer le catalogue MCP : `cd core && PYTHONPATH=. uv run python scripts/gen_mcp_catalog.py ../docs/guides/mcp-outils.md`.

- [ ] **Step 3 : tests rouges (shell)** — `datasetMetrics.test.ts` :
`applyDatasetFilters({ zone: "A", statut: "clos" }, { statut: "ouvert" })` → `{ zone: "A", statut: "ouvert" }` ;
`datasets.hooks.test.tsx` : avec un dataset `filters: { statut: "ouvert" }`, le corps envoyé à `POST /collections/{id}/aggregate`
contient `filters.statut === "ouvert"` ; un rechargement (`getDatasetConfig`) restitue `filters` ; `featuresUrl` et `exportDataSource`
portent `statut=ouvert` dans leur requête ; `DatasetEditPage.test.tsx` : deux lignes `statut=ouvert` / `annee__gte=2024` sont sauvées en
`filters`, et l'aide « filtre de présentation » est affichée.
Run : `cd shell && npx vitest run src/lib/datasetMetrics.test.ts src/api/domains/datasets.hooks.test.tsx src/pages/DatasetEditPage.test.tsx` → FAIL.

- [ ] **Step 4 : implémenter (shell)** — `types.ts:1547-1566` → `filters?: Record<string, string>;` dans les **deux** branches de
`DatasetConfig` ; `base.ts:242-253` → `filters: Record<string, string>;` dans `ResolvedDataset`, et `resolveDataset` (l. 482-511) recopie
`filters: payload.filters ?? {}` ; `lib/datasetMetrics.ts` :

```ts
// DATA-13 : filtre de présentation du dataset, prioritaire sur celui de la source (même règle que le cœur).
export function applyDatasetFilters(
  query: Record<string, unknown>,
  filters: Record<string, string> | undefined,
): Record<string, unknown> {
  return filters && Object.keys(filters).length > 0 ? { ...query, ...filters } : query;
}
```

`datasets.ts` : appliquer `applyDatasetFilters(<query>, cachedDataset?.filters)` **avant** `resolveMetricMeasures` (l. 176, 200), dans la
lecture d'entités (`featuresUrl`, l. 312), dans `exportDataSource` (l. 351) et dans la lecture ArcGIS (`buildArcgisItemsUrl`, l. 128 :
le filtre devient une clause `where` d'égalité — si la grammaire `__in`/bornes n'est pas traduisible côté ArcGIS, la traduire ou
refuser explicitement, et le consigner) ; `getDatasetConfig` (l. 260) recopie `filters` dans ses deux branches ; le cache de
`saveDatasetConfig` (l. 288) le garde.
`DatasetEditPage.tsx` : le `Textarea` du kit (`shell/src/ui/kit/Textarea.tsx`) « Filtre du dataset (une condition `champ=valeur` par
ligne) », sérialisé en `filters` (lignes sans `=` ignorées), avec l'aide : « Filtre de présentation : il définit ce que le dataset compte.
Il ne restreint pas l'accès aux données de la collection source. » Clés i18n `datasetEdit.filtersLabel` / `datasetEdit.filtersHelp`
dans `i18n/domains/admin.ts` (+ `en/admin.ts`).

- [ ] **Step 5 : documents** — section `### A28` de `docs/vision/2026-07-04-feuille-de-route-geostudio.md` (l. 1184), après la décision
(l. 1192), ajouter :
« **Amendement proposé 2026-12-08 (DATA-13, couloir K) — à valider par Tanguy** : en 1.0, un dataset = source + filtre de présentation +
métriques nommées (agrégats simples, sans CEL libre). Le filtre n'est pas une frontière d'accès (RLS, limites géographiques, GAP-22).
Métriques dérivées (ratio), dimensions et datasets alimentés par pipeline exportables : post-1.0. »
Guide `docs/guides/applications-no-code.md` : paragraphe « Filtre du dataset » avec la même mise en garde.

- [ ] **Step 6 : vert** — `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_dataset_filters.py tests/test_dataset_metrics_schema.py tests/test_alert_jobs.py tests/test_mcp_tools_run_analytics_query.py tests/test_mcp_tools_run_analytics_query_arcgis.py tests/test_mcp_tools_dataset_create.py -q --basetemp=$SCRATCH/pt-prod` ;
commande du Step 3 : PASS ; `npm run build` + `node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold` : vert.
Régénérer OpenAPI + types TS.

- [ ] **Step 7 : falsification** — inverser la fusion (`{**filters, **request.filters}`) : `test_dataset_filter_is_merged_and_wins` échoue ;
annuler. Retirer `filters` de `resolveDataset` : le test de rechargement de `datasets.hooks.test.tsx` échoue ; annuler.

- [ ] **Step 8 : commit**

```bash
git add core/app/configs/schemas.py core/app/analytics/aggregate.py core/app/alerts/jobs.py core/app/mcp/tools/analytics.py core/app/harvest/routes.py \
  core/app/mcp/tools/dataset.py core/tests/test_dataset_filters.py core/tests/test_alert_jobs.py core/tests/test_mcp_tools_run_analytics_query.py \
  core/tests/test_mcp_tools_dataset_create.py shell/src/api/types.ts shell/src/api/base.ts shell/src/lib/datasetMetrics.ts \
  shell/src/lib/datasetMetrics.test.ts shell/src/api/domains/datasets.ts shell/src/api/domains/datasets.hooks.test.tsx \
  shell/src/pages/DatasetEditPage.tsx shell/src/pages/DatasetEditPage.test.tsx shell/src/i18n/domains/admin.ts shell/src/i18n/en/admin.ts \
  docs/vision/2026-07-04-feuille-de-route-geostudio.md docs/guides/applications-no-code.md docs/guides/mcp-outils.md \
  core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(analytique): filtre de présentation du dataset, A28 amendé à valider (DATA-13)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 20 : plafonds des op visibles dans le catalogue et l'inspecteur de nœud

**Constats :** DATA-15. J est fusionné : `ops_catalog()` existe (`core/app/pipelines/ops/contracts.py:960`). Constantes revérifiées
le 2026-12-08 : `execute.MAX_GEOMETRY_ROWS`/`MAX_GEOMETRY_VERTICES` (l. 20-21), `geometry.MAX_FEATURES`/`MAX_VERTICES`/`TIMEOUT_S`/
`MAX_OUTPUT_ROWS` (l. 44-47) et `MAX_AREA_FEATURES = 2_000` (l. 49, borne réelle de `transform.intersector`, l. 762),
`raster_processing.MAX_PIXELS`/`MAX_ROWS = 10`/`MAX_SECONDS` (l. 57-62), `routing.MAX_ROWS = 500` (l. 34 ; `transform.route` et
`transform.isochrone`), `filtering.NEIGHBOR_FINDER_MAX_ROWS_WITHOUT_DISTANCE` (l. 118), `zonal.MAX_POLYGONS` (l. 16),
`geocode.MAX_ADDRESSES` (l. 22).

**Files :**
- Modify : `core/app/pipelines/ops/contracts.py` (`op_limits()`, clé `limits` dans `ops_catalog()`)
- Create : `core/tests/test_pipeline_op_limits.py`
- Modify : `shell/src/api/types.ts:1964-1976` (`PipelineOpEntry.limits?`), `shell/src/builder/pipeline/PipelineNodeInspector.tsx:363-400`, `shell/src/builder/pipeline/PipelineNodeInspector.test.tsx`
- Modify : `shell/src/i18n/domains/automation.ts`, `shell/src/i18n/en/automation.ts`

**Interfaces :**
- Produit : `op_limits() -> dict[str, dict[str, float]]` (clés : `maxRows`, `maxVertices`, `maxFeatures`, `timeoutSeconds`, `maxOutputRows`,
  `maxRowsWithoutDistance`, `maxPolygons`, `maxAddresses`, `maxPixels`) ; `ops_catalog()[op]["limits"]` présent quand non vide ;
  shell `PipelineOpEntry.limits?: Record<string, number>`.

- [ ] **Step 1 : test rouge** — `core/tests/test_pipeline_op_limits.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-15 : les bornes d'exécution sont lisibles dans le catalogue, avant le run."""

from app.pipelines.ops import contracts
from app.pipelines.ops.contracts import OPERATIONS, op_limits, ops_catalog


def test_known_bounded_ops_expose_their_limits():
    limits = op_limits()
    assert limits["transform.neighborFinder"]["maxRowsWithoutDistance"] == 5000
    assert limits["transform.zonalStats"]["maxPolygons"] == 1000
    assert limits["transform.geocode"]["maxAddresses"] == 50_000
    assert limits["transform.route"]["maxRows"] == limits["transform.isochrone"]["maxRows"] == 500
    assert limits["transform.chop"]["maxFeatures"] == 20_000
    assert limits["transform.intersector"]["maxFeatures"] == 2_000  # MAX_AREA_FEATURES, pas MAX_FEATURES
    python_ops = [op for op, c in OPERATIONS.items() if c.execute and c.execute.__module__.endswith(".execute")]
    assert python_ops and all(limits[op]["maxRows"] == 1_000_000 for op in python_ops)


def test_catalogue_carries_limits_only_when_present():
    catalog = ops_catalog()
    for op, entry in catalog.items():
        assert ("limits" in entry) == (op in op_limits())
    assert contracts  # module importé une fois (cycle d'import éventuel détecté ici)
```

(Valeurs revérifiées dans le code le 2026-12-08 ; si une constante change avant l'exécution, aligner l'assertion sur la constante.)
Run : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_pipeline_op_limits.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/pipelines/ops/contracts.py`, avant `ops_catalog` :

```python
def op_limits() -> dict[str, dict[str, float]]:
    """DATA-15 : bornes d'exécution par op, lues sur les constantes des modules (jamais recopiées)."""
    from app.pipelines.ops import execute as py_exec
    from app.pipelines.ops import filtering, geocode
    from app.pipelines.ops import geometry as geom  # ex-geom2 (v0.3-B T16)
    from app.pipelines.ops import raster_processing as rproc  # ex-raster2 (v0.3-B T16)
    from app.pipelines.ops import routing
    from app.raster import zonal

    out: dict[str, dict[str, float]] = {}
    for op, c in OPERATIONS.items():
        if c.execute is not None and c.execute.__module__ == py_exec.__name__:
            out[op] = {"maxRows": py_exec.MAX_GEOMETRY_ROWS, "maxVertices": py_exec.MAX_GEOMETRY_VERTICES}
    for c in geom.CONTRACTS:
        out[c.op] = {
            "maxFeatures": geom.MAX_FEATURES,
            "maxVertices": geom.MAX_VERTICES,
            "timeoutSeconds": geom.TIMEOUT_S,
            "maxOutputRows": geom.MAX_OUTPUT_ROWS,
        }
    # transform.intersector : faces en O(n²), borné plus bas que les autres (geometry.py:49,762).
    out["transform.intersector"] = {**out["transform.intersector"], "maxFeatures": geom.MAX_AREA_FEATURES}
    for c in rproc.CONTRACTS:
        out[c.op] = {
            "maxRows": rproc.MAX_ROWS,
            "maxPixels": rproc.MAX_PIXELS,
            "timeoutSeconds": rproc.MAX_SECONDS,
        }
    for op in ("transform.route", "transform.isochrone"):
        out[op] = {"maxRows": routing.MAX_ROWS}
    out["transform.neighborFinder"] = {
        "maxRowsWithoutDistance": filtering.NEIGHBOR_FINDER_MAX_ROWS_WITHOUT_DISTANCE
    }
    out["transform.zonalStats"] = {"maxPolygons": zonal.MAX_POLYGONS}
    out["transform.geocode"] = {"maxAddresses": geocode.MAX_ADDRESSES}
    return {op: v for op, v in out.items() if op in OPERATIONS}
```

et dans `ops_catalog`, après la construction de l'entrée :

```python
    limits = op_limits()
    ...
        if op in limits:
            catalog[op]["limits"] = limits[op]
```

(calculer `limits` une fois en tête de fonction.) Vérifier qu'aucun import circulaire n'apparaît (imports locaux à la fonction : voulu).

Shell : `types.ts:1964-1976`, `PipelineOpEntry` → `limits?: Record<string, number>;`. Imports de l'inspecteur :
`import type { MessageKey } from "../../i18n"` (type exporté par `shell/src/i18n/index.ts:11`) et
`import { formatNumber } from "../../lib/format"` (`lib/format.ts:68`) — chemins relatifs à vérifier depuis `builder/pipeline/`. `PipelineNodeInspector.tsx`, avant `{unmatchedErrors.map(…)}` :

```tsx
      {opEntry.limits && (
        <p className="text-xs text-ink-2">
          {t("pipelineNodeInspector.limits", {
            list: Object.entries(opEntry.limits)
              .map(([k, v]) => `${t(LIMIT_LABEL_KEYS[k as LimitKey] ?? "pipelineNodeInspector.limitOther")} ${formatNumber(v)}`)
              .join(" · "),
          })}
        </p>
      )}
```

avec, au niveau module :

```tsx
type LimitKey =
  | "maxRows" | "maxVertices" | "maxFeatures" | "timeoutSeconds" | "maxOutputRows"
  | "maxRowsWithoutDistance" | "maxPolygons" | "maxAddresses" | "maxPixels";
const LIMIT_LABEL_KEYS: Record<LimitKey, MessageKey> = {
  maxRows: "pipelineNodeInspector.limitMaxRows",
  maxVertices: "pipelineNodeInspector.limitMaxVertices",
  maxFeatures: "pipelineNodeInspector.limitMaxFeatures",
  timeoutSeconds: "pipelineNodeInspector.limitTimeout",
  maxOutputRows: "pipelineNodeInspector.limitMaxOutputRows",
  maxRowsWithoutDistance: "pipelineNodeInspector.limitNoDistance",
  maxPolygons: "pipelineNodeInspector.limitMaxPolygons",
  maxAddresses: "pipelineNodeInspector.limitMaxAddresses",
  maxPixels: "pipelineNodeInspector.limitMaxPixels",
};
```

(`formatNumber` est la fonction imposée par la règle ESLint de locale.)
i18n `automation` (fr / en) :

```ts
  "pipelineNodeInspector.limits": "Limites d'exécution : {list}",
  "pipelineNodeInspector.limitMaxRows": "lignes max.",
  "pipelineNodeInspector.limitMaxVertices": "sommets max.",
  "pipelineNodeInspector.limitMaxFeatures": "entités max.",
  "pipelineNodeInspector.limitTimeout": "secondes max.",
  "pipelineNodeInspector.limitMaxOutputRows": "lignes produites max.",
  "pipelineNodeInspector.limitNoDistance": "lignes max. sans distance",
  "pipelineNodeInspector.limitMaxPolygons": "polygones max.",
  "pipelineNodeInspector.limitMaxAddresses": "adresses max.",
  "pipelineNodeInspector.limitMaxPixels": "pixels max.",
  "pipelineNodeInspector.limitOther": "borne",
```
```ts
  "pipelineNodeInspector.limits": "Execution limits: {list}",
  "pipelineNodeInspector.limitMaxRows": "max rows",
  "pipelineNodeInspector.limitMaxVertices": "max vertices",
  "pipelineNodeInspector.limitMaxFeatures": "max features",
  "pipelineNodeInspector.limitTimeout": "max seconds",
  "pipelineNodeInspector.limitMaxOutputRows": "max output rows",
  "pipelineNodeInspector.limitNoDistance": "max rows without distance",
  "pipelineNodeInspector.limitMaxPolygons": "max polygons",
  "pipelineNodeInspector.limitMaxAddresses": "max addresses",
  "pipelineNodeInspector.limitMaxPixels": "max pixels",
  "pipelineNodeInspector.limitOther": "limit",
```

`PipelineNodeInspector.test.tsx` : avec une entrée de catalogue `limits: { maxFeatures: 20000, timeoutSeconds: 60 }`, le texte
« Limites d'exécution : entités max. 20 000 · secondes max. 60 » s'affiche (espace insécable selon `formatNumber` : asserter par regex).

- [ ] **Step 3 : vert** — commande du Step 1 + `tests/test_pipeline_ops_contracts.py` ; `cd shell && npx vitest run src/builder/pipeline/PipelineNodeInspector.test.tsx` : PASS ;
`npm run lint` (détecteur i18n) : vert. Régénérer OpenAPI + types TS si le modèle de réponse de `GET /v1/pipelines/ops` est typé
(diff attendu sur `limits`) ; la référence des op n'est **pas** concernée (`render_ops` ne lit pas le catalogue, `gen_reference_docs.py:88-124`).

- [ ] **Step 4 : falsification** — supprimer la boucle `geom.CONTRACTS` : l'assertion `transform.chop` de
`test_known_bounded_ops_expose_their_limits` échoue ; annuler. Retirer la surcharge `transform.intersector` : l'assertion à 2 000 échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/pipelines/ops/contracts.py core/tests/test_pipeline_op_limits.py shell/src/api/types.ts \
  shell/src/builder/pipeline/PipelineNodeInspector.tsx shell/src/builder/pipeline/PipelineNodeInspector.test.tsx \
  shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts
git commit -m "feat(pipelines): plafonds d'exécution visibles avant le run (DATA-15)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 21 : revue de clôture du couloir K

**Files :**
- Modify : `CHANGELOG.md` (section `[Unreleased]`, l. 8), `docs/revue/2026-09-04-backlog.md`, `docs/superpowers/plans/_v1-constats-non-planifies.md`
  (fichier **suivi par git** depuis `c9d0eb48` : note en tête, cf. Step 4)

- [ ] **Step 1 : portes de qualité (fichiers touchés seulement)** — si T17 est reportée (H non fusionné et T17 non exécutée), retirer
de la liste `tests/test_sdk_package.py`, `../sdk/build.test.mjs` et la ligne `npm pack` : T21 ne dépend pas de T17 (décision du contrôleur).

```bash
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py app/ratelimit app/sql_ident.py app/bbox.py app/errors.py app/filter_values.py app/cell_safety.py app/job_timeouts.py app/ogc_crs.py app/egress_guard.py app/job_errors.py app/jobs/engine.py app/jobs/after_commit.py app/settings.py app/error_codes.py
(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json
uv run lint-imports
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest \
  tests/test_default_basemap.py tests/test_external_basemaps.py tests/test_referentiels.py tests/test_sld_import.py tests/test_export_geoparquet_fgb.py \
  tests/test_settings.py tests/test_deployability.py tests/test_ogc_discovery.py tests/test_ows_wfs.py tests/test_ows_wms.py \
  tests/test_webhooks_events_k.py tests/test_webhooks_outbox.py tests/test_alert_jobs.py tests/test_routes.py \
  tests/test_mcp_tools_features_write.py tests/test_mcp_tools_data.py tests/test_mcp_tools_render_map.py tests/test_mcp_read_only_mode.py \
  tests/test_mcp_annotations.py tests/test_mcp_catalog_doc.py tests/test_ratelimit.py tests/test_ratelimit_budgets.py tests/test_ratelimit_share_link.py \
  tests/test_copilot_llm_provider.py tests/test_copilot_vllm.py tests/test_copilot_stream.py tests/test_copilot_routes.py tests/test_copilot_governance.py \
  tests/test_share_links_routes.py tests/test_security_jobs.py tests/test_migration_0310_share_link_allowed_origins.py tests/test_model_alembic_parity.py \
  tests/test_compliance_kit.py tests/test_auth_me_capabilities.py tests/test_sdk_package.py \
  tests/test_pipeline_ops_quality.py tests/test_pipeline_catalog_v1.py tests/test_pipeline_ops_contracts.py tests/test_pipeline_op_limits.py \
  tests/test_dataset_filters.py tests/test_dataset_metrics_schema.py tests/test_mcp_tools_run_analytics_query.py tests/test_mcp_tools_dataset_create.py \
  tests/test_geo_limits_paths.py tests/test_feature_health_rest_surface.py tests/test_feature_inventory.py tests/test_reference_docs.py \
  -q --basetemp=$SCRATCH/pt-prod
PYTHONPATH=. uv run python scripts/gen_reference_docs.py --check
PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --check
PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json
cd ../shell
npm run gen:api-types && git diff --exit-code ../core/openapi.json src/api/generated/core-schema.d.ts   # diff vide attendu (déjà régénéré par chaque tâche)
npm run lint && npm run format:check && npx tsc --noEmit -p .
npx vitest run src/map src/pages/ReferentielLoader.test.tsx src/pages/CatalogSpatialFilter.test.tsx src/pages/DatasetEditPage.test.tsx \
  src/builder/grid.test.ts src/builder/widgets/ExplorerMenu.test.tsx src/api/domains/copilotStream.test.ts src/api/domains/datasets.hooks.test.tsx \
  src/builder/copilot src/shell/ShareForm.test.tsx src/lib/datasetMetrics.test.ts src/builder/pipeline/PipelineNodeInspector.test.tsx \
  src/ui/kit/FileInput.test.tsx src/test/rawControlGuard.test.ts src/test/hGuard.test.ts
rm -rf dist dist-export && npm run build && node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold
npx playwright test e2e/app-builder.spec.ts e2e/embed.spec.ts e2e/a11y-audit.spec.ts --project=chromium
node --test scripts/check-persona-gates.test.mjs scripts/check-nightly-journeys.test.mjs ../sdk/build.test.mjs
cd .. && python3 scripts/check_versions.py && pre-commit run actionlint --all-files
```

Attendu : tout vert. Rejouer en isolation tout échec avant de se l'imputer (pièges SP-49 et intermittents listés dans `CLAUDE.md`).
Une suite E2E complète reste due avant la fusion (piège n°6) : le contrôleur la lance (pas de suite complète dans le couloir).

- [ ] **Step 2 : jumelles (piège n°14)** — vérifier et consigner dans le rapport :
  `feature.changed` émis aussi par `restore_feature_version` et `remove_feature` (passent par `record_change`), et **filtré** par le
  droit de lecture du créateur du webhook sur chaque site d'émission (P5) ;
  `allowedOrigins` présent dans l'export RGPD des liens si `compliance` les sérialise (`grep -rn "share_link" core/app/compliance`), absent
  de toute réponse anonyme (`/share-links/{token}`, `/embed`, `/public/*`) ;
  `parquet`/`fgb` acceptés par l'export de moissonnage **et** par l'export de collection ;
  `copilotProviderHost` cohérent avec un fournisseur de tenant (surcharge) ;
  budget de débit partagé REST ↔ MCP sur les trois outils coûteux (`create_collection`, `export_collection`, `render_map`, P6) ;
  route SSE soumise au groupe `llm` ;
  filtre de dataset appliqué sur les 4 chemins shell (agrégat, entités, export, ArcGIS) et les 3 chemins cœur (alertes, MCP, harvest).

- [ ] **Step 3 : CHANGELOG** — section `[Unreleased]` (l. 8), sous-sections suffixées « (v0.6-K) » sur le patron « (v0.6-J) »
(`CHANGELOG.md:179-212`) :
  - `### Added — produit (v0.6-K)` : référentiels IGN (cadastre, limites, Plan IGN vecteur), communes ADMIN EXPRESS chargeables (UX-16) ;
    import SLD (UX-24) ; export GeoParquet/FlatGeobuf (GEO-09) ; webhooks `item.deleted`/`item.published`/`feature.changed`/`alert.fired`
    (GEO-22) ; outils MCP `create_feature`, `update_feature` (`expectedEtag` obligatoire), `create_collection`, `export_collection`,
    `search_stac`, `render_map` (GEO-15/16) ; copilote en flux `POST /v1/copilot/turn/stream` (GEO-19) ; paquet `@geostudio/sdk` construit en
    CI, non publié (GEO-21, si T17 exécutée) ; op `transform.assert` (DATA-12) ; filtre de présentation du dataset (DATA-13) ; plafonds d'op
    dans le catalogue (DATA-15) ; aperçu téléphone/tablette du builder (UX-15) ; kit de conformité (SEC-21).
  - `### Changed (v0.6-K)` : **fond par défaut des nouvelles cartes = Plan IGN** (SEC-19) ; **WFS/Tiles/WMS/WMTS actifs par défaut**,
    publication par collection (GEO-11, ADR 0033) ; CSP de `/embed/` posée par le shell à partir du cœur, plus par Traefik (SEC-17).
  - `### Security (v0.6-K)` : origines autorisées par lien d'intégration (`frame-ancestors` par lien, SEC-17) ; mention du fournisseur du
    copilote (SEC-22) ; webhooks filtrés par le droit de lecture de leur créateur, `alert.fired` sans valeur (P5) ; outils MCP coûteux
    soumis au budget de leur route REST (P6).

- [ ] **Step 4 : backlog et suivi** — `docs/revue/2026-09-04-backlog.md` : une entrée par report de la section Écarts, numérotées **à partir
de REV-540** (la dernière existante est REV-497 ; plage réservée au couloir) — DATA-20, import de projet QGIS, client LLM natif, flux de
jetons, `delete_feature`, glyphes locales, dimensions/ratio de dataset, jetons perdus d'un appel LLM en cours à la déconnexion (P8),
publication npm du SDK (P11, décision Tanguy) — avec le constat d'origine ; plus une entrée « à valider par Tanguy » par décision P1-P14.
`_v1-constats-non-planifies.md` (suivi par git) : note en tête « Couloir K (2026-12-06, corrigé 2026-12-08) : UX-15/16/19/20/24,
GEO-09/11/15/16/18/19/21/22, SEC-17/19/21/22, DATA-12/13/15 planifiés ; SEC-18, DATA-14, GEO-28 déjà couverts ; DATA-20 reporté », et
l'ajouter au `git add`.
Aucun récit dans `CLAUDE.md` § Livré (le contrôleur pose la ligne). Bilan de fonctionnalités : régénéré par le contrôleur à la fusion (X7).

- [ ] **Step 5 : commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md docs/superpowers/plans/_v1-constats-non-planifies.md
git commit -m "docs: clôture du couloir K, enrichissements produit 1.0

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts


### Constats du périmètre déjà couverts ou déjà vrais (retirés du couloir)

- **SEC-18** (anti-rejeu de la preuve de travail en mémoire alors que Helm déploie 2 réplicas) : couvert par **v0.3-B T6** (CORE-08) —
  `core.replicas: 1` par défaut, HA multi-réplicas post-1.0, l'anti-rejeu `collect/pow.py` est cité nommément comme état de processus assumé (ADR 0019 amendé).
- **DATA-14** (ETL éteint par défaut) : couvert par **v0.4-E T8** (D8, `CORE_ETL_ENABLED=true` sur compose, `.env.example`, Helm).
- **GEO-28** (WFS-T à geler comme frontière) : couvert par **v0.6-I T1** (ADR 0032 § 4 : « WFS 2.0 = lecture seule, une `typeName`, pas de WFS-T »).
- **SEC-22, partie verrou** : déjà vrai dans le code — `CORE_LLM_EGRESS_ALLOWLIST` borne le fournisseur d'instance et refuse en 422 l'URL d'un fournisseur
  d'organisation hors liste (`copilot/admin_routes.py:95-97`). Seules la mention UI et la doc « mode souverain » sont livrées (T16).
- **UX-15, partie dispositions** : déjà vrai — trois dispositions `sm/md/lg` éditables (`AppBuilderPage.tsx:465-479`, `grid.ts:posFor/positionsFor`) ;
  `breakpoints: {}` est une clé morte (son retrait relève du migrateur de H T8). T4 n'ajoute que le cadre de largeur.
- **UX-16, partie fonds** : Plan IGN et Ortho IGN existaient déjà (`basemaps.ts:44-55`, AUD-122) mais pas par défaut, sans cadastre ni limites. T1 complète.
- **UX-20, partie V11** : la feuille de route v1.0 porte déjà une porte produit (V11 : parcours « wow », personas ≥ 7/10). Le constat visait les portes G1-G9
  (v0.2.0) ; T3 ajoute V13 (parcours par persona outillé) et marque G1-G9 comme historiques.
- **GEO-18, partie vLLM** : J T11 rend un point d'accès privé et une clé facultative possibles ; T12 ne fait que durcir l'analyse des réponses.

### Reportés (raison)

- **DATA-20 (sous-pipelines / transformer réutilisable, L)** : reporté post-1.0. Il change l'exécution du graphe (`runtime.py`) que v0.4-E vient d'isoler
  (sous-processus, reprise par nœud, points de reprise) et que J gradue ; un sous-pipeline exige résolution de version épinglée, détection de cycle,
  droits de lecture du pipeline enfant à l'écriture **et** à l'exécution, portée des secrets et lineage. C'est un ajout **non cassant** au document pipeline
  (nouvelle op `transform.subPipeline`), donc compatible avec le gel du contrat 1.0 (ADR 0030) : il peut arriver en 1.1 sans rupture. Coût estimé 3 à 4 tâches,
  au-delà du budget du couloir. REV à ouvrir en clôture.
- **UX-24, import de projet QGIS** : un `.qgs` référence des sources locales (chemins, connexions PostGIS du poste) non transportables ; l'import SLD (T5)
  couvre le besoin « reprendre ma symbologie » (QGIS exporte le SLD). Post-1.0.
- **GEO-18, clients natifs Anthropic/Mistral/Ollama** : D7b retient vLLM (protocole OpenAI) ; un deuxième chemin de code par fournisseur doublerait la
  surface de test du copilote. Mistral et Ollama exposent une API compatible OpenAI ; T12 fige leurs variantes de réponse (Anthropic : non testé). À rouvrir si le banc J T14 montre un écart.
- **GEO-19, flux de jetons** : T13/T14 diffusent les étapes (le gros de la latence perçue : jusqu'à 6 allers-retours) ; le flux mot à mot exige un `chat`
  en streaming dans le client LLM et la réassemblée des `tool_calls` partiels. Post-1.0.
- **GEO-15, `delete_feature`** : outil destructif sans annulation simple pour un agent (le journal ARC-15 ne restaure pas une suppression). Ajouter si demandé.
- **GEO-15, téléchargement d'un export par MCP** : `export_collection` rend un `jobId` et un chemin REST ; un outil qui renverrait l'URL présignée exposerait
  un lien anonyme dans le contexte de l'agent. Décision à prendre avec SEC.
- **GEO-21, aides Lit** : le paquet ne porte que les types (sans dépendance). Des aides `LitElement` ajouteraient `lit` en dépendance et un build ; à faire si un
  intégrateur le demande.
- **SEC-19, glyphes** : les fonds raster `xyz:` chargent encore leurs polices depuis `demotiles.maplibre.org` (défaut `text-font` du style-spec :
  `Open Sans Regular`) ; servir des glyphes locales (plusieurs Mo) ou vérifier que la Géoplateforme sert ce jeu de polices est reporté. La requête de glyphe ne
  porte pas l'emprise consultée.
- **SEC-19, `CORE_DEFAULT_BASEMAP`** : pas de réglage du fond par défaut (D2 : francophone d'abord). Un exploitant hors de France déclare un fond partagé de tenant.
  Ajouter la variable si un exploitant le demande.
- **DATA-13, métriques dérivées (ratio), dimensions, export des datasets ArcGIS/pipeline** : post-1.0, écrit dans l'amendement A28 (T19).
- **GEO-22, écritures en masse** : `writer.collection` et l'import n'émettent pas `feature.changed` (pas de passage par `record_change`) ; documenté dans le guide webhooks.

### Hypothèses à vérifier en premier par l'implémenteur (piège n°3)

1. **Géoplateforme** : identifiants WMTS (`CADASTRALPARCELS.PARCELLAIRE_EXPRESS`, `LIMITES_ADMINISTRATIVES_EXPRESS.LATEST`), styles (`PCI vecteur`, `normal`),
   URL du style vecteur `PLAN.IGN/standard.json`, nom de la couche WFS `ADMINEXPRESS-COG-CARTO.LATEST:commune`, champ `insee_dep`, support de `CQL_FILTER`
   (T1 Step 1, T2 Step 1).
2. **État hérité de v0.3-B** : noms des champs `Settings` (`core_ows_enabled`, `core_base_url`, `core_llm_provider`, `core_llm_api_url`), `app.errors.code_for_status`,
   fixture `core_db`, renommage `geom2`→`geometry` et `raster2`→`raster_processing` (T20). Si l'un manque, arrêter et remonter au contrôleur.
3. **FastAPI/asyncio** (T13) : la tâche du tour diffusé a sa propre session (la session de requête se ferme avec la réponse) ; une
   annulation asyncio (`task.cancel()`) n'est délivrée qu'une fois, ce qui laisse le `finally` d'audit s'exécuter — prouvé par le test de
   déconnexion. **FastMCP** (T11) : un outil `structured_output=False` qui renvoie `[Image(...), str]` produit un bloc image puis un bloc
   texte (`_convert_to_content`, listes aplaties — vérifié dans le paquet installé).
4. **geopandas/pyogrio** : `to_parquet` écrit la métadonnée `geo` ; `to_file(driver="FlatGeobuf", engine="pyogrio")` disponible dans la GDAL embarquée (T6).
5. **Traefik et SSE** : le flux du copilote n'a jamais été rejoué derrière Traefik (même réserve que les notifications D7) : vérifier l'absence de mise en tampon
   au rejeu sur stack réelle (`X-Accel-Buffering: no` est posé pour nginx).
6. **Traefik et nginx** (T15, P10) : `customResponseHeaders` de Traefik remplace l'en-tête de même nom renvoyé par l'amont (motif du
   retrait de `csp-dynamic-embed@file` du routeur `shell-embed`) ; `envsubst` des gabarits et `15-local-resolvers.envsh` de l'image
   `nginx:1.29-alpine` sous `USER nginx` — prouver par `nginx -t` dans l'image construite (commande au Step 2 de T15).
7. **npm** (T17, P11) : aucune publication dans ce couloir. Si Tanguy décide de publier : disponibilité du scope `@geostudio` (sinon
   `@tlenenao/geostudio-sdk`) et secret `NPM_TOKEN` = **action du propriétaire**, dans un couloir ultérieur.
8. **Fournisseurs LLM** : URL OpenAI-compatibles de Mistral et forme des `tool_calls` d'Ollama, à relire dans la documentation officielle au moment de T12.
9. **Rôle par défaut** (v0.2.1 SEC-06 : Lecteur) : les tests MCP qui créent des collections promeuvent l'utilisateur mock en `creator` (T10).
10. **Ordre** : I et J sont fusionnés (T7, T12, T18, T20 débloquées). T17 après H T16 si H fusionne avant ; sinon en dernière tâche du
    couloir. Ordre interne : T6 avant T10 ; T10 avant T11 (`consume_rest_budget`) ; T13 avant T14. Si H ou DEPS fusionne avant K :
    rechaîner `down_revision` de 0310 et le compte de routes (G1). Toute nouvelle route est un **ajout** (aucune ligne à poser dans
    `core/api-breaking-accepted.txt` de H T3) ; si H a fusionné, vérifier que `oasdiff` reste vert à chaque régénération.

### Migrations, ADR, fichiers partagés

- Migration utilisée : **0310** (plage 0310-0319). ADR : **0033**.
- Fichiers partagés touchés : voir « Fichiers partagés » en tête du plan (liste à jour du 2026-12-08).

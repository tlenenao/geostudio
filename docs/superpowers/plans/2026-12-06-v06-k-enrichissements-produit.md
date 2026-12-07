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

## Global Constraints

- Couloir **K**, vague v0.6, **en parallèle de H, I, J**, après la fusion de v0.5 (F, G) dans `dev`.
- Base de test : `gs_v1_prod` (conteneur `gs-v1-test`, port 5433). `SCRATCH=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad` (ou le scratchpad de la session).
- Commande cœur type : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-prod`.
- Commande shell type : `cd shell && npx vitest run src/<chemin>.test.ts` ; E2E : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`.
- Migrations réservées : **0310-0319** ; utilisée : **0310** seulement. `down_revision` = tête de `dev` au démarrage de la tâche (`cd core && uv run alembic heads`).
- ADR nouveaux à partir de **0033** ; utilisé : **0033**. Ne pas réutiliser 0030/0031 (H) ni 0032 (I).
- Toute variable d'environnement passe par `app.settings.Settings` (v0.3-B T1) ; toute erreur par `ApiError(status, code, detail)` (v0.3-B T7) — utiliser `code_for_status(status)` de `app.errors` quand aucun membre d'`ErrorCode` dédié n'existe.
- Tests cœur : sur PostGIS (fixture `core_db` de v0.3-B T9, ou les fixtures des fichiers de test existants qu'on complète). Jamais de SQLite.
- Toute route/modèle modifié → régénérer OpenAPI + types TS :
  `cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json && cd ../shell && npm run gen:api-types`
  (si H T1 a changé l'incantation — export « tous flags » —, utiliser la sienne).
- Toute surface nouvelle (route REST, outil MCP, route shell) → ligne dans `docs/revue/inventaire-fonctionnalites.jsonl`. Tout outil MCP nouveau → `cd core && PYTHONPATH=. uv run python scripts/gen_mcp_catalog.py --write` (vérifier le nom exact de l'option dans le script).
- Nouvelle méthode d'`ItemClient` : **optionnelle** (`méthode?(…)`) et appelée par `client.méthode?.(…)`, sauf si v0.5-G T8 a imposé le repli unique `unsupported` : suivre alors son patron.
- Textes du shell : toujours via `t()` ; clé ajoutée dans `shell/src/i18n/domains/<d>.ts` **et** `shell/src/i18n/en/<d>.ts`.
- Docs et messages en français ; code et identifiants en anglais. Commits conventionnels en français, `git add` ciblé, terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- RAM : pytest ciblé en foreground, vitest par fichier, aucune stack Docker, aucun build d'image.

## Fichiers partagés (insertions localisées seulement)

`core/app/main.py` (T2 : un `include_router`), `docker-compose.yml` (T7), `.env.example` (T1, T7),
`deploy/helm/geostudio/values.yaml` (T7), `core/pyproject.toml` (T2 : une couche), `CHANGELOG.md` (T21),
`docs/revue/2026-09-04-backlog.md` (T21), `docs/revue/inventaire-fonctionnalites.jsonl` (T2, T5, T9-T11, T13),
`shell/src/api/types.ts` (T2, T5, T13-T15, T19), `core/app/mcp/tools/__init__.py` (T9-T11),
`scripts/check_versions.py` (T17), `.github/workflows/release.yml` (T17), `shell/package.json` (T3).
`shell/src/api/itemClient.ts` n'est **pas** touché (méthodes ajoutées dans des domaines existants).

## Dépendances vers les autres couloirs

| Couloir | Interface consommée | Tâches K concernées |
|---|---|---|
| v0.3-B (fusionné) | `get_settings()`, `ApiError`, `code_for_status`, fixture `core_db`, modules d'op renommés (T16 : `geom2`→`geometry`, `raster2`→`raster_processing`) | toutes |
| v0.4-E (fusionné) | `shell/e2e/journeys/nightly.txt`, `check-nightly-journeys.mjs` (T17) ; D8 (ETL par défaut, T8) | T3 |
| v0.5-F (fusionné) | `DataPage.tsx` (T4), parcours `journeys/j14/wow.spec.ts` (T21), surfaces copilote (T17-T19) | T2, T3, T13, T14 |
| v0.5-G (fusionné) | repli `unsupported` (T8), DTO tirés de l'OpenAPI (T9-T10) | T2, T5, T13-T15 |
| **H** (parallèle) | export OpenAPI tous flags (T1), `x-stability` (T2), `oasdiff` (T3, ADR 0030 : ajouts seulement), `sdk.d.ts` gelé (T16, ADR 0031) | **T17 attend H T16** ; toutes les routes : ajouts seulement |
| **I** (parallèle) | registre de conformité `/conformance` (T1), ADR 0032 | **T7 attend I T1** |
| **J** (parallèle) | `check_url(..., allow_internal_hosts)` + clé LLM facultative (T11), `ESSENTIAL_OPS`/`ops_catalog()` (T10), `gen_reference_docs.py` (T15) | **T12 attend J T11** ; **T18 et T20 attendent J T10** ; régénérer les références J T15 après T7, T18, T20 |

## Carte des fichiers

| Bloc | Fichiers principaux |
|---|---|
| A Référentiels français | `shell/src/map/{basemaps,referentiels}.ts`, `LayerPicker.tsx`, `core/app/ingestion/importer.py`, `core/app/referentiels/` (nouveau), `shell/src/pages/DataPage.tsx` |
| B Produit | `docs/vision/2026-12-06-feuille-de-route-v1.0.md`, `shell/e2e/journeys/personas.json`, `shell/scripts/check-persona-gates.mjs`, `shell/src/builder/grid.ts`, `shell/src/pages/AppBuilderPage.tsx`, `core/app/styles/sld_import.py`, `shell/src/map/LayersPanel.tsx` |
| C Interop | `core/app/analytics/export.py`, `core/app/features/routes.py`, `core/app/outbox/emit.py`, `core/app/history/service.py`, `docs/adr/0033-*.md` |
| D Agents/IA | `core/app/mcp/tools/{features_write,data_tools,render_map}.py`, `core/app/copilot/{llm_provider,routes}.py`, `shell/src/api/domains/apps.ts`, `shell/src/builder/copilot/CopilotChat.tsx` |
| E Sécurité | `core/alembic/versions/0310_share_link_allowed_origins.py`, `core/app/sharing/*`, `shell/src/pages/EmbedPage.tsx`, `docs/conformite/` (nouveau) |
| F SDK | `sdk/` (nouveau, hors workspace npm), `.github/workflows/release.yml` |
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
- Modify : `core/app/ingestion/importer.py:63-69`
- Create : `core/tests/test_default_basemap.py`
- Modify : `.env.example` (commentaire AUD-122, l. ~382-385)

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

Chercher les autres assertions sur l'ancien défaut : `grep -rn "demotiles.maplibre.org/style.json\|_EXTERNAL_BASEMAP_STYLE" core/app core/tests shell/src shell/e2e`
et remplacer celles qui décrivent le **défaut** d'une nouvelle carte (pas celles qui listent le fond « Clair »).
`.env.example`, commentaire AUD-122 : ajouter la ligne « Défaut des nouvelles cartes : Plan IGN (Géoplateforme, SEC-19) ; les fonds Carto et démo MapLibre restent proposés au choix. »
Les cartes existantes gardent leur fond enregistré (aucune migration de données : choix de l'auteur).

- [ ] **Step 6 : vert** — relancer les deux commandes du Step 4 : PASS.

- [ ] **Step 7 : falsification** — remettre temporairement `DEFAULT_BASEMAP = BASEMAPS[3]` : `basemaps.test.ts` doit échouer ; annuler. Retirer `externalEnabled &&` : le test souverain de `LayerPicker.test.tsx` doit échouer ; annuler.

- [ ] **Step 8 : commit**

```bash
git add shell/src/map/basemaps.ts shell/src/map/basemaps.test.ts shell/src/map/referentiels.ts shell/src/map/referentiels.test.ts \
  shell/src/map/LayerPicker.tsx shell/src/map/LayerPicker.test.tsx shell/src/i18n/domains/map.ts shell/src/i18n/en/map.ts \
  core/app/ingestion/importer.py core/tests/test_default_basemap.py .env.example
git commit -m "feat(carte): Plan IGN par défaut et référentiels cadastre/limites (SEC-19, UX-16)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 2 : communes ADMIN EXPRESS d'un département chargeables depuis l'espace Données

**Constats :** UX-16 (référentiels « d'office », partie données).

**Files :**
- Create : `core/app/referentiels/__init__.py`, `core/app/referentiels/service.py`, `core/app/referentiels/routes.py`
- Create : `core/tests/test_referentiels.py`
- Modify : `core/app/main.py` (un `include_router`, à côté de `geocoding_routes`, l. ~646)
- Modify : `core/pyproject.toml` (couche `"app.referentiels"` juste au-dessus de `"app.ingestion"`)
- Modify : `shell/src/api/types.ts` (méthode optionnelle `loadFrenchCommunes?`), `shell/src/api/domains/exportsIngestion.ts`
- Create : `shell/src/pages/ReferentielLoader.tsx`, `shell/src/pages/ReferentielLoader.test.tsx`
- Modify : `shell/src/pages/DataPage.tsx` (v0.5-F T4 : insérer `<ReferentielLoader />`), `shell/src/i18n/domains/misc.ts`, `shell/src/i18n/en/misc.ts`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Consomme : `run_import(session, *, tenant_id, created_by, filename, content, collection_title, lat_field, lon_field) -> ImportResult` (`collection_id`, `item_id`) ; `app.geocoding.egress.build_guarded_client(timeout) -> httpx.Client` (allowlist `CORE_GEOCODING_EGRESS_ALLOWLIST`, défaut `data.geopf.fr`).
- Produit : `communes_url(departement: str) -> str` ; `load_communes(session, *, tenant_id: str, user_id: str, departement: str, fetch: Callable[[str], bytes]) -> ImportResult` ;
  `POST /v1/referentiels/communes {departement}` → 201 `{collectionId, itemId}` (privilège `data.manage`, audit `referentiel.load`) ;
  `ItemClient.loadFrenchCommunes?(departement: string): Promise<{ collectionId: string; itemId: string | null }>`.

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

from app.audit.service import write_audit
from app.errors import ApiError, code_for_status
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
    with build_guarded_client(timeout=30.0) as client:
        response = client.get(url)
        response.raise_for_status()
        if len(response.content) > MAX_BYTES:
            raise ApiError(413, code_for_status(413), "référentiel trop volumineux")
        return response.content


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
        raise ApiError(422, code_for_status(422), f"code de département invalide : {departement!r}")
    content = fetch(communes_url(dep))
    try:
        features = json.loads(content).get("features") or []
    except (ValueError, AttributeError) as exc:
        raise ApiError(502, code_for_status(502), "réponse de la Géoplateforme illisible") from exc
    if not features:
        raise ApiError(404, code_for_status(404), f"aucune commune pour le département {dep}")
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

(Vérifier le chemin réel de `write_audit` : `grep -rn "^def write_audit" core/app`.)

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
from app.errors import ApiError, code_for_status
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
    except httpx.HTTPError as exc:
        raise ApiError(502, code_for_status(502), "Géoplateforme injoignable") from exc
    return ReferentielLoaded(collectionId=result.collection_id, itemId=result.item_id)
```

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
```

- [ ] **Step 5 : vert** — commande du Step 3 : PASS. Puis `cd core && uv run lint-imports` : PASS.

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
```

Run : `cd shell && npx vitest run src/pages/ReferentielLoader.test.tsx` → FAIL.

- [ ] **Step 7 : shell, implémenter** — `shell/src/api/types.ts`, dans l'interface `ItemClient` près des méthodes d'import :

```ts
  /** UX-16 : communes ADMIN EXPRESS d'un département importées en collection (+ carte). */
  loadFrenchCommunes?(departement: string): Promise<{ collectionId: string; itemId: string | null }>;
```

`shell/src/api/domains/exportsIngestion.ts`, dans l'objet de méthodes retourné :

```ts
    async loadFrenchCommunes(departement: string) {
      return request<{ collectionId: string; itemId: string | null }>(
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
import { useItemClient } from "../api/ItemClientProvider";
import { Button } from "../ui/kit/Button";
import { Input } from "../ui/kit/Input";
import { t } from "../i18n";
import "../i18n/domains/misc";

export function ReferentielLoader({ onLoaded }: { onLoaded: (itemId: string | null) => void }) {
  const client = useItemClient();
  const queryClient = useQueryClient();
  const [dep, setDep] = useState("");
  const load = useMutation({
    mutationFn: (code: string) => client.loadFrenchCommunes!(code),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      onLoaded(res.itemId);
    },
  });
  if (!client.loadFrenchCommunes) return null;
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

`shell/src/pages/DataPage.tsx` : sous les actions de l'onglet `datasets`, si l'utilisateur a `data.manage`
(même garde que l'action « Importer » de la page), insérer
`<ReferentielLoader onLoaded={(itemId) => itemId && openItem(itemId)} />` en réutilisant le `useOpenItem()` déjà consommé par la page.

`docs/revue/inventaire-fonctionnalites.jsonl` (une ligne) :

```json
{"id": "donnees-referentiels-communes-admin-express", "domaine": "Données", "fonctionnalite": "Référentiel communes ADMIN EXPRESS chargeable", "description": "Communes d'un département lues sur le WFS de la Géoplateforme IGN et importées en collection + carte depuis l'espace Données. UX-16.", "preuve": ["core/tests/test_referentiels.py", "shell/src/pages/ReferentielLoader.test.tsx"], "surfaces": {"rest": ["POST /v1/referentiels/communes"], "mcp": [], "shell": [], "autre": []}, "publiques": [], "priorite": "moyenne", "priorite_source": "manuel-couloir-k", "note_sp42": "Entrée créée par le couloir K (v0.6).", "note_sp42_date": "2026-12-06"}
```

- [ ] **Step 8 : vert** — `cd shell && npx vitest run src/pages/ReferentielLoader.test.tsx src/pages/DataPage.test.tsx` : PASS. Régénérer OpenAPI + types TS (Global Constraints).

- [ ] **Step 9 : falsification** — retirer la regex `_DEPARTEMENT` (accepter tout) : `test_invalid_departement_is_refused_before_any_request` doit échouer ; annuler.

- [ ] **Step 10 : commit**

```bash
git add core/app/referentiels core/tests/test_referentiels.py core/app/main.py core/pyproject.toml \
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
- Modify : `shell/package.json` (script `lint`), `.github/workflows/ci.yml` (la ligne `node --test …` posée par v0.4-E T17), `shell/e2e/journeys/nightly.txt` (si un persona n'y a aucun parcours)

**Interfaces :**
- Consomme : `shell/e2e/journeys/nightly.txt` (v0.4-E T17 : un chemin de spec par ligne, relatif à `shell/e2e/journeys/`).
- Produit : `personaViolations({ personas, nightly, exists }): string[]` ; `PERSONAS = ["decideur", "analyste-sig", "data-engineer", "admin-systeme", "dev-tiers", "auditeur-securite"]`.

- [ ] **Step 1 : test rouge** — `shell/scripts/check-persona-gates.test.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { test } from "node:test";
import { PERSONAS, personaViolations } from "./check-persona-gates.mjs";

const full = Object.fromEntries(
  PERSONAS.map((p) => [p, { promise: `promesse ${p}`, journeys: [`${p}/a.spec.ts`] }]),
);
const nightly = PERSONAS.map((p) => `${p}/a.spec.ts`);

test("six personas, chacun avec une promesse et un parcours nocturne existant : vert", () => {
  assert.deepEqual(personaViolations({ personas: full, nightly, exists: () => true }), []);
});

test("un persona manquant, sans promesse, ou sans parcours nocturne : rouge", () => {
  const { decideur, ...rest } = full;
  assert.match(personaViolations({ personas: rest, nightly, exists: () => true })[0], /decideur/);
  const noPromise = { ...full, decideur: { promise: "", journeys: ["decideur/a.spec.ts"] } };
  assert.match(personaViolations({ personas: noPromise, nightly, exists: () => true })[0], /promesse/);
  const notNightly = nightly.filter((n) => !n.startsWith("dev-tiers"));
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
  const root = join(dirname(fileURLToPath(import.meta.url)), "..", "e2e", "journeys");
  const personas = JSON.parse(readFileSync(join(root, "personas.json"), "utf-8"));
  const nightly = readFileSync(join(root, "nightly.txt"), "utf-8")
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"));
  const errors = personaViolations({ personas, nightly, exists: (j) => existsSync(join(root, j)) });
  for (const e of errors) console.error(e);
  process.exit(errors.length ? 1 : 0);
}
```

`shell/e2e/journeys/personas.json` (les parcours existent : `ls shell/e2e/journeys/j*/`) :

```json
{
  "decideur": {
    "promise": "J'ouvre sur mon téléphone le tableau de bord partagé par mon service et je lis des chiffres justes, sans formation.",
    "journeys": ["j14/wow.spec.ts", "j02/reader-data.spec.ts", "j12/map-touch.spec.ts"]
  },
  "analyste-sig": {
    "promise": "J'importe mon fichier, je le croise avec les référentiels IGN et je publie une carte et ses agrégats en une session.",
    "journeys": ["j03/map-ui.spec.ts", "j05/aggregate-api.spec.ts"]
  },
  "data-engineer": {
    "promise": "J'automatise une chaîne de données planifiée, testée et isolée, sans écrire de code serveur.",
    "journeys": ["j06b/run-api.spec.ts", "j07/harvest-api.spec.ts"]
  },
  "admin-systeme": {
    "promise": "J'installe l'instance de mon organisation en une commande, je la sauvegarde, la restaure et la mets à jour sans perte.",
    "journeys": ["j08/admin-ui.spec.ts", "j09b/recovery.spec.ts"]
  },
  "dev-tiers": {
    "promise": "J'intègre une app dans mon site et je pilote la plateforme par API ou par agent IA, sous les droits de l'utilisateur.",
    "journeys": ["j11/mcp-api.spec.ts", "j01/embed-share-link.spec.ts"]
  },
  "auditeur-securite": {
    "promise": "Je vérifie qui a vu et modifié quoi, que chaque partage est borné, et je trouve le dossier de conformité prêt.",
    "journeys": ["j08/compliance-usage-api.spec.ts", "j13/sharing-api.spec.ts"]
  }
}
```

Run : `cd shell && node scripts/check-persona-gates.mjs`. Pour chaque persona signalé « aucun parcours dans nightly.txt »,
ajouter à `shell/e2e/journeys/nightly.txt` le premier parcours de sa liste **qui tourne déjà vert sur stack réelle** dans
`scripts/audit/run-suite.sh` ; sinon le consigner en Écarts du rapport de tâche (la porte V13 restera rouge jusqu'à la nocturne).
Puis relancer `node scripts/check-nightly-journeys.mjs` (ratio ≥ 30 % de v0.4-E inchangé).

`shell/package.json`, script `lint` : ajouter ` && node scripts/check-persona-gates.mjs` en fin de chaîne.
`.github/workflows/ci.yml` : sur la ligne `node --test scripts/check-e2e-quarantine.test.mjs … scripts/check-nightly-journeys.test.mjs`, ajouter ` scripts/check-persona-gates.test.mjs`.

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

Remplacer « 12 portes » par « 13 portes » dans le titre du § 2 et la phrase qui suit, et ajouter la ligne :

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
- Modify : `shell/src/pages/AppBuilderPage.tsx:494-505`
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
                  <div data-testid="device-frame" style={deviceFrameStyle(breakpoint)}>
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

- [ ] **Step 3 : E2E** — `shell/e2e/app-builder.spec.ts`, ajouter un test qui réutilise la mise en place du premier test du fichier
(ouverture d'une app en édition via ses mocks) :

```ts
test("UX-15 : le palier mobile réduit le canevas à la largeur d'un téléphone", async ({ page }) => {
  // même mise en place que le premier test du fichier (installMocks + ouverture de l'app en édition)
  const frame = page.getByTestId("device-frame");
  await page.getByRole("button", { name: /mobile/i }).first().click();
  const box = await frame.boundingBox();
  expect(box!.width).toBeLessThanOrEqual(390);
});
```

(Le nom accessible vient de `appBuilder.editBreakpointAria` : vérifier le libellé réel du palier `sm` dans `shell/src/i18n/domains/*.ts` et ajuster le `name`.)

- [ ] **Step 4 : vert** — `cd shell && npx vitest run src/builder/grid.test.ts && npx playwright test e2e/app-builder.spec.ts --project=chromium` : PASS.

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
- Modify : `shell/src/map/LayersPanel.tsx:325-372` (`LayerPaintAdvancedEditor`), `shell/src/map/LayersPanel.test.tsx`
- Modify : `shell/src/i18n/domains/map.ts`, `shell/src/i18n/en/map.ts`, `docs/revue/inventaire-fonctionnalites.jsonl`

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
from app.errors import ApiError, code_for_status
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
        raise ApiError(422, code_for_status(422), str(exc)) from exc
    return SldImportResult(paint=paint, skipped=skipped)
```

- [ ] **Step 3 : vert (cœur)** — commande du Step 1 : PASS. Régénérer OpenAPI + types TS.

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
(import depuis `../api/ItemClientProvider`), un état `const [sldMessage, setSldMessage] = useState<string | null>(null);` et

```tsx
  async function importSld(file: File) {
    if (!client?.importSldPaint) return;
    try {
      const { paint, skipped } = await client.importSldPaint(
        await file.text(),
        layer.geometryKind ?? "polygon",
      );
      setDraft(JSON.stringify(paint, null, 2));
      // `symbology` l'emporte sur `paint` au rendu : on le retire pour que le style importé s'affiche.
      onChangeLayer({ ...layer, paint, symbology: undefined });
      setSldMessage(t("layersPanel.sldImported", { skipped: skipped.length }));
    } catch {
      setSldMessage(t("layersPanel.sldInvalid"));
    }
  }
```

et, dans le bloc `{open && (…)}`, sous le `textarea` :

```tsx
          {client?.importSldPaint && (
            <label className="mt-1 flex items-center gap-1 text-xs">
              {t("layersPanel.sldImport")}
              <input
                type="file"
                accept=".sld,.xml,application/xml"
                className="text-xs"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (f) void importSld(f);
                }}
              />
            </label>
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
  await userEvent.click(screen.getByRole("button", { name: /avancé/i }));
  const file = new File(["<StyledLayerDescriptor/>"], "s.sld", { type: "application/xml" });
  await userEvent.upload(screen.getByLabelText(/Importer un style SLD/), file);
  await waitFor(() => expect(onChange).toHaveBeenCalled());
  const next = onChange.mock.calls.at(-1)![0][0];
  expect(next.paint).toEqual({ "fill-color": "#00aa00" });
  expect(next.symbology).toBeUndefined();
});
```

Inventaire : ajouter `"POST /v1/styles/sld/import"` aux `surfaces.rest` de l'entrée qui porte déjà `"POST /v1/styles/sld"`
(`grep -n 'styles/sld' docs/revue/inventaire-fonctionnalites.jsonl`).

- [ ] **Step 5 : vert** — `cd shell && npx vitest run src/map/LayersPanel.test.tsx` : PASS.

- [ ] **Step 6 : falsification** — supprimer `symbology: undefined` : le test shell échoue ; annuler. Remplacer `defusedxml` par `xml.etree` : `test_hostile_or_broken_xml_is_refused` échoue ; annuler.

- [ ] **Step 7 : commit**

```bash
git add core/app/styles/sld_import.py core/app/styles/routes.py core/tests/test_sld_import.py shell/src/api/types.ts \
  shell/src/api/domains/layers.ts shell/src/map/LayersPanel.tsx shell/src/map/LayersPanel.test.tsx shell/src/i18n/domains/map.ts \
  shell/src/i18n/en/map.ts docs/revue/inventaire-fonctionnalites.jsonl core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(styles): import d'un style SLD sur une couche (UX-24)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc C — Interopérabilité

### Task 6 : export GeoParquet et FlatGeobuf

**Constats :** GEO-09.

**Files :**
- Modify : `core/app/analytics/export.py:32-46,138-215` (types de média, deux sérialiseurs, aiguillage)
- Modify : `core/app/features/routes.py:728` (`EXPORT_FORMATS_ITEMS`), `core/app/harvest/routes.py:585` (`_EXPORT_FORMATS_ITEMS`)
- Create : `core/tests/test_export_geoparquet_fgb.py`
- Modify : `shell/src/builder/widgets/ExplorerMenu.tsx:14`, `shell/src/pages/DatasetEditPage.tsx:157`, `shell/src/builder/widgets/ExplorerMenu.test.tsx`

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
```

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

    clean = json.loads(json.dumps(features, default=_json_default))  # dates/Decimal -> JSON
    return gpd.GeoDataFrame.from_features(clean, crs="EPSG:4326")


def features_to_geoparquet(features: list[dict[str, Any]]) -> bytes:
    """GEO-09 : même sérialiseur que le lac (geopandas -> métadonnée GeoParquet `geo`)."""
    buf = io.BytesIO()
    _frame(features).to_parquet(buf, index=False)
    return buf.getvalue()


def features_to_flatgeobuf(features: list[dict[str, Any]]) -> bytes:
    with tempfile.TemporaryDirectory() as scratch_dir:
        out = Path(scratch_dir) / "out.fgb"
        _frame(features).to_file(out, driver="FlatGeobuf", engine="pyogrio")
        return out.read_bytes()
```

(ajouter `import io` en tête si absent), et dans `features_to_format`, avant le `raise` final :

```python
    if format == "parquet":
        return features_to_geoparquet(features)
    if format == "fgb":
        return features_to_flatgeobuf(features)
```

`core/app/features/routes.py:728` : `EXPORT_FORMATS_ITEMS = {"csv", "xlsx", "geojson", "gpkg", "parquet", "fgb"}` ;
`core/app/harvest/routes.py:585` : même ensemble. `export_job_max` : inchangé (défaut 200 000 hors csv/geojson).
`dataexport/jobs.py` passe déjà par `features_to_format` pour tout format en mémoire autre que `gpkg` : vérifier
(`sed -n 120,135p core/app/dataexport/jobs.py`) qu'aucun ensemble de formats n'y est codé en dur.

Shell : `ExplorerMenu.tsx:14` → `const ITEMS_FORMATS_WITH_GEOMETRY = ["csv", "xlsx", "geojson", "gpkg", "parquet", "fgb"];` ;
`DatasetEditPage.tsx:157` → `hasGeometry ? ["csv", "xlsx", "geojson", "gpkg", "parquet", "fgb"] : ["csv", "xlsx"]`.
Dans `ExplorerMenu.test.tsx`, ajouter l'assertion que `parquet` et `fgb` sont proposés quand `hasGeometry` est vrai et absents sinon
(calquer le test existant de `gpkg`).

- [ ] **Step 3 : vert** — commande du Step 1 : PASS ; `cd shell && npx vitest run src/builder/widgets/ExplorerMenu.test.tsx` : PASS.

- [ ] **Step 4 : falsification** — retirer `"fgb"` de `EXPORT_FORMATS_ITEMS` : le test paramétré échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/analytics/export.py core/app/features/routes.py core/app/harvest/routes.py core/tests/test_export_geoparquet_fgb.py \
  shell/src/builder/widgets/ExplorerMenu.tsx shell/src/builder/widgets/ExplorerMenu.test.tsx shell/src/pages/DatasetEditPage.tsx
git commit -m "feat(export): GeoParquet et FlatGeobuf (GEO-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 7 : WFS, OGC API Tiles, WMS et WMTS en lecture allumés par défaut (ADR 0033)

**Constats :** GEO-11 ; tranche la question « allumage par défaut de WFS/Tiles/WMS en lecture » de la feuille de route § 6.
**Attend I T1** (registre de conformité : `/conformance` doit annoncer Tiles dès que les routes sont montées).

**Décision :** `CORE_OWS_ENABLED` et `CORE_OWS_WMS_ENABLED` passent à `true` par défaut. La publication reste
**par collection** (`owsEnabled`, défaut `false`) et la lecture passe toujours par la porte des Features (`can()`, RLS,
masquage, limites géographiques). Le raster (`CORE_RASTER_ENABLED`) reste éteint (dépend de TiTiler et d'un bucket).

**Files :**
- Modify : `core/app/settings.py` (défauts `core_ows_enabled`, `core_ows_wms_enabled`), `core/tests/test_settings.py`
- Modify : `core/app/ows/routes.py:49-52`, `core/app/ows/wms_routes.py:56-59` (docstrings)
- Modify : `docker-compose.yml:351-352`, `.env.example:331,336`, `deploy/helm/geostudio/values.yaml:86-87`
- Modify : `core/tests/test_deployability.py:735-746`, `core/tests/test_ows_wfs.py:122,299`, `core/tests/test_ows_wms.py:83`
- Create : `docs/adr/0033-standards-ogc-en-lecture-par-defaut.md` ; Modify : `docs/adr/README.md`, `docs/guides/deploiement.md`

**Interfaces :**
- Produit : `Settings().core_ows_enabled is True`, `Settings().core_ows_wms_enabled is True` sans variable posée ; compose et Helm rendent `true`.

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

`core/tests/test_deployability.py:739,746` : remplacer `== "false"` par `== "true"` et la docstring par « … valeur effective par défaut `true` (ADR 0033) ».
`core/tests/test_ows_wfs.py:122,299` et `core/tests/test_ows_wms.py:83` : `monkeypatch.delenv(…)` → `monkeypatch.setenv("CORE_OWS_ENABLED", "false")`
(resp. `CORE_OWS_WMS_ENABLED`), puisque l'absence de variable signifie désormais « allumé ».

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_settings.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/settings.py` (lignes posées par v0.3-B, `grep -n "core_ows" core/app/settings.py`) :

```python
    core_ows_enabled: bool = True       # GEO-11 / ADR 0033 : WFS 2.0 + OGC API Tiles en lecture
    core_ows_wms_enabled: bool = True   # GEO-11 / ADR 0033 : WMS 1.3.0 + WMTS 1.0.0
```

Docstrings de `is_ows_enabled` / `is_wms_enabled` : « Défaut vrai (ADR 0033) ; publication par collection (`owsEnabled`). »
`docker-compose.yml` : `CORE_OWS_ENABLED: ${CORE_OWS_ENABLED:-true}`, `CORE_OWS_WMS_ENABLED: ${CORE_OWS_WMS_ENABLED:-true}`.
`.env.example` : `CORE_OWS_ENABLED=true`, `CORE_OWS_WMS_ENABLED=true`, et dans les deux commentaires remplacer « "false" (défaut) ne monte aucune
route » par « "true" (défaut, ADR 0033) ; "false" ne monte aucune route ».
`deploy/helm/geostudio/values.yaml:86-87` : `"true"`. Vérifier par valeur (piège n°2) :
`docker compose config 2>/dev/null | grep -n "CORE_OWS"` → `"true"` sur `core`.

`docs/adr/0033-standards-ogc-en-lecture-par-defaut.md` :

```markdown
# ADR 0033 : standards OGC en lecture actifs par défaut

- Statut : acceptée (à valider par Tanguy avant le tag v0.6.0)
- Date : 2026-12-06
- Constat : GEO-11 (analyse v1.0) ; question ouverte de la feuille de route v1.0 § 6

## Contexte

WFS 2.0, OGC API Tiles, WMS 1.3.0 et WMTS 1.0.0 (ADR 0018, 0020) étaient éteints par défaut : une
instance standard n'était pas interrogeable depuis QGIS ou ArcGIS Pro sans modifier `.env`.

## Décision

1. `CORE_OWS_ENABLED=true` et `CORE_OWS_WMS_ENABLED=true` par défaut (compose, `.env.example`, Helm, `Settings`).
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

- [ ] **Step 3 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_settings.py tests/test_deployability.py tests/test_ows_wfs.py tests/test_ows_wms.py -q --basetemp=$SCRATCH/pt-prod` : PASS.
Régénérer la référence des variables (J T15) : `cd core && PYTHONPATH=. uv run python scripts/gen_reference_docs.py --write`.

- [ ] **Step 4 : falsification** — remettre `${CORE_OWS_ENABLED:-false}` dans le compose : `test_deployability.py` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/settings.py core/tests/test_settings.py core/app/ows/routes.py core/app/ows/wms_routes.py docker-compose.yml .env.example \
  deploy/helm/geostudio/values.yaml core/tests/test_deployability.py core/tests/test_ows_wfs.py core/tests/test_ows_wms.py \
  docs/adr/0033-standards-ogc-en-lecture-par-defaut.md docs/adr/README.md docs/guides/deploiement.md docs/reference/variables-environnement.md
git commit -m "feat(ows): standards OGC en lecture actifs par défaut, publication par collection (GEO-11, ADR 0033)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 8 : webhooks sortants — `item.deleted`, `item.published`, `feature.changed`, `alert.fired`

**Constats :** GEO-22.

**Files :**
- Modify : `core/app/outbox/emit.py:18-23`, `core/app/webhooks/routes.py:31`
- Modify : `core/app/configs/routes.py:536-575` (`delete_item`), `core/app/items/repository.py:786-789` (`update_item`)
- Modify : `core/app/history/service.py:46-66` (`record_change`), `core/app/alerts/jobs.py:440-447`
- Create : `core/tests/test_webhooks_events_k.py`
- Modify : `docs/guides/webhooks-signature.md` (liste des événements)

**Interfaces :**
- Produit : `EVENT_TYPES` = les 4 existants + `"item.deleted"`, `"item.published"`, `"feature.changed"`, `"alert.fired"` ;
  payloads (identifiants seulement, ADR 0027) : `item.deleted {itemId}`, `item.published {itemId, resourceType}`,
  `feature.changed {collectionId, fid, op}` (`op ∈ create|update|restore|delete`), `alert.fired {itemId, value}`.
- Limite assumée : les écritures en masse (`writer.collection`, import) ne passent pas par `record_change` et n'émettent pas `feature.changed`.

- [ ] **Step 1 : test rouge** — `core/tests/test_webhooks_events_k.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-22 : nouveaux événements de webhook, émis dans la transaction de l'écriture."""

import pytest
from sqlalchemy import select

from app.db import make_engine, make_session_factory, request_scoped_session
from app.history.service import record_change
from app.outbox.emit import EVENT_TYPES
from app.outbox.models import OutboundWebhook, OutboxEvent
from app.tenants.repository import get_or_create_default_tenant
from app.webhooks.routes import EventType

pytestmark = pytest.mark.postgis


def test_event_catalogue_is_extended_and_in_sync():
    for ev in ("item.deleted", "item.published", "feature.changed", "alert.fired"):
        assert ev in EVENT_TYPES
    assert set(EventType.__args__) == set(EVENT_TYPES)


def _hook(s, tenant_id, events):
    s.add(
        OutboundWebhook(
            id="h1", tenant_id=tenant_id, url="https://example.invalid/hook", event_types=list(events),
            enabled=True,
        )
    )
    s.flush()


def test_feature_change_emits_feature_changed(core_db):
    factory = make_session_factory(make_engine(core_db))
    with request_scoped_session(factory) as s:
        tenant = get_or_create_default_tenant(s)
        _hook(s, tenant.id, ["feature.changed"])
        record_change(
            s, tenant_id=tenant.id, collection_id="c1", fid="7", op="update",
            before={"properties": {}}, after={"properties": {}}, actor_id=None,
        )
    with factory() as s:
        ev = s.scalars(select(OutboxEvent)).one()
        assert ev.event_type == "feature.changed"
        assert {k: ev.payload[k] for k in ("collectionId", "fid", "op")} == {
            "collectionId": "c1", "fid": "7", "op": "update",
        }
```

(Les champs obligatoires d'`OutboundWebhook` sont à recopier depuis `app/outbox/models.py` — secret de signature,
horodatages — si le constructeur ci-dessus en omet.) Ajouter un test par autre événement en appelant le site d'émission :
`items_repo.update_item(..., is_published=True)` sur un item non publié → `item.published` (et **rien** si l'item l'était déjà) ;
la route `DELETE /v1/items/{id}` via le `client` de `tests/test_configs_routes.py` (`grep -n "def client" tests/test_configs_routes.py`) → `item.deleted`.
Pour `alert.fired`, compléter le test de transition existant de `tests/test_alerts_jobs.py` (`grep -n "firing" tests/test_alerts_jobs.py`)
avec un webhook abonné et l'assertion d'une ligne `alert.fired`.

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
```

`core/app/webhooks/routes.py:31` :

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

`core/app/history/service.py`, dans `record_change` après `session.flush()` :

```python
    # GEO-22 : une ligne d'outbox par webhook abonné, dans la même transaction (ADR 0027).
    emit(
        session,
        tenant_id=tenant_id,
        event_type="feature.changed",
        payload={"collectionId": collection_id, "fid": str(fid), "op": op},
    )
```

(+ `from app.outbox.emit import emit` ; `app.history` est au-dessus d'`app.outbox` dans le contrat de couches : `uv run lint-imports` le confirme.)
ponytail: un `SELECT` des webhooks par écriture d'entité ; mettre la liste en cache par tenant si l'écriture unitaire devient un goulot.

`core/app/items/repository.py`, dans `update_item` : avant `if is_published is not None:`, poser
`was_published = item.is_published`, puis après le `emit(... "item.updated" ...)` existant :

```python
    if is_published is True and not was_published:
        emit(
            session,
            tenant_id=tenant_id,
            event_type="item.published",
            payload={"itemId": item.id, "resourceType": item.resource_type},
        )
```

`core/app/configs/routes.py::delete_item`, juste après `_delete_config_and_item(...)` :

```python
    emit(session, tenant_id=user.tenant_id, event_type="item.deleted", payload={"itemId": item_id})
```

`core/app/alerts/jobs.py`, après `alerts_repo.mark_evaluated(... state=new_state, transitioned=transitioned)` (branche nominale) :

```python
            if transitioned and new_state == "firing":
                emit(
                    session,
                    tenant_id=tenant_id,
                    event_type="alert.fired",
                    payload={"itemId": item_id, "value": value},
                )
```

`docs/guides/webhooks-signature.md` : tableau « Événements » avec les 8 types et leurs champs.

- [ ] **Step 3 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_webhooks_events_k.py tests/test_webhooks_outbox.py tests/test_webhooks_routes.py tests/test_alerts_jobs.py -q --basetemp=$SCRATCH/pt-prod && uv run lint-imports` : PASS. Régénérer OpenAPI + types TS (le `Literal` est dans le schéma).

- [ ] **Step 4 : falsification** — retirer `and not was_published` : le test « déjà publié → rien » échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/outbox/emit.py core/app/webhooks/routes.py core/app/history/service.py core/app/items/repository.py \
  core/app/configs/routes.py core/app/alerts/jobs.py core/tests/test_webhooks_events_k.py core/tests/test_alerts_jobs.py \
  docs/guides/webhooks-signature.md core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(webhooks): événements item.deleted, item.published, feature.changed et alert.fired (GEO-22)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc D — Agents et IA

### Task 9 : MCP — créer et modifier des entités (`create_feature`, `update_feature`)

**Constats :** GEO-15 (écriture d'entités ; `delete_feature` reporté, cf. Écarts).

**Files :**
- Modify : `core/app/features/routes.py:1039-1135` (extraction de `insert_feature_core`), `:1170` (renommage `_replace` → `replace_feature_core`, 3 appelants)
- Create : `core/app/mcp/tools/features_write.py`, `core/tests/test_mcp_tools_features_write.py`
- Modify : `core/app/mcp/tools/__init__.py`, `core/app/mcp/tools/write_tools.py` (`DESTRUCTIVE_TOOL_NAMES` + `update_feature`), `core/tests/test_mcp_read_only_mode.py:151-166`
- Modify : `docs/guides/mcp-outils.md` (généré), `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Produit : `insert_feature_core(session, user, col, payload: dict, *, introspect, repo, rls, relations, response: Response | None = None, audit_extra: dict | None = None) -> int | str` (validation, règles de relation, insertion sous RLS, journal ARC-15, `feature_count`, audit `feature.create`) ;
  `replace_feature_core(col, fid, payload, response, if_match, user, session, introspect, repo, rls, masked, op, relations) -> None` (ex-`_replace`, signature inchangée).
- Produit (MCP) : `create_feature(collectionId: str, feature: dict) -> {"id": fid}` ; `update_feature(collectionId: str, fid: str, feature: dict) -> {"id": fid}` ; tous deux `@write_tool`, refusés en mode lecture seule.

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
            {"collectionId": cid, "fid": fid, "feature": {"type": "Feature", "properties": {"titre": "Arbre dégagé"}, "geometry": POINT}},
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
    assert "inconnu" in err


def test_write_tools_refused_in_read_only_mode(app_client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    with app_client:
        cid = _register_incidents_collection(app_client)
        err = call_tool_expecting_error(
            app_client, "create_feature", {"collectionId": cid, "feature": {"type": "Feature", "properties": {}}}
        )
    assert "lecture seule" in err
```

(Le nom de la table du journal ARC-15 : `grep -n "__tablename__" core/app/history/models.py`.)
`core/tests/test_mcp_read_only_mode.py:151` : ajouter `"create_feature"` et `"update_feature"` à l'ensemble attendu.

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
        raise HTTPException(status_code=409, detail="feature conflicts with an existing row") from exc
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

(garder la pose de l'en-tête `Location` et le `return {"id": fid}`). Si v0.3-B a converti ces `HTTPException` en `ApiError`,
recopier la forme du code fusionné. Renommer `_replace` en `replace_feature_core` (définition + 2 appels : `put_feature`, `restore_feature_version`).
Garde de non-régression : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_features_routes_write.py tests/test_collect_idempotency*.py -q --basetemp=$SCRATCH/pt-prod` : PASS
(`ls core/tests | grep -i "collect\|features_routes_write"` pour les noms exacts).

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
from app.collections.introspection_pg import introspect_table
from app.collections.sensitive import may_read_sensitive
from app.db import request_scoped_session
from app.features import repository as features_repository
from app.features.rls import rls_scope
from app.features.routes import _get_writable, insert_feature_core, replace_feature_core
from app.mcp.tools.identity import http_exception_to_value_error, resolve_actor, user_geo_limits
from app.mcp.tools.write_tools import write_tool
from app.relations.service import RelationHooks

_READ_ONLY = "Mode démo : lecture seule, écritures désactivées."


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
            try:
                col = _get_writable(session, user, collectionId)
                fid = insert_feature_core(session, user, col, feature, **_deps(session, user))
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"id": fid}

    @server.tool()
    @write_tool
    async def update_feature(ctx: Context, collectionId: str, fid: str, feature: dict) -> dict:
        """Replace one feature (full replacement, like PUT /collections/{id}/items/{fid}):
        properties absent from `feature` are set to NULL, except sensitive ones you cannot see.
        Same permissions, validation, history and audit as the REST route."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            try:
                col = _get_writable(session, user, collectionId)
                deps = _deps(session, user)
                replace_feature_core(
                    col, fid, feature, Response(), None, user, session,
                    deps["introspect"], deps["repo"], deps["rls"],
                    not may_read_sensitive(session, user, col), "update", deps["relations"],
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"id": fid}
```

`core/app/mcp/tools/__init__.py` : importer `features_write` et l'ajouter au tuple de `register_tools` après `catalog`.
`core/app/mcp/tools/write_tools.py` : `DESTRUCTIVE_TOOL_NAMES` reçoit `"update_feature"`.
Vérifier que `app.mcp` peut importer `app.relations` et `app.features` (`uv run lint-imports`).

- [ ] **Step 4 : vert** — commande du Step 1 + `tests/test_mcp_annotations.py tests/test_mcp_catalog_doc.py` : PASS après
`cd core && PYTHONPATH=. uv run python scripts/gen_mcp_catalog.py --write`.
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

**Constats :** GEO-15 (import/création de collection, export, recherche STAC).

**Files :**
- Create : `core/app/mcp/tools/data_tools.py`, `core/tests/test_mcp_tools_data.py`
- Modify : `core/app/mcp/tools/__init__.py`, `core/tests/test_mcp_read_only_mode.py`, `docs/guides/mcp-outils.md`, `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Consomme : `create_empty_collection(session, *, tenant_id, owner_id, title, columns, geometry_type, srid, introspect, apply_ddl)` ;
  `EmptyCollectionCreate` ; `app.dataexport.routes.start_export(session, *, tenant_id, collection_id, user_id, fmt, masked, query) -> str` ;
  `app.stac.routes._run_search(request, session, user, *, bbox, intersects, datetime_param, collections, ids, limit, token, introspect, repo, rls, masked)`.
- Produit (MCP) : `create_collection(title, columns=[], geometryType=None) -> {"id", "title"}` (`data.manage`) ;
  `export_collection(collectionId, format) -> {"jobId", "statusPath"}` ; `search_stac(bbox=None, collections=None, datetime=None, limit=10) -> FeatureCollection`.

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
            {"title": "Signalements", "columns": [{"name": "titre", "type": "text"}], "geometryType": "Point"},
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

    monkeypatch.setattr(dataexport_routes, "defer_export", lambda job_id, tenant_id: None)
    with app_client:
        cid = _register_incidents_collection(app_client)
        res = call_tool(app_client, "export_collection", {"collectionId": cid, "format": "geojson"})
    assert res["jobId"] and res["statusPath"].endswith(res["jobId"])


def test_search_stac_finds_the_public_collection_items(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        res = call_tool(app_client, "search_stac", {"collections": [cid], "limit": 5})
    assert res["type"] == "FeatureCollection" and len(res["features"]) == 1
```

(Champ `columns` : recopier la forme exacte d'`EmptyCollectionColumn` — `grep -n "class EmptyCollectionColumn" -A8 core/app/collections/schemas.py`.
`defer_export` est passé par défaut à `start_export` : si la valeur par défaut est liée à la définition, patcher `start_export` via le paramètre `defer` comme le fait `tests/test_dataexport*.py`.)
`core/tests/test_mcp_read_only_mode.py` : ajouter `"create_collection"` et `"export_collection"` à l'ensemble attendu.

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
from app.mcp.tools.identity import http_exception_to_value_error, resolve_actor, user_geo_limits
from app.mcp.tools.write_tools import write_tool
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.stac.routes import _run_search

_READ_ONLY = "Mode démo : lecture seule, écritures désactivées."


def register(server: FastMCP, session_factory) -> None:
    @server.tool()
    @write_tool
    async def create_collection(
        ctx: Context, title: str, columns: list[dict] | None = None, geometryType: str | None = None
    ) -> dict:
        """Create an empty collection (PostGIS table) — mirrors POST /collections/empty.
        columns: [{"name", "type"}]; geometryType: Point, LineString, Polygon (or Multi*), or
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
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            try:
                return _run_search(
                    request,
                    session,
                    user,
                    bbox=tuple(bbox) if bbox else None,
                    intersects=None,
                    datetime_param=datetime,
                    collections=collections,
                    ids=None,
                    limit=min(limit, 100),
                    token=None,
                    introspect=introspect_table,
                    repo=features_repository,
                    rls=functools.partial(rls_scope, geo_limits=user_geo_limits(session, user)),
                    masked=get_masked_for_user(user=user, session=session),
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
```

Points à vérifier dans le code fusionné : nom du champ `core_base_url` dans `Settings` ; `get_masked_for_user` appelable
directement (paramètres explicites, aucune dépendance surchargée) ; forme de retour de `_run_search` (objet sérialisable : si c'est
une `GeoJSONResponse`, renvoyer `json.loads(resp.body)`). `start_export` commit avant de déférer (comportement de la route, voulu).
`__init__.py` : importer `data_tools` et l'ajouter au tuple après `features_write`.

- [ ] **Step 3 : vert** — commande du Step 1 + `tests/test_mcp_read_only_mode.py` : PASS. `gen_mcp_catalog.py --write`, inventaire :
ajouter `"create_collection", "export_collection", "search_stac"` à `surfaces.mcp` de l'entrée `mcp-ecriture-donnees`.

- [ ] **Step 4 : falsification** — retirer `require_privilege(...)` : `test_reader_cannot_create_a_collection` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/mcp/tools/data_tools.py core/app/mcp/tools/__init__.py core/tests/test_mcp_tools_data.py core/tests/test_mcp_read_only_mode.py \
  docs/guides/mcp-outils.md docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(mcp): création de collection, export et recherche STAC pour les agents (GEO-15)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 11 : MCP — `render_map` (PNG d'une carte, boucle de vérification visuelle)

**Constats :** GEO-16.

**Files :**
- Create : `core/app/mcp/tools/render_map.py`, `core/tests/test_mcp_tools_render_map.py`
- Modify : `core/app/mcp/tools/__init__.py`, `docs/guides/mcp-outils.md`, `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Consomme : `app.ows.render.new_canvas(bbox, w, h)`, `draw_features(canvas, features, style)`, `to_png(canvas, bg) -> bytes` ;
  `style_from_symbology(symbology, kind)`, `kind_of_geometry_type(t)` ; `select_features(session, info, limit, offset, count_mode, bbox, bbox_srid, out_srid)`.
- Produit : `view_bbox_3857(center: tuple[float, float], zoom: float, width: int, height: int) -> tuple[float, float, float, float]` ;
  outil `render_map(itemId: str, width: int = 800, height: int = 600) -> Image(png)` — couches `collectionId` visibles seulement (8 au plus,
  2 000 entités par couche), fond blanc (pas de fond tiers), lecture sous `can()` + RLS + masquage.

- [ ] **Step 1 : test rouge** — `core/tests/test_mcp_tools_render_map.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-16 : rendu PNG d'une carte pour un agent multimodal."""

import base64

import pytest

from app.mcp.tools.render_map import view_bbox_3857
from tests.test_mcp_tools_create import call_tool_raw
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
```

(Signature exacte de `configs_repo.create_config` : `grep -n "^def create_config" -A8 core/app/configs/repository.py` ; recopier l'appel d'un test voisin si elle diffère.)

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_mcp_tools_render_map.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/mcp/tools/render_map.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-16 : `render_map` — PNG d'une carte (couches de collections, symbologie déclarative)
par le renderer Pillow du WMS (ADR 0020), sans fond tiers. Même lecture que l'API Features :
`can()` sur la carte et sur chaque collection, RLS, masquage, limites géographiques.
Ne dépend pas de CORE_OWS_WMS_ENABLED ni de `owsEnabled` (aucune route OGC exposée)."""

import math

from fastapi import HTTPException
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
from app.mcp.tools.identity import (
    http_exception_to_value_error,
    require_access,
    resolve_actor,
    user_geo_limits,
)
from app.ows import render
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


def register(server: FastMCP, session_factory) -> None:
    @server.tool()
    async def render_map(ctx: Context, itemId: str, width: int = 800, height: int = 600) -> Image:
        """Render a saved map item to a PNG (its collection layers with their symbology, white
        background, no third-party basemap) so you can check the result visually. Read-only."""
        width, height = max(64, min(width, 1600)), max(64, min(height, 1600))
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            require_access(session, user=user, item_id=itemId, action="read")
            cfg = configs_repo.get_config_by_item(session, itemId)
            if cfg is None or cfg.kind != "map" or cfg.config.map is None:
                raise ValueError("not a map item")
            view = cfg.config.map.view
            bbox = view_bbox_3857(tuple(view.center), view.zoom, width, height)
            canvas = render.new_canvas(bbox, width, height)
            geo_limits = user_geo_limits(session, user)
            layers = [ly for ly in cfg.config.map.layers if ly.visible and ly.collectionId]
            for layer in layers[:MAX_LAYERS]:
                try:
                    col = get_collection_for_read(session, user, layer.collectionId)
                except HTTPException as exc:
                    raise http_exception_to_value_error(exc) from exc
                info = introspect_table(session, col.table_name)
                if info.geometry_column is None:
                    continue
                masked = not may_read_sensitive(session, user, col)
                if masked:
                    info = hide_sensitive_columns(info, col.sensitive_fields)
                kind = layer.geometryKind or kind_of_geometry_type(col.geometry_type)
                with rls_scope(session, col.tenant_id, masked=masked, geo_limits=geo_limits):
                    page = select_features(
                        session, info, limit=MAX_FEATURES_PER_LAYER, offset=0, count_mode="none",
                        bbox=bbox, bbox_srid=3857, out_srid=3857,
                    )
                render.draw_features(canvas, page.features, style_from_symbology(layer.symbology, kind))
            return Image(data=render.to_png(canvas, (255, 255, 255)), format="png")
```

(Vérifier la forme attendue par `new_canvas` — emprise dans le SRID des coordonnées dessinées — en relisant `app/ows/render.py:104-135`
et `_render_locked` de `wms_routes.py`, qui passe la même emprise que celle de lecture.)
`__init__.py` : importer `render_map` (module) et l'ajouter au tuple ; ajouter `"render_map"` aux outils en lecture (rien à faire : non décoré `@write_tool`).

- [ ] **Step 3 : vert** — commande du Step 1 : PASS. `gen_mcp_catalog.py --write` ; inventaire : `"render_map"` dans `surfaces.mcp` de `mcp-ecriture-donnees`.

- [ ] **Step 4 : falsification** — remplacer `out_srid=3857` par `4326` : le point tombe hors image, l'assertion « pixel non blanc » échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/mcp/tools/render_map.py core/app/mcp/tools/__init__.py core/tests/test_mcp_tools_render_map.py docs/guides/mcp-outils.md docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(mcp): outil render_map, rendu PNG d'une carte pour les agents (GEO-16)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 12 : client LLM tolérant aux variantes OpenAI-compatibles (Mistral, Ollama, vLLM, Anthropic)

**Constats :** GEO-18. **Attend J T11** (clé facultative, point d'accès privé). Pas de client natif par fournisseur (cf. Écarts) :
on durcit l'unique client sur les variantes réelles de réponse.

**Files :**
- Modify : `core/app/copilot/llm_provider.py:116-135` (analyse de la réponse)
- Modify : `core/app/copilot/routes.py` (message assistant réinjecté : `content` à `None` quand vide)
- Create : `core/tests/test_llm_provider_compat.py`
- Modify : `docs/guides/mcp.md` (tableau « Fournisseurs testés »)

**Interfaces :**
- Produit : `parse_chat_message(message: dict) -> tuple[str, list[ToolCall]]` (accepte `arguments` en objet ou en chaîne, `id` absent, `content` liste de segments ou `null`).

- [ ] **Step 1 : test rouge** — `core/tests/test_llm_provider_compat.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-18 : formes de réponse réelles des fournisseurs « OpenAI-compatibles »."""

import json

import httpx
import pytest

from app.copilot.llm_provider import OpenAICompatibleLLMProvider, parse_chat_message

CASES = {
    "openai": {"content": None, "tool_calls": [{"id": "c1", "type": "function",
               "function": {"name": "whoami", "arguments": "{}"}}]},
    "ollama-arguments-objet": {"content": "", "tool_calls": [{"id": "c1", "function": {
               "name": "search_catalog", "arguments": {"q": "eau"}}}]},
    "mistral-sans-id": {"content": "", "tool_calls": [{"function": {"name": "whoami", "arguments": "{}"}}]},
    "segments": {"content": [{"type": "text", "text": "Bon"}, {"type": "text", "text": "jour"}]},
}


@pytest.mark.parametrize("name", CASES)
def test_parse_variants(name):
    text, calls = parse_chat_message(CASES[name])
    assert isinstance(text, str)
    for i, c in enumerate(calls):
        assert c.id and c.name and isinstance(c.arguments, dict)
    if name == "segments":
        assert text == "Bonjour"
    if name == "ollama-arguments-objet":
        assert calls[0].arguments == {"q": "eau"}


async def test_provider_handles_object_arguments_end_to_end():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": CASES["ollama-arguments-objet"]}],
                                         "usage": {"prompt_tokens": 3, "completion_tokens": 2}})

    provider = OpenAICompatibleLLMProvider(
        api_url="http://llm.test/v1/chat/completions", api_key="", model="m",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    turn = await provider.chat([{"role": "user", "content": "x"}], [])
    assert turn.tool_calls[0].arguments == {"q": "eau"} and turn.prompt_tokens == 3
```

(Si les tests asynchrones exigent un marqueur — `grep -n "asyncio_mode\|anyio" core/pyproject.toml` —, l'ajouter comme dans `tests/test_copilot_llm_provider.py`.)

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest tests/test_llm_provider_compat.py -q --basetemp=$SCRATCH/pt-prod` → FAIL (`ImportError: parse_chat_message`).

- [ ] **Step 2 : implémenter** — `core/app/copilot/llm_provider.py`, au niveau module :

```python
def parse_chat_message(message: dict[str, Any]) -> tuple[str, list[ToolCall]]:
    """GEO-18 : tolère les variantes des serveurs « compatibles » — `arguments` déjà objet
    (Ollama), `id` absent (certaines versions de Mistral), `content` en liste de segments ou null."""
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
        calls.append(ToolCall(id=tc.get("id") or f"call_{i}", name=fn["name"], arguments=args))
    return text, calls
```

et dans `chat`, remplacer le calcul de `tool_calls` et de `text` par :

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

`core/app/copilot/routes.py::_run_turn`, message assistant réinjecté : `"content": turn.text or None,` (un `content: ""` à côté de
`tool_calls` est refusé par certains serveurs compatibles).

`docs/guides/mcp.md` : section « Fournisseurs testés » — tableau `CORE_LLM_API_URL` par fournisseur (OpenAI, Mistral
`https://api.mistral.ai/v1/chat/completions`, Ollama `http://<hôte>:11434/v1/chat/completions` avec
`CORE_LLM_ALLOW_PRIVATE_ENDPOINT=true` de J T11, vLLM, Anthropic `https://api.anthropic.com/v1/chat/completions`
— couche de compatibilité OpenAI de l'éditeur), avec la mention : « formes de réponse figées par `test_llm_provider_compat.py` ;
banc réel : J T14 ». Vérifier chaque URL dans la documentation officielle du fournisseur au moment de l'écrire (piège n°3).

- [ ] **Step 3 : vert** — `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_llm_provider_compat.py tests/test_copilot_llm_provider.py tests/test_copilot_*.py -q --basetemp=$SCRATCH/pt-prod` : PASS.

- [ ] **Step 4 : falsification** — remettre `json.loads(raw or "{}")` sans test `isinstance` : le cas Ollama échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/copilot/llm_provider.py core/app/copilot/routes.py core/tests/test_llm_provider_compat.py docs/guides/mcp.md
git commit -m "fix(copilote): client LLM tolérant aux variantes Mistral, Ollama, vLLM et Anthropic (GEO-18)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 13 : copilote en flux — route SSE `POST /v1/copilot/turn/stream` (cœur)

**Constats :** GEO-19 (partie cœur : étapes visibles pendant les allers-retours ; le flux de jetons est reporté, cf. Écarts).

**Files :**
- Modify : `core/app/copilot/routes.py:269-400` (`_run_turn` : paramètre `on_step`), `:451-520` (factorisation `_execute_turn`, nouvelle route)
- Create : `core/tests/test_copilot_stream.py`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Produit : `_run_turn(..., on_step: Callable[[str], Awaitable[None]] | None = None)` appelé avec le nom de chaque outil MCP **avant** son exécution ;
  `POST /v1/copilot/turn/stream` (même corps que `/copilot/turn`) → `text/event-stream` :
  `event: step` / `data: {"tool": "<nom>"}`, puis `event: result` / `data: <CopilotTurnResponse>` **ou** `event: error` / `data: {"status": int, "detail": str}`.
  Audit `copilot.turn` identique à la route non diffusée.

- [ ] **Step 1 : test rouge** — `core/tests/test_copilot_stream.py` (harnais : celui de `tests/test_copilot_routes.py` —
`grep -n "def client\|FakeLLMProvider\|McpLoopbackSession" core/tests/test_copilot_routes.py` — dont on réutilise la fixture qui
fournit un client authentifié, un `mcpToken` valide et un fournisseur `FakeLLMProvider` scripté) :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-19 : le tour du copilote est diffusé en SSE (étapes, puis résultat)."""

import json

from app.copilot.llm_provider import LLMTurn, ToolCall


def _events(raw: str) -> list[tuple[str, dict]]:
    out = []
    for frame in raw.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in frame.splitlines() if ": " in line)
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_stream_emits_a_step_per_tool_then_the_result(copilot_client, script_llm, stub_mcp_tool):
    script_llm([
        LLMTurn(text="", tool_calls=[ToolCall(id="c1", name="whoami", arguments={})]),
        LLMTurn(text="Vous êtes alice."),
    ])
    stub_mcp_tool("whoami", '{"username": "alice"}')
    resp = copilot_client.post("/v1/copilot/turn/stream", json=copilot_client.turn_body("Qui suis-je ?"))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = _events(resp.text)
    assert events[0] == ("step", {"tool": "whoami"})
    assert events[-1][0] == "result" and events[-1][1]["reply"] == "Vous êtes alice."


def test_stream_reports_errors_as_an_event(copilot_client, script_llm):
    script_llm(None)  # fournisseur non configuré -> 503 dans la route non diffusée
    resp = copilot_client.post("/v1/copilot/turn/stream", json=copilot_client.turn_body("x"))
    kind, data = _events(resp.text)[-1]
    assert kind == "error" and data["status"] == 503
```

Les fixtures `copilot_client`, `script_llm`, `stub_mcp_tool` sont à écrire dans ce fichier en **recopiant** la mise en place de
`tests/test_copilot_routes.py` (surcharge de `get_llm_provider` par monkeypatch, `McpLoopbackSession.call_tool`/`list_tools` simulés,
`mcp_token_subject` simulé) ; ne pas inventer d'autre mécanisme.

Run : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_copilot_stream.py -q --basetemp=$SCRATCH/pt-prod` → FAIL (404).

- [ ] **Step 2 : implémenter** — `core/app/copilot/routes.py` :

1. Signature de `_run_turn` : ajouter `on_step: Callable[[str], Awaitable[None]] | None = None,` ; dans la boucle, juste avant
   `tools_called.append(tc.name)` :

```python
            if on_step is not None:
                await on_step(tc.name)
```

2. Extraire le corps de `copilot_turn` (vérification du jeton MCP → `finally` d'audit inclus) dans :

```python
async def _execute_turn(
    body: CopilotTurnRequest,
    user: User,
    session: Session,
    on_step: Callable[[str], Awaitable[None]] | None = None,
) -> CopilotTurnResponse:
    ...  # corps actuel de copilot_turn, à l'identique, en passant on_step=on_step à _run_turn
```

et réduire `copilot_turn` à `return await _execute_turn(body, user, session)`.

3. Nouvelle route :

```python
@router.post("/copilot/turn/stream", response_class=StreamingResponse)
async def copilot_turn_stream(
    body: CopilotTurnRequest,
    user: User = Depends(get_current_user),
    # Portée « request » (défaut) et non « function » : la session doit rester ouverte pendant
    # la diffusion (quota, fournisseur, audit de fin de tour).
    session: Session = Depends(get_session),
) -> StreamingResponse:
    """GEO-19 : mêmes gardes que /copilot/turn ; chaque appel d'outil est annoncé avant
    exécution (`step`), puis le résultat (`result`) ou l'erreur (`error`)."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def frame(event: str, data: object) -> str:
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    async def on_step(tool: str) -> None:
        await queue.put(frame("step", {"tool": tool}))

    async def run() -> None:
        try:
            result = await _execute_turn(body, user, session, on_step=on_step)
            await queue.put(frame("result", result.model_dump()))
        except HTTPException as exc:
            await queue.put(frame("error", {"status": exc.status_code, "detail": str(exc.detail)}))
        except Exception:
            logger.exception("copilot stream failed")
            await queue.put(frame("error", {"status": 500, "detail": "erreur interne"}))
        finally:
            await queue.put(None)

    async def events():
        task = asyncio.create_task(run())
        try:
            while (item := await queue.get()) is not None:
                yield item
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
```

(imports : `from collections.abc import Awaitable, Callable`, `from fastapi.responses import StreamingResponse` ; `asyncio`, `json`, `logger`
existent déjà dans le module — vérifier.) Vérifier la sémantique de `Depends(get_session)` sans `scope` dans la version de FastAPI
de `uv.lock` (piège n°3) : le test d'audit ci-dessous prouve que la session vit jusqu'à la fin du flux. Ajouter au test :

```python
def test_stream_writes_the_turn_audit(copilot_client, script_llm):
    script_llm([LLMTurn(text="ok")])
    copilot_client.post("/v1/copilot/turn/stream", json=copilot_client.turn_body("x"))
    assert copilot_client.audit_actions().count("copilot.turn") == 1
```

(`audit_actions()` : petite aide de la fixture qui lit `SELECT action FROM audit_log`.)

Inventaire : ajouter `"POST /v1/copilot/turn/stream"` aux `surfaces.rest` de l'entrée qui porte `"POST /v1/copilot/turn"`.

- [ ] **Step 3 : vert** — `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_copilot_stream.py tests/test_copilot_routes.py -q --basetemp=$SCRATCH/pt-prod` : PASS. Régénérer OpenAPI + types TS.

- [ ] **Step 4 : falsification** — déplacer l'appel `on_step` **après** `call_tool` : l'ordre reste vrai mais l'étape arrive trop tard ;
pour le détecter, faire lever `stub_mcp_tool` et vérifier que l'événement `step` précède bien l'`error` (ajouter cette assertion) ; annuler le déplacement.

- [ ] **Step 5 : commit**

```bash
git add core/app/copilot/routes.py core/tests/test_copilot_stream.py docs/revue/inventaire-fonctionnalites.jsonl core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(copilote): tour diffusé en SSE, étapes visibles avant la réponse (GEO-19)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 14 : copilote en flux — consommation par le shell

**Constats :** GEO-19 (partie shell).

**Files :**
- Modify : `shell/src/api/types.ts:945-958` (`copilotTurn` : 3e paramètre optionnel), `shell/src/api/domains/apps.ts:135-142`
- Modify : `shell/src/builder/copilot/CopilotChat.tsx` (`send` : étape affichée)
- Create : `shell/src/api/domains/apps.stream.test.ts` ; Modify : `shell/src/builder/copilot/CopilotChat.test.tsx`
- Modify : `shell/src/i18n/domains/automation.ts`, `shell/src/i18n/en/automation.ts`

**Interfaces :**
- Produit : `copilotTurn(itemId, payload, onStep?: (tool: string) => void): Promise<CopilotTurnResult>` — avec `onStep`, appel de
  `/copilot/turn/stream` et lecture SSE ; sans, comportement inchangé. Erreur SSE → `ApiError`-like (`Error` portant `status`).

- [ ] **Step 1 : test rouge** — `shell/src/api/domains/apps.stream.test.ts` (MSW, patron de `notifications.stream.test.ts`) :

```ts
// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { expect, test, vi } from "vitest";
import { createItemClient } from "../itemClient";
import { server } from "../../test/msw/server";

const sse = (frames: string[]) =>
  new HttpResponse(frames.join(""), { headers: { "Content-Type": "text/event-stream" } });

test("GEO-19 : les étapes arrivent avant le résultat", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse([
        'event: step\ndata: {"tool": "search_catalog"}\n\n',
        'event: result\ndata: {"reply": "Trouvé", "clientOps": []}\n\n',
      ]),
    ),
  );
  const client = createItemClient({ coreUrl: "https://core.test/v1", getToken: () => "t" });
  const onStep = vi.fn();
  const body = { message: "x", history: [], mcpToken: "m", currentConfig: {}, clientTools: [] };
  const result = await client.copilotTurn(undefined, body, onStep);
  expect(onStep).toHaveBeenCalledWith("search_catalog");
  expect(result.reply).toBe("Trouvé");
});

test("un événement error devient une erreur avec son statut", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse(['event: error\ndata: {"status": 503, "detail": "non configuré"}\n\n']),
    ),
  );
  const client = createItemClient({ coreUrl: "https://core.test/v1", getToken: () => "t" });
  const body = { message: "x", history: [], mcpToken: "m", currentConfig: {}, clientTools: [] };
  await expect(client.copilotTurn(undefined, body, vi.fn())).rejects.toMatchObject({ status: 503 });
});
```

(Recopier la valeur de `coreUrl` attendue par `createItemClient` dans `notifications.stream.test.ts`.)
Run : `cd shell && npx vitest run src/api/domains/apps.stream.test.ts` → FAIL.

- [ ] **Step 2 : implémenter** — `shell/src/api/types.ts` : ajouter à `copilotTurn` le paramètre `onStep?: (tool: string) => void,` après `payload`.
`shell/src/api/domains/apps.ts` :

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
      // GEO-19 : même corps, réponse diffusée (fetch + flux : EventSource ne sait pas faire de POST).
      const res = await base.authFetch(
        `${base.coreUrl}/copilot/turn/stream`,
        {
          method: "POST",
          headers: { Accept: "text/event-stream", "Content-Type": "application/json" },
          body: JSON.stringify({ itemId, ...payload }),
        },
        COPILOT_TURN_TIMEOUT_MS,
      );
      await ensureOk(res);
      const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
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
          const parsed = JSON.parse(data);
          if (event === "step") onStep(parsed.tool as string);
          else if (event === "result") return parsed as CopilotTurnResult;
          else if (event === "error") {
            throw Object.assign(new Error(parsed.detail as string), { status: parsed.status as number });
          }
        }
      }
      throw new Error("copilot stream ended without result");
    },
```

(`base`, `ensureOk` : vérifier qu'ils sont accessibles dans `createAppsMethods` — sinon les importer comme `notifications.ts`.)
Mettre à jour les stubs `copilotTurn(..._args: unknown[])` de `StaticItemClient.ts`/`DesktopItemClient.ts` seulement si `tsc` l'exige.

`CopilotChat.tsx` : état `const [step, setStep] = useState<string | null>(null);` ; dans `send`, passer
`(tool) => setStep(tool)` en 3e argument de `client.copilotTurn(...)` et `setStep(null)` dans le `finally` ; dans le rendu, sous le bouton :

```tsx
      {sending && step && (
        <p aria-live="polite" className="text-xs text-ink-2">
          {t("copilot.stepRunning", { tool: step })}
        </p>
      )}
```

i18n : `"copilot.stepRunning": "Outil en cours : {tool}…"` / `"copilot.stepRunning": "Running tool: {tool}…"`.
`CopilotChat.test.tsx` : le mock `copilotTurn` appelle `onStep("search_catalog")` puis résout ; vérifier que « Outil en cours : search_catalog » s'affiche pendant l'attente.

- [ ] **Step 3 : vert** — `cd shell && npx vitest run src/api/domains/apps.stream.test.ts src/builder/copilot/CopilotChat.test.tsx` : PASS ; `npx tsc --noEmit -p .` : 0 erreur.

- [ ] **Step 4 : falsification** — ignorer l'événement `step` dans la boucle : le premier test échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add shell/src/api/types.ts shell/src/api/domains/apps.ts shell/src/api/domains/apps.stream.test.ts shell/src/builder/copilot/CopilotChat.tsx \
  shell/src/builder/copilot/CopilotChat.test.tsx shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts
git commit -m "feat(copilote): étapes du tour affichées en direct dans le shell (GEO-19)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc E — Sécurité et conformité

### Task 15 : liens d'intégration à origines autorisées (migration 0310)

**Constats :** SEC-17.

**Conception :** la page `/embed/:token` est un fichier statique servi par nginx : un `frame-ancestors` **par lien** n'est pas
calculable par Traefik. Le contrôle est donc fait **par la page elle-même**, qui connaît l'origine de son parent
(`location.ancestorOrigins`, sinon `document.referrer`) et refuse de rendre quand l'origine n'est pas autorisée — fermé par défaut
si l'origine est inconnue. Un site tiers ne peut ni falsifier `ancestorOrigins` ni exécuter de code dans la page encadrée.
Liste vide = comportement actuel (intégrable partout), affiché comme tel à l'auteur.

**Files :**
- Create : `core/alembic/versions/0310_share_link_allowed_origins.py`, `core/tests/test_migration_0310_share_link_allowed_origins.py`
- Modify : `core/app/sharing/models.py:98-112`, `core/app/sharing/schemas.py:12-41`, `core/app/sharing/repository.py:270-283`, `core/app/items/routes.py:251-375`
- Modify : `core/tests/test_share_links_routes.py`
- Modify : `shell/src/pages/embed/resolveShareLink.ts`, `shell/src/pages/EmbedPage.tsx`, `shell/src/pages/EmbedPage.test.tsx`
- Create : `shell/src/pages/embed/frameOrigin.ts`, `shell/src/pages/embed/frameOrigin.test.ts`
- Modify : `shell/src/api/types.ts:481-487,994-997`, `shell/src/api/domains/items.ts:276-285`, `shell/src/api/domains/items.hooks.ts:293-301`, `shell/src/shell/ShareForm.tsx`, i18n (domaine des clés `shareForm.*`)

**Interfaces :**
- Produit : colonne `share_link.allowed_origins JSON NOT NULL DEFAULT '[]'` ; `CreateShareLinkRequest.allowedOrigins: list[str]` (≤ 10, forme `https?://hôte[:port]`, normalisée en minuscules) ;
  `ShareLinkListItem.allowedOrigins`, `ResolvedShareLink.allowedOrigins` ;
  `createShareLink(itemId, ttlDays, allowedOrigins?: string[])` ; `useCreateShareLink(itemId).mutateAsync({ ttlDays, allowedOrigins })` ;
  `frameOrigin(win: Window): string | null | undefined` (`undefined` = page non encadrée) ; `frameAllowed(allowed: string[], origin: string | null | undefined): boolean`.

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
PREVIOUS = "<tête de dev avant 0310>"  # à remplir : `uv run alembic heads` au démarrage de la tâche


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

`core/tests/test_share_links_routes.py` (fixture `client` du fichier) :

```python
def test_link_carries_its_allowed_origins_to_the_public_resolution(client):
    resp = client.post(
        f"/v1/items/{client.item_id}/share-links",
        json={"ttlDays": 1, "allowedOrigins": ["https://Mairie.example.fr", "http://intra.local:8080"]},
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    resolved = client.get(f"/v1/share-links/{token}").json()
    assert resolved["allowedOrigins"] == ["https://mairie.example.fr", "http://intra.local:8080"]
    listed = client.get(f"/v1/items/{client.item_id}/share-links").json()
    assert listed[0]["allowedOrigins"] == ["https://mairie.example.fr", "http://intra.local:8080"]


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "https://a.fr/path", "https://*.fr", "ftp://a.fr", "https://a.fr; frame-ancestors *"])
def test_malformed_origin_is_refused(client, bad):
    resp = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": [bad]})
    assert resp.status_code == 422


def test_link_without_origins_stays_embeddable_everywhere(client):
    token = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1}).json()["token"]
    assert client.get(f"/v1/share-links/{token}").json()["allowedOrigins"] == []
```

Run : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_migration_0310_share_link_allowed_origins.py tests/test_share_links_routes.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter (cœur)** — `core/alembic/versions/0310_share_link_allowed_origins.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""share_link.allowed_origins : origines autorisées à encadrer un lien (SEC-17)

Revision ID: 0310
Revises: <tête de dev avant 0310>
Create Date: 2026-12-06
"""

import sqlalchemy as sa

from alembic import op

revision = "0310"
down_revision = "<tête de dev avant 0310>"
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

(`tenant_id` et l'audit existent déjà sur `share_link` : colonne ajoutée à une table existante, aucune table nouvelle.)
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

_ORIGIN = re.compile(r"^https?://[a-z0-9.-]+(?::\d{1,5})?$")
MAX_ALLOWED_ORIGINS = 10


class CreateShareLinkRequest(BaseModel):
    ttlDays: int
    allowedOrigins: list[str] = []

    @field_validator("ttlDays")
    @classmethod
    def ttl_within_server_cap(cls, ttl_days: int) -> int:
        if ttl_days < 1 or ttl_days > _MAX_SHARE_LINK_TTL_DAYS:
            raise ValueError(f"ttlDays must be between 1 and {_MAX_SHARE_LINK_TTL_DAYS}")
        return ttl_days

    @field_validator("allowedOrigins")
    @classmethod
    def origins_are_plain_origins(cls, origins: list[str]) -> list[str]:
        """SEC-17 : origines exactes seulement (ni chemin, ni joker, ni directive)."""
        if len(origins) > MAX_ALLOWED_ORIGINS:
            raise ValueError(f"at most {MAX_ALLOWED_ORIGINS} allowed origins")
        normalized = [o.strip().lower().rstrip("/") for o in origins]
        bad = [o for o in normalized if not _ORIGIN.match(o)]
        if bad:
            raise ValueError(f"invalid origin(s): {bad}")
        return list(dict.fromkeys(normalized))
```

Ajouter `allowedOrigins: list[str] = []` à `ShareLinkListItem` et à `ResolvedShareLink`.
`core/app/sharing/repository.py::create_share_link` : paramètre `allowed_origins: list[str] | None = None` → `allowed_origins=list(allowed_origins or [])`.
`core/app/items/routes.py` : `create_share_link_route` passe `allowed_origins=body.allowedOrigins` et ajoute `"allowedOrigins": body.allowedOrigins`
au payload d'audit ; `list_share_links_route` et `resolve_share_link_route` remplissent `allowedOrigins=list(link.allowed_origins or [])`.
Vérifier le comparateur modèle↔Alembic : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_models_match_migrations.py -q --basetemp=$SCRATCH/pt-prod`
(`ls core/tests | grep -i "model.*migration\|alembic_compare"` pour le nom exact).

- [ ] **Step 3 : vert (cœur)** — commande du Step 1 : PASS. Régénérer OpenAPI + types TS.

- [ ] **Step 4 : tests rouges (shell)** — `shell/src/pages/embed/frameOrigin.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { frameAllowed, frameOrigin } from "./frameOrigin";

const win = (o: { top?: unknown; ancestors?: string[]; referrer?: string }) => {
  const self = {} as Window;
  return Object.assign(self, {
    self,
    top: o.top ?? {},
    location: { ancestorOrigins: o.ancestors } as unknown as Location,
    document: { referrer: o.referrer ?? "" } as Document,
  }) as Window;
};

test("SEC-17 : origine du parent direct, sinon referrer, sinon inconnue", () => {
  expect(frameOrigin(win({ ancestors: ["https://mairie.fr"] }))).toBe("https://mairie.fr");
  expect(frameOrigin(win({ referrer: "https://mairie.fr/page?x=1" }))).toBe("https://mairie.fr");
  expect(frameOrigin(win({}))).toBeNull();
});

test("une page ouverte directement n'est pas encadrée", () => {
  const w = win({});
  Object.assign(w, { top: w });
  expect(frameOrigin(w)).toBeUndefined();
});

test("contrôle fermé par défaut quand une liste est posée", () => {
  expect(frameAllowed([], "https://n-importe.fr")).toBe(true);
  expect(frameAllowed(["https://mairie.fr"], "https://mairie.fr")).toBe(true);
  expect(frameAllowed(["https://mairie.fr"], "https://pirate.fr")).toBe(false);
  expect(frameAllowed(["https://mairie.fr"], null)).toBe(false);
  expect(frameAllowed(["https://mairie.fr"], undefined)).toBe(true);
});
```

`shell/src/pages/EmbedPage.test.tsx` : ajouter un cas où `resolveShareLink` répond `allowedOrigins: ["https://mairie.fr"]` et où la page
est encadrée par `https://pirate.fr` (stub de `frameOrigin` via `vi.mock("./embed/frameOrigin", …)`) → le texte « n'est pas autorisé » s'affiche et
`AppRenderer` n'est pas rendu.
Run : `cd shell && npx vitest run src/pages/embed/frameOrigin.test.ts src/pages/EmbedPage.test.tsx` → FAIL.

- [ ] **Step 5 : implémenter (shell)** — `shell/src/pages/embed/frameOrigin.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// SEC-17 : la page d'intégration vérifie elle-même l'origine de son parent (un frame-ancestors
// par lien n'est pas calculable pour un fichier statique). `ancestorOrigins` (Chromium, WebKit)
// n'est pas falsifiable par le parent ; Firefox retombe sur `document.referrer`, absent si le
// parent pose `referrerpolicy="no-referrer"` : l'origine est alors inconnue et le rendu refusé.
export function frameOrigin(win: Window): string | null | undefined {
  if (win.top === win.self) return undefined;
  const ancestors = (win.location as Location & { ancestorOrigins?: ArrayLike<string> }).ancestorOrigins;
  if (ancestors && ancestors.length > 0) return ancestors[0];
  try {
    return win.document.referrer ? new URL(win.document.referrer).origin : null;
  } catch {
    return null;
  }
}

export function frameAllowed(allowed: string[], origin: string | null | undefined): boolean {
  if (allowed.length === 0 || origin === undefined) return true;
  return origin !== null && allowed.includes(origin);
}
```

`resolveShareLink.ts` : type `ResolvedShareLink` + `allowedOrigins?: string[]`.
`EmbedPage.tsx` : après le contrôle `EMBEDDABLE_RESOURCE_TYPES`, insérer :

```tsx
  if (!frameAllowed(linkQuery.data.allowedOrigins ?? [], frameOrigin(window))) {
    return (
      <p role="alert" className="p-4 text-sm text-danger">
        {t("embed.originRefused")}
      </p>
    );
  }
```

i18n : `"embed.originRefused": "Ce lien n'est pas autorisé à s'afficher sur ce site."` / `"This link is not allowed to be displayed on this site."`
(même domaine que `embed.notEmbeddable`).

Partage : `types.ts` → `ShareLinkInfo.allowedOrigins?: string[]` et `createShareLink(itemId: string, ttlDays: number, allowedOrigins?: string[])` ;
`items.ts` → corps `{ ttlDays, allowedOrigins: allowedOrigins ?? [] }` ;
`items.hooks.ts` → `mutationFn: (v: { ttlDays: number; allowedOrigins?: string[] }) => client.createShareLink(itemId, v.ttlDays, v.allowedOrigins)`.
`ShareForm.tsx` : état `const [origins, setOrigins] = useState("");`, appel `createLink.mutateAsync({ ttlDays, allowedOrigins: origins.split(/\s+/).filter(Boolean) })`,
et sous le sélecteur de durée :

```tsx
      <label className="flex flex-col gap-1 text-xs text-ink">
        {t("shareForm.allowedOriginsLabel")}
        <textarea
          className="min-h-12 rounded-md border border-control bg-surface p-2 text-xs text-ink"
          placeholder="https://www.ma-commune.fr"
          value={origins}
          onChange={(e) => setOrigins(e.target.value)}
        />
        <span className="text-ink-2">{t("shareForm.allowedOriginsHelp")}</span>
      </label>
```

i18n : `"shareForm.allowedOriginsLabel": "Sites autorisés à intégrer ce lien (un par ligne)"`,
`"shareForm.allowedOriginsHelp": "Vide : le lien peut être intégré sur n'importe quel site."` (+ anglais).
Dans `renderLink`, afficher `link.allowedOrigins?.join(", ")` quand la liste n'est pas vide. Adapter `ShareForm.test.tsx` à la nouvelle forme d'appel.
Ajouter une ligne à `SECURITY.md` (section partage) : contrôle d'origine fait par la page, limite Firefox + `no-referrer` (fermé).

- [ ] **Step 6 : vert** — `cd shell && npx vitest run src/pages/embed/frameOrigin.test.ts src/pages/EmbedPage.test.tsx src/shell/ShareForm.test.tsx` : PASS ;
`npx playwright test e2e/embed*.spec.ts --project=chromium` (`ls shell/e2e | grep -i embed`) : PASS.

- [ ] **Step 7 : falsification** — dans `frameAllowed`, renvoyer `true` quand `origin === null` : le cas « inconnue » échoue ; annuler.

- [ ] **Step 8 : commit**

```bash
git add core/alembic/versions/0310_share_link_allowed_origins.py core/tests/test_migration_0310_share_link_allowed_origins.py \
  core/app/sharing/models.py core/app/sharing/schemas.py core/app/sharing/repository.py core/app/items/routes.py core/tests/test_share_links_routes.py \
  shell/src/pages/embed/frameOrigin.ts shell/src/pages/embed/frameOrigin.test.ts shell/src/pages/embed/resolveShareLink.ts \
  shell/src/pages/EmbedPage.tsx shell/src/pages/EmbedPage.test.tsx shell/src/api/types.ts shell/src/api/domains/items.ts \
  shell/src/api/domains/items.hooks.ts shell/src/shell/ShareForm.tsx shell/src/shell/ShareForm.test.tsx shell/src/i18n SECURITY.md \
  core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(partage): origines autorisées par lien d'intégration (SEC-17, migration 0310)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 16 : kit de conformité (registre, AIPD, art. 28, homologation, flux) et transparence du copilote

**Constats :** SEC-21 (kit absent), SEC-22 (transfert possible hors UE sans mention ; **déjà vrai** : le verrou d'instance existe,
`CORE_LLM_EGRESS_ALLOWLIST` s'applique au fournisseur d'instance **et** à celui d'un tenant, refusé à l'écriture en 422 —
`copilot/admin_routes.py:95-97`. Manque : la mention dans l'UI et sa documentation comme « mode souverain »).

**Files :**
- Create : `docs/conformite/README.md`, `registre-traitements.md`, `aipd-modele.md`, `clauses-sous-traitance-art28.md`, `homologation-rgs.md`, `flux-de-donnees.md`
- Create : `core/tests/test_compliance_kit.py`
- Modify : `core/app/auth/routes.py:55-125` (`MeCapabilities.copilotProviderHost`), `core/app/copilot/governance.py` (fonction `effective_provider_host`)
- Modify : `shell/src/api/types.ts` (`MeCapabilities`), `shell/src/builder/copilot/CopilotChat.tsx`, `shell/src/builder/copilot/CopilotChat.test.tsx`, i18n `automation`
- Modify : `.env.example` (commentaire `CORE_LLM_EGRESS_ALLOWLIST` : « mode souverain »)

**Interfaces :**
- Produit : `effective_provider_host(session, tenant_id: str) -> str | None` (hôte de l'URL du fournisseur du tenant, sinon de l'instance ; `None` si copilote éteint ou fournisseur factice) ;
  `GET /v1/me` → `capabilities.copilotProviderHost: string | null`.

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
    "CORE_GEOCODING_URL",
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
    assert len(text) > 800 and "À compléter par l'exploitant" in text or name == "README.md"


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
def test_me_exposes_the_copilot_provider_host(client, monkeypatch):
    monkeypatch.setenv("CORE_LLM_PROVIDER", "openai")
    monkeypatch.setenv("CORE_LLM_API_URL", "https://api.mistral.ai/v1/chat/completions")
    caps = client.get("/v1/me").json()["capabilities"]
    assert caps["copilotProviderHost"] == "api.mistral.ai"
    monkeypatch.setenv("CORE_LLM_PROVIDER", "")
    assert client.get("/v1/me").json()["capabilities"]["copilotProviderHost"] is None
```

Run : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_compliance_kit.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : code** — `core/app/copilot/governance.py` :

```python
def effective_provider_host(session: Session, tenant_id: str) -> str | None:
    """SEC-22 : hôte auquel partent les messages du copilote pour ce tenant (affiché à l'utilisateur)."""
    from urllib.parse import urlparse

    from app.auth.dependency import is_copilot_enabled

    if not is_copilot_enabled() or get_settings_global().core_llm_provider in (None, "", "fake"):
        return None
    row = get_settings(session, tenant_id)
    url = row.api_url if row is not None and row.api_url else get_settings_global().core_llm_api_url
    return urlparse(url or "").hostname
```

(`get_settings` de ce module est la ligne de réglages du tenant ; importer `from app.settings import get_settings as get_settings_global`
et vérifier les noms de champs `core_llm_provider`/`core_llm_api_url` posés par v0.3-B T2. Si `app.copilot` ne peut pas être importé par
`app.auth` — `uv run lint-imports` —, calculer l'hôte dans `get_me` via une injection, comme `get_export_job_starter`.)
`core/app/auth/routes.py` : `MeCapabilities.copilotProviderHost: str | None = None` et, dans `get_me`,
`copilotProviderHost=effective_provider_host(session, user.tenant_id),`.

Shell : `types.ts` → `copilotProviderHost?: string | null;` dans `MeCapabilities` ; `CopilotChat.tsx` : `const host = useMe().data?.capabilities.copilotProviderHost;`
(hook `useMe` de `../../api/hooks`) et, en tête du rendu :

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

- [ ] **Step 4 : vert** — commande du Step 1 + le test de `/me` : PASS ; `cd shell && npx vitest run src/builder/copilot/CopilotChat.test.tsx` : PASS. Régénérer OpenAPI + types TS.

- [ ] **Step 5 : falsification** — retirer la ligne `CORE_ROUTING_URL` de `flux-de-donnees.md` : le test paramétré échoue ; annuler.

- [ ] **Step 6 : commit**

```bash
git add docs/conformite core/tests/test_compliance_kit.py core/app/copilot/governance.py core/app/auth/routes.py core/tests/test_auth_me_capabilities.py \
  shell/src/api/types.ts shell/src/builder/copilot/CopilotChat.tsx shell/src/builder/copilot/CopilotChat.test.tsx \
  shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts .env.example core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "docs(conformité): kit RGPD/RGS et mention du fournisseur du copilote (SEC-21, SEC-22)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc F — SDK distribué

### Task 17 : paquet npm `@geostudio/sdk` (types du contrat DOM v1), publié au tag

**Constats :** GEO-21. **Attend H T16** (contrat DOM v1 gelé dans `examples/external-widget/sdk.d.ts`, ADR 0031).
**Hors workspace npm** (piège n°13) : `sdk/` est un dossier autonome, sans dépendance, qui recopie le fichier gelé au `prepack`.

**Files :**
- Create : `sdk/package.json`, `sdk/README.md`, `sdk/build.mjs`, `sdk/build.test.mjs`, `sdk/.gitignore`
- Modify : `scripts/check_versions.py` (source `sdk/package.json`), `.github/workflows/release.yml` (job `publish-sdk`), `.github/workflows/ci.yml` (`node --test sdk/build.test.mjs`)
- Create : `core/tests/test_sdk_package.py`

**Interfaces :**
- Produit : paquet `@geostudio/sdk@<version du dépôt>` = `index.d.ts` (copie exacte de `examples/external-widget/sdk.d.ts`) + `README.md` ;
  job `publish-sdk` (`npm publish --provenance --access public`, secret `NPM_TOKEN`, après `verify-published`).

- [ ] **Step 1 : tests rouges** — `sdk/build.test.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { build } from "./build.mjs";

test("GEO-21 : le paquet porte exactement le contrat DOM gelé", () => {
  build();
  const shipped = readFileSync(new URL("./index.d.ts", import.meta.url), "utf-8");
  const frozen = readFileSync(new URL("../examples/external-widget/sdk.d.ts", import.meta.url), "utf-8");
  assert.equal(shipped, frozen);
  assert.match(shipped, /export interface GeoStudioWidgetElement/);
});

test("version alignée sur le dépôt (V3)", () => {
  const sdk = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf-8"));
  const shell = JSON.parse(readFileSync(new URL("../shell/package.json", import.meta.url), "utf-8"));
  assert.equal(sdk.version, shell.version);
  assert.deepEqual(sdk.files, ["index.d.ts", "README.md"]);
  assert.equal(sdk.license, "Apache-2.0");
});
```

`core/tests/test_sdk_package.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-21 : le SDK est publié au tag, avec provenance, après les images."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_release_publishes_the_sdk_with_provenance():
    jobs = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())["jobs"]
    job = jobs["publish-sdk"]
    assert "verify-published" in job["needs"]
    assert job["permissions"]["id-token"] == "write"
    runs = " ".join(str(s.get("run", "")) for s in job["steps"])
    assert "npm publish --provenance --access public" in runs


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
  "scripts": { "prepack": "node build.mjs" },
  "publishConfig": { "access": "public" }
}
```

`sdk/build.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
// GEO-21 : une seule source de vérité, le contrat gelé par H (ADR 0031) ; le paquet en est une copie.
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

`sdk/.gitignore` : `index.d.ts`. `sdk/README.md` : installation (`npm i -D @geostudio/sdk`), exemple
`import type { GeoStudioWidgetElement } from "@geostudio/sdk";`, lien vers le guide SDK et l'ADR 0031, politique de version (= version de GeoStudio, contrat v1 additif).

`scripts/check_versions.py::collect`, ajouter :

```python
        "sdk/package.json": json.loads((root / "sdk/package.json").read_text())["version"],
```

`.github/workflows/release.yml`, nouveau job (recopier les SHA d'`actions/checkout` et `actions/setup-node` déjà épinglés dans ce fichier ou dans `ci.yml`) :

```yaml
  publish-sdk:
    needs: [verify-tag, verify-published]
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      contents: read
      id-token: write   # provenance npm
    steps:
      - uses: actions/checkout@<sha épinglé>
      - uses: actions/setup-node@<sha épinglé>
        with:
          node-version: 22
          registry-url: https://registry.npmjs.org
      - run: npm publish --provenance --access public
        working-directory: sdk
        env:
          NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}
```

`.github/workflows/ci.yml` : ajouter `node --test sdk/build.test.mjs` à côté de la ligne `node --test` du shell (depuis la racine).

- [ ] **Step 3 : vert** — `node --test sdk/build.test.mjs && python3 scripts/check_versions.py && actionlint .github/workflows/release.yml .github/workflows/ci.yml && (cd core && uv run pytest tests/test_sdk_package.py -q --basetemp=$SCRATCH/pt-prod)` : PASS. `cd sdk && npm pack --dry-run` liste exactement `index.d.ts`, `README.md`, `package.json`.

- [ ] **Step 4 : falsification** — passer `sdk/package.json` en `0.0.1` : `check_versions.py` et `build.test.mjs` échouent ; annuler.

- [ ] **Step 5 : commit**

```bash
git add sdk scripts/check_versions.py .github/workflows/release.yml .github/workflows/ci.yml core/tests/test_sdk_package.py
git commit -m "feat(sdk): paquet npm @geostudio/sdk publié au tag avec provenance (GEO-21)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc G — Données et ETL

### Task 18 : `transform.assert` — tests de qualité sur la sortie d'un run

**Constats :** DATA-12. **Attend J T10** (`ESSENTIAL_OPS`, porte « 0 expérimentale » : l'op naît non expérimentale).

**Files :**
- Modify : `core/app/pipelines/ops/quality.py` (paramètres, exécution, contrat)
- Modify : `core/tests/test_pipeline_ops_quality.py`
- Modify : `docs/reference/operations-pipeline.md` (régénéré par J T15), FME : rien (op GeoStudio, pas de ligne FME)

**Interfaces :**
- Produit : op `transform.assert` (transform, entrée unique, `execute`) ; paramètres `TransformAssertParams` :
  `notNull: list[str] = []`, `unique: list[str] = []`, `minRows: int | None`, `maxRows: int | None`, `freshness: {column: str, maxAgeHours: float} | None`.
  Sortie = l'entrée inchangée ; tout contrôle en échec lève `PipelineRuntimeError` qui nomme le contrôle et le nombre de lignes fautives (le run échoue).

- [ ] **Step 1 : test rouge** — `core/tests/test_pipeline_ops_quality.py`, ajouter :

```python
def test_assert_passes_rows_through(conn):
    conn.execute("CREATE TABLE src AS SELECT * FROM (VALUES (1, 'a'), (2, 'b')) t(id, nom)")
    quality.execute_assert(
        conn, input_view="src", view_name="out",
        params={"notNull": ["nom"], "unique": ["id"], "minRows": 1, "maxRows": 10},
    )
    assert conn.execute("SELECT count(*) FROM out").fetchone()[0] == 2


@pytest.mark.parametrize(
    "params, message",
    [
        ({"notNull": ["nom"]}, "notNull(nom) : 1 ligne"),
        ({"unique": ["id"]}, "unique(id) : 1 valeur"),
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


def test_assert_is_registered_and_not_experimental():
    assert "transform.assert" in OPERATIONS and not OPERATIONS["transform.assert"].experimental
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

    notNull: list[str] = []
    unique: list[str] = []
    minRows: int | None = Field(default=None, ge=0)
    maxRows: int | None = Field(default=None, ge=0)
    freshness: AssertFreshness | None = None


def execute_assert(conn, *, input_view: str, view_name: str, params: dict) -> None:
    p = TransformAssertParams.model_validate(params)
    have = _columns(conn, input_view)
    wanted = [*p.notNull, *p.unique, *([p.freshness.column] if p.freshness else [])]
    missing = [c for c in wanted if c not in have]
    if missing:
        raise PipelineRuntimeError(f"transform.assert: colonne(s) introuvable(s) : {missing}")
    src = _qi(input_view)
    failures: list[str] = []
    for col in p.notNull:
        n = conn.execute(f"SELECT count(*) FROM {src} WHERE {_qi(col)} IS NULL").fetchone()[0]
        if n:
            failures.append(f"notNull({col}) : {n} ligne(s)")
    for col in p.unique:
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

(+ `Field` est déjà importé.) Dans `CONTRACTS.extend([...])`, ajouter `_c("assert", TransformAssertParams, execute=execute_assert),`.
`maxAgeHours` fractionnaire est tronqué à l'heure : documenté dans la docstring si l'implémenteur garde `int`, ou utiliser `to_seconds`.
Régénérer la référence des op : `cd core && PYTHONPATH=. uv run python scripts/gen_reference_docs.py --write`.
Si J T10 impose qu'une op nouvelle soit classée (essentielle ou non), **ne pas** l'ajouter à `ESSENTIAL_OPS` (18 op fixées par J) — la palette la trouve par recherche.

- [ ] **Step 3 : vert** — commande du Step 1 + `tests/test_pipeline_ops_contracts.py tests/test_reference_docs.py` : PASS.

- [ ] **Step 4 : falsification** — retirer `WHERE {_qi(col)} IS NOT NULL` du contrôle `unique` : écrire un cas avec deux `NULL` (doit passer), constater l'échec ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/pipelines/ops/quality.py core/tests/test_pipeline_ops_quality.py docs/reference/operations-pipeline.md
git commit -m "feat(pipelines): op transform.assert, tests de qualité sur la sortie d'un run (DATA-12)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 19 : filtre de dataset appliqué partout où ses métriques le sont ; amendement explicite d'A28

**Constats :** DATA-13 (partie filtre ; dimensions et métriques dérivées reportées, cf. Écarts).

**Files :**
- Modify : `core/app/configs/schemas.py:283-312` (`DatasetPayload.filters`), `core/app/analytics/aggregate.py:290` (`apply_dataset`)
- Modify : `core/app/alerts/jobs.py:165`, `core/app/mcp/tools/analytics.py:107`, `core/app/harvest/routes.py:96`
- Create : `core/tests/test_dataset_filters.py`
- Modify : `shell/src/api/types.ts` (`DatasetPayload.filters?`), `shell/src/lib/datasetMetrics.ts`, `shell/src/lib/datasetMetrics.test.ts`, `shell/src/api/domains/datasets.ts:159,175-184`
- Modify : `shell/src/pages/DatasetEditPage.tsx` (éditeur « champ=valeur »), i18n `misc`
- Modify : `docs/vision/2026-07-04-feuille-de-route-geostudio.md` (§ 8, ligne A28), `docs/vision/2026-12-06-feuille-de-route-v1.0.md` (§ 6 : A28 tranché)

**Interfaces :**
- Produit : `DatasetPayload.filters: dict[str, str]` (≤ 20 clés, même grammaire que `AggregateRequestBody.filters` : `champ`, `champ__in`, `__ne`, `__contains`, bornes) ;
  `apply_dataset(request: AggregateRequestBody, dataset) -> AggregateRequestBody` = `resolve_metrics` puis fusion des filtres (**le filtre du dataset l'emporte** sur celui de la requête pour une même clé) ;
  shell `applyDatasetFilters(query, filters): Record<string, unknown>`.

- [ ] **Step 1 : test rouge** — `core/tests/test_dataset_filters.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-13 : un dataset porte un filtre gouverné, appliqué avec ses métriques."""

import pytest
from pydantic import ValidationError

from app.analytics.aggregate import AggregateMeasure, AggregateRequestBody, apply_dataset
from app.configs.schemas import DatasetPayload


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


def test_no_filter_keeps_the_request():
    req = AggregateRequestBody(filters={"zone": "A"})
    assert apply_dataset(req, _ds()).filters == {"zone": "A"}
```

Run : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_dataset_filters.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/configs/schemas.py`, `DatasetPayload` (après `metrics`) :

```python
    # DATA-13 (A28 amendé 2026-12-06) : filtre gouverné du dataset, même grammaire que
    # AggregateRequestBody.filters ; appliqué partout où ses métriques le sont.
    filters: dict[str, str] = Field(default_factory=dict)

    @field_validator("filters")
    @classmethod
    def _check_filters(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > MAX_DATASET_FILTERS:
            raise ValueError(f"at most {MAX_DATASET_FILTERS} filters")
        return v
```

(+ `MAX_DATASET_FILTERS = 20` à côté de `MAX_DATASET_METRICS`.)
`core/app/analytics/aggregate.py`, après `resolve_metrics` :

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

Remplacer `resolve_metrics(payload.query, dataset.metrics)` (alerts), `resolve_metrics(query, payload.metrics)` (MCP) et
`resolve_metrics(body, dataset.metrics if dataset else {})` (harvest) par `apply_dataset(<requête>, <dataset ou payload>)`
(pour harvest : `apply_dataset(body, dataset) if dataset else body`). Relire chaque site : la variable qui porte le `DatasetPayload`.

Shell : `types.ts` → `filters?: Record<string, string>;` dans le type du payload de dataset ; `lib/datasetMetrics.ts` :

```ts
// DATA-13 : filtre gouverné du dataset, prioritaire sur celui de la source (même règle que le cœur).
export function applyDatasetFilters(
  query: Record<string, unknown>,
  filters: Record<string, string> | undefined,
): Record<string, unknown> {
  return filters && Object.keys(filters).length > 0 ? { ...query, ...filters } : query;
}
```

`datasets.ts` : aux deux appels `resolveMetricMeasures(source.query, …)` / `resolveMetricMeasures(resolved.query, …)`, envelopper
`applyDatasetFilters(<query>, cachedDataset?.filters)` **avant** `resolveMetricMeasures`, et pour la lecture d'entités (`resolved` non statistique)
poser `resolved = { ...resolved, query: applyDatasetFilters(resolved.query, cachedDataset?.filters) }`.
`datasetMetrics.test.ts` : `applyDatasetFilters({ zone: "A", statut: "clos" }, { statut: "ouvert" })` → `{ zone: "A", statut: "ouvert" }`.
`DatasetEditPage.tsx` : un `textarea` « Filtre du dataset (une condition `champ=valeur` par ligne) » qui sérialise en `filters`
(lignes sans `=` ignorées), libellés i18n `datasetEdit.filtersLabel` / `datasetEdit.filtersHelp` (+ anglais).

Documents : ligne A28 de `docs/vision/2026-07-04-feuille-de-route-geostudio.md` § 8 — ajouter
« **Amendé 2026-12-06 (DATA-13)** : en 1.0, un dataset = source + filtre gouverné + métriques nommées (agrégats simples, sans CEL libre) ;
métriques dérivées (ratio), dimensions et datasets alimentés par pipeline exportables : post-1.0. » ;
feuille de route v1.0 § 6, phrase « Restent à trancher » : retirer « A28 (modèle dataset) » et ajouter « A28 amendé (DATA-13, couloir K) ».

- [ ] **Step 3 : vert** — `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_dataset_filters.py tests/test_dataset_metrics*.py tests/test_alerts_jobs.py tests/test_mcp_tools_analytics*.py -q --basetemp=$SCRATCH/pt-prod` ;
`cd shell && npx vitest run src/lib/datasetMetrics.test.ts src/api/domains/datasets.hooks.test.tsx src/pages/DatasetEditPage.test.tsx` : PASS. Régénérer OpenAPI + types TS.

- [ ] **Step 4 : falsification** — inverser la fusion (`{**filters, **request.filters}`) : `test_dataset_filter_is_merged_and_wins` échoue ; annuler.

- [ ] **Step 5 : commit**

```bash
git add core/app/configs/schemas.py core/app/analytics/aggregate.py core/app/alerts/jobs.py core/app/mcp/tools/analytics.py core/app/harvest/routes.py \
  core/tests/test_dataset_filters.py shell/src/api/types.ts shell/src/lib/datasetMetrics.ts shell/src/lib/datasetMetrics.test.ts \
  shell/src/api/domains/datasets.ts shell/src/pages/DatasetEditPage.tsx shell/src/i18n/domains/misc.ts shell/src/i18n/en/misc.ts \
  docs/vision/2026-07-04-feuille-de-route-geostudio.md docs/vision/2026-12-06-feuille-de-route-v1.0.md core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(analytique): filtre gouverné du dataset, A28 amendé (DATA-13)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 20 : plafonds des op visibles dans le catalogue et l'inspecteur de nœud

**Constats :** DATA-15. **Attend J T10** (même fonction `ops_catalog()`).

**Files :**
- Modify : `core/app/pipelines/ops/contracts.py` (`op_limits()`, clé `limits` dans `ops_catalog()`)
- Create : `core/tests/test_pipeline_op_limits.py`
- Modify : `shell/src/api/types.ts:1915-1925` (`PipelineOpEntry.limits?`), `shell/src/builder/pipeline/PipelineNodeInspector.tsx:363-400`, `shell/src/builder/pipeline/PipelineNodeInspector.test.tsx`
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
    python_ops = [op for op, c in OPERATIONS.items() if c.execute and c.execute.__module__.endswith(".execute")]
    assert python_ops and all(limits[op]["maxRows"] == 1_000_000 for op in python_ops)


def test_catalogue_carries_limits_only_when_present():
    catalog = ops_catalog()
    for op, entry in catalog.items():
        assert ("limits" in entry) == (op in op_limits())
    assert contracts  # module importé une fois (cycle d'import éventuel détecté ici)
```

(Vérifier `zonal.MAX_POLYGONS`, `MAX_ADDRESSES` dans le code fusionné : si J ou v0.3-B les a changés, aligner l'assertion sur la constante, pas sur un littéral.)
Run : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_pipeline_op_limits.py -q --basetemp=$SCRATCH/pt-prod` → FAIL.

- [ ] **Step 2 : implémenter** — `core/app/pipelines/ops/contracts.py`, avant `ops_catalog` :

```python
def op_limits() -> dict[str, dict[str, float]]:
    """DATA-15 : bornes d'exécution par op, lues sur les constantes des modules (jamais recopiées)."""
    from app.pipelines.ops import execute as py_exec
    from app.pipelines.ops import filtering, geocode
    from app.pipelines.ops import geometry as geom  # ex-geom2 (v0.3-B T16)
    from app.pipelines.ops import raster_processing as rproc  # ex-raster2 (v0.3-B T16)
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
    for c in rproc.CONTRACTS:
        out[c.op] = {"maxPixels": rproc.MAX_PIXELS, "timeoutSeconds": rproc.MAX_SECONDS}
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

(calculer `limits` une fois en tête de fonction.) Si `transform.route`/`transform.isochrone` existent toujours après J, ajouter
`{"maxRows": routing.MAX_ROWS}` pour chacun. Vérifier qu'aucun import circulaire n'apparaît (imports locaux à la fonction : voulu).

Shell : `types.ts`, `PipelineOpEntry` → `limits?: Record<string, number>;`. `PipelineNodeInspector.tsx`, avant `{unmatchedErrors.map(…)}` :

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

(`formatNumber` : la fonction de `shell/src/lib/format` imposée par la règle ESLint de locale — `grep -n "export function format" shell/src/lib/format.ts`.)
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

- [ ] **Step 3 : vert** — commande du Step 1 + `tests/test_pipeline_ops_contracts.py` ; `cd shell && npx vitest run src/builder/pipeline/PipelineNodeInspector.test.tsx` : PASS.
Régénérer la référence des op (J T15) si elle affiche le catalogue.

- [ ] **Step 4 : falsification** — supprimer la boucle `geom.CONTRACTS` : `test_catalogue_carries_limits_only_when_present` reste vert mais un test ajouté
`assert op_limits()["transform.clip"]["maxFeatures"]` (op de `geometry` : vérifier un nom réel) échoue ; garder ce test, annuler la suppression.

- [ ] **Step 5 : commit**

```bash
git add core/app/pipelines/ops/contracts.py core/tests/test_pipeline_op_limits.py shell/src/api/types.ts \
  shell/src/builder/pipeline/PipelineNodeInspector.tsx shell/src/builder/pipeline/PipelineNodeInspector.test.tsx \
  shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts docs/reference/operations-pipeline.md
git commit -m "feat(pipelines): plafonds d'exécution visibles avant le run (DATA-15)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 21 : revue de clôture du couloir K

**Files :**
- Modify : `CHANGELOG.md` (section `[Unreleased]`), `docs/revue/2026-09-04-backlog.md`, `docs/superpowers/plans/_v1-constats-non-planifies.md` (colonne d'état, ou note en tête)

- [ ] **Step 1 : portes de qualité (fichiers touchés seulement)**

```bash
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py app/settings.py app/error_codes.py
uv run lint-imports
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_prod uv run pytest \
  tests/test_default_basemap.py tests/test_referentiels.py tests/test_sld_import.py tests/test_export_geoparquet_fgb.py \
  tests/test_settings.py tests/test_deployability.py tests/test_ows_wfs.py tests/test_ows_wms.py tests/test_webhooks_events_k.py \
  tests/test_mcp_tools_features_write.py tests/test_mcp_tools_data.py tests/test_mcp_tools_render_map.py tests/test_mcp_read_only_mode.py \
  tests/test_llm_provider_compat.py tests/test_copilot_stream.py tests/test_copilot_routes.py tests/test_share_links_routes.py \
  tests/test_migration_0310_share_link_allowed_origins.py tests/test_compliance_kit.py tests/test_sdk_package.py \
  tests/test_pipeline_ops_quality.py tests/test_dataset_filters.py tests/test_pipeline_op_limits.py tests/test_mcp_catalog_doc.py \
  tests/test_feature_inventory.py tests/test_reference_docs.py -q --basetemp=$SCRATCH/pt-prod
cd ../shell
npm run lint && npm run format:check && npx tsc --noEmit -p .
npx vitest run src/map src/pages/ReferentielLoader.test.tsx src/pages/EmbedPage.test.tsx src/pages/embed src/builder/grid.test.ts \
  src/builder/widgets/ExplorerMenu.test.tsx src/api/domains/apps.stream.test.ts src/builder/copilot src/shell/ShareForm.test.tsx \
  src/lib/datasetMetrics.test.ts src/builder/pipeline/PipelineNodeInspector.test.tsx
npx playwright test e2e/app-builder.spec.ts e2e/a11y-audit.spec.ts --project=chromium
node --test scripts/check-persona-gates.test.mjs ../sdk/build.test.mjs
cd .. && python3 scripts/check_versions.py && actionlint .github/workflows/*.yml
```

Attendu : tout vert. Rejouer en isolation tout échec avant de se l'imputer (pièges SP-49 et intermittents listés dans `CLAUDE.md`).

- [ ] **Step 2 : jumelles (piège n°14)** — vérifier et consigner dans le rapport :
  `feature.changed` émis aussi par `restore_feature_version` et `remove_feature` (passent par `record_change`) ;
  `allowedOrigins` présent dans l'export RGPD des liens si `compliance` les sérialise (`grep -rn "share_link" core/app/compliance`) ;
  `parquet`/`fgb` acceptés par l'export de moissonnage **et** par l'export de collection ; `copilotProviderHost` cohérent avec un fournisseur de tenant.

- [ ] **Step 3 : CHANGELOG** — section `[Unreleased]`, sous « Added » / « Changed » / « Security » :
  - Added : référentiels IGN (cadastre, limites, Plan IGN vecteur), communes ADMIN EXPRESS chargeables (UX-16) ; import SLD (UX-24) ; export GeoParquet/FlatGeobuf (GEO-09) ;
    webhooks `item.deleted`/`item.published`/`feature.changed`/`alert.fired` (GEO-22) ; outils MCP `create_feature`, `update_feature`, `create_collection`,
    `export_collection`, `search_stac`, `render_map` (GEO-15/16) ; copilote en flux `POST /v1/copilot/turn/stream` (GEO-19) ; paquet `@geostudio/sdk` (GEO-21) ;
    op `transform.assert` (DATA-12) ; filtre de dataset (DATA-13) ; plafonds d'op dans le catalogue (DATA-15) ; aperçu téléphone/tablette du builder (UX-15) ; kit de conformité (SEC-21).
  - Changed : **fond par défaut des nouvelles cartes = Plan IGN** (SEC-19) ; **WFS/Tiles/WMS/WMTS actifs par défaut**, publication par collection (GEO-11, ADR 0033).
  - Security : origines autorisées par lien d'intégration (SEC-17) ; mention du fournisseur du copilote (SEC-22).

- [ ] **Step 4 : backlog et suivi** — `docs/revue/2026-09-04-backlog.md` : une entrée `REV-nnn` par report de la section Écarts (DATA-20, import de projet QGIS,
client LLM natif, flux de jetons, `delete_feature`, glyphes locales, dimensions/ratio de dataset), avec le constat d'origine.
`_v1-constats-non-planifies.md` : note en tête « Couloir K (2026-12-06) : UX-15/16/19/20/24, GEO-09/11/15/16/18/19/21/22, SEC-17/19/21/22, DATA-12/13/15 planifiés ;
SEC-18, DATA-14, GEO-28 déjà couverts ; DATA-20 reporté » (fichier non commité du contrôleur : ne modifier que si le contrôleur le demande).
Aucun récit dans `CLAUDE.md` § Livré (le contrôleur pose la ligne). Bilan de fonctionnalités : régénéré par le contrôleur à la fusion (X7).

- [ ] **Step 5 : commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md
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
  surface de test du copilote. Anthropic et Mistral exposent une API compatible OpenAI ; T12 fige leurs variantes. À rouvrir si le banc J T14 montre un écart.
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
3. **FastAPI** : `Depends(get_session)` sans `scope` garde la session ouverte pendant un `StreamingResponse` (T13, prouvé par le test d'audit) ;
   **FastMCP** : un outil qui renvoie `Image(data=…, format="png")` produit un bloc `{"type": "image", "mimeType": "image/png"}` (T11).
4. **geopandas/pyogrio** : `to_parquet` écrit la métadonnée `geo` ; `to_file(driver="FlatGeobuf", engine="pyogrio")` disponible dans la GDAL embarquée (T6).
5. **Traefik et SSE** : le flux du copilote n'a jamais été rejoué derrière Traefik (même réserve que les notifications D7) : vérifier l'absence de mise en tampon
   au rejeu sur stack réelle (`X-Accel-Buffering: no` est posé pour nginx).
6. **Navigateurs** : `location.ancestorOrigins` absent de Firefox ; le repli `document.referrer` échoue fermé avec `referrerpolicy="no-referrer"` (T15, écrit dans `SECURITY.md`).
7. **npm** : disponibilité du scope `@geostudio` (sinon `@tlenenao/geostudio-sdk`, et corriger T17) ; création du secret `NPM_TOKEN` = **action du propriétaire**.
8. **Fournisseurs LLM** : URL OpenAI-compatibles d'Anthropic et de Mistral, forme des `tool_calls` d'Ollama, à relire dans la documentation officielle au moment de T12.
9. **Rôle par défaut** (v0.2.1 SEC-06 : Lecteur) : les tests MCP qui créent des collections promeuvent l'utilisateur mock en `creator` (T10).
10. **Ordre de fusion** : T7 après I T1 ; T12 après J T11 ; T17 après H T16 ; T18 et T20 après J T10. Toute nouvelle route est un **ajout** (aucune ligne à poser
    dans `core/api-breaking-accepted.txt` de H T3) ; si H a fusionné, vérifier que `oasdiff` reste vert à chaque régénération.

### Migrations, ADR, fichiers partagés

- Migration utilisée : **0310** (plage 0310-0319). ADR : **0033**.
- Fichiers partagés touchés : `core/app/main.py` (T2), `docker-compose.yml` (T7), `.env.example` (T1, T7, T16), `deploy/helm/geostudio/values.yaml` (T7),
  `core/pyproject.toml` (T2), `CHANGELOG.md` et backlog (T21), `inventaire-fonctionnalites.jsonl` (T2, T5, T9-T11, T13), `shell/src/api/types.ts`,
  `core/app/mcp/tools/__init__.py`, `scripts/check_versions.py`, `release.yml`, `ci.yml`, `shell/package.json`.

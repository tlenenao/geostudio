# v0.5-G « Shell rapide et typé » : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** rendre le shell rapide (carte 2D sans deck.gl, préchargement, budgets par chunk bloquants, marge de bundle de 5 %, LCP en nocturne, aucun spinner après le premier chargement) et typé (repli `unsupported` unique, DTO vérifiés contre l'OpenAPI par un cliquet, props de widget schématisées et publiées, `ui/` legacy supprimé), puis outiller l'accessibilité (cibles ≥ 24 px vérifiées par axe, déclaration RGAA publiée ; audit manuel = action du propriétaire).

**Architecture :** quatre blocs indépendants, dans cet ordre : (A) **carte légère** : `mapDeckOverlay.ts` chargé par `import()` seulement si une couche `deck`/`tiles3d` est visible, `routePreload.ts`, budgets par chunk dans `check-bundle-size.mjs`, spec LCP nocturne ; (B) **interactions** : `placeholderData: keepPreviousData` sur les sources de données et le catalogue, états de source stables par identité et `WidgetHost` mémoïsé ; (C) **contrat typé** : `partialItemClient()` (Proxy sur une liste exhaustive des méthodes vérifiée à la compilation), garde de parité DTO à cliquet (`scripts/check-dto-parity.mjs`), modèles Pydantic des props de widget (`core/app/configs/widget_props.py`) injectés dans l'OpenAPI et dans `/schemas/app-config`, consommés en TypeScript ; (D) **accessibilité** : règle axe `target-size` activée dans l'audit, plages prédéfinies du filtre de période, page `/accessibilite`.

**Tech Stack :** React 19 + TanStack Query 5 + Vite 8 + Vitest + Playwright + axe-core 4.14 ; deck.gl 9.4 / loaders.gl 4.5 ; FastAPI + Pydantic 2 ; openapi-typescript.

## Global Constraints

- Constats couverts : SHELL-01, SHELL-02, SHELL-03, SHELL-04, SHELL-06, SHELL-08, SHELL-09, SHELL-10, SHELL-12, SHELL-13, UX-14, UX-18, spec en quarantaine **t03-006** (plan maître § 7 X6, REV-B ouvert par ETL tâche 16). Source : `docs/revue/analyse-v1.0/04-shell-frontend.md` (principal), `05-produit-ux.md` (UX-14/18) ; feuille de route `docs/vision/2026-12-06-feuille-de-route-v1.0.md` § 3 v0.5, § 5, § 6.
- La ligne de la feuille de route dit « SHELL-07/10 » pour le contrat typé : SHELL-07 est le widget carte → item `map` (**D13, couloir v0.5-F**). Ce plan traite SHELL-08/09/10 (le contenu réel de la ligne : DTO OpenAPI, props schématisées, repli unique) et **ne touche pas** `builder/widgets/mapWidget.tsx` ni le schéma des props `map`.
- Hors périmètre (couloir v0.5-F) : restructuration de la navigation en 4 espaces, parcours données d'exemple, fusion App/Dashboard/Site, copilote visible, D13.
- Migrations : plage réservée **0260-0269**, **aucune utilisée** (aucune table ni colonne).
- Base de test : `gs_v1_shell`. `$SCRATCH` = scratchpad de la session d'exécution.
- Commandes de test (les seules autorisées dans les étapes) :
  - cœur : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_shell uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-v05g`
  - shell : `cd shell && npx vitest run src/<chemin>.test.ts(x)`
  - scripts shell : `cd shell && node --test scripts/<fichier>.test.mjs`
  - E2E ciblé : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`
  - build ciblé (budgets) : `cd shell && rm -rf dist && npm run build && node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold .bundle-chunk-budgets.json`
- Interdits : `docker compose up`, build d'image, suite complète (pytest/vitest/playwright sans fichier).
- Toute route/modèle modifié → régénérer OpenAPI + types TS (piège n°1) :
  `cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json && cd ../shell && npm run gen:api-types`
- Toute surface nouvelle → ligne dans `docs/revue/inventaire-fonctionnalites.jsonl`. Ce plan en ajoute **une** : route shell `/accessibilite` (tâche 17). Aucune route REST ni outil MCP nouveau.
- Aucune variable d'environnement nouvelle.
- E2E : aucune nouvelle attente `waitForTimeout` sans pragma `// e2e-wait-ok: <propriété mesurée>` (budget ≤ 20 posé par ETL tâche 13, `scripts/check-e2e-waits.mjs`).
- Conventions shell : `h-9` par défaut, `h-8` gardé par `hGuard.test.ts` ; tokens `--gs-*` (aucune couleur Tailwind brute, `lint:colors`) ; tout texte via `t()` avec clé fr **et** en (`npm run lint` bloque le français en dur) ; `aria-expanded`/`aria-controls` sur tout déclencheur de panneau.
- Commits : conventionnels, en français, `git add` ciblé, pied exact `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- `CHANGELOG.md` en anglais, section `## [Unreleased]`. Pas de récit dans `CLAUDE.md`.

**Fichiers partagés touchés (insertions petites et localisées) :**
- avec v0.5-F (parallèle, conflits probables) : `shell/src/shell/routes.tsx` (route `/accessibilite`, `PublicCatalogPage` en `lazy`), `shell/src/shell/RouteTitle.tsx`, `shell/src/pages/CatalogPage.tsx` (une prop `onIntent`), `shell/src/shell/useOpenItem.ts`, `shell/src/ui/kit/ItemCard.tsx`, `shell/src/builder/templates.ts` (lecture seule ; `items.ts` passe à un `import()`), `core/app/configs/widget_props.py` (F y ajoute `MapWidgetProps` pour D13) ;
- avec les couloirs déjà écrits : `shell/package.json` (chaîne `lint`), `.github/workflows/ci.yml` (job `shell`), `shell/e2e/quarantine.json` et `shell/e2e/journeys/nightly.txt` (ETL), `shell/src/shell/chrome/StatusBar.tsx` (URG), `shell/src/api/types.ts`, `core/app/main.py` (`_openapi`), `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts`, `CHANGELOG.md`, `docs/revue/2026-09-04-backlog.md`, `docs/revue/inventaire-fonctionnalites.jsonl`, catalogues i18n (`catalog.fr.ts`, `en/core.ts`, `domains/{widgets,misc}.ts`, `en/{widgets,misc}.ts`).
- **Non touchés** : `shell/src/api/itemClient.ts`, `docker-compose.yml`, `.env.example`.

**Dépendances (ce plan s'exécute après la fusion de v0.2.1 → v0.4) :**
- ETL tâche 9 : `shell/e2e/quarantine.json` (`{ entries: QuarantineEntry[] }`) et `check-e2e-quarantine.mjs` ; tâche 13 : `check-e2e-waits.mjs` ; tâche 16 : REV-B (t03-006) ouvert, `bug()` → `test()` dans `t03/bundle.spec.ts` et entrée de quarantaine `t03-006 : la charge initiale garde 5 % de marge sous le seuil` ; tâche 17 : `e2e/journeys/nightly.txt`, `scripts/check-nightly-journeys.mjs` (`MIN_RATIO = 0.3`), `run-suite.sh --specs-file`, workflow `nightly-journeys.yml`, et l'étape CI `- run: node --test scripts/check-e2e-quarantine.test.mjs scripts/check-e2e-waits.test.mjs scripts/check-nightly-journeys.test.mjs` du job `shell`.
- URG : `/internal/kit-gallery` absente du build de prod (`import.meta.env.DEV`) ; `StatusBar` affiche la version réelle.
- DATA tâche 15 : `data.tsx` paginé côté serveur avec `placeholderData: keepPreviousData` (ce plan ne retouche pas le tableau) ; tâche 14 : indicateur exact.
- CORE (fusion X2) : toute nouvelle erreur passe par le catalogue d'erreurs ; ce plan n'en crée pas (les props invalides passent par le 422 existant de `validate_document`).
- v0.6 CONTRACT (après) : export OpenAPI « tous flags » (CORE-02) nécessaire pour fermer les DTO restés `pending` ; gel strict (`extra="forbid"`) des props de widget ; SDK sandbox.

---

## Carte des fichiers

| Fichier | Rôle | Tâche |
|---|---|---|
| `shell/src/map/mapDeckOverlay.ts` (nouveau) | tout ce qui importe deck.gl/loaders.gl | 1 |
| `shell/src/map/mapDeckTerrain.ts` | terrain, `tilesetKey`, `needsDeck`, plus aucun import deck | 1 |
| `shell/src/map/MapView.tsx` | overlay créé à la demande | 1 |
| `shell/src/map/MapView.deckLazy.test.tsx` (nouveau) | preuve « carte 2D = 0 import deck » | 1 |
| `shell/scripts/check-bundle-size.mjs` + `.test.mjs` (nouveau) | budgets par chunk, marge 5 % | 2, 3 |
| `shell/.bundle-chunk-budgets.json` (nouveau) | budgets bruts par nom de chunk | 2 |
| `shell/src/shell/routePreload.ts` + test (nouveaux) | préchargement par chemin | 4 |
| `shell/e2e/journeys/t03/lcp-routes.spec.ts` (nouveau) | LCP p75 nocturne (V9) | 5 |
| `shell/src/builder/DataContext.tsx`, `WidgetHost.tsx` | `keepPreviousData`, états stables, `memo` | 6, 7 |
| `shell/src/api/partialItemClient.ts` + test (nouveaux) | repli `unsupported` unique | 8 |
| `shell/scripts/check-dto-parity.mjs` + test, `scripts/dto-parity.json`, `src/api/dtoParity.types.ts` (nouveaux) | cliquet DTO ↔ OpenAPI | 9, 10 |
| `core/app/configs/widget_props.py` + `core/tests/test_widget_props.py` (nouveaux) | schéma des props | 11 |
| `shell/src/builder/widgets/widgetPropsParity.test.ts`, `src/builder/widgetProps.ts` (nouveaux) | parité registre ↔ schéma, types | 12, 13 |
| `shell/src/test/propCoercionGuard.test.ts` + baseline (nouveaux) | cliquet des coercions `String(props.x)` | 13 |
| `shell/src/pages/AccessibilityStatementPage.tsx`, `src/pages/accessibility/declaration.ts` (nouveaux) | déclaration RGAA | 17 |

---

### Task 1 : deck.gl et 3D Tiles chargés à la demande (SHELL-01)

**Constats :** SHELL-01 (`map/mapDeckTerrain.ts:2-7`, `map/MapView.tsx:21`, `MapView-*.js` 996 Ko mesuré le 2026-12-06).

**Files :**
- Create : `shell/src/map/mapDeckOverlay.ts`
- Modify : `shell/src/map/mapDeckTerrain.ts:1-91` (imports deck, `buildDeckLayer`, `buildTiles3DLayer`, `applyDeckLayers` déplacés)
- Modify : `shell/src/map/MapView.tsx:21,35-47,163,361-366,409-416,486,524-557`
- Create : `shell/src/map/MapView.deckLazy.test.tsx`
- Modify : `shell/src/map/MapView.test.tsx` (attentes deck rendues asynchrones)

**Interfaces :**
- Produit (`mapDeckTerrain.ts`) : `needsDeck(layers: MapConfig["layers"]): boolean` ; inchangés : `TERRAIN_SOURCE_ID`, `DeckLayer`, `Tiles3DMapLayer`, `tilesetKey(layer)`, `releaseLumaCanvasObserver(map)`, `applyTerrain(map, terrain)`.
- Produit (`mapDeckOverlay.ts`, chunk dynamique nommé `mapDeckOverlay`, consommé par la tâche 2) : `createDeckOverlay(): MapboxOverlay`, `buildDeckLayer(layer: DeckLayer)`, `buildTiles3DLayer(layer, onTilesetLoad?, getAuthToken?, getCoreUrl?, getShareLinkToken?)`, `applyDeckLayers(overlay, layers, onTilesetLoad?, getAuthToken?, getCoreUrl?, getShareLinkToken?): void` (signatures identiques à l'actuel `mapDeckTerrain.ts`).

- [ ] **Step 1 : test rouge (fichier dédié : le cache de modules de vitest est partagé par fichier)**

`shell/src/map/MapView.deckLazy.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// SHELL-01 : une carte 2D ne doit jamais évaluer le module deck.gl. Fichier séparé de
// MapView.test.tsx : le cache de modules est partagé entre les tests d'un même fichier.
import { render, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { MapConfig } from "../api/types";
import { mapInstances } from "../test/MockMaplibreMap";
import { overlayInstances } from "../test/MockDeckgl";

const deck = vi.hoisted(() => ({ loads: 0 }));

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  class ScaleControl {
    constructor(public opts: unknown) {}
  }
  return { Map: MockMap, ScaleControl, setWorkerUrl: () => {} };
});
vi.mock("./mapDeckOverlay", async (importOriginal) => {
  deck.loads += 1;
  return importOriginal();
});
vi.mock("@deck.gl/mapbox", async () => {
  const { MockMapboxOverlay } = await import("../test/MockDeckgl");
  return { MapboxOverlay: MockMapboxOverlay };
});
vi.mock("@deck.gl/aggregation-layers", async () => {
  const { HeatmapLayer, HexagonLayer } = await import("../test/MockDeckgl");
  return { HeatmapLayer, HexagonLayer };
});
vi.mock("@deck.gl/layers", async () => {
  const { ColumnLayer } = await import("../test/MockDeckgl");
  return { ColumnLayer };
});
vi.mock("@deck.gl/geo-layers", async () => {
  const { Tile3DLayer } = await import("../test/MockDeckgl");
  return { Tile3DLayer };
});
vi.mock("@loaders.gl/3d-tiles", async () => {
  const { Tiles3DLoader } = await import("../test/MockLoadersGl");
  return { Tiles3DLoader };
});

const { MapView } = await import("./MapView");

const base: MapConfig = {
  basemap: { style: "https://demotiles.maplibre.org/style.json" },
  view: { center: [2, 46], zoom: 5 },
  layers: [],
};

beforeEach(() => {
  mapInstances.length = 0;
  overlayInstances.length = 0;
});

test("une carte 2D sans couche deck ni tiles3d n'évalue jamais le module deck.gl", async () => {
  render(<MapView config={base} />);
  expect(mapInstances).toHaveLength(1);
  // Laisse passer une éventuelle promesse d'import dynamique.
  await new Promise((r) => setTimeout(r, 0));
  expect(deck.loads).toBe(0);
  expect(overlayInstances).toHaveLength(0);
});

test("une couche deck visible charge le module puis monte l'overlay entrelacé", async () => {
  const cfg: MapConfig = {
    ...base,
    layers: [
      { id: "h", title: "H", visible: true, kind: "deck", deckType: "heatmap", dataUrl: "d" },
    ],
  };
  render(<MapView config={cfg} />);
  await waitFor(() => expect(overlayInstances).toHaveLength(1));
  expect(deck.loads).toBe(1);
  expect(overlayInstances[0].constructorProps).toMatchObject({ interleaved: true });
  expect(mapInstances[0].controls).toContain(overlayInstances[0]);
  expect(overlayInstances[0].props.layers[0].deckType).toBe("HeatmapLayer");
});
```

- [ ] **Step 2 : rouge**

Run : `cd shell && npx vitest run src/map/MapView.deckLazy.test.tsx`
Attendu : FAIL. Le mock `./mapDeckOverlay` échoue à la résolution (module absent) ou, une fois le module créé sans toucher `MapView`, le 1er test échoue avec `expected 1 to be 0` pour `overlayInstances` (overlay construit au montage).

- [ ] **Step 3 : `mapDeckOverlay.ts`**

Créer `shell/src/map/mapDeckOverlay.ts` en **déplaçant** depuis `mapDeckTerrain.ts` les 5 imports deck/loaders (l. 3-7), `buildDeckLayer`, `buildTiles3DLayer` et `applyDeckLayers` (corps inchangés), avec cet en-tête et cette fonction ajoutée :

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-01 : seul module du shell qui importe deck.gl et loaders.gl. MapView le charge par
// `import()` uniquement quand une couche `deck` ou `tiles3d` est visible : une carte 2D ne
// télécharge jamais ce chunk (filet : MapView.deckLazy.test.tsx, budget `mapDeckOverlay`).
import { MapboxOverlay } from "@deck.gl/mapbox";
import { HeatmapLayer, HexagonLayer } from "@deck.gl/aggregation-layers";
import { ColumnLayer } from "@deck.gl/layers";
import { Tile3DLayer } from "@deck.gl/geo-layers";
import { Tiles3DLoader } from "@loaders.gl/3d-tiles";
import type { MapConfig } from "../api/types";
import { isHostedTilesetUrl } from "./hostedCoreUrl";
import { tilesetKey, type DeckLayer, type Tiles3DMapLayer } from "./mapDeckTerrain";

// interleaved : les couches deck.gl s'insèrent dans la pile MapLibre et partagent son contexte
// WebGL2 et son tampon de profondeur (les 3D Tiles sont masquées par le terrain).
export function createDeckOverlay(): MapboxOverlay {
  return new MapboxOverlay({ layers: [], interleaved: true });
}
```

Dans `mapDeckTerrain.ts` : supprimer les l. 3-7 et les trois fonctions déplacées ; garder `import * as maplibregl from "maplibre-gl";` (utilisé par `releaseLumaCanvasObserver`/`applyTerrain`) et ajouter :

```ts
/** SHELL-01 : vrai si la carte a besoin de deck.gl (couche deck ou tiles3d visible). */
export function needsDeck(layers: MapConfig["layers"]): boolean {
  return layers.some((l) => l.visible && (l.kind === "deck" || l.kind === "tiles3d"));
}
```

- [ ] **Step 4 : `MapView.tsx`**

1. L. 21 : `import { MapboxOverlay } from "@deck.gl/mapbox";` devient `import type { MapboxOverlay } from "@deck.gl/mapbox";`.
2. L. 42-47 : l'import depuis `./mapDeckTerrain` devient
   `import { tilesetKey, releaseLumaCanvasObserver, applyTerrain, needsDeck } from "./mapDeckTerrain";`
   et ajouter `type DeckModule = typeof import("./mapDeckOverlay");`.
3. Après `const overlayRef = useRef<MapboxOverlay | null>(null);` (l. 163) :
   `const deckModRef = useRef<DeckModule | null>(null);`
4. Après la définition de `handleTilesetLoad`, ajouter :

```tsx
  // SHELL-01 : deck.gl n'est chargé (puis l'overlay monté) qu'à la première couche deck/tiles3d
  // visible ; ensuite l'overlay reste et reçoit chaque mise à jour, y compris une liste vide.
  const syncDeck = useCallback(
    (map: maplibregl.Map) => {
      const apply = (overlay: MapboxOverlay, mod: DeckModule) =>
        mod.applyDeckLayers(
          overlay,
          layersRef.current,
          handleTilesetLoad,
          getAuthTokenRef.current,
          getCoreUrlRef.current,
          getShareLinkTokenRef.current,
        );
      if (overlayRef.current && deckModRef.current) {
        apply(overlayRef.current, deckModRef.current);
        return;
      }
      if (!needsDeck(layersRef.current)) return;
      void import("./mapDeckOverlay").then((mod) => {
        // Carte démontée (ou remplacée) pendant le téléchargement du chunk.
        if (mapRef.current !== map) return;
        deckModRef.current = mod;
        if (!overlayRef.current) {
          overlayRef.current = mod.createDeckOverlay();
          map.addControl(overlayRef.current);
        }
        apply(overlayRef.current, mod);
      });
    },
    [handleTilesetLoad],
  );
```

5. Supprimer les l. 361-366 (commentaire `interleaved`, `new MapboxOverlay`, `overlayRef.current = overlay`, `map.addControl(overlay)`).
6. Dans le gestionnaire `load` (l. 409-416) : remplacer l'appel `applyDeckLayers(overlay, …)` par `syncDeck(map);`.
7. Nettoyage (l. 486) : `map.removeControl(overlay);` devient
   `if (overlayRef.current) map.removeControl(overlayRef.current);` ; après `overlayRef.current = null;` ajouter `deckModRef.current = null;`.
8. Effet des couches (l. 524-557) : `const overlay = overlayRef.current;` et `|| !overlay` disparaissent de la garde ; l'appel `applyDeckLayers(overlay, …)` devient `syncDeck(map);` ; ajouter `syncDeck` aux dépendances (`[layersKey, handleTilesetLoad, handlePopup, syncDeck]`).

- [ ] **Step 5 : adapter `MapView.test.tsx`**

Les tests qui lisent `overlayInstances` juste après `render` (montage deck, hexbin/column, ré-application, Tile3D, interleaved…) passent en `async` et attendent l'overlay :
`await waitFor(() => expect(overlayInstances).toHaveLength(1));` avant la première lecture. Un test qui vérifiait la présence d'un overlay sur une carte **sans** couche deck est inversé (`toHaveLength(0)`), c'est le comportement voulu.

- [ ] **Step 6 : vert + falsification**

Run : `cd shell && npx vitest run src/map/MapView.deckLazy.test.tsx src/map/MapView.test.tsx`
Attendu : PASS. Falsification : remettre temporairement `import "./mapDeckOverlay";` en tête de `MapView.tsx` → le 1er test de `MapView.deckLazy.test.tsx` échoue (`deck.loads` = 1) ; retirer.

- [ ] **Step 7 : preuve de build**

Run : `cd shell && rm -rf dist && npm run build && node -e 'const m=require("./dist/.vite/manifest.json");const fs=require("fs");for(const[k,v]of Object.entries(m))if(/MapView|mapDeckOverlay/.test(v.name||""))console.log(v.name,(fs.statSync("dist/"+v.file).size/1024).toFixed(0),"Ko",JSON.stringify(v.imports||[]))'`
Attendu : `MapView` ≤ 300 Ko et ses `imports` statiques sans `mapDeckOverlay` ; une ligne `mapDeckOverlay` (le gros du poids). Noter les deux tailles dans le rapport de tâche (la tâche 2 en fait des budgets).

- [ ] **Step 8 : E2E carte et 3D**

Run : `cd shell && npx playwright test e2e/tileset3d.spec.ts e2e/terrain3d-hosting.spec.ts e2e/map-editor.spec.ts e2e/map-editor-leak.spec.ts --project=chromium`
Attendu : PASS. **À vérifier (piège n°3)** : `MapboxOverlay` ajouté **après** le `load` du style en mode `interleaved` doit insérer ses couches (lire `@deck.gl/mapbox/dist/mapbox-overlay.js`, `onAdd` → `_onAddInterleaved`) ; si l'insertion exige un style chargé avant `addControl`, c'est déjà le cas ici (appel depuis `load`).

- [ ] **Step 9 : commit**

```bash
git add shell/src/map/mapDeckOverlay.ts shell/src/map/mapDeckTerrain.ts shell/src/map/MapView.tsx shell/src/map/MapView.test.tsx shell/src/map/MapView.deckLazy.test.tsx
git commit -m "perf(shell): deck.gl et 3D Tiles chargés seulement si une couche les utilise (SHELL-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : budgets bloquants par chunk (SHELL-02)

**Constats :** SHELL-02 (aucun budget par chunk ; `scripts/check-bundle-size.mjs:16` exclut les imports dynamiques, ce qui est juste pour la charge initiale mais laisse grossir MapView/SqlLab sans limite).

**Files :**
- Modify : `shell/scripts/check-bundle-size.mjs` (fonctions exportées, 3e argument)
- Create : `shell/scripts/check-bundle-size.test.mjs`, `shell/.bundle-chunk-budgets.json`
- Modify : `.github/workflows/ci.yml` (job `shell` : appel du script + étape `node --test`)

**Interfaces :**
- Consomme : chunk `mapDeckOverlay` et taille de `MapView` (tâche 1).
- Produit : `initialChunkFiles(manifest, entryKey): Set<string>` (exporté), `chunkBudgetViolations(manifest: object, sizeOf: (file: string) => number, budgets: Record<string, number>): string[]` ; fichier `.bundle-chunk-budgets.json` = `{ "<nom de chunk ou clé de manifeste>": <Ko bruts> }`.

- [ ] **Step 1 : test rouge**

`shell/scripts/check-bundle-size.test.mjs` :

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { chunkBudgetViolations, initialChunkFiles } from "./check-bundle-size.mjs";

const manifest = {
  "index.html": { file: "assets/index.js", isEntry: true, imports: ["_vendor.js"], dynamicImports: ["src/map/MapView.tsx"] },
  "_vendor.js": { file: "assets/vendor.js", name: "vendor" },
  "src/map/MapView.tsx": { file: "assets/MapView.js", name: "MapView", isDynamicEntry: true },
};
const sizes = { "assets/index.js": 100 * 1024, "assets/vendor.js": 50 * 1024, "assets/MapView.js": 310 * 1024 };
const sizeOf = (f) => sizes[f];

test("la charge initiale ignore les imports dynamiques", () => {
  assert.deepEqual([...initialChunkFiles(manifest, "index.html")].sort(), ["assets/index.js", "assets/vendor.js"]);
});
test("un chunk au-delà de son budget est signalé avec sa taille", () => {
  const [v] = chunkBudgetViolations(manifest, sizeOf, { MapView: 300 });
  assert.match(v, /MapView : 310\.0 Ko > budget 300 Ko/);
});
test("un chunk dans son budget passe", () => {
  assert.deepEqual(chunkBudgetViolations(manifest, sizeOf, { MapView: 320, vendor: 60 }), []);
});
test("un budget qui ne désigne aucun chunk est une erreur (budget orphelin)", () => {
  const [v] = chunkBudgetViolations(manifest, sizeOf, { SqlLabPage: 450 });
  assert.match(v, /SqlLabPage : aucun chunk/);
});
test("la clé du manifeste est acceptée en plus du nom", () => {
  assert.deepEqual(chunkBudgetViolations(manifest, sizeOf, { "src/map/MapView.tsx": 320 }), []);
});
```

Run : `cd shell && node --test scripts/check-bundle-size.test.mjs`
Attendu : FAIL (`does not provide an export named 'chunkBudgetViolations'` : le script n'exporte rien et exécute `main` à l'import).

- [ ] **Step 2 : implémentation**

Dans `shell/scripts/check-bundle-size.mjs` :
1. `import { fileURLToPath } from "node:url";` ; `function initialChunkFiles` devient `export function initialChunkFiles`.
2. Ajouter :

```js
// SHELL-02 : budget brut par chunk (nom Rollup ou clé du manifeste). Un budget orphelin est
// une erreur : un renommage de chunk ne doit pas désarmer le filet en silence.
export function chunkBudgetViolations(manifest, sizeOf, budgets) {
  const out = [];
  for (const [name, budgetKb] of Object.entries(budgets)) {
    const files = Object.entries(manifest)
      .filter(([key, e]) => (key === name || e.name === name) && e.file.endsWith(".js"))
      .map(([, e]) => e.file);
    if (files.length === 0) {
      out.push(`${name} : aucun chunk de ce nom dans le manifeste (budget orphelin)`);
      continue;
    }
    const kb = Math.max(...files.map((f) => sizeOf(f) / 1024));
    if (kb > budgetKb) out.push(`${name} : ${kb.toFixed(1)} Ko > budget ${budgetKb} Ko`);
  }
  return out;
}
```

3. `main(manifestPath, thresholdPath)` devient `main(manifestPath, thresholdPath, budgetsPath)` ; à la fin de `main`, avant de rendre la main :

```js
  if (budgetsPath) {
    const budgets = JSON.parse(readFileSync(budgetsPath, "utf-8"));
    const violations = chunkBudgetViolations(manifest, (f) => readFileSync(join(distDir, f)).length, budgets);
    if (violations.length) {
      console.error(`ÉCHEC : budgets par chunk dépassés :\n  ${violations.join("\n  ")}`);
      process.exit(1);
    }
    console.log(`Budgets par chunk : ${Object.keys(budgets).length} vérifiés`);
  }
```

4. Dernière ligne : `if (process.argv[1] === fileURLToPath(import.meta.url)) main(process.argv[2], process.argv[3], process.argv[4]);`

- [ ] **Step 3 : vert**

Run : `cd shell && node --test scripts/check-bundle-size.test.mjs` → 5 tests verts.

- [ ] **Step 4 : budgets mesurés**

Run : `cd shell && rm -rf dist && npm run build && node -e 'const m=require("./dist/.vite/manifest.json");const fs=require("fs");for(const v of Object.values(m))if(/^(MapView|mapDeckOverlay|vendor-map|vendor-echarts|SqlLabPage|PipelineBuilderPage|AppBuilderPage)$/.test(v.name||""))console.log(v.name,Math.ceil(fs.statSync("dist/"+v.file).size/1024))'`

Créer `shell/.bundle-chunk-budgets.json` avec, pour chaque chunk, `ceil(mesuré × 1,05)` **sauf** `MapView` fixé à `300` (cible du rapport SHELL § 4.2, atteinte par la tâche 1) :

```json
{
  "MapView": 300,
  "mapDeckOverlay": 0,
  "vendor-map": 0,
  "vendor-echarts": 0,
  "SqlLabPage": 0,
  "PipelineBuilderPage": 0,
  "AppBuilderPage": 0
}
```

Remplacer chaque `0` par la valeur calculée ci-dessus (ordre de grandeur au 2026-12-06 : vendor-map 932 → 979, vendor-echarts 821 → 863, SqlLabPage 434 → 456, PipelineBuilderPage 210 → 221, AppBuilderPage 57 → 60). Un `0` restant fait échouer le script, c'est voulu.

- [ ] **Step 5 : CI**

`.github/workflows/ci.yml`, job `shell` :
- `- run: node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold` devient
  `- run: node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold .bundle-chunk-budgets.json` ;
- l'étape `node --test …` posée par ETL tâche 17 reçoit ` scripts/check-bundle-size.test.mjs` en fin de liste. Si elle n'existe pas (ETL non fusionné), ajouter après `- run: npm run lint` : `- run: node --test scripts/check-bundle-size.test.mjs`.

Run : `actionlint .github/workflows/ci.yml && cd shell && node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold .bundle-chunk-budgets.json`
Attendu : actionlint muet ; `Budgets par chunk : 7 vérifiés`.

- [ ] **Step 6 : falsification** : passer `"MapView": 100` → le script sort en `1` avec `MapView : … Ko > budget 100 Ko` ; remettre `300`.

- [ ] **Step 7 : commit**

```bash
git add shell/scripts/check-bundle-size.mjs shell/scripts/check-bundle-size.test.mjs shell/.bundle-chunk-budgets.json .github/workflows/ci.yml
git commit -m "ci(shell): budgets bloquants par chunk (MapView ≤ 300 Ko, SHELL-02)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : t03-006 — 5 % de marge sous le seuil de charge initiale

**Constats :** SHELL-02 (marge 4,6 Ko), t03-006 / REV-B (quarantaine ETL tâche 16), X6 du plan maître. Mesure du 2026-12-06 : 635,4 Ko pour un seuil de 640 ; 5 % de marge exige ≤ 608 Ko ; **cible ≤ 600 Ko**.

**Contributeurs vérifiés dans `dist/` (2026-12-06) :** `templates-*.js` 11,4 Ko est dans la charge initiale uniquement parce que `api/domains/items.ts:25` importe statiquement `builder/templates` (seul `createConfigItem` s'en sert) ; `PublicCatalogPage` est importée statiquement par `shell/routes.tsx:27` et embarque `i18n/domains/misc` (13 Ko de source) dans l'entrée ; `useOutbox-*.js` (37,7 Ko) contient en réalité la config et les clients de domaine d'`ItemClient` (incompressible à ce stade).

**Files :**
- Modify : `shell/scripts/check-bundle-size.mjs` (règle de marge), `shell/scripts/check-bundle-size.test.mjs`
- Modify : `shell/src/api/domains/items.ts:25,141-147`
- Modify : `shell/src/shell/routes.tsx:27,403`
- Create : `shell/src/api/domains/items.lazyTemplates.test.ts`
- Modify : `shell/e2e/quarantine.json` (retrait de l'entrée t03-006), `docs/revue/2026-09-04-backlog.md` (REV-B → fermé)

**Interfaces :**
- Consomme : `main(manifestPath, thresholdPath, budgetsPath)` (tâche 2) ; entrée de quarantaine ETL `{ file: "e2e/journeys/t03/bundle.spec.ts", title: "t03-006 : la charge initiale garde 5 % de marge sous le seuil", ticket: "REV-B" }`.
- Produit : `marginViolation(totalKb: number, thresholdKb: number, minMargin = 0.05): string | null` ; `.bundle-size-threshold` inchangé (640).

- [ ] **Step 1 : test rouge de la règle**

Ajouter à `shell/scripts/check-bundle-size.test.mjs` (et `marginViolation` à l'import) :

```js
test("t03-006 : moins de 5 % de marge sous le seuil est une erreur", () => {
  assert.match(marginViolation(635.4, 640), /marge 4\.6 Ko < 5 % \(32\.0 Ko\)/);
});
test("5 % de marge ou plus passe", () => {
  assert.equal(marginViolation(600, 640), null);
});
```

Run : `cd shell && node --test scripts/check-bundle-size.test.mjs` → FAIL (`marginViolation` non exporté).

- [ ] **Step 2 : la règle**

```js
// t03-006 / SHELL-02 : le seuil n'est pas une cible. Sous 5 % de marge, le prochain ajout
// casse la CI ou fait relever le seuil : on déplace du code vers un import dynamique avant.
export function marginViolation(totalKb, thresholdKb, minMargin = 0.05) {
  const margin = thresholdKb - totalKb;
  if (margin >= thresholdKb * minMargin) return null;
  return `marge ${margin.toFixed(1)} Ko < ${minMargin * 100} % (${(thresholdKb * minMargin).toFixed(1)} Ko) — déplacer du code vers un import dynamique plutôt que relever le seuil`;
}
```

Dans `main`, remplacer le bloc `AVERTISSEMENT … (< 3 %)` par :

```js
  const margin = marginViolation(totalKb, thresholdKb);
  if (totalKb <= thresholdKb && margin) {
    console.error(`ÉCHEC : ${margin}`);
    process.exit(1);
  }
```

Run : `cd shell && node --test scripts/check-bundle-size.test.mjs` → vert. Puis le build ciblé (Global Constraints) → **ÉCHEC attendu** `marge 4.6 Ko < 5 %` : preuve que la règle mord.

- [ ] **Step 3 : test rouge du gabarit chargé à la demande**

`shell/src/api/domains/items.lazyTemplates.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// t03-006 : les gabarits (templates.data.json) ne servent qu'à créer un item ; un import
// statique les mettait dans la charge initiale de toutes les pages.
import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

test("items.ts n'importe pas builder/templates statiquement", () => {
  const src = readFileSync("src/api/domains/items.ts", "utf8");
  expect(src).not.toMatch(/^import [^;]*builder\/templates/m);
  expect(src).toMatch(/await import\("\.\.\/\.\.\/builder\/templates"\)/);
});
```

Run : `cd shell && npx vitest run src/api/domains/items.lazyTemplates.test.ts` → FAIL.

- [ ] **Step 4 : `items.ts`**

Supprimer la l. 25 (`import { bindDataSources, getTemplate } from "../../builder/templates";`). En tête de `createConfigItem` (avant la l. 141) :

```ts
      // t03-006 : gabarits chargés à la création seulement (hors charge initiale).
      const { bindDataSources, getTemplate } = await import("../../builder/templates");
```

- [ ] **Step 5 : `PublicCatalogPage` en route `lazy`**

`shell/src/shell/routes.tsx` : supprimer la l. 27 et ajouter avec les autres `lazy` :

```tsx
const PublicCatalogPage = lazy(() =>
  import("../pages/PublicCatalogPage").then((m) => ({ default: m.PublicCatalogPage })),
);
```

(La route `/public` l. 403 est sous le `<Suspense>` d'`AppRoutes`, l. 412 : rien d'autre à changer.)

- [ ] **Step 6 : mesurer, puis compléter si besoin**

Run : le build ciblé. Si la charge initiale est encore > 600 Ko, identifier les modules restants (diagnostic, rien n'est commité) :

```bash
cd shell && npx vite build --sourcemap --outDir "$SCRATCH/dist-analyze" >/dev/null && node -e '
const d=process.argv[1],m=require(d+"/.vite/manifest.json"),fs=require("fs");
const e=Object.keys(m).find(k=>m[k].isEntry),seen=new Set(),files=[];
(function w(k){if(seen.has(k))return;seen.add(k);const x=m[k];if(!x)return;files.push(x.file);(x.imports||[]).forEach(w)})(e);
const by={};for(const f of files){const p=d+"/"+f+".map";if(!fs.existsSync(p))continue;const s=JSON.parse(fs.readFileSync(p));
s.sources.forEach((src,i)=>{by[src]=(by[src]||0)+((s.sourcesContent||[])[i]||"").length})}
Object.entries(by).sort((a,b)=>b[1]-a[1]).slice(0,40).forEach(([s,n])=>console.log((n/1024).toFixed(1),s))' "$SCRATCH/dist-analyze"
```

Déplacer derrière un `import()` ou un `lazy()` les modules de page ou de domaine i18n qui n'ont rien à faire au premier rendu (même patron que les étapes 4-5), **jamais** le routeur, `ItemClient`, React Query ni le chrome. Chaque déplacement garde son test existant vert.

- [ ] **Step 7 : vert du budget et du parcours, sortie de quarantaine**

Run : le build ciblé → `Charge JS/CSS initiale mesurée : ≤ 600 Ko`, aucun `ÉCHEC`.
Run : `cd shell && (npx vite preview --port 4174 >/dev/null 2>&1 &) && sleep 3 && SHELL_URL=http://localhost:4174 npx playwright test -c playwright.journeys.config.ts e2e/journeys/t03/bundle.spec.ts -g "t03-006|seuil" ; kill %1 2>/dev/null; pkill -f "vite preview --port 4174"`
Attendu : les deux tests de seuil passent (ils ne lisent que `index.html` et les assets, pas de stack).

Retirer de `shell/e2e/quarantine.json` l'entrée `t03-006` (garder les autres). Dans `docs/revue/2026-09-04-backlog.md`, entrée REV-B (numéro réel attribué à la fusion d'ETL) : `**État :** fermé (2026-12-xx, plan v0.5-G tâche 3) — <mesure> Ko pour 640, règle de marge 5 % bloquante dans check-bundle-size.mjs.` Recalculer le compteur du sommaire avec `scripts/revue/count-backlog-etat.sh docs/revue/2026-09-04-backlog.md`.

Run : `cd shell && npx vitest run src/api/domains/items.lazyTemplates.test.ts src/shell/routes.test.tsx src/shell/routeReachability.test.ts && node scripts/check-e2e-quarantine.mjs`
Attendu : PASS ; quarantaine sans entrée t03-006.

- [ ] **Step 8 : commit**

```bash
git add shell/scripts/check-bundle-size.mjs shell/scripts/check-bundle-size.test.mjs shell/src/api/domains/items.ts shell/src/api/domains/items.lazyTemplates.test.ts shell/src/shell/routes.tsx shell/e2e/quarantine.json docs/revue/2026-09-04-backlog.md
git commit -m "perf(shell): charge initiale sous 600 Ko et marge de 5 % bloquante (t03-006)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Ajouter au `git add` les fichiers déplacés à l'étape 6, le cas échéant.)

---

### Task 4 : préchargement des routes (SHELL-03)

**Constats :** SHELL-03 (0 `prefetch/modulepreload` ; cascade page → `MapView` → `vendor-map`).

**Files :**
- Create : `shell/src/shell/routePreload.ts`, `shell/src/shell/routePreload.test.ts`
- Modify : `shell/src/shell/useOpenItem.ts:84-92`, `shell/src/ui/kit/ItemCard.tsx:10-18,46-52`, `shell/src/pages/CatalogPage.tsx:431-436`

**Interfaces :**
- Produit : `preloadPath(path: string): void` (idempotent, échec silencieux ré-essayable), `ROUTE_PRELOADS: ReadonlyArray<readonly [RegExp, ReadonlyArray<() => Promise<unknown>>]>` ; `useOpenItem()` renvoie en plus `prefetchItem(pk: string, type: ResourceType, item?: Item): void` ; `ItemCard` accepte `onIntent?: (pk: string, type: ResourceType, item?: Item) => void`.

- [ ] **Step 1 : test rouge**

`shell/src/shell/routePreload.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { beforeEach, expect, test, vi } from "vitest";

const loads = vi.hoisted(() => ({ editor: 0, mapView: 0, builder: 0, runtime: 0 }));
vi.mock("../pages/MapEditorPage", () => (loads.editor++, { MapEditorPage: () => null }));
vi.mock("../map/MapView", () => (loads.mapView++, { MapView: () => null }));
vi.mock("../pages/AppBuilderPage", () => (loads.builder++, { AppBuilderPage: () => null }));
vi.mock("../pages/AppRuntimePage", () => (loads.runtime++, { AppRuntimePage: () => null }));

const { preloadPath } = await import("./routePreload");
const flush = () => new Promise((r) => setTimeout(r, 0));

beforeEach(() => Object.keys(loads).forEach((k) => (loads[k as keyof typeof loads] = 0)));

test("une carte précharge l'éditeur ET MapView en parallèle (plus de cascade)", async () => {
  preloadPath("/maps/abc?x=1");
  await flush();
  expect(loads.editor).toBe(1);
  expect(loads.mapView).toBe(1);
});

test("/apps/:pk/edit précharge le builder, pas le runtime", async () => {
  preloadPath("/apps/p1/edit");
  await flush();
  expect(loads.builder).toBe(1);
  expect(loads.runtime).toBe(0);
});

test("un chemin inconnu ne charge rien", async () => {
  preloadPath("/settings");
  await flush();
  expect(Object.values(loads).every((n) => n === 0)).toBe(true);
});
```

Run : `cd shell && npx vitest run src/shell/routePreload.test.ts` → FAIL (module absent).

- [ ] **Step 2 : `routePreload.ts`**

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-03 : précharge les chunks d'une destination à l'intention (survol/focus) et au clic,
// pour que la page et ses imports paresseux (MapView) partent en parallèle au lieu de
// s'enchaîner. import() est dédoublonné par le chargeur de modules : appeler deux fois ne
// télécharge qu'une fois ; un échec réseau n'est pas mémorisé (nouvel essai au prochain appel).
type Loader = () => Promise<unknown>;

export const ROUTE_PRELOADS: ReadonlyArray<readonly [RegExp, ReadonlyArray<Loader>]> = [
  [/^\/maps\/[^/]+$/, [() => import("../pages/MapEditorPage"), () => import("../map/MapView")]],
  [/^\/apps\/[^/]+\/edit$/, [() => import("../pages/AppBuilderPage")]],
  [/^\/apps\/[^/]+(\/[^/]+)?$/, [() => import("../pages/AppRuntimePage")]],
  [/^\/datasets\/[^/]+\/edit$/, [() => import("../pages/DatasetEditPage")]],
  [/^\/items\/[^/]+$/, [() => import("../pages/ItemDetailPage")]],
];

export function preloadPath(path: string): void {
  const pathname = path.split(/[?#]/)[0];
  const match = ROUTE_PRELOADS.find(([re]) => re.test(pathname));
  for (const load of match?.[1] ?? []) void load().catch(() => undefined);
}
```

Run : `cd shell && npx vitest run src/shell/routePreload.test.ts` → PASS.

- [ ] **Step 3 : branchement**

`shell/src/shell/useOpenItem.ts` : `import { preloadPath } from "./routePreload";` ; la dernière ligne d'`openItemAsync` devient

```ts
    const path = editorPath(pk, type, item);
    preloadPath(path);
    void navigate(path);
```

et avant `return { onOpenItem, openError };` :

```ts
  // SHELL-03 : appelé au survol/focus d'une carte d'item (ItemCard.onIntent).
  const prefetchItem = (pk: string, type: ResourceType, item?: Item) =>
    preloadPath(editorPath(pk, type, item));
  return { onOpenItem, prefetchItem, openError };
```

`shell/src/ui/kit/ItemCard.tsx` : ajouter `onIntent` aux props (`onIntent?: (pk: string, type: ResourceType, item?: Item) => void;`) et sur le `<Button>` d'ouverture :

```tsx
        onPointerEnter={() => onIntent?.(item.pk, item.resourceType, item)}
        onFocus={() => onIntent?.(item.pk, item.resourceType, item)}
```

`shell/src/pages/CatalogPage.tsx` : la page reçoit déjà `onOpenItem` de sa route ; ajouter une prop `onPrefetchItem?: (pk: string, type: ResourceType, item?: Item) => void` à `CatalogPage`, la passer à `ItemCard` (`onIntent={onPrefetchItem}`), et dans la route qui appelle `useOpenItem()` (`CatalogRoute`, `shell/routes.tsx`), transmettre `onPrefetchItem={prefetchItem}`.

- [ ] **Step 4 : test d'intention**

Ajouter à `shell/src/ui/kit/ItemCard.test.tsx` (créer le fichier s'il n'existe pas, mêmes imports que les autres tests du kit) :

```tsx
test("SHELL-03 : le survol et le focus du bouton Ouvrir signalent l'intention", async () => {
  const onIntent = vi.fn();
  const item = { pk: "m1", resourceType: "map", title: "Carte", abstract: "", owner: "a", thumbnailUrl: null, date: "", configId: null, isPublished: false, license: "", language: "fr", permissions: { read: true, write: true, share: true, delete: true } } as unknown as Item;
  render(<ItemCard item={item} onOpen={vi.fn()} onIntent={onIntent} />);
  const btn = screen.getByRole("button", { name: /Carte/ });
  await userEvent.hover(btn);
  btn.focus();
  expect(onIntent).toHaveBeenCalledWith("m1", "map", item);
  expect(onIntent.mock.calls.length).toBeGreaterThanOrEqual(2);
});
```

Run : `cd shell && npx vitest run src/ui/kit/ItemCard.test.tsx src/shell/routePreload.test.ts src/pages/CatalogPage.test.tsx` → PASS.

- [ ] **Step 5 : commit**

```bash
git add shell/src/shell/routePreload.ts shell/src/shell/routePreload.test.ts shell/src/shell/useOpenItem.ts shell/src/ui/kit/ItemCard.tsx shell/src/ui/kit/ItemCard.test.tsx shell/src/pages/CatalogPage.tsx shell/src/shell/routes.tsx
git commit -m "perf(shell): préchargement des chunks de destination à l'intention (SHELL-03)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5 : LCP p75 en CI nocturne (porte V9)

**Constats :** SHELL-02 (LCP jamais joué en CI), V9 (LCP p75 < 2,5 s, 4G + CPU ×4, sur `/`, `/public`, `/maps/:id`, `/apps/:id`).

**Contrainte vérifiée (`t03/vitals.spec.ts:57-58`, j02-004) :** un rechargement dur d'une route authentifiée repasse par Keycloak et retombe sur `/`. Le LCP « à froid » se mesure donc sur des routes atteignables sans session : `/public`, `/public/items/:pk` d'une **carte publiée** (proxy de `/maps/:id`), `/apps/:pk` d'une **app publiée** (route publique `shell/routes.tsx:399`), et `/` après connexion (même patron que le test « catalogue à froid » existant).

**Files :**
- Create : `shell/e2e/journeys/t03/lcp-routes.spec.ts`
- Modify : `shell/e2e/journeys/nightly.txt` (une ligne)

**Interfaces :**
- Consomme : `apiFor`, `createMap`, `installVitals`, `readVitals`, `stubBasemap` (`t03/helpers.ts`), `loginOidc`, `stamp` (`_fixtures/env.ts`) ; nocturne ETL tâche 17 (`nightly.txt`, `run-suite.sh --specs-file`).
- Produit : 4 tests `lcp-routes : <route> LCP p75 < 2500 ms` avec annotation `mesure`.

- [ ] **Step 1 : la spec**

`shell/e2e/journeys/t03/lcp-routes.spec.ts` :

```ts
/* eslint-disable @typescript-eslint/no-explicit-any -- sondes navigateur */
// V9 / SHELL-02 : LCP p75 < 2,5 s sous 4G lente + CPU ×4 (profil Lighthouse mobile), 5 chargements
// à froid par route, chacun dans un contexte neuf (cache vide). Joué chaque nuit (nightly.txt).
import { test, expect, type Browser, type Page } from "@playwright/test";
import { loginOidc, stamp } from "../_fixtures/env";
import { apiFor, createMap, installVitals, readVitals, stubBasemap } from "./helpers";

const LCP_P75_MAX = 2500;
const RUNS = 5;

async function throttle(page: Page): Promise<void> {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions", {
    offline: false,
    latency: 150,
    downloadThroughput: (1.6 * 1024 * 1024) / 8,
    uploadThroughput: (750 * 1024) / 8,
  });
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
}

async function coldLcp(browser: Browser, path: string, login: boolean): Promise<number> {
  const context = await browser.newContext({ locale: "fr-FR" });
  const page = await context.newPage();
  try {
    await installVitals(page);
    await stubBasemap(page);
    if (login) await loginOidc(page, "reader");
    await throttle(page);
    await page.goto(path);
    await page.waitForLoadState("networkidle").catch(() => undefined);
    await expect.poll(async () => (await readVitals(page)).lcp, { timeout: 30_000 }).not.toBeNull();
    return (await readVitals(page)).lcp as number;
  } finally {
    await context.close();
  }
}

function p75(values: number[]): number {
  const s = [...values].sort((a, b) => a - b);
  return s[Math.ceil(0.75 * s.length) - 1];
}

test.describe("lcp-routes (V9)", () => {
  test.setTimeout(10 * 60_000);
  let mapPk = "";
  let appPk = "";

  test.beforeAll(async () => {
    const creator = await apiFor("creator");
    mapPk = await createMap(creator, `${stamp("lcp")}-carte`, null);
    const app = await creator.send("POST", "/v1/configs", {
      title: `${stamp("lcp")}-app`,
      config: {
        version: 1,
        kind: "app",
        theme: {},
        dataSources: [],
        messages: [],
        layout: {
          type: "grid",
          breakpoints: {},
          items: [{ id: "t", widget: "text", x: 0, y: 0, w: 12, h: 2, props: { text: "Tableau de bord" } }],
        },
      },
    });
    if (app.status !== 201) throw new Error(`app ${app.status}`);
    appPk = app.body.itemId;
    for (const pk of [mapPk, appPk]) {
      // Même appel que j10/seed.ts (createSite, publish: true).
      const p = await creator.send("PATCH", `/v1/items/${pk}`, { isPublished: true });
      if (p.status !== 200) throw new Error(`publish ${pk} ${p.status}`);
    }
  });

  const cases: [label: string, path: () => string, login: boolean][] = [
    ["/", () => "/", true],
    ["/public", () => "/public", false],
    ["/maps/:id (carte publiée)", () => `/public/items/${mapPk}`, false],
    ["/apps/:id (app publiée)", () => `/apps/${appPk}`, false],
  ];

  for (const [label, path, login] of cases) {
    test(`lcp-routes : ${label} LCP p75 < ${LCP_P75_MAX} ms`, async ({ browser }, testInfo) => {
      const runs: number[] = [];
      for (let i = 0; i < RUNS; i++) runs.push(await coldLcp(browser, path(), login));
      const v = p75(runs);
      testInfo.annotations.push({
        type: "mesure",
        description: `${label} LCP p75=${Math.round(v)} ms (runs ${runs.map(Math.round).join("/")})`,
      });
      expect(v).toBeLessThan(LCP_P75_MAX);
    });
  }
});
```

- [ ] **Step 2 : nocturne**

Ajouter `e2e/journeys/t03/lcp-routes.spec.ts` en fin de `shell/e2e/journeys/nightly.txt`.

Run : `cd shell && node scripts/check-nightly-journeys.mjs && npx eslint e2e/journeys/t03/lcp-routes.spec.ts && npx prettier --check e2e/journeys/t03/lcp-routes.spec.ts && node scripts/check-e2e-waits.mjs && npx playwright test -c playwright.journeys.config.ts --list e2e/journeys/t03/lcp-routes.spec.ts | tail -1`
Attendu : ratio ≥ 30 % ; lint/format/waits verts ; `Total: 4 tests in 1 file`. La spec n'est pas exécutée ici (stack requise) : la première nuit fait office de preuve, un rouge y est un défaut réel de performance à traiter.

**À vérifier à l'implémentation (piège n°3) :**
- `run-suite.sh --lane all` (ETL tâche 17) parcourt-il le dossier `t03` ? Si les lanes listent leurs dossiers, ajouter `t03` à la lane `all` ; la spec ne dépend d'aucune graine volumineuse.
- `/public/items/:pk` d'un item `map` rend-il la carte (`PublicItemPage`) ? Sinon, remplacer ce cas par une navigation SPA mesurée en « prêt » (`softNav` de `vitals.spec.ts`) et consigner l'écart dans le rapport.
- `PATCH /v1/items/{pk}` exige `If-Match` depuis V11-1 : si `creator.send` ne le pose pas, passer `{ "If-Match": "*" }` selon la signature réelle de `Api.send` (`_fixtures`).

- [ ] **Step 3 : commit**

```bash
git add shell/e2e/journeys/t03/lcp-routes.spec.ts shell/e2e/journeys/nightly.txt
git commit -m "test(shell): LCP p75 des 4 routes de la porte V9 en nocturne

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : plus de spinner après le premier chargement (SHELL-04)

**Constats :** SHELL-04 (`builder/DataContext.tsx:92-105,125` : `loading: r.isLoading`, aucune `placeholderData` ; `api/domains/items.hooks.ts:15-34`). Un cross-filter ou un filtre change la clé de requête : la source repasse en `isLoading`, et `chart.tsx:447`, `pivot.tsx:87`, `data.tsx:116,308`, `indicator.tsx:360` remplacent le widget par `<LoadingState/>`.

**Files :**
- Modify : `shell/src/builder/DataContext.tsx:92-105`
- Modify : `shell/src/api/domains/items.hooks.ts:2,15-34`
- Modify : `shell/src/builder/DataContext.test.tsx` (1 test ajouté)
- Create : `shell/src/api/domains/items.hooks.test.tsx`

**Interfaces :** inchangées (`DataSourceState.loading` ne vaut plus `true` qu'au tout premier chargement d'une source).

- [ ] **Step 1 : tests rouges**

Ajouter à `shell/src/builder/DataContext.test.tsx` :

```tsx
test("SHELL-04 : un filtre garde les lignes affichées pendant le rechargement (pas de spinner)", async () => {
  let release: (v: unknown) => void = () => {};
  const queryDataSource = vi
    .fn()
    .mockResolvedValueOnce([{ id: 1, properties: {} }])
    .mockImplementationOnce(() => new Promise((r) => (release = r)));
  const client = {
    queryDataSource,
    featuresUrl: vi.fn().mockReturnValue("https://fs/parcs/items.json"),
  } as unknown as ItemClient;
  function Filter() {
    const setFilter = useSetFilter();
    return <button onClick={() => setFilter("ds1", { q: "x" })}>filtrer</button>;
  }
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <DataProvider sources={sources}>
          <Probe />
          <Filter />
        </DataProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.getByText(/records:1/)).toBeInTheDocument());
  await userEvent.click(screen.getByText("filtrer"));
  await waitFor(() => expect(queryDataSource).toHaveBeenCalledTimes(2));
  expect(screen.queryByText("loading")).toBeNull();
  expect(screen.getByText(/records:1/)).toBeInTheDocument();
  release([]);
});
```

`shell/src/api/domains/items.hooks.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { expect, test, vi } from "vitest";
import { ItemClientProvider } from "../ItemClientProvider";
import type { ItemClient } from "../types";
import { useItems } from "./items.hooks";

test("SHELL-04 : changer de page/filtre garde la liste précédente pendant le chargement", async () => {
  const page1 = { items: [{ pk: "a" }], total: 1 };
  const listItems = vi
    .fn()
    .mockResolvedValueOnce(page1)
    .mockImplementationOnce(() => new Promise(() => {}));
  const client = { listItems } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>{children}</ItemClientProvider>
    </QueryClientProvider>
  );
  const { result, rerender } = renderHook(({ q }) => useItems({ q }), {
    wrapper,
    initialProps: { q: "" },
  });
  await waitFor(() => expect(result.current.data).toEqual(page1));
  rerender({ q: "parc" });
  await waitFor(() => expect(listItems).toHaveBeenCalledTimes(2));
  expect(result.current.data).toEqual(page1);
  expect(result.current.isPlaceholderData).toBe(true);
  expect(result.current.isLoading).toBe(false);
});
```

Run : `cd shell && npx vitest run src/builder/DataContext.test.tsx src/api/domains/items.hooks.test.tsx`
Attendu : FAIL (« loading » affiché ; `data` undefined après rerender).

- [ ] **Step 2 : implémentation**

`DataContext.tsx` : `import { keepPreviousData, useQueries } from "@tanstack/react-query";` et dans l'objet de requête des sources (après `queryKey`) :

```ts
        // SHELL-04 : un filtre/cross-filter change la clé ; les lignes précédentes restent
        // affichées pendant le rechargement (isLoading reste faux, aucun spinner).
        placeholderData: keepPreviousData,
```

`items.hooks.ts` : `import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";` et `placeholderData: keepPreviousData,` dans `useItems` et `useItemFacets`.

- [ ] **Step 3 : vert + falsification**

Run : `cd shell && npx vitest run src/builder/DataContext.test.tsx src/api/domains/items.hooks.test.tsx src/pages/CatalogPage.test.tsx src/builder/widgets/chart.test.tsx src/builder/widgets/pivot.test.tsx`
Attendu : PASS. Falsification : retirer `placeholderData` de `DataContext.tsx` → le nouveau test échoue (« loading ») ; remettre.

Run : `cd shell && npx playwright test e2e/analytics-context.spec.ts e2e/catalog.spec.ts --project=chromium` (`ls e2e | grep -i catalog` pour le nom exact du spec du catalogue) → PASS.

- [ ] **Step 4 : commit**

```bash
git add shell/src/builder/DataContext.tsx shell/src/builder/DataContext.test.tsx shell/src/api/domains/items.hooks.ts shell/src/api/domains/items.hooks.test.tsx
git commit -m "perf(shell): données précédentes gardées pendant un rechargement, plus de spinner (SHELL-04)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : `WidgetHost` mémoïsé, états de source stables (SHELL-06)

**Constats :** SHELL-06 (`DataContext.tsx:107-143` reconstruit `states` à chaque rendu ; `WidgetHost.tsx:64` le consomme ; 0 `memo`). Constat supplémentaire à la lecture : `AppRenderer.tsx:147` recrée `handleNavigate` à chaque rendu, `WidgetHost` recrée `user` : un `memo` naïf ne tiendrait pas.

**Files :**
- Modify : `shell/src/builder/DataContext.tsx` (fonction exportée `sameDataSourceState`, cache d'identité)
- Modify : `shell/src/builder/WidgetHost.tsx:48-140`
- Create : `shell/src/builder/WidgetHost.memo.test.tsx`

**Interfaces :**
- Produit : `sameDataSourceState(a: DataSourceState, b: DataSourceState): boolean` ; `WidgetHost` (même signature publique) ; corps interne `WidgetBody = memo(...)`.

- [ ] **Step 1 : test rouge**

`shell/src/builder/WidgetHost.memo.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// SHELL-06 : filtrer la source A ne doit pas re-rendre un widget lié à la source B.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { DataSource, ItemClient, WidgetItem } from "../api/types";
import type { AuthState } from "../auth/useAuth";
import { DataProvider, sameDataSourceState, useSetFilter } from "./DataContext";
import { _resetRegistry, registerWidget } from "./registry";
import { WidgetHost } from "./WidgetHost";

const authState: AuthState = {
  isLoading: false,
  isAuthenticated: true,
  username: "u",
  error: null,
  getAccessToken: () => "t",
  signIn: vi.fn(),
  signOut: vi.fn(),
};
vi.mock("../auth/useAuth", () => ({ useAuth: () => authState }));

const renders: Record<string, number> = {};
beforeEach(() => {
  _resetRegistry();
  for (const k of Object.keys(renders)) delete renders[k];
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => null,
    Component: ({ props, ctx }) => {
      const id = String(props.dataSourceId);
      renders[id] = (renders[id] ?? 0) + 1;
      return <p>{`${id}:${ctx.data?.records.length ?? "-"}`}</p>;
    },
  });
});

const sources: DataSource[] = [
  { id: "a", type: "features", service: "featureserv", layer: "la", query: {} },
  { id: "b", type: "features", service: "featureserv", layer: "lb", query: {} },
];
const item = (id: string): WidgetItem => ({ id, widget: "probe", x: 0, y: 0, w: 2, h: 2, props: { dataSourceId: id } });

function FilterA() {
  const setFilter = useSetFilter();
  return <button onClick={() => setFilter("a", { q: "x" })}>filtrer A</button>;
}

test("filtrer la source A ne re-rend pas le widget lié à B", async () => {
  const client = {
    queryDataSource: vi.fn(async (s: DataSource) =>
      s.id === "a" && s.query.q ? [] : [{ id: 1, properties: {} }],
    ),
    featuresUrl: vi.fn().mockReturnValue("https://fs/x"),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <DataProvider sources={sources}>
          <WidgetHost item={item("a")} mode="runtime" navigate={() => {}} />
          <WidgetHost item={item("b")} mode="runtime" navigate={() => {}} />
          <FilterA />
        </DataProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.getByText("b:1")).toBeInTheDocument());
  await waitFor(() => expect(screen.getByText("a:1")).toBeInTheDocument());
  const before = renders.b;
  await userEvent.click(screen.getByText("filtrer A"));
  await waitFor(() => expect(screen.getByText("a:0")).toBeInTheDocument());
  expect(renders.b).toBe(before);
});

test("sameDataSourceState compare resolvedSource par valeur et le reste par identité", () => {
  const records: never[] = [];
  const s = { loading: false, error: false, records, resolvedSource: sources[0] };
  expect(sameDataSourceState(s, { ...s, resolvedSource: { ...sources[0] } })).toBe(true);
  expect(sameDataSourceState(s, { ...s, records: [] })).toBe(false);
});
```

Run : `cd shell && npx vitest run src/builder/WidgetHost.memo.test.tsx` → FAIL (`sameDataSourceState` non exporté ; puis `renders.b` augmente).

- [ ] **Step 2 : `DataContext.tsx`**

1. Imports : ajouter `useEffect, useRef` à l'import React et `DataRecord` à l'import de types.
2. Au niveau module :

```ts
const EMPTY_RECORDS: DataRecord[] = [];

/** SHELL-06 : deux états de source équivalents gardent la même identité (memo des widgets). */
export function sameDataSourceState(a: DataSourceState, b: DataSourceState): boolean {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]) as Set<keyof DataSourceState>;
  for (const k of keys) {
    if (k === "resolvedSource") {
      if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) return false;
    } else if (!Object.is(a[k], b[k])) return false;
  }
  return true;
}
```

3. Dans `DataProvider`, avant `const states` : `const prevStates = useRef<Record<string, DataSourceState>>({});`
4. Dans la boucle : `records: r.data?.records ?? []` devient `records: r.data?.records ?? EMPTY_RECORDS`, et l'affectation `states[s.id] = { … }` devient :

```ts
    const next: DataSourceState = { /* objet actuel, inchangé */ };
    const prev = prevStates.current[s.id];
    states[s.id] = prev && sameDataSourceState(prev, next) ? prev : next;
```

5. Après la boucle : `useEffect(() => { prevStates.current = states; });`

- [ ] **Step 3 : `WidgetHost.tsx`**

Renommer le corps actuel de `WidgetHost` en `function WidgetBodyImpl({ item, mode, pages, navigate, breakpoint, theme, data }: { …props actuels…; data: DataSourceState | undefined })`, en y supprimant `const states = useDataStates();`, `const dsId = …` et `const data = …` (désormais reçu), et en remplaçant `const user = { name: username ?? "" };` par `const user = useMemo(() => ({ name: username ?? "" }), [username]);`. Puis :

```tsx
// SHELL-06 : le corps n'est re-rendu que si SA source, son item ou un contexte qu'il lit change.
const WidgetBody = memo(WidgetBodyImpl);

export function WidgetHost(props: {
  item: WidgetItem;
  mode: RenderMode;
  pages?: Page[];
  navigate?: (pageId: string) => void;
  breakpoint?: Breakpoint;
  theme?: Theme;
}) {
  const states = useDataStates();
  const dsId = props.item.props.dataSourceId as string | undefined;
  // handleNavigate d'AppRenderer change d'identité à chaque rendu : référence stable ici.
  const navRef = useRef(props.navigate);
  useEffect(() => {
    navRef.current = props.navigate;
  });
  const stableNavigate = useCallback((pageId: string) => navRef.current?.(pageId), []);
  return (
    <WidgetBody
      {...props}
      navigate={props.navigate ? stableNavigate : undefined}
      data={dsId ? states[dsId] : undefined}
    />
  );
}
```

Imports React : `Component, memo, useCallback, useEffect, useMemo, useRef, type ReactNode` ; type `DataSourceState` depuis `../api/types`.

- [ ] **Step 4 : vert + falsification**

Run : `cd shell && npx vitest run src/builder/WidgetHost.memo.test.tsx src/builder/WidgetHost.test.tsx src/builder/DataContext.test.tsx src/builder/AppRenderer.test.tsx`
Attendu : PASS. Falsification : remplacer `memo(WidgetBodyImpl)` par `WidgetBodyImpl` → le 1er test échoue (`renders.b` augmente) ; remettre.

Run : `cd shell && npx playwright test e2e/analytics-context.spec.ts e2e/app-builder-delete-widget.spec.ts --project=chromium` → PASS.

- [ ] **Step 5 : commit**

```bash
git add shell/src/builder/DataContext.tsx shell/src/builder/WidgetHost.tsx shell/src/builder/WidgetHost.memo.test.tsx
git commit -m "perf(shell): un widget ne se re-rend plus quand une autre source change (SHELL-06)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8 : un seul repli `unsupported` pour les clients partiels (SHELL-08, § 5)

**Constats :** SHELL-08 (`staticExport/StaticItemClient.ts:23` 177 stubs, `desktop/DesktopItemClient.ts:23` ~171 stubs, `unsupported()` copié).

**Choix (sobre et sûr) :** un `Proxy` ne doit renvoyer un rejet que pour un **nom de méthode d'`ItemClient`** : sinon `await client`, `toJSON`, `$$typeof` ou un `asymmetricMatch` de vitest recevraient une fonction. La liste des noms est un objet `satisfies Record<keyof ItemClient, …>` : le compilateur refuse un oubli comme un nom en trop, et il porte quelles méthodes sont optionnelles (un client partiel les laisse absentes : `client.queryDataSourcePage ? … : …`).

**Files :**
- Create : `shell/src/api/partialItemClient.ts`, `shell/src/api/partialItemClient.test.ts`
- Modify : `shell/src/staticExport/StaticItemClient.ts` (≈ 600 → ≈ 120 lignes), `shell/src/desktop/DesktopItemClient.ts` (≈ 716 → ≈ 280 lignes)

**Interfaces :**
- Produit : `partialItemClient(impl: PartialItemClientImpl, message: () => string): ItemClient` ; `type PartialItemClientImpl = Pick<ItemClient, RequiredSyncKeys> & Partial<ItemClient>` (les méthodes synchrones requises `invalidateDatasetCache`, `featuresUrl`, `attachmentFileUrl` doivent être fournies) ; `ITEM_CLIENT_METHODS` (objet `as const`).

- [ ] **Step 1 : test rouge**

`shell/src/api/partialItemClient.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { partialItemClient } from "./partialItemClient";

const client = partialItemClient(
  {
    invalidateDatasetCache() {},
    featuresUrl: () => "about:blank",
    attachmentFileUrl: () => "about:blank",
    async getAppConfig() {
      return { version: 1, kind: "app" } as never;
    },
  },
  () => "indisponible ici",
);

test("une méthode fournie est appelée", async () => {
  await expect(client.getAppConfig("x")).resolves.toMatchObject({ kind: "app" });
});
test("une méthode requise absente rejette avec le message", async () => {
  await expect(client.listItems({})).rejects.toThrow("indisponible ici");
});
test("une méthode optionnelle absente reste absente (garde `client.x ? … : …`)", () => {
  expect(client.queryDataSourcePage).toBeUndefined();
  expect(client.getAuthToken).toBeUndefined();
});
test("le client n'est jamais un thenable ni un objet piégé pour les outils", async () => {
  await expect(Promise.resolve(client)).resolves.toBe(client);
  expect((client as unknown as Record<string, unknown>).toJSON).toBeUndefined();
  expect((client as unknown as Record<string, unknown>).$$typeof).toBeUndefined();
});
```

Run : `cd shell && npx vitest run src/api/partialItemClient.test.ts` → FAIL (module absent).

- [ ] **Step 2 : `partialItemClient.ts`**

Générer la liste des méthodes depuis l'interface **courante** (elle aura grandi depuis le 2026-12-06 : 199 méthodes, dont 22 optionnelles) :

```bash
cd shell && awk '/^export interface ItemClient \{/{f=1;next} f&&/^}/{exit} f' src/api/types.ts \
  | grep -oE "^  [a-zA-Z]+\??[(<:]" | sed -E 's/^  //; s/[(<:]$//' \
  | awk '{ if ($0 ~ /\?$/) { sub(/\?$/, ""); print "  " $0 ": \"optional\"," } else print "  " $0 ": \"method\"," }'
```

Écrire `shell/src/api/partialItemClient.ts` en collant cette sortie dans `ITEM_CLIENT_METHODS` :

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-08 : repli unique des clients partiels (export statique, desktop). Une méthode non
// fournie rejette avec un message traduit ; une méthode OPTIONNELLE non fournie reste absente.
// Ajouter une méthode à ItemClient = une ligne ici (le compilateur l'exige), plus trois stubs.
import type { ItemClient } from "./types";

type OptionalKeys<T> = { [K in keyof T]-?: object extends Pick<T, K> ? K : never }[keyof T];
type SyncKeys<T> = {
  [K in keyof T]-?: T[K] extends (...args: never[]) => Promise<unknown> ? never : K;
}[keyof T];
type RequiredSyncKeys = Exclude<SyncKeys<ItemClient>, OptionalKeys<ItemClient>>;
export type PartialItemClientImpl = Pick<ItemClient, RequiredSyncKeys> & Partial<ItemClient>;

export const ITEM_CLIENT_METHODS = {
  listItems: "method",
  getItemFacets: "method",
  // … sortie de la commande ci-dessus, une ligne par méthode …
} as const satisfies Record<keyof ItemClient, "method" | "optional">;

type MarkedOptional = {
  [K in keyof typeof ITEM_CLIENT_METHODS]: (typeof ITEM_CLIENT_METHODS)[K] extends "optional" ? K : never;
}[keyof typeof ITEM_CLIENT_METHODS];
type Equal<A, B> = (<T>() => T extends A ? 1 : 2) extends <T>() => T extends B ? 1 : 2 ? true : false;
// Une méthode marquée "optional" doit l'être dans l'interface, et réciproquement.
export const _optionalMarksMatch: Equal<MarkedOptional, OptionalKeys<ItemClient>> = true;

const KINDS: Readonly<Record<string, "method" | "optional">> = ITEM_CLIENT_METHODS;

export function partialItemClient(impl: PartialItemClientImpl, message: () => string): ItemClient {
  return new Proxy(impl as ItemClient, {
    get(target, key, receiver) {
      if (Reflect.has(target, key)) return Reflect.get(target, key, receiver);
      if (typeof key !== "string" || KINDS[key] !== "method") return undefined;
      return () => Promise.reject(new Error(message()));
    },
  });
}
```

(Le commentaire `// … sortie …` est remplacé par la sortie réelle : aucune ligne de commentaire ne reste dans l'objet.)

Run : `cd shell && npx vitest run src/api/partialItemClient.test.ts && npx tsc --noEmit -p .` → PASS, 0 erreur.

- [ ] **Step 3 : migrer `StaticItemClient.ts`**

Supprimer la fonction `unsupported` et toutes les méthodes dont le corps est exactement `return unsupported();`. Outil jetable (non commité) :

```bash
cd shell && node -e '
const fs=require("fs");for(const f of process.argv.slice(1)){let s=fs.readFileSync(f,"utf8");const n=s.length;
s=s.replace(/^ {4}(async )?\w+\([^)]*\)(: [^{\n]+)? \{\n {6}return unsupported\(\);\n {4}\},\n/gm,"");
fs.writeFileSync(f,s);console.log(f,n,"->",s.length)}' src/staticExport/StaticItemClient.ts src/desktop/DesktopItemClient.ts
```

Puis, à la main, dans `StaticItemClient.ts` : `return {` devient `return partialItemClient({`, la fermeture `};` devient `}, () => t("staticExport.unsupported"));`, `import { partialItemClient } from "../api/partialItemClient";`, retirer les commentaires devenus orphelins (ceux qui précédaient un stub supprimé) et les imports de types inutilisés (`npx eslint` les signale). Garder `invalidateDatasetCache`, `featuresUrl`, `attachmentFileUrl` et toute méthode réellement implémentée. Mettre à jour le commentaire d'en-tête : « les méthodes sans sens hors backend rejettent via `partialItemClient` ».

- [ ] **Step 4 : migrer `DesktopItemClient.ts`** : même procédure, message `() => t(<clé actuelle utilisée par son unsupported()>)`.

- [ ] **Step 5 : vert**

Run : `cd shell && npx tsc --noEmit -p . && npx vitest run src/api/partialItemClient.test.ts src/staticExport src/desktop && npx eslint src/staticExport src/desktop src/api/partialItemClient.ts`
Run : `cd shell && npm run build:export-runtime && npm run build:desktop-runtime` → les deux bundles se construisent.
Run : `cd shell && npx playwright test e2e/app-export.spec.ts --project=chromium` (`ls e2e | grep -i export` pour les specs d'export statique) → PASS.
Rapport : nombre de lignes supprimées (`git diff --stat`).

- [ ] **Step 6 : commit**

```bash
git add shell/src/api/partialItemClient.ts shell/src/api/partialItemClient.test.ts shell/src/staticExport/StaticItemClient.ts shell/src/desktop/DesktopItemClient.ts
git commit -m "refactor(shell): un seul repli unsupported pour les clients partiels (SHELL-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9 : garde de parité DTO ↔ OpenAPI à cliquet + lot 1 (SHELL-09)

**Constats :** SHELL-09 (184 types manuscrits dans `api/types.ts`, 2 fichiers de parité : `meSchemaParity.types.ts`, `builderSchemaParity.types.ts`).

**Principe :** chaque type exporté par `api/types.ts` est soit **vérifié** (importé par un fichier `src/api/*Parity.types.ts` qui l'assère contre `components["schemas"]` à la compilation), soit **local** (ne traverse jamais le réseau, raison obligatoire), soit **en attente** (liste nominative qui ne peut que diminuer). `tsc --noEmit` prouve la parité ; le script prouve que la classification est complète.

**Files :**
- Create : `shell/scripts/check-dto-parity.mjs`, `shell/scripts/check-dto-parity.test.mjs`, `shell/scripts/dto-parity.json`, `shell/src/api/dtoParity.types.ts`
- Modify : `shell/package.json` (`lint`), `.github/workflows/ci.yml` (étape `node --test`), `shell/src/api/types.ts` (corrections de dérive révélées)

**Interfaces :**
- Produit : `dtoParityViolations({ typeNames: string[], verified: Set<string>, shellOnly: Record<string,string>, pending: string[] }): string[]` ; `dto-parity.json` = `{ "shellOnly": { "<Type>": "<raison>" }, "pending": ["<Type>", …] }` ; dans `dtoParity.types.ts`, `type Received<Shell, Core extends Shell>` (ce que le cœur renvoie est lisible par le shell) et `type Sent<Shell extends Core, Core>` (ce que le shell envoie est accepté par le cœur).

- [ ] **Step 1 : test rouge**

`shell/scripts/check-dto-parity.test.mjs` :

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { dtoParityViolations } from "./check-dto-parity.mjs";

const base = { typeNames: ["Item", "RenderMode", "Job"], verified: new Set(["Item"]), shellOnly: { RenderMode: "état UI" }, pending: ["Job"] };

test("classification complète : rien à signaler", () => {
  assert.deepEqual(dtoParityViolations(base), []);
});
test("un nouveau type sans parité ni classement est refusé", () => {
  const [v] = dtoParityViolations({ ...base, typeNames: [...base.typeNames, "Neuf"] });
  assert.match(v, /Neuf : type exporté sans parité/);
});
test("un type vérifié encore listé en attente doit sortir de la liste (cliquet)", () => {
  const [v] = dtoParityViolations({ ...base, verified: new Set(["Item", "Job"]) });
  assert.match(v, /Job : vérifié, à retirer de pending/);
});
test("une raison vide pour un type local est refusée", () => {
  const [v] = dtoParityViolations({ ...base, shellOnly: { RenderMode: "" } });
  assert.match(v, /RenderMode : raison manquante/);
});
test("une entrée qui ne correspond à aucun type est obsolète", () => {
  const [v] = dtoParityViolations({ ...base, pending: ["Job", "Disparu"] });
  assert.match(v, /Disparu : absent de api\/types\.ts/);
});
```

Run : `cd shell && node --test scripts/check-dto-parity.test.mjs` → FAIL (module absent).

- [ ] **Step 2 : le script**

`shell/scripts/check-dto-parity.mjs` :

```js
// SHELL-09 : chaque type exporté par src/api/types.ts est vérifié contre l'OpenAPI du cœur
// (importé par un src/api/*Parity.types.ts, contrôlé par tsc), local (raison) ou en attente
// (liste nominative de scripts/dto-parity.json qui ne peut que diminuer). Lancé par npm run lint.
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export function dtoParityViolations({ typeNames, verified, shellOnly, pending }) {
  const names = new Set(typeNames);
  const pend = new Set(pending);
  const out = [];
  for (const n of typeNames) {
    if (verified.has(n)) {
      if (pend.has(n)) out.push(`${n} : vérifié, à retirer de pending`);
    } else if (!(n in shellOnly) && !pend.has(n)) {
      out.push(`${n} : type exporté sans parité (src/api/*Parity.types.ts) ni classement (scripts/dto-parity.json)`);
    }
  }
  for (const [n, reason] of Object.entries(shellOnly)) {
    if (!reason.trim()) out.push(`${n} : raison manquante dans shellOnly`);
    if (!names.has(n)) out.push(`${n} : absent de api/types.ts (entrée obsolète)`);
  }
  for (const n of pend) if (!names.has(n)) out.push(`${n} : absent de api/types.ts (entrée obsolète)`);
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = join(fileURLToPath(new URL(".", import.meta.url)), "..");
  const types = readFileSync(join(root, "src/api/types.ts"), "utf8");
  const typeNames = [...types.matchAll(/^export (?:type|interface) (\w+)/gm)].map((m) => m[1]);
  const verified = new Set();
  for (const f of readdirSync(join(root, "src/api")).filter((f) => f.endsWith("Parity.types.ts"))) {
    const src = readFileSync(join(root, "src/api", f), "utf8");
    for (const m of src.matchAll(/import type \{([^}]+)\} from "\.\/types"/g))
      for (const n of m[1].split(",")) verified.add(n.trim());
  }
  const cfg = JSON.parse(readFileSync(join(root, "scripts/dto-parity.json"), "utf8"));
  const v = dtoParityViolations({ typeNames, verified, shellOnly: cfg.shellOnly, pending: cfg.pending });
  if (v.length) {
    console.error(v.join("\n"));
    process.exit(1);
  }
  console.log(`parité DTO : ${verified.size} vérifiés, ${Object.keys(cfg.shellOnly).length} locaux, ${cfg.pending.length} en attente`);
}
```

Run : `cd shell && node --test scripts/check-dto-parity.test.mjs` → 5 verts.

- [ ] **Step 3 : lot 1 des assertions**

`shell/src/api/dtoParity.types.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
/**
 * SHELL-09 — parité de compilation des DTO d'ItemClient avec l'OpenAPI du cœur.
 * Received<Shell, Core> : la réponse du cœur est lisible par le type manuscrit du shell.
 * Sent<Shell, Core> : le corps envoyé par le shell est accepté par le cœur.
 * Un type absent d'ici est classé dans scripts/dto-parity.json (garde : check-dto-parity.mjs).
 */
import type { components } from "./generated/core-schema";
import type {
  ApiKeyCreated,
  ApiKeySummary,
  DirectoryUser,
  FrequencyCatalogEntry,
  GeoLimit,
  GeocodeResult,
  Group,
  GroupClaimMapping,
  GroupMember,
  Impact,
  ImpactDependent,
  Item,
  ItemFacets,
  ItemPage,
  KeywordFacet,
  LanguageCatalogEntry,
  LicenseCatalogEntry,
  Lineage,
  LineageNode,
  LlmSettings,
  LlmSettingsWrite,
  MetadataCatalog,
  NotificationSummary,
  OwnerFacet,
  PrivilegeCatalogEntry,
  PurgeReceipt,
  Role,
  RoleCreateInput,
  RolePatchInput,
  SavedSqlQuery,
  ShareLinkInfo,
  Sharing,
  StatusFacet,
  UpdatePatch,
  UsageActorStat,
  UsageResourceStat,
  UsageSummary,
  UsageTask,
} from "./types";

type G = components["schemas"];
type Received<_Shell, _Core extends _Shell> = true;
type Sent<_Shell extends _Core, _Core> = true;

export type _Item = Received<Item, G["ItemRead"]>;
export type _ItemPage = Received<ItemPage, G["ItemPage"]>;
export type _ItemFacets = Received<ItemFacets, G["ItemFacets"]>;
export type _OwnerFacet = Received<OwnerFacet, G["OwnerFacet"]>;
export type _KeywordFacet = Received<KeywordFacet, G["KeywordFacet"]>;
export type _StatusFacet = Received<StatusFacet, G["StatusFacet"]>;
export type _UpdatePatch = Sent<UpdatePatch, G["ItemUpdatePatch"]>;
export type _Group = Received<Group, G["GroupRead"]>;
export type _GroupMember = Received<GroupMember, G["GroupMemberRead"]>;
export type _GroupClaimMapping = Received<GroupClaimMapping, G["ClaimMappingRead"]>;
export type _Sharing = Received<Sharing, G["Sharing"]>;
export type _ShareLinkInfo = Received<ShareLinkInfo, G["ShareLinkListItem"]>;
export type _GeoLimit = Received<GeoLimit, G["GeoLimitRead"]>;
export type _NotificationSummary = Received<NotificationSummary, G["NotificationRead"]>;
export type _ApiKeySummary = Received<ApiKeySummary, G["ApiKeyRead"]>;
export type _ApiKeyCreated = Received<ApiKeyCreated, G["ApiKeyCreated"]>;
export type _Role = Received<Role, G["RoleRead"]>;
export type _RoleCreateInput = Sent<RoleCreateInput, G["RoleCreate"]>;
export type _RolePatchInput = Sent<RolePatchInput, G["RolePatch"]>;
export type _PrivilegeCatalogEntry = Received<PrivilegeCatalogEntry, G["PrivilegeCatalogEntry"]>;
export type _UsageSummary = Received<UsageSummary, G["UsageSummaryRead"]>;
export type _UsageTask = Received<UsageTask, G["UsageTaskRead"]>;
export type _UsageActorStat = Received<UsageActorStat, G["UsageActorStatRead"]>;
export type _UsageResourceStat = Received<UsageResourceStat, G["UsageResourceStatRead"]>;
export type _LlmSettings = Received<LlmSettings, G["LlmSettingsRead"]>;
export type _LlmSettingsWrite = Sent<LlmSettingsWrite, G["LlmSettingsWrite"]>;
export type _SavedSqlQuery = Received<SavedSqlQuery, G["SavedQueryRead"]>;
export type _MetadataCatalog = Received<MetadataCatalog, G["MetadataCatalog"]>;
export type _LicenseCatalogEntry = Received<LicenseCatalogEntry, G["LicenseCatalogEntry"]>;
export type _FrequencyCatalogEntry = Received<FrequencyCatalogEntry, G["FrequencyCatalogEntry"]>;
export type _LanguageCatalogEntry = Received<LanguageCatalogEntry, G["LanguageCatalogEntry"]>;
export type _Impact = Received<Impact, G["ImpactRead"]>;
export type _ImpactDependent = Received<ImpactDependent, G["DependentRead"]>;
export type _Lineage = Received<Lineage, G["LineageRead"]>;
export type _LineageNode = Received<LineageNode, G["LineageNodeRead"]>;
export type _PurgeReceipt = Received<PurgeReceipt, G["PurgeReceiptResponse"]>;
export type _GeocodeResult = Received<GeocodeResult, G["GeocodeResult"]>;
export type _DirectoryUser = Received<DirectoryUser, G["UserSummary"]>;
```

**À vérifier d'abord (piège n°3) :** chaque nom de schéma contre `src/api/generated/core-schema.d.ts` **régénéré** (`grep -n "        <Nom>: {"`). Les noms ci-dessus existent au 2026-12-06 sauf peut-être `UserSummary` (annuaire) : si un schéma manque (route sans `response_model` ou derrière un flag éteint à l'export), retirer la paire d'ici et mettre le type en `pending`.

Run : `cd shell && npx tsc --noEmit -p .` — chaque erreur `does not satisfy the constraint` est une **dérive réelle** : corriger le type manuscrit dans `types.ts` pour refléter le cœur (le cœur fait foi : champ manquant, littéral trop large, `bbox` tuple vs `number[]`…), ou, si le type sert aussi d'état local plus étroit, remplacer le type manuscrit par un alias dérivé (`export type X = components["schemas"]["…"]`). Lister chaque dérive corrigée dans le rapport de tâche.

- [ ] **Step 4 : classement initial**

`shell/scripts/dto-parity.json` : `shellOnly` (types qui ne traversent jamais le réseau, raison obligatoire) :

```json
{
  "shellOnly": {
    "ItemClient": "interface du sas, pas un DTO",
    "RenderMode": "mode de rendu d'AppRenderer (edit/preview/runtime)",
    "DataSourceState": "état React d'une source dans DataContext",
    "ListItemsParams": "paramètres de requête de GET /items, pas un corps",
    "ItemScope": "valeur d'un paramètre de requête",
    "ItemSort": "valeur d'un paramètre de requête",
    "PageParams": "paramètres de pagination côté shell",
    "CopilotSurface": "surface d'UI où le copilote est monté",
    "ThemeColors": "couleurs résolues pour le rendu, dérivées du thème"
  },
  "pending": []
}
```

Run : `cd shell && node scripts/check-dto-parity.mjs` : il liste tous les types non classés. Les ajouter à `pending` (ordre alphabétique). Un type dont le schéma existe et qui passe trivialement va plutôt dans `dtoParity.types.ts`.

- [ ] **Step 5 : branchement**

`shell/package.json`, script `lint` : ajouter ` && node scripts/check-dto-parity.mjs` en fin de chaîne. `.github/workflows/ci.yml` : ` scripts/check-dto-parity.test.mjs` en fin de l'étape `node --test` du job `shell`.

Run : `cd shell && node --test scripts/check-dto-parity.test.mjs && node scripts/check-dto-parity.mjs && npx tsc --noEmit -p . && npx vitest run src/api/meSchemaParity.test.ts src/api/itemClient.test.ts && actionlint .github/workflows/ci.yml`
Attendu : vert ; `parité DTO : N vérifiés, 9 locaux, M en attente` (noter N et M).

Falsification : ajouter `export type Bidon = { a: string };` à `types.ts` → `check-dto-parity.mjs` échoue (`Bidon : type exporté sans parité`) ; retirer. Ajouter un champ requis inexistant à `Group` → `tsc` échoue sur `_Group` ; retirer.

- [ ] **Step 6 : commit**

```bash
git add shell/scripts/check-dto-parity.mjs shell/scripts/check-dto-parity.test.mjs shell/scripts/dto-parity.json shell/src/api/dtoParity.types.ts shell/src/api/types.ts shell/package.json .github/workflows/ci.yml
git commit -m "test(shell): parité DTO ↔ OpenAPI à cliquet, lot catalogue/identité/administration (SHELL-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10 : parité DTO, lot 2 (données, automatisation, documents de config)

**Constats :** SHELL-09 (suite).

**Files :**
- Modify : `shell/src/api/dtoParity.types.ts`, `shell/scripts/dto-parity.json` (retraits de `pending`), `shell/src/api/types.ts` (dérives)

**Interfaces :** consomme `Received`/`Sent` et la garde (tâche 9).

- [ ] **Step 1 : assertions (rouge attendu sur les dérives)**

Ajouter à `dtoParity.types.ts` (et aux imports depuis `./types`) :

```ts
// Données
export type _CollectionProfile = Received<CollectionProfile, G["CollectionProfileResponse"]>;
export type _CollectionColumnProfile = Received<CollectionColumnProfile, G["ColumnProfile"]>;
export type _CollectionRelation = Received<CollectionRelation, G["RelationOut"]>;
export type _RelatedRecords = Received<RelatedRecords, G["RelatedRecords"]>;
export type _AttachmentSummary = Received<AttachmentSummary, G["AttachmentRead"]>;
export type _EmptyCollectionColumn = Sent<EmptyCollectionColumn, G["EmptyCollectionColumn"]>;
export type _CreateEmptyCollectionInput = Sent<CreateEmptyCollectionInput, G["EmptyCollectionCreate"]>;
export type _CollectionCreateInput = Sent<CollectionCreateInput, G["CollectionCreate"]>;
export type _CollectionPatchInput = Sent<CollectionPatchInput, G["CollectionPatch"]>;
export type _FieldDomain = Received<FieldDomain, G["FieldDomain"]>;
export type _MapIconOut = Received<MapIconOut, G["MapIconOut"]>;
export type _TenantBasemapOut = Received<TenantBasemapOut, G["BasemapOut"]>;
export type _ConfigRevisionInfo = Received<ConfigRevisionInfo, G["RevisionInfo"]>;
// Automatisation
export type _SecretSummary = Received<SecretSummary, G["ConnectorSecretOut"]>;
export type _HarvestSourceCreateInput = Sent<HarvestSourceCreateInput, G["HarvestSourceCreate"]>;
export type _HarvestSourcePatchInput = Sent<HarvestSourcePatchInput, G["HarvestSourcePatch"]>;
export type _ExtensionCreateInput = Sent<ExtensionCreateInput, G["ExtensionCreate"]>;
export type _ExtensionPatchInput = Sent<ExtensionPatchInput, G["ExtensionPatch"]>;
export type _AlertRuleSummary = Received<AlertRuleSummary, G["AlertRuleSummary"]>;
export type _AlertRulePayload = Sent<AlertRulePayload, G["AlertRulePayload"]>;
export type _AlertCondition = Sent<AlertCondition, G["AlertCondition"]>;
export type _ReportSchedulePayload = Sent<ReportSchedulePayload, G["ReportSchedulePayload"]>;
export type _ReportRunStatus = Received<ReportRunStatus, G["ReportRunStatus"]>;
export type _PipelinePayload = Sent<PipelinePayload, G["PipelinePayload"]>;
export type _PipelineNode = Sent<PipelineNode, G["PipelineNode"]>;
export type _PipelineEdge = Sent<PipelineEdge, G["PipelineEdge"]>;
export type _PipelineParameter = Sent<PipelineParameter, G["PipelineParameter"]>;
export type _PipelineRetryPolicy = Sent<PipelineRetryPolicy, G["PipelineRetryPolicy"]>;
export type _PipelineRefreshPolicy = Sent<PipelineRefreshPolicy, G["PipelineRefreshPolicy"]>;
export type _PipelineCanvasNote = Sent<PipelineCanvasNote, G["PipelineCanvasNote"]>;
// Documents de config (sens « envoyé », comme builderSchemaParity.types.ts)
export type _BookmarkPayload = Sent<BookmarkPayload, G["BookmarkPayload"]>;
export type _BookmarkCrossFilterEntry = Sent<BookmarkCrossFilterEntry, G["BookmarkCrossFilterEntry"]>;
export type _DatasetColumnMeta = Sent<DatasetColumnMeta, G["DatasetColumnMeta"]>;
export type _DatasetMetric = Sent<DatasetMetric, G["DatasetMetric"]>;
export type _PopupConfig = Sent<PopupConfig, G["PopupConfig"]>;
export type _PopupField = Sent<PopupField, G["PopupField"]>;
export type _ClusterConfig = Sent<ClusterConfig, G["ClusterConfig"]>;
export type _LayerFilterClause = Sent<LayerFilterClause, G["LayerFilterClause"]>;
export type _AtlasConfig = Sent<AtlasConfig, G["AtlasConfig"]>;
export type _MapTerrainConfig = Sent<MapTerrainConfig, G["MapTerrain"]>;
export type _MapTimePlayerConfig = Sent<MapTimePlayerConfig, G["MapTimePlayer"]>;
export type _PrintLayoutConfig = Sent<PrintLayoutConfig, G["PrintLayout"]>;
export type _BaseMap = Sent<BaseMap, G["BaseMap"]>;
export type _MapViewport = Sent<MapViewport, G["MapView"]>;
export type _Page = Sent<Page, G["Page"]>;
export type _AppLayout = Sent<AppLayout, G["Layout"]>;
export type _WidgetItem = Sent<WidgetItem, G["LayoutItem"]>;
export type _ActionMessage = Sent<ActionMessage, G["Message"]>;
export type _AppConfig = Sent<AppConfig, G["BuilderConfig"]>;
```

**À vérifier d'abord :** même contrôle des noms de schéma que la tâche 9 ; `ActionMessage.from` ↔ alias `from` de `Message` (`from_` Python, `alias="from"`) ; `AppConfig` peut porter des champs que `BuilderConfig` déclare dans un autre ordre de littéraux : corriger le shell.

- [ ] **Step 2 : corriger les dérives** (même règle que la tâche 9, étape 3 ; le cœur fait foi ; lister chaque correction).
- [ ] **Step 3 : cliquet** : retirer de `pending` chaque type désormais importé. Run : `cd shell && node scripts/check-dto-parity.mjs && npx tsc --noEmit -p . && npx vitest run src/api/itemClient.test.ts src/builder/AppRenderer.test.tsx src/pages/PipelineBuilderPage.test.tsx`
Attendu : vert ; `M` (en attente) a baissé d'au moins 45 ; les types restants en attente sont ceux dont le schéma n'existe pas dans `openapi.json` (routes sans `response_model` ou derrière un flag) : ils dépendent de v0.6 CONTRACT (CORE-02), à noter dans « Écarts ».
- [ ] **Step 4 : commit**

```bash
git add shell/src/api/dtoParity.types.ts shell/scripts/dto-parity.json shell/src/api/types.ts
git commit -m "test(shell): parité DTO, lot données/automatisation/documents de config (SHELL-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11 : schéma des props de widget côté cœur, publié et appliqué à l'écriture (SHELL-10)

**Constats :** SHELL-10 (`core/app/configs/schemas.py:61` `props: dict` ; le MCP et le copilote ne peuvent pas valider une config de widget).

**Choix :** un modèle Pydantic par type natif (sauf `map`, D13 / couloir F) ; scalaires typés acceptant aussi une liaison `{"$expr": "<CEL>"}` (`builder/exprBindings.ts`) ; **clé inconnue tolérée en v0.5** (`extra="allow"`, gel strict en v0.6 avec le contrat 1.0) ; validation à l'écriture seulement, par `document_warnings` (les configs stockées restent lisibles, l'écart remonte en `warnings`), y compris les widgets imbriqués (`props.items` d'une modale/d'un tiroir, onglets) via `widget_nodes`. Publication : `x-widgetProps` dans `GET /v1/schemas/app-config` (donc aussi la ressource MCP `schema://app-config`) et composants OpenAPI injectés dans `_openapi()` (types TS générés, tâche 13). **Aucune route nouvelle.**

**Files :**
- Create : `core/app/configs/widget_props.py`, `core/tests/test_widget_props.py`
- Modify : `core/app/configs/document_validation.py:148-170` (`_layout_errors`)
- Modify : `core/app/configs/schemas.py:810-816` (`app_config_json_schema`)
- Modify : `core/app/main.py:284-311` (`_openapi`, 2 lignes)
- Regenerate : `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl` (ligne `configs-schema-publier-le-schema-json-d-appconfig-en-http` : description complétée)

**Interfaces :**
- Produit : `WIDGET_PROPS: dict[str, type[WidgetProps]]`, `widget_props_errors(node: dict) -> list[str]`, `widget_props_json_schema() -> dict`, `widget_props_openapi_components() -> dict[str, dict]`, modèles `ExprBinding`, `WidgetProps`, `WidgetPropsCatalog` (un champ optionnel par type) ; composants OpenAPI `WidgetPropsCatalog`, `<Type>WidgetProps`, `ExprBinding`.
- Pour le couloir F (D13) : ajouter `MapWidgetProps` à `WIDGET_PROPS` et à `WidgetPropsCatalog`, retirer `"map"` de `UNSCHEMATIZED` dans le test.

- [ ] **Step 1 : test rouge**

`core/tests/test_widget_props.py` :

```python
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path

from app.configs.document_validation import document_warnings
from app.configs.schemas import BuilderConfig, app_config_json_schema
from app.configs.widget_props import WIDGET_PROPS, widget_props_errors
from app.configs.widget_registry import BUILTIN_WIDGET_TYPES

ROOT = Path(__file__).resolve().parents[2]
UNSCHEMATIZED = {"map"}  # D13 : schéma posé par le couloir v0.5-F


def _app(items: list[dict]) -> BuilderConfig:
    return BuilderConfig.model_validate(
        {"version": 1, "kind": "app", "layout": {"type": "grid", "items": items}}
    )


def test_every_builtin_widget_has_a_props_schema() -> None:
    assert set(WIDGET_PROPS) == BUILTIN_WIDGET_TYPES - UNSCHEMATIZED


def test_typed_prop_is_rejected_with_widget_and_field() -> None:
    errs = widget_props_errors({"id": "g1", "widget": "gallery", "props": {"limit": "beaucoup"}})
    assert errs and "widget 'g1'" in errs[0] and "limit" in errs[0]


def test_expression_binding_is_accepted_for_a_scalar() -> None:
    assert widget_props_errors({"id": "t", "widget": "text", "props": {"text": {"$expr": "vars.x"}}}) == []


def test_unknown_key_is_tolerated_in_v05() -> None:
    assert widget_props_errors({"id": "t", "widget": "text", "props": {"legacy": 1}}) == []


def test_extension_widget_is_not_validated_here() -> None:
    assert widget_props_errors({"id": "x", "widget": "acme.thing", "props": {"limit": "?"}}) == []


def test_nested_widget_in_modal_is_validated() -> None:
    cfg = _app(
        [
            {
                "id": "m",
                "widget": "modal",
                "x": 0,
                "y": 0,
                "w": 2,
                "h": 1,
                "props": {
                    "title": "M",
                    "items": [{"id": "g", "widget": "gallery", "x": 0, "y": 0, "w": 1, "h": 1, "props": {"limit": "?"}}],
                },
            }
        ]
    )
    assert any("widget 'g'" in e for e in document_warnings(cfg))


def test_templates_corpus_validates() -> None:
    """Gabarits du cœur et du shell : la forme réelle écrite aujourd'hui."""
    for path in (ROOT / "core/app/configs/builder_templates.json", ROOT / "shell/src/builder/templates.data.json"):
        from app.configs.document_validation import widget_nodes

        for node in widget_nodes(json.loads(path.read_text(encoding="utf-8"))):
            assert widget_props_errors(node) == [], (path.name, node.get("id"))


def test_published_in_app_config_schema() -> None:
    schema = app_config_json_schema()
    assert "gallery" in schema["x-widgetProps"]["properties"]
```

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_shell uv run pytest tests/test_widget_props.py -q --basetemp=$SCRATCH/pt-v05g`
Attendu : FAIL (`ModuleNotFoundError: app.configs.widget_props`).

- [ ] **Step 2 : `widget_props.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""SHELL-10 : schéma des props de chaque widget natif du shell.

Une prop scalaire accepte aussi une liaison `{"$expr": "<CEL>"}` évaluée côté shell
(shell/src/builder/exprBindings.ts). v0.5 : clé inconnue tolérée (extra="allow") ; le gel
strict arrive avec le contrat 1.0 (v0.6). Validé à l'écriture par document_validation ;
publié dans /schemas/app-config (x-widgetProps) et dans l'OpenAPI (types TS du shell).
`map` est absent : D13 (le widget carte référence un item map), couloir v0.5-F.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError


class ExprBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    expr: str = Field(alias="$expr")


BStr = str | ExprBinding
BNum = float | ExprBinding
BInt = int | ExprBinding
BBool = bool | ExprBinding
Objs = list[dict[str, Any]]


class WidgetProps(BaseModel):
    model_config = ConfigDict(extra="allow")


class TextWidgetProps(WidgetProps):
    text: BStr = ""
    dataSourceId: str = ""


class ImageWidgetProps(WidgetProps):
    src: BStr = ""
    alt: BStr = ""


class ButtonWidgetProps(WidgetProps):
    label: BStr = ""
    href: BStr = ""


class ListWidgetProps(WidgetProps):
    dataSourceId: str = ""
    titleField: str = ""


class TableWidgetProps(WidgetProps):
    dataSourceId: str = ""
    columns: Objs = Field(default_factory=list)
    pageSize: BInt | None = None


class ChartWidgetProps(WidgetProps):
    dataSourceId: str = ""
    chartType: str = "bar"
    categoryField: str = ""
    valueField: str = ""
    stack: BBool = False
    legend: BBool = True
    zoom: BBool = False
    xAxisType: str = "category"
    yAxisType: str = "value"
    yAxisFormat: str = ""
    yAxisUnit: BStr = ""
    title: BStr = ""
    advancedOption: str = ""
    compareEnabled: BBool = False
    comparePeriod: str | None = None
    encodings: dict[str, Any] | None = None


class IndicatorWidgetProps(WidgetProps):
    dataSourceId: str = ""
    label: BStr = ""
    agg: str = "count"
    field: str = ""
    referencePeriod: str | None = None
    sparkline: BBool = False
    criticalWhen: str | None = None
    warningWhen: str | None = None


class PivotWidgetProps(WidgetProps):
    dataSourceId: str = ""
    encodings: dict[str, Any] = Field(default_factory=dict)
    title: BStr = ""


class FilterWidgetProps(WidgetProps):
    field: str = ""
    label: BStr = ""


class SourceFilterWidgetProps(WidgetProps):
    dataSourceId: str = ""
    field: str = ""
    label: BStr = ""


class DateRangeFilterWidgetProps(WidgetProps):
    label: BStr = ""
    presets: list[str] | None = None  # tâche 16


class TimePlayerWidgetProps(WidgetProps):
    from_: str | None = Field(default=None, alias="from")
    to: str | None = None
    stepDays: BInt = 1
    windowDays: BInt = 7
    intervalMs: BInt = 1000
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class VariableInputWidgetProps(WidgetProps):
    variableId: str = ""
    label: BStr = ""


class FormWidgetProps(WidgetProps):
    dataSourceId: str = ""
    fields: Objs = Field(default_factory=list)
    submitLabel: BStr = ""
    geometryType: str | None = None
    mobile: bool = False
    showMyEntries: bool = False


class DrawerWidgetProps(WidgetProps):
    title: BStr = ""
    items: Objs = Field(default_factory=list)
    side: str = "right"


class ModalWidgetProps(WidgetProps):
    title: BStr = ""
    items: Objs = Field(default_factory=list)
    wide: bool = False


class TabsWidgetProps(WidgetProps):
    tabs: Objs = Field(default_factory=list)


class NavWidgetProps(WidgetProps):
    direction: str = "horizontal"


class GalleryWidgetProps(WidgetProps):
    type: str = ""
    tag: str = ""
    limit: BInt = 12
    columns: BInt = 3


class HeroWidgetProps(WidgetProps):
    title: BStr = ""
    subtitle: BStr = ""
    backgroundImageUrl: BStr = ""
    ctaLabel: BStr = ""
    ctaHref: BStr = ""
    align: str = "left"


class RichSectionWidgetProps(WidgetProps):
    markdown: BStr = ""


class DatasetCardWidgetProps(WidgetProps):
    dataSourceId: str = ""
    showDownload: BBool = True
    title: BStr = ""


class FeatureReportWidgetProps(WidgetProps):
    titleTemplate: BStr = ""
    fields: Objs = Field(default_factory=list)


class BasemapGalleryWidgetProps(WidgetProps):
    title: BStr = ""


class SwipeWidgetProps(WidgetProps):
    leftStyle: str = ""
    rightStyle: str = ""
    layers: Objs = Field(default_factory=list)
    center: list[float] | None = None
    zoom: BNum | None = None


class EmptyWidgetProps(WidgetProps):
    """addressSearch, analysis, directions : aucune prop configurable."""


WIDGET_PROPS: dict[str, type[WidgetProps]] = {
    "addressSearch": EmptyWidgetProps,
    "analysis": EmptyWidgetProps,
    "basemapGallery": BasemapGalleryWidgetProps,
    "button": ButtonWidgetProps,
    "chart": ChartWidgetProps,
    "datasetCard": DatasetCardWidgetProps,
    "dateRangeFilter": DateRangeFilterWidgetProps,
    "directions": EmptyWidgetProps,
    "drawer": DrawerWidgetProps,
    "featureReport": FeatureReportWidgetProps,
    "filter": FilterWidgetProps,
    "form": FormWidgetProps,
    "gallery": GalleryWidgetProps,
    "hero": HeroWidgetProps,
    "image": ImageWidgetProps,
    "indicator": IndicatorWidgetProps,
    "list": ListWidgetProps,
    "modal": ModalWidgetProps,
    "nav": NavWidgetProps,
    "pivot": PivotWidgetProps,
    "richSection": RichSectionWidgetProps,
    "selectFilter": SourceFilterWidgetProps,
    "sliderFilter": SourceFilterWidgetProps,
    "swipe": SwipeWidgetProps,
    "table": TableWidgetProps,
    "tabs": TabsWidgetProps,
    "text": TextWidgetProps,
    "timePlayer": TimePlayerWidgetProps,
    "variableInput": VariableInputWidgetProps,
}

WidgetPropsCatalog = type(
    "WidgetPropsCatalog",
    (BaseModel,),
    {
        "__annotations__": {k: v | None for k, v in WIDGET_PROPS.items()},
        **{k: None for k in WIDGET_PROPS},
        "__doc__": "Props de chaque widget natif, par type (SHELL-10).",
    },
)


def widget_props_errors(node: dict) -> list[str]:
    model = WIDGET_PROPS.get(str(node.get("widget")))
    if model is None:  # type d'extension ou `map` : validé ailleurs
        return []
    try:
        model.model_validate(node.get("props") or {})
    except ValidationError as exc:
        name = node.get("id") or node.get("widget")
        return [
            f"widget '{name}' props.{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
            for e in exc.errors()
        ]
    return []


def widget_props_json_schema() -> dict:
    return TypeAdapter(WidgetPropsCatalog).json_schema()


def widget_props_openapi_components() -> dict[str, dict]:
    schema = TypeAdapter(WidgetPropsCatalog).json_schema(ref_template="#/components/schemas/{model}")
    defs = schema.pop("$defs", {})
    defs["WidgetPropsCatalog"] = schema
    return defs
```

**Vérifier chaque type contre l'usage réel** avant l'étape 3 : `grep -n "props\.<nom>\|props as " shell/src/builder/widgets/<fichier>.tsx`. Si un widget écrit une forme qui contredit le modèle (ex. `sparkline` objet, `comparePeriod` nul), **corriger le modèle**, jamais le widget. `WidgetPropsCatalog` par `type()` évite 29 champs recopiés à la main ; si mypy le refuse, écrire la classe explicitement (un champ `<type>: <Modèle> | None = None` par entrée du dict).

- [ ] **Step 3 : branchement**

`document_validation.py` : `from app.configs.widget_props import widget_props_errors` ; dans `_layout_errors`, après `widgets = _widget_ids(...)` :

```python
    # SHELL-10 : props typées de chaque widget, imbriqués compris (props.items, onglets).
    for node in widget_nodes([lay.model_dump() for lay in layouts]):
        errs += widget_props_errors(node)
```

`schemas.py`, `app_config_json_schema()` :

```python
    from app.configs.widget_props import widget_props_json_schema

    schema = BuilderConfig.model_json_schema()
    schema["x-widgetProps"] = widget_props_json_schema()
    return schema
```

(Import local : `widget_props` n'importe rien de `schemas`, mais l'import en tête est aussi acceptable si `lint-imports` et un import circulaire ne s'y opposent pas ; garder la forme qui passe.)

`main.py`, dans `_openapi()`, juste avant `app.openapi_schema = schema` :

```python
        # SHELL-10 : props des widgets publiées comme composants (types TS du shell).
        schema["components"].setdefault("schemas", {}).update(widget_props_openapi_components())
```

et `from app.configs.widget_props import widget_props_openapi_components` avec les imports `app.configs` existants.

- [ ] **Step 4 : vert**

Run : la commande cœur sur `tests/test_widget_props.py tests/test_configs_schemas.py tests/test_config_read_warnings.py tests/test_configs_models.py tests/test_app_config_message_ids.py tests/test_configs_guest_access_routes.py` → PASS. Un échec dans un test existant = une config de test qui écrit une prop mal typée : corriger le modèle si la forme est légitime dans le shell, sinon corriger la donnée de test en le consignant.

Falsification : changer `limit: BInt` en `limit: str` → `test_typed_prop_is_rejected…` échoue ; remettre.

Run : `cd core && uv run ruff check app/configs tests/test_widget_props.py && uv run ruff format --check app/configs tests/test_widget_props.py && uv run lint-imports`

- [ ] **Step 5 : OpenAPI + types TS**

Run : l'incantation de régénération (Global Constraints). Attendu : `core-schema.d.ts` contient `WidgetPropsCatalog`, `GalleryWidgetProps`, `ExprBinding`.
Run : `cd shell && npx tsc --noEmit -p . && npx vitest run src/builder/widgets/builtinWidgetTypes.test.ts` → vert.

Inventaire : compléter la `description` de la ligne `configs-schema-publier-le-schema-json-d-appconfig-en-http` par « Depuis SHELL-10 : porte aussi `x-widgetProps` (schéma des props de chaque widget natif), validé à l'écriture. » et ajouter `core/app/configs/widget_props.py` à `preuve`.

- [ ] **Step 6 : commit**

```bash
git add core/app/configs/widget_props.py core/tests/test_widget_props.py core/app/configs/document_validation.py core/app/configs/schemas.py core/app/main.py core/openapi.json shell/src/api/generated/core-schema.d.ts docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(core): schéma des props de chaque widget, publié et validé à l'écriture (SHELL-10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : parité registre du shell ↔ schéma des props

**Constats :** SHELL-10 (dérive non détectée entre les props qu'un widget lit et celles que le cœur déclare).

**Files :**
- Create : `shell/src/builder/widgets/widgetPropsParity.test.ts`

**Interfaces :** consomme `components.schemas.WidgetPropsCatalog` de `core/openapi.json` (tâche 11) et `registerBuiltinWidgets()`, `listWidgets()`.

- [ ] **Step 1 : le test**

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-10 : chaque prop qu'un widget natif déclare (defaultProps) ou lit (`props.x`) est
// déclarée dans son schéma côté cœur (core/openapi.json, WidgetPropsCatalog). vitest tourne
// avec cwd = shell/ (même patron que builtinWidgetTypes.test.ts).
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { beforeEach, expect, test } from "vitest";
import { _resetRegistry, listWidgets } from "../registry";
import { registerBuiltinWidgets } from "./index";

const UNSCHEMATIZED = new Set(["map"]); // D13, couloir v0.5-F
type Schema = { properties?: Record<string, unknown>; $ref?: string; anyOf?: Schema[] };
const openapi = JSON.parse(readFileSync(resolve(process.cwd(), "../core/openapi.json"), "utf8"));
const comps: Record<string, Schema> = openapi.components.schemas;
const catalog = comps.WidgetPropsCatalog.properties as Record<string, Schema>;

function propsOf(type: string): Set<string> {
  const entry = catalog[type];
  const ref = (entry.$ref ?? entry.anyOf?.find((s) => s.$ref)?.$ref ?? "").split("/").pop()!;
  return new Set(Object.keys(comps[ref].properties ?? {}));
}

beforeEach(() => _resetRegistry());

test("chaque widget natif a un schéma de props", () => {
  registerBuiltinWidgets();
  const missing = listWidgets()
    .map((w) => w.type)
    .filter((t) => !UNSCHEMATIZED.has(t) && !(t in catalog));
  expect(missing).toEqual([]);
});

test("defaultProps de chaque widget ⊆ schéma", () => {
  registerBuiltinWidgets();
  const extra = listWidgets()
    .filter((w) => !UNSCHEMATIZED.has(w.type))
    .flatMap((w) => Object.keys(w.defaultProps).filter((k) => !propsOf(w.type).has(k)).map((k) => `${w.type}.${k}`));
  expect(extra).toEqual([]);
});

test("toute lecture `props.x` d'un fichier de widget est déclarée dans un schéma de ce fichier", () => {
  registerBuiltinWidgets();
  const dir = resolve(process.cwd(), "src/builder/widgets");
  const undeclared: string[] = [];
  for (const f of readdirSync(dir).filter((f) => f.endsWith(".tsx") && !f.endsWith(".test.tsx"))) {
    const src = readFileSync(resolve(dir, f), "utf8");
    // `registerWidget<WidgetPropsOf<"x">>({` après la tâche 13 : le générique est sauté.
    const types = [...src.matchAll(/registerWidget[^(]*\(\{\s*type: "(\w+)"/g)].map((m) => m[1]);
    const schematized = types.filter((t) => !UNSCHEMATIZED.has(t));
    if (schematized.length === 0) continue;
    const declared = new Set(schematized.flatMap((t) => [...propsOf(t)]));
    // `item.props.x` (widgets imbriqués d'un tiroir/onglet) n'est pas une prop de CE widget.
    for (const m of src.matchAll(/(?<![.\w])props\??\.([a-zA-Z_]+)/g))
      if (!declared.has(m[1])) undeclared.push(`${f}: props.${m[1]}`);
  }
  expect([...new Set(undeclared)]).toEqual([]);
});
```

- [ ] **Step 2 : faire passer**

Run : `cd shell && npx vitest run src/builder/widgets/widgetPropsParity.test.ts`
Chaque écart listé = une prop réelle oubliée par la tâche 11 : l'ajouter au modèle du cœur (type vérifié dans le widget), régénérer OpenAPI + types, relancer, jusqu'au vert. `TimePlayerWidgetProps.from_` est publié sous l'alias `from` (`by_alias`) : s'il apparaît comme `from_`, poser `serialization_alias="from"` ou vérifier que le schéma JSON utilise bien l'alias.

Falsification : ajouter temporairement `String(props.inventee)` dans `hero.tsx` → le 3e test échoue sur `hero.tsx: props.inventee` ; retirer.

Run : la commande cœur sur `tests/test_widget_props.py` (si le modèle a changé).

- [ ] **Step 3 : commit**

```bash
git add shell/src/builder/widgets/widgetPropsParity.test.ts core/app/configs/widget_props.py core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "test(shell): parité des props lues par chaque widget avec leur schéma (SHELL-10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13 : props typées dans le shell, cliquet des coercions

**Constats :** SHELL-10 (148 coercitions `String(props.x)`/`Number(props.x)` dans `builder/widgets`, 0 type de props).

**Files :**
- Create : `shell/src/builder/widgetProps.ts`, `shell/src/test/propCoercionGuard.test.ts`, `shell/src/test/propCoercionBaseline.json`
- Modify : `shell/src/builder/registry.ts` (paramètre de type de `registerWidget`), `shell/src/builder/widgets/{gallery,hero,timePlayer,dateRangeFilter,richSection,basemapGallery,datasetCard,navigation}.tsx`

**Interfaces :**
- Consomme : `components["schemas"]["WidgetPropsCatalog"]` (tâche 11).
- Produit : `type WidgetPropsOf<T extends WidgetPropsType> = Resolved<NonNullable<Catalog[T]>>` où `Resolved` remplace `ExprBinding` par sa valeur évaluée (le widget reçoit des props résolues par `resolveExprBindings`) ; `registerWidget<P>(def: WidgetDefinition<P>)`.

- [ ] **Step 1 : cliquet rouge**

`shell/src/test/propCoercionGuard.test.ts` (même patron que `rawControlGuard.test.ts`) :

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-10 : une prop de widget se lit typée (WidgetPropsOf<"x">), pas par coercition. Le nombre
// de `String(props.`/`Number(props.`/`Boolean(props.` par fichier ne peut ni croître ni apparaître.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

const DIR = "src/builder/widgets";
function counts(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const e of readdirSync(DIR)) {
    if (!e.endsWith(".tsx") || e.endsWith(".test.tsx")) continue;
    const f = join(DIR, e).replaceAll("\\", "/");
    const n = (readFileSync(f, "utf8").match(/\b(String|Number|Boolean)\(props(\?\.|\.|\[)/g) ?? []).length;
    if (n > 0) out[f] = n;
  }
  return out;
}
const BASELINE: Record<string, number> = JSON.parse(readFileSync("src/test/propCoercionBaseline.json", "utf8"));

test("aucune coercition de prop nouvelle", () => {
  const grown = Object.entries(counts()).filter(([f, n]) => n > (BASELINE[f] ?? 0));
  expect(grown, "lire la prop typée via WidgetPropsOf<…>").toEqual([]);
});
test("la baseline suit les migrations (cliquet)", () => {
  const now = counts();
  const stale = Object.entries(BASELINE).filter(([f, n]) => (now[f] ?? 0) < n);
  expect(stale, "baseline périmée : abaisser/retirer ces entrées").toEqual([]);
});
```

Créer `src/test/propCoercionBaseline.json` = `{}` puis Run : `cd shell && npx vitest run src/test/propCoercionGuard.test.ts` → FAIL (liste de tous les fichiers). Écrire la baseline avec les comptes affichés (la valeur exacte du jour), → PASS.

- [ ] **Step 2 : types**

`shell/src/builder/widgetProps.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-10 : props d'un widget natif, dérivées du schéma publié par le cœur (WidgetPropsCatalog).
// Les liaisons {"$expr"} sont résolues par WidgetHost avant le rendu : le composant reçoit la valeur.
import type { components } from "../api/generated/core-schema";

type Catalog = components["schemas"]["WidgetPropsCatalog"];
type Binding = components["schemas"]["ExprBinding"];
type Resolved<T> = { [K in keyof T]: Exclude<T[K], Binding> };

export type WidgetPropsType = keyof Catalog;
export type WidgetPropsOf<T extends WidgetPropsType> = Resolved<NonNullable<Catalog[T]>> &
  Record<string, unknown>;
```

`registry.ts` : `export function registerWidget(def: WidgetDefinition): void` devient

```ts
export function registerWidget<P extends Record<string, unknown>>(def: WidgetDefinition<P>): void {
  // Le registre est hétérogène : le type précis ne sert qu'à l'auteur du widget.
  const erased = def as unknown as WidgetDefinition;
  if (registry.has(erased.type)) {
    console.warn(`registerWidget: overwriting an already-registered widget type "${erased.type}"`);
  }
  registry.set(erased.type, erased);
}
```

- [ ] **Step 3 : migrer 8 widgets simples**

Pour chacun de `gallery`, `hero`, `timePlayer`, `dateRangeFilter`, `richSection`, `basemapGallery`, `datasetCard`, `navigation` : `registerWidget<WidgetPropsOf<"<type>">>({ … })` et remplacer chaque `String(props.x ?? "")` par `props.x ?? ""`, `Number(props.x)` par `props.x`, `Boolean(props.x)` par `props.x === true` quand le type le permet. Exemple, `gallery.tsx` :

```tsx
import type { WidgetPropsOf } from "../widgetProps";
// …
  registerWidget<WidgetPropsOf<"gallery">>({
    type: "gallery",
    // …
    Component: ({ props }) => {
      const limit = props.limit ?? 12;
      const columns = props.columns ?? 3;
      const type = props.type ?? "";
      const tag = props.tag ?? "";
```

Une lecture qui doit tolérer une config ancienne (chaîne `"12"` stockée avant la validation) garde `Number(...)` **avec** un commentaire `// config antérieure à SHELL-10 : nombre éventuellement stocké en chaîne` : elle reste comptée par le cliquet, c'est voulu.

Run : `cd shell && npx tsc --noEmit -p . && npx vitest run src/builder/widgets/gallery.test.tsx src/builder/widgets/hero.test.tsx src/builder/widgets/timePlayer.test.tsx src/builder/widgets/dateRangeFilter.test.tsx src/builder/widgets/richSection.test.tsx src/builder/widgets/basemapGallery.test.tsx src/builder/widgets/datasetCard.test.tsx src/builder/widgets/navigation.test.tsx src/test/propCoercionGuard.test.ts`
Attendu : le 2e test du cliquet échoue (« baseline périmée ») : abaisser les 8 entrées dans `propCoercionBaseline.json`, relancer → vert. Rapport : total avant/après (≥ 30 coercitions retirées).

- [ ] **Step 4 : commit**

```bash
git add shell/src/builder/widgetProps.ts shell/src/builder/registry.ts shell/src/test/propCoercionGuard.test.ts shell/src/test/propCoercionBaseline.json shell/src/builder/widgets/gallery.tsx shell/src/builder/widgets/hero.tsx shell/src/builder/widgets/timePlayer.tsx shell/src/builder/widgets/dateRangeFilter.tsx shell/src/builder/widgets/richSection.tsx shell/src/builder/widgets/basemapGallery.tsx shell/src/builder/widgets/datasetCard.tsx shell/src/builder/widgets/navigation.tsx
git commit -m "refactor(shell): props de widget typées depuis le schéma du cœur, cliquet des coercions (SHELL-10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14 : `ui/` legacy supprimé, widgets d'exemple hors du bundle de production (SHELL-12, SHELL-13, § 5)

**Constats :** SHELL-12 (`src/ui/{button,card,input}.tsx`, 0 consommateur hors `card.test.tsx` ; listés dans `hGuard.test.ts:12` et `rawControlBaseline.json:80`) ; SHELL-13 (`builder/examples/index.ts:2-3` importe statiquement `counterWidgetWc` → Lit dans les chunks runtime/builder/embed, filtré seulement à l'exécution).

**Files :**
- Delete : `shell/src/ui/button.tsx`, `shell/src/ui/card.tsx`, `shell/src/ui/card.test.tsx`, `shell/src/ui/input.tsx`
- Modify : `shell/src/test/hGuard.test.ts:12`, `shell/src/test/rawControlBaseline.json:80`
- Modify : `shell/src/builder/examples/index.ts`, `shell/src/pages/AppRuntimePage.tsx:31`, `shell/src/pages/AppBuilderPage.tsx:60`, `shell/src/pages/EmbedPage.tsx:19`
- Create : `shell/src/builder/examples/index.test.ts`

**Interfaces :** `registerExampleWidgets(): Promise<void>` (était `void`).

- [ ] **Step 1 : test rouge des exemples**

`shell/src/builder/examples/index.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, test } from "vitest";
import { _resetRegistry, getWidget } from "../registry";
import { registerExampleWidgets } from "./index";

const w = window as unknown as { __GEOSTUDIO_ENV__?: Record<string, string> };
beforeEach(() => _resetRegistry());
afterEach(() => delete w.__GEOSTUDIO_ENV__);

test("SHELL-13 : aucun import statique des widgets d'exemple (Lit hors bundle de prod)", () => {
  const src = readFileSync("src/builder/examples/index.ts", "utf8");
  expect(src).not.toMatch(/^import [^;]*counterWidget/m);
});

test("mode mock : les exemples sont enregistrés une fois la promesse résolue", async () => {
  w.__GEOSTUDIO_ENV__ = { VITE_AUTH_MODE: "mock" };
  await registerExampleWidgets();
  expect(getWidget("example.counter")).toBeDefined();
});

test("mode oidc : rien n'est enregistré", async () => {
  w.__GEOSTUDIO_ENV__ = { VITE_AUTH_MODE: "oidc" };
  await registerExampleWidgets();
  expect(getWidget("example.counter")).toBeUndefined();
});
```

Run : `cd shell && npx vitest run src/builder/examples/index.test.ts` → FAIL (import statique ; `await` d'un `void`).

**À vérifier :** l'id réel enregistré par `counterWidget.tsx` (`grep -n "type:" src/builder/examples/counterWidget.tsx`) ; ajuster `"example.counter"` si besoin.

- [ ] **Step 2 : implémentation**

`builder/examples/index.ts` : supprimer les deux imports, la fonction devient `export async function registerExampleWidgets(): Promise<void>` et, après `if (mode !== "mock") return;` :

```ts
  // SHELL-13 : chargés à la demande, Lit (vendor-lit) n'entre plus dans les chunks de prod.
  const [{ registerCounterExampleWidget }, { registerCounterWcExampleWidget }] = await Promise.all([
    import("./counterWidget"),
    import("./counterWidgetWc"),
  ]);
  registerCounterExampleWidget();
  registerCounterWcExampleWidget();
```

Dans les 3 pages, `registerExampleWidgets();` (niveau module) devient `await registerExampleWidgets();` : attente de niveau module (cible `es2022` déjà imposée par `i18n/index.ts`), le module de page n'est évalué qu'une fois les exemples enregistrés en mode mock ; en production la promesse se résout immédiatement.

- [ ] **Step 3 : supprimer `ui/` legacy**

```bash
cd shell && git rm src/ui/button.tsx src/ui/card.tsx src/ui/card.test.tsx src/ui/input.tsx
grep -rn "ui/button\|ui/card\|ui/input\|\"\./card\"" src --include=*.ts --include=*.tsx | grep -v "ui/kit"
```

Attendu : 0 ligne. Retirer `"src/ui/button.tsx": …` de `src/test/hGuard.test.ts` (liste blanche) et `"src/ui/input.tsx": 1` de `src/test/rawControlBaseline.json` ; mettre à jour la convention de `CLAUDE.md` ? **Non** (récit) : le contrôleur retirera « `ui/button` legacy » de la liste blanche citée dans `CLAUDE.md` § Conventions à la fusion — le noter dans le rapport.

- [ ] **Step 4 : vert + preuve de build**

Run : `cd shell && npx vitest run src/builder/examples/index.test.ts src/test/hGuard.test.ts src/test/rawControlGuard.test.ts src/pages/AppRuntimePage.test.tsx src/pages/AppBuilderPage.test.tsx src/pages/EmbedPage.test.tsx`
Run : le build ciblé, puis `node -e 'const m=require("./dist/.vite/manifest.json");for(const[k,v]of Object.entries(m))if(/AppRuntimePage|AppBuilderPage|EmbedPage/.test(k))console.log(k,(v.imports||[]).filter(i=>/lit/.test(i)))'` → trois listes vides (`vendor-lit` seulement en import dynamique).
Run : `cd shell && npx playwright test e2e/widget-sdk.spec.ts e2e/external-widget.spec.ts --project=chromium` → PASS (exemples toujours présents en mock).

- [ ] **Step 5 : commit**

```bash
git add shell/src/builder/examples/index.ts shell/src/builder/examples/index.test.ts shell/src/pages/AppRuntimePage.tsx shell/src/pages/AppBuilderPage.tsx shell/src/pages/EmbedPage.tsx shell/src/test/hGuard.test.ts shell/src/test/rawControlBaseline.json
git commit -m "chore(shell): ui/ legacy supprimé, widgets d'exemple et Lit hors du bundle de prod (SHELL-12/13)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Les suppressions sont déjà indexées par `git rm`.)

---

### Task 15 : cibles ≥ 24 px vérifiées automatiquement (UX-14, WCAG 2.5.8)

**Constats :** UX-14 (`builder/widgets/ExplorerMenu.tsx:120` : déclencheur ⋮ en `rounded px-1 text-xs`, < 24 px ; `:134` entrées `px-2 py-1 text-xs`). La règle axe `target-size` existe dans axe-core 4.14 mais est **désactivée par défaut** (vérifié dans `node_modules/axe-core/axe.min.js` : `id:"target-size",…,enabled:!1`, `minSize:24`) : l'audit actuel ne la joue pas.

**Files :**
- Modify : `shell/e2e/a11y-audit.spec.ts:50-77` (`runAxeAudit`)
- Modify : `shell/src/builder/widgets/ExplorerMenu.tsx:117-137`
- Modify : `shell/e2e/dataset-export.spec.ts` (assertion de taille)
- Modify : composants signalés par l'audit (liste dans le rapport)

**Interfaces :** `runAxeAudit(page, pageName)` joue désormais aussi `target-size` ; `EXCLUSIONS` inchangé (entrée nominative + raison).

- [ ] **Step 1 : rouge**

`shell/e2e/a11y-audit.spec.ts`, `runAxeAudit` :

```ts
async function runAxeAudit(page: Page, pageName: string) {
  const results = await new AxeBuilder({ page }).analyze();
  // UX-14 / WCAG 2.5.8 : la règle target-size (24 px) est désactivée par défaut dans axe-core,
  // elle est jouée explicitement sur chaque page de l'échantillon.
  const targets = await new AxeBuilder({ page }).withRules(["target-size"]).analyze();
  const relevant = [...results.violations, ...targets.violations].filter(
    (v) => v.impact === "critical" || v.impact === "serious",
  );
```

(le reste de la fonction inchangé).

Run : `cd shell && npx playwright test e2e/a11y-audit.spec.ts --project=chromium`
Attendu : FAIL avec des `target-size (serious)` : noter chaque cible signalée (page + sélecteur) dans le rapport.

- [ ] **Step 2 : `ExplorerMenu`**

Déclencheur (l. 120) : `className="inline-flex min-h-6 min-w-6 items-center justify-center rounded text-xs text-[var(--gs-color-muted)] hover:bg-[var(--gs-color-surface)]"`.
Entrées du menu (l. 134 et la boucle des formats) : ajouter `min-h-6` à `block w-full px-2 py-1 …`. Bouton d'annulation d'export : idem `min-h-6`.

- [ ] **Step 3 : corriger chaque autre cible signalée**

Patron : `min-h-6 min-w-6` (24 px) sur l'élément interactif, ou espacement ≥ 24 px entre centres (exception WCAG « spacing »). Un lien **dans une phrase** est exempté par la règle elle-même ; ne rien exclure à la main sauf cas prouvé (entrée `EXCLUSIONS` avec page, règle, `nodeIncludes`, raison). Ne jamais passer un contrôle à `h-8` (gardé) ; `h-9` reste la norme.

- [ ] **Step 4 : assertion E2E ciblée sur le menu ⋮**

`shell/e2e/dataset-export.spec.ts`, test « exporter un widget table en CSV depuis une app en mode runtime » : juste avant le premier clic sur le bouton `Explorer` du widget, insérer :

```ts
  // UX-14 : cible du menu ⋮ du widget ≥ 24 × 24 px (WCAG 2.5.8).
  const explorerTrigger = page.getByRole("button", { name: "Explorer" }).first();
  const box = await explorerTrigger.boundingBox();
  expect(box!.width).toBeGreaterThanOrEqual(24);
  expect(box!.height).toBeGreaterThanOrEqual(24);
```

- [ ] **Step 5 : vert + falsification**

Run : `cd shell && npx playwright test e2e/a11y-audit.spec.ts e2e/dataset-export.spec.ts e2e/mobile-layout.spec.ts --project=chromium && npx vitest run src/builder/widgets/ExplorerMenu.test.tsx src/test/hGuard.test.ts`
Attendu : PASS. Falsification : remettre `px-1` sans `min-h-6 min-w-6` sur le déclencheur → `dataset-export.spec.ts` échoue sur la largeur ; remettre.

- [ ] **Step 6 : commit**

```bash
git add shell/e2e/a11y-audit.spec.ts shell/e2e/dataset-export.spec.ts shell/src/builder/widgets/ExplorerMenu.tsx
git commit -m "fix(shell): cibles interactives d'au moins 24 px, vérifiées par axe target-size (UX-14)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Ajouter au `git add` chaque composant corrigé à l'étape 3.)

---

### Task 16 : plages prédéfinies du filtre de période (UX-14)

**Constats :** UX-14 (`builder/widgets/dateRangeFilter.tsx:58-66` : deux `<input type=date>` sans plage prédéfinie ; persona Décideur F5/F6).

**Files :**
- Modify : `shell/src/builder/widgets/dateRangeFilter.tsx`
- Create : `shell/src/builder/widgets/datePresets.ts`, `shell/src/builder/widgets/datePresets.test.ts`
- Modify : `shell/src/builder/widgets/dateRangeFilter.test.tsx`
- Modify : `shell/src/i18n/domains/widgets.ts`, `shell/src/i18n/en/widgets.ts`

**Interfaces :**
- Produit : `type DatePreset = "last7" | "last30" | "monthToDate" | "yearToDate"` ; `presetRange(preset: DatePreset, today: Date): { from: string; to: string }` (dates locales `YYYY-MM-DD`, bornes incluses) ; prop `presets?: DatePreset[]` (défaut : les 4 ; schéma posé en tâche 11).

- [ ] **Step 1 : test rouge**

`shell/src/builder/widgets/datePresets.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { presetRange } from "./datePresets";

const today = new Date(2026, 2, 15); // 15 mars 2026, heure locale

test("7 derniers jours : aujourd'hui inclus", () => {
  expect(presetRange("last7", today)).toEqual({ from: "2026-03-09", to: "2026-03-15" });
});
test("30 derniers jours", () => {
  expect(presetRange("last30", today)).toEqual({ from: "2026-02-14", to: "2026-03-15" });
});
test("mois en cours", () => {
  expect(presetRange("monthToDate", today)).toEqual({ from: "2026-03-01", to: "2026-03-15" });
});
test("année en cours", () => {
  expect(presetRange("yearToDate", today)).toEqual({ from: "2026-01-01", to: "2026-03-15" });
});
```

Ajouter à `dateRangeFilter.test.tsx` :

```tsx
test("UX-14 : une plage prédéfinie applique le contexte en un clic", async () => {
  const DateRangeFilter = getWidget("dateRangeFilter")!.Component;
  render(
    <AnalyticsContextProvider interactions="auto">
      <DateRangeFilter props={{ label: "Période" }} ctx={{ mode: "runtime" } as WidgetContext} />
      <TimeRangeProbe />
    </AnalyticsContextProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Mois en cours" }));
  expect(screen.getByText(/timeRange:\d{4}-\d{2}-01\.\.\d{4}-\d{2}-\d{2}/)).toBeInTheDocument();
});
```

Run : `cd shell && npx vitest run src/builder/widgets/datePresets.test.ts src/builder/widgets/dateRangeFilter.test.tsx` → FAIL.

- [ ] **Step 2 : implémentation**

`datePresets.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// UX-14 : plages usuelles du décideur, en dates locales (le filtre de période manipule des jours).
export type DatePreset = "last7" | "last30" | "monthToDate" | "yearToDate";
export const DATE_PRESETS: DatePreset[] = ["last7", "last30", "monthToDate", "yearToDate"];

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export function presetRange(preset: DatePreset, today: Date): { from: string; to: string } {
  const y = today.getFullYear();
  const m = today.getMonth();
  const d = today.getDate();
  const from = {
    last7: new Date(y, m, d - 6),
    last30: new Date(y, m, d - 29),
    monthToDate: new Date(y, m, 1),
    yearToDate: new Date(y, 0, 1),
  }[preset];
  return { from: iso(from), to: iso(today) };
}
```

`dateRangeFilter.tsx` : `import { DATE_PRESETS, presetRange, type DatePreset } from "./datePresets";` ; dans `Component`, au-dessus des deux champs date :

```tsx
          <div role="group" aria-label={t("widgetDateRangeFilter.presetsAria")} className="flex flex-wrap gap-1">
            {((props.presets as DatePreset[] | undefined) ?? DATE_PRESETS).map((p) => (
              <button
                key={p}
                type="button"
                className="min-h-6 rounded-md border border-[var(--gs-color-border)] px-2 text-xs hover:bg-[var(--gs-color-surface)]"
                onClick={() => {
                  const r = presetRange(p, new Date());
                  update(r.from, r.to);
                }}
              >
                {t(`widgetDateRangeFilter.preset.${p}`)}
              </button>
            ))}
          </div>
```

(Si la tâche 13 a typé ce widget, `props.presets` est déjà typé : retirer le `as`.)

i18n (`domains/widgets.ts` / `en/widgets.ts`) :

```ts
  "widgetDateRangeFilter.presetsAria": "Plages prédéfinies",
  "widgetDateRangeFilter.preset.last7": "7 derniers jours",
  "widgetDateRangeFilter.preset.last30": "30 derniers jours",
  "widgetDateRangeFilter.preset.monthToDate": "Mois en cours",
  "widgetDateRangeFilter.preset.yearToDate": "Année en cours",
```

```ts
  "widgetDateRangeFilter.presetsAria": "Preset ranges",
  "widgetDateRangeFilter.preset.last7": "Last 7 days",
  "widgetDateRangeFilter.preset.last30": "Last 30 days",
  "widgetDateRangeFilter.preset.monthToDate": "Month to date",
  "widgetDateRangeFilter.preset.yearToDate": "Year to date",
```

**À vérifier :** `t()` accepte-t-il une clé construite (`MessageKey` typé) ? Sinon, une table `const PRESET_LABEL: Record<DatePreset, MessageKey> = { last7: "widgetDateRangeFilter.preset.last7", … }`.

- [ ] **Step 3 : vert**

Run : `cd shell && npx vitest run src/builder/widgets/datePresets.test.ts src/builder/widgets/dateRangeFilter.test.tsx src/builder/widgets/widgetPropsParity.test.ts && npm run lint:i18n && npm run lint:colors`
Attendu : PASS (la parité voit `presets`, déclaré en tâche 11).

- [ ] **Step 4 : commit**

```bash
git add shell/src/builder/widgets/datePresets.ts shell/src/builder/widgets/datePresets.test.ts shell/src/builder/widgets/dateRangeFilter.tsx shell/src/builder/widgets/dateRangeFilter.test.tsx shell/src/i18n/domains/widgets.ts shell/src/i18n/en/widgets.ts
git commit -m "feat(shell): plages prédéfinies dans le filtre de période (UX-14)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17 : déclaration d'accessibilité RGAA publiée (UX-18)

**Constats :** UX-18 (0 occurrence `rgaa|déclaration d'accessibilité` dans `shell/src` ; exigence légale pour le secteur public, D2 francophone d'abord).

**Choix :** page publique `/accessibilite` (hors session), contenu structuré selon le modèle de déclaration RGAA 4.1 (état de conformité, résultats, contenus non accessibles, établissement, retour d'information, voies de recours), alimentée par `declaration.ts` (données de l'audit). Tant que l'audit manuel n'est pas fait, l'état affiché est **« non conforme »** (règle RGAA : pas d'audit = non conforme), sans taux. Mention « Accessibilité : <état> » et lien sur chaque page authentifiée (`StatusBar`) et sur le catalogue public. Portée : le logiciel GeoStudio ; l'organisation qui exploite une instance reste responsable de sa propre déclaration (dit sur la page).

**Files :**
- Create : `shell/src/pages/accessibility/declaration.ts`, `shell/src/pages/accessibility/declaration.test.ts`, `shell/src/pages/AccessibilityStatementPage.tsx`, `shell/src/pages/AccessibilityStatementPage.test.tsx`
- Modify : `shell/src/shell/routes.tsx` (route + `lazy`), `shell/src/shell/RouteTitle.tsx` (titre), `shell/src/shell/chrome/StatusBar.tsx` + `StatusBar.test.tsx`, `shell/src/pages/PublicCatalogPage.tsx:134`
- Modify : `shell/src/i18n/catalog.fr.ts`, `shell/src/i18n/en/core.ts` (titre, mention de la barre d'état), `shell/src/i18n/domains/misc.ts`, `shell/src/i18n/en/misc.ts` (page)
- Modify : `shell/e2e/a11y-audit.spec.ts` (audit de la page), `docs/revue/inventaire-fonctionnalites.jsonl` (1 ligne)

**Interfaces :**
- Produit : `type RgaaStatus = "nonConforme" | "partiellementConforme" | "totalementConforme"` ; `rgaaStatus(rate: number | null): RgaaStatus` (null ou < 50 → non conforme ; 50-99,99 → partiellement ; 100 → totalement) ; `DECLARATION: { referential: string; auditDate: string | null; auditor: string | null; conformityRate: number | null; sample: string[]; nonConformities: string[]; derogations: string[]; environment: string[]; tools: string[]; contactUrl: string }`.

- [ ] **Step 1 : tests rouges**

`shell/src/pages/accessibility/declaration.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { DECLARATION, rgaaStatus } from "./declaration";

test("RGAA : sans audit, la déclaration est « non conforme »", () => {
  expect(rgaaStatus(null)).toBe("nonConforme");
  expect(rgaaStatus(49.9)).toBe("nonConforme");
});
test("RGAA : 50 % à 99,99 % → partiellement, 100 % → totalement", () => {
  expect(rgaaStatus(50)).toBe("partiellementConforme");
  expect(rgaaStatus(99.99)).toBe("partiellementConforme");
  expect(rgaaStatus(100)).toBe("totalementConforme");
});
test("un taux sans date d'audit est incohérent", () => {
  expect(DECLARATION.conformityRate === null || DECLARATION.auditDate !== null).toBe(true);
});
```

`shell/src/pages/AccessibilityStatementPage.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { AccessibilityStatementPage } from "./AccessibilityStatementPage";

test("UX-18 : la déclaration expose les rubriques RGAA et l'état de conformité", () => {
  render(
    <MemoryRouter>
      <AccessibilityStatementPage />
    </MemoryRouter>,
  );
  expect(screen.getByRole("main")).toBeInTheDocument();
  expect(screen.getByRole("heading", { level: 1, name: "Déclaration d'accessibilité" })).toBeInTheDocument();
  for (const h of ["État de conformité", "Résultats des tests", "Contenus non accessibles", "Établissement de cette déclaration", "Retour d'information et contact", "Voies de recours"])
    expect(screen.getByRole("heading", { level: 2, name: h })).toBeInTheDocument();
  expect(screen.getByText(/non conforme/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Défenseur des droits/ })).toHaveAttribute("href", "https://formulaire.defenseurdesdroits.fr/");
});
```

Run : `cd shell && npx vitest run src/pages/accessibility/declaration.test.ts src/pages/AccessibilityStatementPage.test.tsx` → FAIL (modules absents).

- [ ] **Step 2 : données**

`shell/src/pages/accessibility/declaration.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// UX-18 : données de la déclaration d'accessibilité (RGAA 4.1). Remplies par l'audit MANUEL
// (action du propriétaire) : date, auditeur, taux, non-conformités, dérogations. Sans audit,
// la page affiche « non conforme » (règle RGAA), jamais un taux inventé.
export type RgaaStatus = "nonConforme" | "partiellementConforme" | "totalementConforme";

export function rgaaStatus(rate: number | null): RgaaStatus {
  if (rate === null || rate < 50) return "nonConforme";
  return rate < 100 ? "partiellementConforme" : "totalementConforme";
}

export const DECLARATION = {
  referential: "RGAA 4.1.2",
  auditDate: null as string | null,
  auditor: null as string | null,
  conformityRate: null as number | null,
  // Échantillon de l'audit (RGAA : pages représentatives + parcours) ; routes du shell.
  sample: [
    "/public",
    "/",
    "/maps/:pk",
    "/apps/:pk",
    "/datasets/:pk/edit",
    "/pipelines/:pk/edit",
    "/analytics/sql",
    "/settings",
    "/collect/:token",
    "/accessibilite",
  ],
  nonConformities: [] as string[],
  derogations: [] as string[],
  environment: [
    "Firefox + NVDA (Windows)",
    "Safari + VoiceOver (macOS, iOS)",
    "Chrome + TalkBack (Android)",
  ],
  tools: [
    "axe-core 4.14 (suite e2e/a11y-audit.spec.ts, dont target-size)",
    "Colour Contrast Analyser",
    "Inspecteurs d'accessibilité des navigateurs",
  ],
  contactUrl: "https://github.com/tlenenao/geostudio/issues/new?labels=accessibilite",
};
```

- [ ] **Step 3 : page**

`shell/src/pages/AccessibilityStatementPage.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { t } from "../i18n";
import { useDocumentMeta } from "../shell/useDocumentMeta";
import { DECLARATION, rgaaStatus } from "./accessibility/declaration";
import "../i18n/domains/misc";

const DEFENSEUR_URL = "https://formulaire.defenseurdesdroits.fr/";

export function AccessibilityStatementPage() {
  useDocumentMeta({ title: t("a11yStatement.title") });
  const d = DECLARATION;
  const status = rgaaStatus(d.conformityRate);
  const list = (items: string[], empty: string) =>
    items.length ? (
      <ul className="list-disc pl-6">
        {items.map((i) => (
          <li key={i}>{i}</li>
        ))}
      </ul>
    ) : (
      <p>{empty}</p>
    );
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-4 p-6 text-ink">
      <h1 className="text-2xl font-semibold">{t("a11yStatement.title")}</h1>
      <p>{t("a11yStatement.scope", { referential: d.referential })}</p>

      <h2 className="text-lg font-semibold">{t("a11yStatement.statusHeading")}</h2>
      <p>{t("a11yStatement.statusText", { status: t(`a11yStatus.${status}`) })}</p>

      <h2 className="text-lg font-semibold">{t("a11yStatement.resultsHeading")}</h2>
      <p>
        {d.conformityRate === null
          ? t("a11yStatement.noAudit")
          : t("a11yStatement.rate", { rate: d.conformityRate, date: d.auditDate ?? "", auditor: d.auditor ?? "" })}
      </p>

      <h2 className="text-lg font-semibold">{t("a11yStatement.inaccessibleHeading")}</h2>
      <h3 className="font-semibold">{t("a11yStatement.nonConformitiesHeading")}</h3>
      {list(d.nonConformities, t("a11yStatement.pendingAudit"))}
      <h3 className="font-semibold">{t("a11yStatement.derogationsHeading")}</h3>
      {list(d.derogations, t("a11yStatement.none"))}

      <h2 className="text-lg font-semibold">{t("a11yStatement.establishedHeading")}</h2>
      <p>{t("a11yStatement.environmentIntro")}</p>
      {list(d.environment, t("a11yStatement.none"))}
      <p>{t("a11yStatement.toolsIntro")}</p>
      {list(d.tools, t("a11yStatement.none"))}
      <p>{t("a11yStatement.sampleIntro")}</p>
      {list(d.sample, t("a11yStatement.none"))}

      <h2 className="text-lg font-semibold">{t("a11yStatement.contactHeading")}</h2>
      <p>
        {t("a11yStatement.contactText")}{" "}
        <a className="underline" href={d.contactUrl}>
          {t("a11yStatement.contactLink")}
        </a>
      </p>
      <p>{t("a11yStatement.operatorNote")}</p>

      <h2 className="text-lg font-semibold">{t("a11yStatement.recourseHeading")}</h2>
      <p>{t("a11yStatement.recourseText")}</p>
      <ul className="list-disc pl-6">
        <li>
          <a className="underline" href={DEFENSEUR_URL}>
            {t("a11yStatement.recourseForm")}
          </a>
        </li>
        <li>{t("a11yStatement.recourseDelegate")}</li>
        <li>{t("a11yStatement.recourseMail")}</li>
      </ul>
    </main>
  );
}
```

**À vérifier :** signature réelle de `useDocumentMeta` (`shell/useDocumentMeta.ts`) ; si elle diffère, suivre l'usage de `PublicCatalogPage.tsx`. Clé construite `a11yStatus.${status}` : même vérification de typage que la tâche 16.

- [ ] **Step 4 : textes (fr puis en)**

`catalog.fr.ts` (chargé avec l'entrée : la barre d'état en a besoin) :

```ts
  "docTitle.accessibility": "Accessibilité",
  "statusBar.accessibility": "Accessibilité : {status}",
  "a11yStatus.nonConforme": "non conforme",
  "a11yStatus.partiellementConforme": "partiellement conforme",
  "a11yStatus.totalementConforme": "totalement conforme",
```

`domains/misc.ts` :

```ts
  "a11yStatement.title": "Déclaration d'accessibilité",
  "a11yStatement.scope": "Le projet GeoStudio s'engage à rendre son logiciel accessible conformément à l'article 47 de la loi n° 2005-102 du 11 février 2005. Cette déclaration porte sur l'interface de GeoStudio, évaluée selon le référentiel {referential}.",
  "a11yStatement.statusHeading": "État de conformité",
  "a11yStatement.statusText": "GeoStudio est {status} avec le RGAA.",
  "a11yStatement.resultsHeading": "Résultats des tests",
  "a11yStatement.noAudit": "Aucun audit manuel complet n'a encore été réalisé : la conformité ne peut pas être déclarée. Des contrôles automatisés (axe-core) sont joués à chaque modification du code.",
  "a11yStatement.rate": "L'audit réalisé le {date} par {auditor} révèle que {rate} % des critères du RGAA sont respectés.",
  "a11yStatement.inaccessibleHeading": "Contenus non accessibles",
  "a11yStatement.nonConformitiesHeading": "Non-conformités",
  "a11yStatement.derogationsHeading": "Dérogations pour charge disproportionnée",
  "a11yStatement.pendingAudit": "Liste établie à l'issue de l'audit manuel.",
  "a11yStatement.none": "Aucune.",
  "a11yStatement.establishedHeading": "Établissement de cette déclaration",
  "a11yStatement.environmentIntro": "Environnements de test (agents utilisateurs et technologies d'assistance) :",
  "a11yStatement.toolsIntro": "Outils utilisés pour l'évaluation :",
  "a11yStatement.sampleIntro": "Pages ayant fait l'objet de la vérification de conformité :",
  "a11yStatement.contactHeading": "Retour d'information et contact",
  "a11yStatement.contactText": "Si vous n'arrivez pas à accéder à un contenu ou à un service, signalez-le pour être orienté vers une alternative accessible :",
  "a11yStatement.contactLink": "ouvrir un signalement d'accessibilité",
  "a11yStatement.operatorNote": "L'organisation qui exploite cette instance de GeoStudio établit sa propre déclaration pour ses contenus et peut être contactée directement.",
  "a11yStatement.recourseHeading": "Voies de recours",
  "a11yStatement.recourseText": "Si vous constatez un défaut d'accessibilité vous empêchant d'accéder à un contenu ou une fonctionnalité, que vous nous l'avez signalé et que vous n'avez pas obtenu de réponse satisfaisante, vous pouvez :",
  "a11yStatement.recourseForm": "écrire au Défenseur des droits (formulaire en ligne)",
  "a11yStatement.recourseDelegate": "contacter le délégué du Défenseur des droits dans votre région ;",
  "a11yStatement.recourseMail": "envoyer un courrier (gratuit, sans timbre) : Défenseur des droits, Libre réponse 71120, 75342 Paris CEDEX 07.",
```

Équivalents anglais dans `en/core.ts` et `en/misc.ts` (même jeu de clés ; texte légal traduit, références françaises conservées : « French Defender of Rights », adresse inchangée).

- [ ] **Step 5 : route, titre, liens**

`routes.tsx` : `const AccessibilityStatementPage = lazy(() => import("../pages/AccessibilityStatementPage").then((m) => ({ default: m.AccessibilityStatementPage })));` et, à côté de `/public` (hors `ProtectedLayout`) : `<Route path="/accessibilite" element={<AccessibilityStatementPage />} />`.
`RouteTitle.tsx` : `["/accessibilite", "docTitle.accessibility"],` avant `["/public", …]`.

`StatusBar.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { Link } from "react-router-dom";
import { useMe } from "../../api/hooks";
import { t } from "../../i18n";
import { DECLARATION, rgaaStatus } from "../../pages/accessibility/declaration";

export function StatusBar() {
  const meQuery = useMe();
  // UX-18 : mention d'accessibilité et lien vers la déclaration sur chaque page.
  const a11y = (
    <Link to="/accessibilite" className="ml-auto inline-flex min-h-6 items-center underline">
      {t("statusBar.accessibility", { status: t(`a11yStatus.${rgaaStatus(DECLARATION.conformityRate)}`) })}
    </Link>
  );
  if (!meQuery.data) return <div className="flex h-6 items-center border-t border-rule px-2 text-xs">{a11y}</div>;
  return (
    <div className="flex h-6 items-center gap-3 border-t border-rule px-2 font-mono text-xs text-ink-3">
      <span>
        v{meQuery.data.version} · {meQuery.data.tenantSlug}
      </span>
      {a11y}
    </div>
  );
}
```

(Hauteur `h-[21px]` → `h-6` : la cible du lien atteint 24 px. Si URG a modifié la ligne de version, garder sa forme et n'ajouter que le lien.) `StatusBar.test.tsx` : envelopper le rendu de `renderBar()` dans `<MemoryRouter>` et ajouter :

```tsx
test("UX-18 : lien vers la déclaration d'accessibilité avec l'état", async () => {
  renderBar();
  expect(await screen.findByRole("link", { name: /Accessibilité : non conforme/ })).toHaveAttribute("href", "/accessibilite");
});
```

`PublicCatalogPage.tsx` : avant `</main>` (l. 134) :

```tsx
      <p className="text-sm text-ink-2">
        <Link to="/accessibilite" className="inline-flex min-h-6 items-center underline">
          {t("statusBar.accessibility", { status: t(`a11yStatus.${rgaaStatus(DECLARATION.conformityRate)}`) })}
        </Link>
      </p>
```

avec `import { Link, useNavigate, useSearchParams } from "react-router-dom";` et l'import de `DECLARATION, rgaaStatus`.

- [ ] **Step 6 : audit automatisé de la page + inventaire**

`shell/e2e/a11y-audit.spec.ts`, à côté du test `PublicCatalogPage` :

```ts
  test("AccessibilityStatementPage (déclaration RGAA, consultation anonyme)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/accessibilite");
    await expect(page.getByRole("heading", { level: 1, name: "Déclaration d'accessibilité" })).toBeVisible();
    await runAxeAudit(page, "AccessibilityStatementPage");
  });
```

`docs/revue/inventaire-fonctionnalites.jsonl`, une ligne :

```json
{"id": "accessibilite-declaration-rgaa-publique", "domaine": "Accessibilité", "fonctionnalite": "Déclaration d'accessibilité RGAA publiée (/accessibilite)", "description": "Page shell publique hors RequireAuth, rubriques du modèle RGAA 4.1 alimentées par shell/src/pages/accessibility/declaration.ts ; « non conforme » tant que l'audit manuel n'est pas fait ; mention et lien dans la barre d'état et sur /public. UX-18.", "preuve": ["shell/src/pages/AccessibilityStatementPage.tsx", "shell/src/pages/accessibility/declaration.ts", "shell/src/shell/routes.tsx"], "surfaces": {"rest": [], "mcp": [], "shell": ["/accessibilite"], "autre": []}, "publiques": [], "priorite": "haute", "priorite_source": "v05-g-ux18"}
```

(Comparer les clés à une ligne voisine récente et compléter les champs obligatoires que `core/tests/test_feature_inventory.py` exige.)

- [ ] **Step 7 : vert**

Run : `cd shell && npx vitest run src/pages/accessibility/declaration.test.ts src/pages/AccessibilityStatementPage.test.tsx src/shell/chrome/StatusBar.test.tsx src/shell/routes.test.tsx src/shell/routeReachability.test.ts src/shell/a11yAuditCoverage.test.ts src/pages/PublicCatalogPage.test.tsx && npm run lint:i18n && npm run lint:i18n-unused`
Run : `cd shell && npx playwright test e2e/a11y-audit.spec.ts --project=chromium`
Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_shell uv run pytest tests/test_feature_inventory.py -q --basetemp=$SCRATCH/pt-v05g`
Attendu : PASS partout.

- [ ] **Step 8 : commit**

```bash
git add shell/src/pages/accessibility shell/src/pages/AccessibilityStatementPage.tsx shell/src/pages/AccessibilityStatementPage.test.tsx shell/src/shell/routes.tsx shell/src/shell/RouteTitle.tsx shell/src/shell/chrome/StatusBar.tsx shell/src/shell/chrome/StatusBar.test.tsx shell/src/pages/PublicCatalogPage.tsx shell/src/i18n/catalog.fr.ts shell/src/i18n/en/core.ts shell/src/i18n/domains/misc.ts shell/src/i18n/en/misc.ts shell/e2e/a11y-audit.spec.ts docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(shell): déclaration d'accessibilité RGAA publiée sur /accessibilite (UX-18)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

**Action du propriétaire (hors agents, après fusion) — audit RGAA manuel :**
1. Faire réaliser l'audit RGAA 4.1.2 complet (106 critères) sur l'échantillon `DECLARATION.sample`, dans les environnements `DECLARATION.environment` (auditeur interne formé ou prestataire ; les contrôles axe ne couvrent qu'environ un tiers des critères).
2. Reporter dans `shell/src/pages/accessibility/declaration.ts` : `auditDate` (ISO), `auditor`, `conformityRate`, `nonConformities` (une ligne par critère non respecté, avec la page), `derogations` justifiées. Le test « taux sans date » empêche une saisie incohérente ; l'état affiché se déduit seul du taux.
3. Ouvrir un REV par non-conformité bloquante ; publier un schéma pluriannuel d'accessibilité si l'organisation exploitante est soumise à l'obligation.

---

### Task 18 : revue de clôture du couloir v0.5-G

**Files :** `CHANGELOG.md`, `docs/revue/2026-09-04-backlog.md`, `docs/revue/analyse-v1.0/04-shell-frontend.md` (aucune modification : rapport daté), rapport de clôture dans le ledger `.superpowers/sdd/v1-shell-progress.md`.

- [ ] **Step 1 : portes de qualité (ciblées)**

```bash
cd core && uv run ruff check . && uv run ruff format --check . \
  && uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py \
  && uv run lint-imports
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_shell uv run pytest \
  tests/test_widget_props.py tests/test_configs_schemas.py tests/test_config_read_warnings.py \
  tests/test_configs_models.py tests/test_feature_inventory.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-v05g
cd ../shell && npm run lint && npm run format:check && npx tsc --noEmit -p .
node --test scripts/check-bundle-size.test.mjs scripts/check-dto-parity.test.mjs
npx vitest run src/map src/shell/routePreload.test.ts src/builder/DataContext.test.tsx \
  src/builder/WidgetHost.test.tsx src/builder/WidgetHost.memo.test.tsx src/api/partialItemClient.test.ts \
  src/api/domains/items.hooks.test.tsx src/api/domains/items.lazyTemplates.test.ts \
  src/builder/widgets src/builder/examples src/test src/pages/AccessibilityStatementPage.test.tsx \
  src/pages/accessibility src/shell/chrome/StatusBar.test.tsx src/staticExport src/desktop
rm -rf dist && npm run build && node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold .bundle-chunk-budgets.json
npm run build:export-runtime && npm run build:desktop-runtime
npx playwright test e2e/a11y-audit.spec.ts e2e/dataset-export.spec.ts e2e/mobile-layout.spec.ts \
  e2e/tileset3d.spec.ts e2e/terrain3d-hosting.spec.ts e2e/map-editor.spec.ts e2e/map-editor-leak.spec.ts \
  e2e/analytics-context.spec.ts e2e/widget-sdk.spec.ts e2e/external-widget.spec.ts --project=chromium
actionlint .github/workflows/ci.yml
```

Attendu : tout vert ; charge initiale ≤ 600 Ko ; 7 budgets vérifiés. La suite E2E complète est jouée par le contrôleur à la fusion (piège n°6), pas ici.

- [ ] **Step 2 : OpenAPI** : régénérer (incantation) et vérifier `git diff --exit-code core/openapi.json shell/src/api/generated/core-schema.d.ts` (diff vide attendu après la tâche 12).

- [ ] **Step 3 : CHANGELOG** (`## [Unreleased]`, en anglais) :

```markdown
### Changed
- Shell: deck.gl and 3D Tiles are loaded only when a map has a `deck` or `tiles3d` layer; 2D maps no longer download them (SHELL-01).
- Shell: per-chunk bundle budgets and a 5 % initial-load margin now fail CI; initial load ≤ 600 KB (SHELL-02, t03-006).
- Shell: destination chunks are preloaded on hover/focus of an item card (SHELL-03).
- Shell: data widgets and the catalogue keep previous results while refetching (no spinner after first load); a widget no longer re-renders when another data source changes (SHELL-04/06).
- Shell: static-export and desktop clients share a single `unsupported` fallback (SHELL-08); `shell/src/ui/{button,card,input}.tsx` removed; SDK example widgets no longer ship in production bundles (SHELL-12/13).
- Core: every built-in widget's props have a JSON Schema, published under `x-widgetProps` in `GET /v1/schemas/app-config` and in OpenAPI; mistyped props are rejected on write (422), unknown keys are still tolerated until the 1.0 contract (SHELL-10).
### Added
- Shell: preset ranges (last 7/30 days, month/year to date) in the date-range filter (UX-14).
- Shell: public accessibility statement at `/accessibilite` (RGAA 4.1 template, "non-compliant" until the manual audit is done) (UX-18).
- Nightly: LCP p75 measured on `/`, `/public`, a published map and a published app under 4G + CPU×4 (V9).
```

- [ ] **Step 4 : backlog et constats** : dans `docs/revue/2026-09-04-backlog.md`, consigner SHELL-01/02/03/04/06/08/10/12/13, UX-14, UX-18 comme fermés par ce couloir (format des entrées existantes), SHELL-09 **partiel** (types restés `pending` : dépendent de v0.6 CORE-02), REV-B (t03-006) fermé (tâche 3) ; recalculer le compteur (`scripts/revue/count-backlog-etat.sh`). Ouvrir un REV « audit RGAA manuel » (propriétaire, voir tâche 17).

- [ ] **Step 5 : revue finale de branche** (piège n°4) par un relecteur sans le récit, sur `git diff dev...v1/shell`, avec en particulier : jumelles (le `memo` de `WidgetHost` et les `WidgetHost` imbriqués de `drawer`/`tabs`/`modal` ; `placeholderData` aussi utile ailleurs ?), clients partiels (une méthode optionnelle marquée `method` serait devenue truthy), widgets imbriqués validés côté cœur, `syncDeck` après démontage, `/accessibilite` dans `ROUTE_TITLES`/audit/inventaire.

- [ ] **Step 6 : commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md
git commit -m "docs: clôture du couloir v0.5-G (CHANGELOG, backlog)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

`CLAUDE.md` § Livré : une ligne, posée par le contrôleur à la fusion (ainsi que la mise à jour de la liste blanche `hGuard` citée en § Conventions et de la marge de bundle citée par la feuille de route § 7).

---

## Écarts

**Constats du périmètre déjà corrigés ou partiellement corrigés dans le code (preuve) :**
- UX-14 « GeoJSON/GPKG proposés sur un KPI » : `ExplorerMenu.tsx:13-20` (`formatsFor`) ne propose déjà les formats géométriques que si `hasGeometry`, et `indicator.tsx:385-389` passe `hasGeometry={data.hasGeometry}`. Reste un cas : un indicateur sur une collection géométrique propose encore GeoJSON/GPKG (export des entités sous-jacentes, légitime). Pas de tâche.
- SHELL-04 côté tableau : DATA tâche 15 pose déjà `placeholderData: keepPreviousData` dans `data.tsx` (pagination serveur). La tâche 6 traite `DataContext` et le catalogue, pas le tableau.
- `/internal/kit-gallery` (UX-10) et la version de la barre d'état : couloir URG.
- Lit : seul `builder/examples/counterWidgetWc.ts` l'importe (vérifié par grep) ; la tâche 14 suffit à le sortir des chunks de prod.

**Reportés (raison) :**
- SHELL-07 / D13 (widget carte → item `map`) et le schéma `MapWidgetProps` : couloir v0.5-F ; `UNSCHEMATIZED = {"map"}` dans deux tests est le point de raccord.
- SHELL-09 complet : les types sans schéma dans `openapi.json` (routes sans `response_model`, routes derrière un flag éteint à l'export : raster, routage, OWS…) restent `pending` ; leur fermeture exige l'export « tous flags » et des `response_model` (v0.6 CONTRACT, CORE-02).
- Gel strict des props (`extra="forbid"`) et typage fin des props structurées (`columns`, `encodings`, `fields`, `items`, `tabs` en `list[dict]`/`dict`) : v0.6 avec le contrat 1.0 et le SDK sandbox (SHELL-10 suite, GEO-20).
- INP p75 < 200 ms (V9) : non mesuré ici ; la tâche 7 traite la cause (rendus en cascade). Une mesure INP nocturne sur un tableau de bord de 10 widgets est à ajouter au couloir qui ferme V9.
- SHELL-05, SHELL-11, SHELL-14 à 25 : hors de ce couloir (DATA, ETL, ou post-1.0 selon le rapport).
- Déclaration propre à chaque organisation exploitante (contact, schéma pluriannuel) : non paramétrable par l'instance en v0.5 (pas de variable d'environnement ajoutée) ; à rouvrir si un exploitant le demande.
- Mesure terrain (RUM web-vitals, SHELL-20) : non incluse.

**Hypothèses à vérifier en premier (piège n°3) :**
- deck.gl 9.4 : `MapboxOverlay` en `interleaved` ajouté après le `load` du style insère bien ses couches (tâche 1, étape 8).
- axe-core : `withRules(["target-size"])` active une règle `enabled: false` (vérifié dans le code minifié 4.14 ; reconfirmer sur la version installée à l'exécution).
- `run-suite.sh --lane all` (ETL) couvre le dossier `t03` ; `/public/items/:pk` rend une carte ; `PATCH /v1/items` et `If-Match` dans `Api.send` (tâche 5).
- Noms des schémas OpenAPI des tâches 9-10 (`UserSummary`, `ConnectorSecretOut`, `RevisionInfo`…) contre `core-schema.d.ts` régénéré.
- `WidgetPropsCatalog` construit par `type()` accepté par Pydantic et mypy ; sinon classe explicite (tâche 11).
- `t()` et les clés construites (`a11yStatus.${…}`, `widgetDateRangeFilter.preset.${…}`) : typage `MessageKey`.
- Mesures de taille (2026-12-06, `dist/` local) : 635,4 Ko initial, MapView 996 Ko ; à remesurer en tête de tâche 1, d'autres couloirs ont pu les déplacer. Si la charge initiale dépasse déjà 640 Ko à l'ouverture du couloir, la tâche 3 passe en premier.

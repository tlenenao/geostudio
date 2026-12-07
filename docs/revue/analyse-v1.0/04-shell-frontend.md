# 04 — Shell React : architecture, performance, dette technique, tests

Analyse en lecture seule, branche `analyse-v1.0` (@ `5bb44ab8`, v0.2.0). Mesures sur le `dist/` local du
2026-12-05 22:22 (postérieur au dernier commit `shell/src`, `ca7a0934`), sur `coverage/coverage-summary.json`
du 2026-12-05 et par grep/wc. Aucun build, test ni E2E relancé. Audits relus : `audit-2026-10-16/00-baseline-shell.md`,
`dimensions/d28.md` (perf perçue), `d32.md` (dette), `100-reliquats-partiels.md`, backlog.

## 1. État des lieux mesuré

| Mesure | Valeur | Preuve |
|---|---|---|
| Code `shell/src` hors tests/générés | 459 fichiers, 65 986 lignes ; 374 fichiers de test vitest ; 124 entrées `e2e/` | `find`/`wc` |
| Charge initiale (JS+CSS brut, entrée seule) | **635,4 Ko / seuil 640 Ko (marge 4,6 Ko)** ; entrée `index-*.js` 223 Ko | `node scripts/check-bundle-size.mjs` ; `.bundle-size-threshold` |
| Route carte (`/maps/:id`, widget carte) | `MapView-*.js` **1 020 Ko (276 Ko gz)** + `vendor-map` **932 Ko (240 Ko gz)** + CSS maplibre 83 Ko + `maplibre-gl-shared.mjs` 482 Ko (worker) | `dist/assets` |
| Autres gros chunks | `vendor-echarts` 821 Ko (lazy), `SqlLabPage` 444 Ko, `PipelineBuilderPage` 215 Ko, `iconLibrary` 166 Ko, `expr` (cel-js) 152 Ko | `dist/assets` |
| Couverture vitest | lignes 91,4 / branches 83,0 / fonctions 85,4 (seuils 89,8 / 81,0 / 80,6) ; `DesktopItemClient.ts` 13 % | `coverage-summary.json`, `.coverage-threshold` |
| `ItemClient` | **199 méthodes** ; `StaticItemClient` 177 `unsupported()`, `DesktopItemClient` ~172 | `src/api/types.ts:872`, `staticExport/StaticItemClient.ts:23`, `desktop/DesktopItemClient.ts:23` |
| Types | `types.ts` 2 015 l., 184 types manuscrits ; `generated/core-schema.d.ts` (14 124 l.) importé par **2 fichiers de parité** seulement | `api/meSchemaParity.types.ts`, `api/builderSchemaParity.types.ts` |
| React Query | 159 `useQuery`, 87 `invalidateQueries` à clés littérales, 6 `placeholderData/keepPreviousData`, 0 `memo`, 0 virtualisation, 2 `useTransition/useDeferredValue` | grep |
| Contrôles hors kit | 308 contrôles natifs dans 79 fichiers (cliquet) | `src/test/rawControlBaseline.json` |
| Lint | règles compilateur React désactivées ; 15 `disable exhaustive-deps`, 3 `disable rules-of-hooks` (garde de mode d'auth constante) | `eslint.config.js:82-86`, `builder/copilot/useMcpToken.ts:63-73` |
| E2E | `retries: 2` en CI ; 115 `waitForTimeout` ; 29 `skip/fixme` (dont gabarits `bug()` des journeys) | `playwright.config.ts:8`, `e2e/journeys/t01b/helpers.ts:12` |
| Versions | `shell/package.json` **0.1.0**, `core/pyproject.toml:3` 0.1.0, `desktop-etl/src-tauri/tauri.conf.json:4` 0.1.0 vs tag `v0.2.0` | fichiers |

15 plus gros fichiers (hors générés/tests, catalogues i18n exclus) : `api/types.ts` 2015 · `builder/widgets/form.tsx` 1547
(`FormComponent` seul l.797-1514, 21 `useState`) · `map/MapSymbologyEditor.tsx` 861 · `builder/widgets/mapSymbology.ts` 824 ·
`shell/ImportFileButton.tsx` 724 · `builder/pipeline/SecretParamSelect.tsx` 722 · `desktop/DesktopItemClient.ts` 716 ·
`map/LayersPanel.tsx` 713 · `pages/AppBuilderPage.tsx` 701 · `map/MapView.tsx` 685 · `pages/VisualQueryWizardPage.tsx` 682 ·
`pages/PipelineBuilderPage.tsx` 670 · `map/MapMeasureSketchToolbar.tsx` 647 · `map/mapApplyLayers.ts` 639 · `api/base.ts` 631.

## 2. Forces à préserver

- **Runtime unique tenu** : `AppRenderer` (`builder/AppRenderer.tsx:88`) est le seul moteur ; consommé par builder, runtime, embed, sites, page publique, dataset et export statique (`staticExport/entry.tsx`). `EmbedAppRenderer` n'est qu'un enrobage. Desktop n'embarque que `PipelineBuilderPage` (`desktop/DesktopApp.tsx:22`). Règle n°3 respectée.
- Sas `ItemClient` respecté : 7 `fetch()` directs hors client, tous justifiés (PUT S3 présigné, sidecar desktop, export statique).
- Découpage par route réel (27 `lazy()` dans `shell/routes.tsx` + domaines), ECharts et MapView chargés en `lazy` dans les widgets (`builder/widgets/chart.tsx:30`, `mapWidget.tsx:37`), ECharts en import modulaire `echarts/core` (`builder/EChart.tsx:3`).
- Filets outillés : seuil de bundle et de couverture non régressifs, gardes ESLint locales (a11y panneau, label), i18n/couleurs/`h-8`/contrôles bruts en cliquet, parité de types à la compilation.
- Adoption massive de React Query (2 seuls `useEffect`+client dans pages/builder/map).

## 3. Constats

Classés par valeur/effort décroissant.

| id | type | constat | preuve | impact | effort | v1.0 |
|---|---|---|---|---|---|---|
| SHELL-01 | optimiser | **deck.gl + loaders.gl 3D-Tiles chargés pour toute carte, même 2D simple** (d28 #1, L12 : toujours vrai). Carte = ~1,95 Mo brut / ~516 Ko gz de JS avant premier rendu. | `map/mapDeckTerrain.ts:2-7` (imports statiques Heatmap/Hexagon/Column/Tile3D/Tiles3DLoader), `map/MapView.tsx:21` (`MapboxOverlay` statique) ; `MapView-*.js` 1 020 Ko | fort | M | bloquant |
| SHELL-02 | améliorer | **Marge de bundle initiale 4,6 Ko** (CLAUDE.md dit 6 Ko : déjà dépassé) ; mesure en brut, entrée seule, **aucun budget par chunk** (MapView, vendor-map, SqlLab) ; `vitals.spec`/LCP non joué en CI (d28 #8 toujours vrai). Le prochain ajout cassera la CI ou fera relever le seuil. | `.bundle-size-threshold` = 640 ; `scripts/check-bundle-size.mjs:16` (dynamicImports exclus) ; `.github/workflows/ci.yml:361` seul appel ; LCP mesuré seulement par `e2e/journeys/t03/helpers.ts:114-122` | fort | S | bloquant |
| SHELL-03 | optimiser | **Aucun préchargement** : cascade page → MapView → vendor-map, repli spinner plein écran (d28 #2 toujours vrai). | 0 occurrence `prefetch/modulepreload` dans `src` ; `shell/routes.tsx:263,412` (`<LoadingState/>`) | fort | S | bloquant |
| SHELL-04 | améliorer | **Rechargement en spinner à chaque filtre** : catalogue et widgets de données sans `placeholderData` ; un cross-filter remplace le widget par `LoadingState` (d28 #3/#4 toujours vrai). | `builder/DataContext.tsx:92-105,125` (`loading: r.isLoading`) ; `api/domains/items.hooks.ts` sans `placeholderData` ; 6 usages dans tout `src` | fort | S | bloquant |
| SHELL-05 | améliorer | **Widget tableau trié/paginé côté client sur les 100 premières lignes** : chiffres faux au-delà (d28 #5 toujours vrai). | `api/domains/datasets.ts:108-112` (ni `limit`/`offset`/`sortby`) ; `builder/widgets/data.tsx:324-334` | fort | M | bloquant |
| SHELL-06 | optimiser | **Tous les widgets se re-rendent à chaque changement de n'importe quelle source** : `states`/`datasets` reconstruits à chaque rendu et consommés par chaque `WidgetHost`, 0 `memo` dans le shell. Dashboard à 10+ widgets = rendus en cascade (INP). | `builder/DataContext.tsx:42,107,143` ; `builder/WidgetHost.tsx:64` | moyen | S | souhaitable |
| SHELL-07 | améliorer | **Deux modèles d'auteur de carte** : le widget carte reconstruit un `MapConfig` depuis ses props (fond, terrain, caméra, couches) au lieu de référencer un item `map`. Toute capacité de l'éditeur doit être recâblée dans le widget (SP-51 « parité » en est le symptôme). | `builder/widgets/mapWidget.tsx:57` (`defaultProps: {dataSourceId, layers}`), `:337-350` (`const config: MapConfig = {...}`) | fort | L | souhaitable |
| SHELL-08 | optimiser | **Interface `ItemClient` obèse (199 méthodes)** : ~350 stubs `unsupported()` dupliqués dans 2 clients ; chaque nouvelle méthode coûte 3 implémentations. Un repli unique (Proxy ou `Partial` + garde) supprime ~1 000 lignes sans toucher la règle du sas. | `api/types.ts:872` ; `staticExport/StaticItemClient.ts:23` et `desktop/DesktopItemClient.ts:23` (même `unsupported()` copié) | moyen | S | souhaitable |
| SHELL-09 | améliorer | **Décision figée « types générés depuis l'OpenAPI » non tenue** : 184 types manuscrits, 2 fichiers de parité (Me, MapConfig/MapLayer/DataSource) ; dérive DTO non détectée ailleurs (d32 toujours vrai). | `api/types.ts` ; `api/builderSchemaParity.types.ts:11-21` | fort | L | souhaitable |
| SHELL-10 | améliorer | **Props de widget non schématisées côté cœur** (`props: dict`) et non typées côté shell (148 coercitions `String(props.x)`/`Number(props.x)`) : le MCP/copilote ne peut pas valider une config de widget (règle n°2 partielle). | `core/app/configs/schemas.py:61` ; grep `builder/widgets` ; `builder/registry.ts:38-46` | fort | L | souhaitable |
| SHELL-11 | améliorer | **Traité (couloir v0.4-E, plan `docs/superpowers/plans/2026-12-06-v04-e-etl-isole-reel-ci.md`, 2026-12-07)** : E2E à `retries: 0`, attentes sur signal (`waitForTimeout` ramenés à 19 pour un budget outillé de 20, `check-e2e-waits.mjs`), `analytics-context` vert sous charge. Constat d'origine : **E2E : `retries: 2` en CI masque l'instabilité** ; 115 `waitForTimeout` ; flaky récents corrigés par `toPass`/attentes réessayées, pas par signaux. `ingestion-cancel` corrigé (`exact: true`), `touch-map` sous `toPass` 24 s, `analytics-context` signalé rouge sur base du 2026-10-17 (CLAUDE.md). | `playwright.config.ts:8` ; `e2e/ingestion-cancel.spec.ts:40` ; `e2e/touch-map.spec.ts:112-115` ; commit `f10dac71` | moyen | M | bloquant |
| SHELL-12 | optimiser | `ui/` legacy (`button`, `card`, `input`) **sans aucun consommateur** : code mort, encore listé dans les gardes. | `src/ui/*.tsx` (67 l.) ; grep 0 import ; `src/test/hGuard.test.ts:12`, `rawControlBaseline.json:80` | faible | S | souhaitable |
| SHELL-13 | optimiser | Lit (27 Ko `vendor-lit`) embarqué dans runtime/builder/embed pour des **widgets d'exemple actifs seulement en mode mock** (filtre à l'exécution, pas au build). | `builder/examples/index.ts:3,14` ; `pages/AppRuntimePage.tsx:10,31` | faible | S | souhaitable |
| SHELL-14 | améliorer | **Pas de frontière d'imports dans le shell** (le cœur a 40 contrats) : cycle `map` ↔ `builder` (15 fichiers `map/` importent `builder/`, 6 l'inverse), `builder` importe `shell/` ; `mapSymbology.ts` (824 l.) rangé sous `builder/widgets` mais consommé par 10 fichiers `map/`. | grep ; `builder/widgets/mapWidget.tsx:33`, `builder/print/ExportPanel.tsx:8` | moyen | M | souhaitable |
| SHELL-15 | améliorer | Clés React Query littérales dispersées (87 invalidations, `["items"…]` ×19) : pas de fabrique de clés, risque d'invalidation ratée à chaque nouvelle route. | grep `queryKey:` / `invalidateQueries` | moyen | S | souhaitable |
| SHELL-16 | améliorer | Composants géants : `FormComponent` 717 lignes dans une fonction (21 `useState`), `form.tsx` 1 547 l. ; 14 autres fichiers > 630 l. Coût de revue et régressions croisées. | `builder/widgets/form.tsx:797-1514` | moyen | M | souhaitable |
| SHELL-17 | améliorer | 308 contrôles natifs hors kit dans 79 fichiers (AUD-126 partiel : toujours vrai). | `src/test/rawControlBaseline.json` | moyen | M | souhaitable |
| SHELL-18 | améliorer | Règles du compilateur React (react-hooks 7) désactivées, « ~50 sites » ; 15 `exhaustive-deps` désactivés. Préalable à React Compiler (mémoïsation automatique qui traiterait SHELL-06). | `eslint.config.js:82-86` | moyen | M | post-1.0 |
| SHELL-19 | améliorer | Versions non alignées : shell, cœur et desktop en 0.1.0 alors que `v0.2.0` est tagué ; aucune version exposée dans l'UI (nv). | `shell/package.json:4`, `core/pyproject.toml:3`, `desktop-etl/src-tauri/tauri.conf.json:4` | faible | S | bloquant |
| SHELL-20 | enrichir | Aucune mesure terrain (RUM/web-vitals) en production : la porte LCP < 2,5 s (plan G7) n'est vérifiable qu'en rejeu manuel. | 0 `web-vitals` dans `src` ; `e2e/journeys/t03/helpers.ts:114` seul | moyen | S | souhaitable |
| SHELL-21 | optimiser | SQL Lab : CodeMirror importé statiquement (chunk 444 Ko) (d28 #6, désormais vérifié). | `pages/SqlLabPage.tsx:5-9` | faible | S | post-1.0 |
| SHELL-22 | optimiser | Vignettes sans `loading="lazy"`/dimensions (0/4 `<img>`) (d28 #7 vérifié). | `ui/kit/ItemCard.tsx`, `builder/widgets/gallery.tsx` | faible | S | souhaitable |
| SHELL-23 | améliorer | Composants d'upload dupliqués : `RasterUploadButton`/`Terrain3DUploadButton` (188 l., diff 68 l.) + `Tileset3DUploadButton` (198 l.) (d32 toujours vrai). | `map/RasterUploadButton.tsx`, `map/Terrain3DUploadButton.tsx`, `shell/Tileset3DUploadButton.tsx` | faible | S | souhaitable |
| SHELL-24 | améliorer | `DesktopItemClient` couvert à 13 % ; la couverture élevée de `MapView` (97 %) est obtenue en jsdom sans WebGL : peu probante. | `coverage-summary.json` | faible | S | souhaitable |
| SHELL-25 | améliorer | TypeScript 7 bloqué (typescript-eslint, openapi-typescript `^5`) ; `baseUrl` à retirer ; `noUncheckedIndexedAccess` absent. | historique `:8223` ; `tsconfig.json:19` | faible | S | post-1.0 |

## 4. Ce que « parfait en 1.0 » veut dire pour ce domaine

1. **LCP p75 < 2,5 s** (4G émulée, CPU ×4) sur `/`, `/public`, `/maps/:id` (carte 2D) et `/apps/:id`, mesuré par `journeys/t03` en job CI nightly ; **INP p75 < 200 ms** sur un dashboard de 10 widgets reliés par cross-filter.
2. **Budgets** : charge initiale ≤ 560 Ko brut (marge ≥ 10 %) ; carte 2D sans couche deck ≤ 350 Ko gz de JS total ; budget par chunk dynamique (MapView ≤ 300 Ko brut) bloquant en CI.
3. **Zéro rechargement en spinner** après le premier chargement (catalogue, widgets de données, pagination) ; tableau paginé et trié côté serveur, `total` exact.
4. **E2E CI `retries: 0`**, 3 exécutions complètes consécutives vertes, `waitForTimeout` ≤ 20.
5. **Zéro double implémentation** : `ui/` legacy supprimé, un seul repli `unsupported` pour les clients partiels, widget carte capable de référencer un item `map`, upload présigné factorisé.
6. **Contrat typé** : 100 % des DTO de `ItemClient` dérivés ou vérifiés contre `core-schema.d.ts` ; schémas de props des widgets publiés dans `/schemas/app-config`.

## 5. Ce qu'il faut supprimer ou geler avant 1.0

- Supprimer `shell/src/ui/{button,card,input}.tsx` et leurs entrées dans `hGuard.test.ts` / `rawControlBaseline.json`.
- Sortir `builder/examples` du bundle de production (import conditionnel au build, ou `import()` sous mode mock).
- Supprimer les ~350 stubs `unsupported()` au profit d'un repli unique.
- Geler l'ajout de props de widget non typées et de méthodes `ItemClient` sans DTO généré.
- Geler le contrat SDK Web Components en **préversion** tant que les props ne sont pas schématisées (SHELL-10) : pas de « 1.0 » du SDK.
- Geler la montée TypeScript 7 jusqu'au support typescript-eslint (aucune valeur produit).

## 6. Questions produit pour Tanguy

1. Le widget carte doit-il **référencer un item `map`** (une source de vérité, éditeur unique) ou garder sa config inline ? (SHELL-07 : le code ne tranche pas, les deux coexistent.)
2. Porte LCP : quel profil cible (4G lente / fibre, mobile milieu de gamme / poste de bureau) ? Le chiffre 2,62 s mesuré (REV-267) n'en précise pas.
3. Adopter **React Compiler** pour la 1.0 (lève SHELL-06/18, ~50 sites à réécrire) ou rester en mémoïsation manuelle ciblée ?
4. SDK d'extensions : reste-t-il en préversion à la 1.0 ?
5. Périmètre desktop 1.0 : seulement l'éditeur de pipeline (état actuel) ? Sinon le client à 13 % de couverture devient un risque.

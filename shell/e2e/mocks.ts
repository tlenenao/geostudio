import { test, type Locator, type Page } from "@playwright/test";
import type { components } from "../src/api/generated/core-schema";
import { E2E_BASEMAP_STYLE, routeE2eBasemap } from "./fixtures/mapStyle";
import { fulfillNoContent, fulfillProblem, fulfillRaw, fulfillTyped } from "./typedRoute";

// Garde d'herméticité : hôtes que le navigateur peut joindre sans mock explicite.
// - localhost / 127.0.0.1 : serveur de prévisualisation et serveur de widgets (PW_PORT…) ;
// - core.test : cœur factice, routé par mockCore et les specs (une route manquante y lève
//   la bannière de connectivité, comportement testé par client-errors) ;
// Les fonds de carte (basemap.test et les fonds tiers de l'app : IGN, demotiles, CARTO) sont
// servis localement par fixtures/mapStyle.ts, route posée après la garde.
// Tout autre hôte (minio.test ou external.test non routés, tuiles d'un service tiers…) est avorté et fait échouer
// le test en le nommant : une dépendance à Internet ne revient jamais en silence.
const ALLOWED_HOSTS = new Set(["localhost", "127.0.0.1", "core.test"]);
let blockedRequests: string[] = [];
test.afterEach(() => {
  const blocked = [...new Set(blockedRequests)].slice(0, 10);
  blockedRequests = [];
  if (blocked.length)
    throw new Error(`requêtes vers un hôte non mocké (garde mockCore) :\n${blocked.join("\n")}`);
});

type Schemas = components["schemas"];
type ItemRead = Schemas["ItemRead"];
type BuilderConfig = Schemas["BuilderConfig"];

const DEFAULT_ITEM_PERMISSIONS = {
  read: true,
  write: true,
  delete: true,
  share: true,
  publish: true,
};

// QDC-06 : un item complet au sens du contrat `ItemRead` (le cœur renvoie toujours tous ces
// champs) ; chaque mock ne précise que ce qui le distingue.
export function itemRead(
  i: Partial<ItemRead> & Pick<ItemRead, "pk" | "resourceType" | "title">,
): ItemRead {
  return {
    abstract: "",
    categories: [],
    configId: null,
    contentStatus: "none",
    date: "2026-01-01",
    isPublished: false,
    keywords: [],
    language: "fr",
    license: "",
    owner: "mockuser",
    permissions: DEFAULT_ITEM_PERMISSIONS,
    thumbnailUrl: null,
    updatedAt: "2026-01-01T00:00:00Z",
    ...i,
  };
}

export type ConfigInput = Partial<BuilderConfig> & Pick<BuilderConfig, "kind">;

// Un document de config au sens du contrat `BuilderConfig` (défauts renvoyés par le cœur).
function fullConfig(c: ConfigInput): BuilderConfig {
  return { navigationMode: "tabs", schemaVersion: 2, ...c };
}

// Une réponse `ConfigRead` complète (le cœur renvoie toujours version et warnings).
export function configRead(
  r: Pick<Schemas["ConfigRead"], "id" | "itemId" | "kind"> & {
    config: ConfigInput;
    version?: number;
  },
): Schemas["ConfigRead"] {
  return { version: 1, warnings: [], ...r, config: fullConfig(r.config) };
}

const ALL = [
  itemRead({
    pk: "1",
    resourceType: "app",
    title: "Alpha",
    abstract: "A",
    owner: "alice",
    thumbnailUrl: null,
    date: "2026-01-01",
    configId: null,
    isPublished: false,
    permissions: { read: true, write: true, delete: true, share: true, publish: true },
  }),
  itemRead({
    pk: "2",
    resourceType: "dashboard",
    title: "Beta",
    abstract: "B",
    owner: "alice",
    thumbnailUrl: null,
    date: "2026-01-01",
    configId: null,
    isPublished: false,
    permissions: { read: true, write: true, delete: true, share: true, publish: true },
  }),
  itemRead({
    pk: "3",
    resourceType: "dataset",
    title: "Gamma",
    abstract: "G",
    owner: "alice",
    thumbnailUrl: null,
    date: "2026-01-01",
    configId: null,
    isPublished: false,
    permissions: { read: true, write: true, delete: true, share: true, publish: true },
  }),
];

const DEFAULT_MAP_CONFIG: ConfigInput = {
  kind: "map",
  map: {
    basemap: { style: E2E_BASEMAP_STYLE },
    view: { center: [2.4, 46.6], zoom: 5 },
    layers: [],
  },
};

// Task 16 (SP-24 — la preuve de sortie) : une carte publiée portant une seule
// couche tuilée avec popup, servie sous l'item "map-1". Vue à zoom 0 pour
// coller à la fixture MVT (tuile 0/0/0, cf. core/scripts/dump_mvt_fixture.py).
const TILED_MAP_CONFIG: ConfigInput = {
  kind: "map",
  map: {
    basemap: { style: E2E_BASEMAP_STYLE },
    view: { center: [0, 0], zoom: 0 },
    layers: [
      {
        id: "communes",
        title: "Communes",
        visible: true,
        kind: "vector",
        // https, pas http : isHostedCollectionUrl (MapView.tsx) compare des
        // origines complètes (protocole inclus) avant d'attacher le jeton de
        // session — même origine que VITE_CORE_URL ("https://core.test",
        // playwright.config.ts) requise pour que la tuile soit authentifiée.
        tilesUrl: "https://core.test/v1/collections/communes/tiles/{z}/{x}/{y}.mvt",
        sourceLayer: "communes",
        collectionId: "communes",
        geometryKind: "polygon",
        pkColumn: "id",
        popup: { titleField: "nom", fields: [{ name: "population", label: "Habitants" }] },
      },
    ],
  },
};

// SHELL-24 : une couche de données GeoJSON (polygone rouge opaque au centre de
// la vue), pour prouver que le canvas WebGL dessine réellement une donnée.
const RED_GEOJSON = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      properties: {},
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [-60, -40],
            [60, -40],
            [60, 40],
            [-60, 40],
            [-60, -40],
          ],
        ],
      },
    },
  ],
};
const RED_MAP_CONFIG: ConfigInput = {
  kind: "map",
  map: {
    basemap: { style: E2E_BASEMAP_STYLE },
    view: { center: [0, 0], zoom: 1 },
    layers: [
      {
        id: "red",
        title: "Rouge",
        visible: true,
        kind: "feature",
        url: "https://core.test/fixtures/red.geojson",
        renderAs: "fill",
        paint: { "fill-color": "#ff0000", "fill-opacity": 1 },
      },
    ],
  },
};

const DEFAULT_APP_CONFIG: ConfigInput = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  layout: { type: "grid", breakpoints: {}, items: [] },
};

// Fixture canonique de GET /me — seule source de vérité pour ce payload
// (revue transverse SP-30l, finding 6 : trois copies quasi-identiques de ce
// littéral existaient, mockCore() ci-dessous et deux specs distinctes ;
// désormais toutes les trois passent par mockMe()).
//
// role/privileges (Task 17, plan roles-privileges-implementation) : remplace
// isAdmin/isAnalyst/hasAnyEditorRole, retirés du modèle Me côté cœur et
// shell. Défaut "creator" — même mapping que l'ancien hasAnyEditorRole: true
// (un éditeur, ni admin ni analyste) — miroir exact de
// BUILT_IN_ROLE_PRIVILEGES["creator"] (core/app/roles/privileges.py) et de
// la fixture `creator` de shell/src/auth/capabilities.test.ts.
const DEFAULT_ME: Schemas["MeResponse"] = {
  id: "u-mock",
  username: "mockuser",
  firstName: "Mock",
  lastName: "User",
  email: null,
  tenantId: "t-mock",
  role: { id: "role-creator", name: "Créateur", slug: "creator" },
  privileges: [
    "catalog.manage",
    "maps.manage",
    "data.view",
    "data.manage",
    "apps.manage",
    "automation.manage",
    "automation.secrets.manage",
    "analytics.view",
    "tasks.view",
  ],
  version: "0.1.0",
  tenantSlug: "demo",
  // GAP-65 (1/3) : Me.capabilities est désormais lu par getMe() (doublon
  // délibéré de GET /instance) — sans ce champ, cette fixture redeviendrait
  // incomplète face au vrai MeResponse du cœur (précédent SP-43 §1.5,
  // mockCollection). GAP-31 : AppLayout.tsx lit désormais readOnly et
  // tileset3dEnabled d'ici (au lieu de GET /instance) pour la bannière
  // démo et le bouton "Nouveau tileset 3D" du TopBar — ces deux champs
  // affectent donc un comportement observé ; les autres composants qui
  // lisent encore useInstanceInfo() directement (form.tsx,
  // Tileset3DUploadButton, TerrainPanel, pages d'admin...) restent inchangés
  // et continuent d'exiger leur propre surcharge de GET /instance.
  capabilities: {
    readOnly: false,
    etlEnabled: false,
    exportEnabled: false,
    appExportEnabled: false,
    tileset3dEnabled: false,
    terrain3dEnabled: false,
    copilotEnabled: false,
    adminToolsEnabled: false,
    quotasEnabled: false,
    rasterEnabled: false,
    routingEnabled: false,
    experimentalOpsEnabled: false,
    externalBasemapsEnabled: true,
  },
};

type MeOverrides = Omit<Partial<Schemas["MeResponse"]>, "capabilities"> & {
  capabilities?: Partial<Schemas["MeResponse"]["capabilities"]>;
};

export function mockMe(page: Page, overrides: MeOverrides = {}) {
  return page.route("https://core.test/**/me", async (route) => {
    await fulfillTyped(route, "/v1/me", "get", {
      ...DEFAULT_ME,
      ...overrides,
      // Fusion superficielle dédiée à `capabilities` : un appelant qui ne
      // veut basculer qu'un seul indicateur (ex. `{ readOnly: true }`) ne
      // doit pas avoir à recopier tous les autres champs par défaut.
      capabilities: { ...DEFAULT_ME.capabilities, ...overrides.capabilities },
    });
  });
}

// Fixture canonique de GET /items/{pk} — un vrai cœur renvoie TOUJOURS un
// bloc `permissions` (SP-29a), jamais absent. Sans ce défaut par défaut, un
// mock d'item construit à la main sert une forme que le cœur ne produit
// jamais dès qu'une page consomme `hasPermission(item, ...)` — classe de
// défaut documentée F-tests-06 (revue SP-42), qui a cassé 8 tests E2E dès
// que DatasetEditPage a gagné un tel garde. Défaut "propriétaire" (les
// quatre permissions à true) : les specs qui veulent un rôle restreint
// passent `overrides.permissions`.
export function mockItemDetail(page: Page, pk: string, overrides: Partial<ItemRead> = {}) {
  return page.route(`https://core.test/v1/items/${pk}`, async (route) => {
    await fulfillTyped(
      route,
      "/v1/items/{item_id}",
      "get",
      itemRead({
        pk,
        resourceType: "dataset",
        title: "",
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: null,
        isPublished: false,
        keywords: [],
        permissions: DEFAULT_ITEM_PERMISSIONS,
        ...overrides,
      }),
    );
  });
}

// Fixture canonique du payload de collection servi par _collection_json()
// (core/app/collections/routes.py) — SP-43 Étape 3, même patron que
// mockMe() (SP-30l) pour la dérive équivalente sur GET /me. Les 23 clés
// doivent rester synchronisées avec core/tests/test_collections_json_contract.py
// (EXPECTED_KEYS) — un futur champ ajouté côté cœur doit être ajouté ici
// ET dans ce test Python, sinon cette fixture redevient incomplète comme
// les 3 littéraux qu'elle remplace (cf. spec SP-43 §1.5).
const DEFAULT_COLLECTION = {
  id: "points_interet",
  title: "Points d'intérêt",
  description: "",
  tableName: "points_interet",
  isPublic: false,
  editable: true,
  geometryType: "Point",
  srid: 4326,
  pkColumn: "id",
  permissions: { read: true, write: true, delete: false, share: true, publish: true },
  featureCount: 0,
  owner: "mockuser",
  attachmentFields: [] as { key: string; label: string }[],
  license: "",
  licenseUri: "",
  producer: "",
  contact: "",
  updateFrequency: "",
  lineage: "",
  language: "fr",
  version: "",
  temporalStart: null as string | null,
  temporalEnd: null as string | null,
};

// Le cœur sert null pour géométrie/SRID d'une collection non spatiale ; `publish` n'est pas
// toujours porté par les permissions d'une collection.
type CollectionFixture = Omit<
  typeof DEFAULT_COLLECTION,
  "geometryType" | "srid" | "permissions"
> & {
  geometryType: string | null;
  srid: number | null;
  permissions: Omit<typeof DEFAULT_COLLECTION.permissions, "publish"> & { publish?: boolean };
};

export function mockCollection(overrides: Partial<CollectionFixture> = {}): CollectionFixture {
  return { ...DEFAULT_COLLECTION, ...overrides };
}

// Quatre profils canoniques (Task 17, plan roles-privileges-implementation) —
// mêmes valeurs que BUILT_IN_ROLE_PRIVILEGES (core/app/roles/privileges.py)
// et les fixtures admin/creator/analyst/reader de
// shell/src/auth/capabilities.test.ts. Les specs qui ont besoin d'un rôle
// différent du défaut ("creator", cf. DEFAULT_ME ci-dessus) passent
// mockMe(page, ADMIN_ME) / mockMe(page, ANALYST_ME) / mockMe(page, READER_ME)
// plutôt que de composer leur propre littéral role/privileges.
// Origine du serveur de widgets externes (cf. playwright.config.ts, PW_WIDGET_PORT).
export const WIDGET_ORIGIN = `http://localhost:${process.env.PW_WIDGET_PORT ?? 4174}`;

export const ADMIN_ME = {
  role: { id: "role-admin", name: "Administrateur", slug: "admin" },
  privileges: [
    "catalog.manage",
    "maps.manage",
    "data.view",
    "data.manage",
    "apps.manage",
    "automation.manage",
    "automation.secrets.manage",
    "analytics.view",
    "analytics.sql_lab.access",
    "tasks.view",
    "tasks.view_all",
    "admin.users.manage",
    "admin.roles.manage",
    "admin.harvest.manage",
    "admin.collections.manage",
    "admin.extensions.manage",
    "admin.secrets.manage",
    "settings.instance.manage",
    "tenant.brand.manage",
  ],
};

export const CREATOR_ME = {
  role: { id: "role-creator", name: "Créateur", slug: "creator" },
  privileges: [
    "catalog.manage",
    "maps.manage",
    "data.view",
    "data.manage",
    "apps.manage",
    "automation.manage",
    "automation.secrets.manage",
    "analytics.view",
    "tasks.view",
  ],
};

export const ANALYST_ME = {
  role: { id: "role-analyst", name: "Analyste", slug: "analyst" },
  privileges: ["data.view", "analytics.view", "analytics.sql_lab.access", "tasks.view"],
};

export const READER_ME = {
  role: { id: "role-reader", name: "Lecteur", slug: "reader" },
  privileges: [] as string[],
};

/**
 * AUD-022 : un gabarit à sources `features` du cœur exige de lier chaque source à une
 * vraie collection avant « Créer ». Lie chaque slug à la collection mockée de même id
 * si elle existe, sinon à « communes ».
 */
export async function bindTemplateSources(dialog: Locator) {
  for (const select of await dialog
    .locator("label", { hasText: "Collection pour « " })
    .locator("select")
    .all()) {
    const label = (await select.evaluate((el) => el.closest("label")?.textContent)) ?? "";
    const slug = /« (.+) »/.exec(label)?.[1] ?? "";
    await select.locator('option[value="communes"]').waitFor({ state: "attached" });
    const exists = (await select.locator(`option[value="${slug}"]`).count()) > 0;
    await select.selectOption(exists ? slug : "communes");
  }
}

export const BRAND_NOT_FOUND: components["schemas"]["ProblemDetails"] = {
  type: "about:blank",
  title: "Not Found",
  status: 404,
  detail: "brand not found",
  code: "brand_not_found",
};

export async function mockCore(page: Page) {
  // Enregistrée en premier, donc consultée en dernier : toute route posée ensuite (par un
  // spec pour minio.test, external.test…) passe avant elle.
  blockedRequests = [];
  await page.route(
    (url) => /^https?:$/.test(url.protocol) && !ALLOWED_HOSTS.has(url.hostname),
    (route) => {
      blockedRequests.push(`${route.request().method()} ${route.request().url()}`);
      return route.abort("blockedbyclient");
    },
  );
  // Route du cœur non mockée : 404, comme un vrai cœur. Laissée au réseau, elle échouait en
  // CoreUnreachableError et levait la bannière de connectivité en plein geste (page décalée de
  // 35 px, le tap tombait à côté — touch-map « deux taps »).
  await page.route("https://core.test/**", (route) =>
    // hors-contrat-openapi : filet 404 des routes du cœur non mockées
    fulfillRaw(route, { status: 404, json: { detail: "not mocked" } }),
  );
  await routeE2eBasemap(page);
  // Sondage de notifications du chrome : toute route enregistrée ensuite par un spec le surcharge.
  // REV-367 i : fonds de carte du tenant (aucun par défaut).
  await page.route("https://core.test/v1/basemaps", (route) =>
    fulfillTyped(route, "/v1/basemaps", "get", []),
  );
  // Catalogue de manifestes (B06) chargé par tout AppRenderer, et icônes de carte : non mockés,
  // leur échec levait la bannière en plein geste (décalage de mise en page de 36 px, le
  // mouseup tombait hors du canvas — analytics-context « map extent reactivity »).
  await page.route("https://core.test/v1/schemas/widgets", (route) =>
    fulfillTyped(route, "/v1/schemas/widgets", "get", { manifests: {}, widgets: {} }),
  );
  await page.route("https://core.test/v1/map-icons", (route) =>
    route.request().method() === "GET"
      ? fulfillTyped(route, "/v1/map-icons", "get", [])
      : route.fallback(),
  );
  // Section « Clés d'API » des préférences : sans mock, la requête partait vers le vrai DNS
  // (ERR_NAME_NOT_RESOLVED -> CoreUnreachableError) et levait PAR INTERMITTENCE la bannière
  // d'injoignabilité sur /settings (capture instable de looks-gallery). Une spec qui en a besoin
  // (api-keys.spec.ts) pose sa propre route, consultée avant celle-ci.
  await page.route("https://core.test/v1/api-keys", (route) =>
    route.request().method() === "GET"
      ? fulfillTyped(route, "/v1/api-keys", "get", [])
      : route.fallback(),
  );
  // T14 : marque blanche du tenant, absente par défaut (le cœur répond 404 : look par défaut).
  // Le <link> du look est posé par AppLayout dès /me ; brand-admin.spec.ts pose ses propres routes.
  await page.route("https://core.test/v1/looks/tenant-*.css*", (route) =>
    fulfillProblem(route, BRAND_NOT_FOUND),
  );
  await page.route("https://core.test/v1/tenant/brand", (route) =>
    route.request().method() === "GET" ? fulfillProblem(route, BRAND_NOT_FOUND) : route.fallback(),
  );
  await page.route("https://core.test/v1/notifications**", (route) => {
    const url = route.request().url();
    // Flux SSE indisponible par défaut : le shell retombe sur le sondage.
    if (url.includes("/stream")) return fulfillRaw(route, { status: 404, json: {} });
    if (url.includes("/unread-count"))
      return fulfillTyped(route, "/v1/notifications/unread-count", "get", { count: 0 });
    if (url.includes("/preference"))
      return fulfillTyped(route, "/v1/notifications/preference", "get", { value: "all" });
    return fulfillTyped(route, "/v1/notifications", "get", {
      notifications: [],
      total: 0,
      page: 1,
      pageSize: 20,
    });
  });
  const deleted = new Set<string>();
  // Stateful store: keyed by item id, holds the last PUT body per item.
  const savedConfigs = new Map<string, ConfigInput>();
  let published = false;
  // Item 1 (Alpha) — title tracking for edit test (SP-30b/Task 6). Hoisted
  // here (rather than left next to the "/items/1" route below) so it's
  // declared before any route-handler closure that reads it — a future spec
  // ordering that made a route fire during the earlier declaration would
  // otherwise hit the TDZ (final review of SP-30b, finding 3).
  let item1Title = "Alpha";

  // Config history / restore (Task 18) — item "1" (Alpha) carries a
  // two-version story: the config served by GET /configs/by-item/1 starts
  // as "version 2" (current), and POST /configs/{id}/rollback with
  // {version: 1} flips this flag so subsequent GETs return "version 1"
  // instead — the same stateful-swap style already used for `published`/
  // `sitePublished` above.
  let rolledBackToVersion1 = false;
  const APP_CONFIG_V2: ConfigInput = {
    ...DEFAULT_APP_CONFIG,
    layout: {
      type: "grid",
      breakpoints: {},
      items: [
        { id: "w1", widget: "text", x: 0, y: 0, w: 4, h: 2, props: { text: "Titre version 2" } },
      ],
    },
  };
  const APP_CONFIG_V1: ConfigInput = {
    ...DEFAULT_APP_CONFIG,
    layout: {
      type: "grid",
      breakpoints: {},
      items: [
        { id: "w1", widget: "text", x: 0, y: 0, w: 4, h: 2, props: { text: "Titre version 1" } },
      ],
    },
  };

  // Site portal (SP-16a) — state for the created-then-published site.
  let siteSlug: string | null = null;
  let sitePublished = false;
  const SITE_APP_CONFIG: ConfigInput = {
    version: 1,
    kind: "site",
    theme: {},
    dataSources: [],
    layout: {
      type: "grid",
      breakpoints: {},
      items: [
        {
          id: "t1",
          widget: "text",
          x: 0,
          y: 0,
          w: 4,
          h: 2,
          props: { text: "Bienvenue sur le portail" },
        },
      ],
    },
    messages: [],
    pages: [],
  };

  // Content widgets (SP-16b) — a second published item, distinct from the
  // site itself, for the Gallery to list and link to.
  const GALLERY_ITEM = itemRead({
    pk: "8",
    resourceType: "app",
    title: "Carte des risques",
    abstract: "Resume des risques",
    owner: "mockuser",
    thumbnailUrl: null,
    date: "2026-01-01",
    configId: null,
    isPublished: true,
    permissions: { read: true, write: true, delete: true, share: true, publish: true },
    keywords: ["risques"],
  });
  const GALLERY_ITEM_CONFIG: ConfigInput = {
    version: 1,
    kind: "app",
    theme: {},
    dataSources: [],
    messages: [],
    layout: {
      type: "grid",
      breakpoints: {},
      items: [
        {
          id: "t1",
          widget: "text",
          x: 0,
          y: 0,
          w: 4,
          h: 2,
          props: { text: "Detail de l'article" },
        },
      ],
    },
  };

  await page.route("https://core.test/**/items*", async (route) => {
    const url = new URL(route.request().url());
    const scope = url.searchParams.get("scope");
    const type = url.searchParams.get("type");
    const sort = url.searchParams.get("sort");
    const keywords = url.searchParams.getAll("keyword");
    // Honour `type` (revue finale de branche, M2). LayerPicker fires a
    // hosted-tileset3d lookup (`?type=tileset3d`) against this same generic
    // endpoint whenever it renders; answering it with every fixture item
    // regardless of type conjures phantom LayerSources sharing another
    // source's title — exactly what broke harvest-wms.spec.ts, which had to
    // patch its own local override the same way. Fixed here so the default
    // handler stops being armed for the next spec.
    let visible = ALL.filter((r) => !deleted.has(r.pk) && (!type || r.resourceType === type));
    if (keywords.length > 0) {
      visible = visible.filter((r) =>
        keywords.every((k) => ((r as { keywords?: string[] }).keywords ?? []).includes(k)),
      );
    }
    // Honore `sort` (SP-55, GAP-05) : preuve E2E que le tri demandé par le
    // shell est bien reflété dans l'ordre d'affichage — les autres specs
    // pré-existantes n'envoient jamais ce paramètre, comportement inchangé.
    if (sort === "title_asc") visible = [...visible].sort((a, b) => a.title.localeCompare(b.title));
    if (sort === "title_desc")
      visible = [...visible].sort((a, b) => b.title.localeCompare(a.title));
    const items = scope === "mine" ? [] : visible;
    await fulfillTyped(route, "/v1/items", "get", {
      items,
      total: items.length,
      page: 1,
      pageSize: 12,
    });
  });

  await mockMe(page);

  // Instance info (SP-9 démo lecture seule) — AppLayout appelle
  // GET /instance sans condition sur chaque page via useInstanceInfo().
  // Défaut readOnly: false pour que toute spec pré-existante (qui ne
  // surcharge jamais cette route) se comporte exactement comme avant.
  // La spec dédiée au mode lecture seule surcharge cette route elle-même.
  await page.route("https://core.test/v1/instance", async (route) => {
    await fulfillTyped(route, "/v1/instance", "get", { readOnly: false });
  });

  // Extensions registry (SP-8b) — AppBuilderPage/AppRuntimePage call
  // GET /extensions unconditionally on mount; default to none active so
  // every pre-existing spec (which never registers an extension) behaves
  // exactly as before. Specs that need one or more active extensions
  // override this route themselves.
  //
  // Host-scoped (not "**/extensions*"): the shell's own client-side route
  // "/admin/extensions" (SP-8c admin page) also matches a path-only glob
  // ending in "extensions*" — that would intercept the browser's document
  // navigation to that page and break rendering, same rationale as
  // "/items/1"/"/items/9" below.
  await page.route("https://core.test/v1/extensions*", async (route) => {
    await fulfillTyped(route, "/v1/extensions", "get", { extensions: [] });
  });

  // SP-42, revue de la dernière passe de correctifs (point 2, Critical) :
  // MapEditorPage/AppBuilderPage/PipelineBuilderPage/ReportEditPage appellent
  // désormais toutes useItem(pk) (GET /items/{pk}) pour verrouiller
  // Enregistrer sur permissions.write. "**/items*" ci-dessus (liste) ne
  // matche jamais un id imbriqué : son dernier segment est un `*` simple, qui
  // ne traverse pas "/" — un id qui n'a pas sa propre route dédiée plus bas
  // (seuls "1"/"9"/"site-1" en ont une) restait donc totalement non mocké,
  // et itemQuery finissait en erreur/jamais résolu. Filet générique — item
  // propriétaire par défaut (permissions.write=true) pour ne rien changer au
  // comportement des specs pré-existantes qui n'affirment pas sur les
  // permissions elles-mêmes. Enregistré AVANT les routes spécifiques
  // ci-dessous : en dernier arrivé gagne (Playwright), "1"/"9"/"site-1"
  // gardent leur propre réponse avec état (titre édité, etc.), ce filet ne
  // sert que les ids qu'aucune spec ne mocke explicitement (ex. "77",
  // "map-1", "pipe-1").
  await page.route(/https:\/\/core\.test\/v1\/items\/[^/?]+(\?.*)?$/, async (route) => {
    const url = new URL(route.request().url());
    const pk = url.pathname.split("/").pop()!;
    await fulfillTyped(
      route,
      "/v1/items/{item_id}",
      "get",
      itemRead({
        pk,
        resourceType: "map",
        title: pk,
        abstract: "",
        owner: "alice",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: `cfg-${pk}`,
        isPublished: false,
        keywords: [],
        permissions: { read: true, write: true, delete: true, share: true, publish: true },
        license: "",
        language: "fr",
      }),
    );
  });

  // SP-55 (GAP-05) : CatalogPage appelle GET /items/facets sans condition
  // (useItemFacets). Enregistré APRÈS le filet générique /items/{pk}
  // ci-dessus — sinon celui-ci matcherait "facets" comme un id d'item
  // littéral (même piège que côté cœur, routes.py::get_item_facets,
  // et côté MSW, src/test/msw/handlers.ts) — "en dernier arrivé gagne"
  // (Playwright).
  await page.route("https://core.test/v1/items/facets*", async (route) => {
    await fulfillTyped(route, "/v1/items/facets", "get", {
      owners: [],
      keywords: [],
      statuses: [],
    });
  });

  // Scoped to the cœur's host (not "**/items/1"): the shell's own client-side
  // route is also "/items/1" (same path, different origin — localhost:4173
  // vs. https://core.test), so a path-only glob here would also intercept
  // the browser's document navigation to that page and break rendering.
  await page.route("https://core.test/v1/items/1", async (route) => {
    if (route.request().method() === "PATCH") {
      const body = await route.request().postDataJSON();
      if (typeof body.title === "string") item1Title = body.title;
    }
    await fulfillTyped(
      route,
      "/v1/items/{item_id}",
      "get",
      itemRead({
        ...ALL[0],
        title: item1Title,
      }),
    );
  });

  await page.route("https://core.test/**/configs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const body = await route.request().postDataJSON();
    if (body?.config?.kind === "site") {
      siteSlug = body.slug ?? "mon-portail";
      await fulfillTyped(
        route,
        "/v1/configs",
        "post",
        configRead({ id: "cfg-site", kind: "site", itemId: "site-1", config: { kind: "site" } }),
        201,
      );
    } else if (body?.config?.kind === "map") {
      // Map creation path — return itemId "77" so the test lands on /maps/77.
      await fulfillTyped(
        route,
        "/v1/configs",
        "post",
        configRead({ id: "cfg-1", kind: "map", itemId: "77", config: { kind: "map" } }),
        201,
      );
    } else if (body?.config?.kind === "dataset") {
      await fulfillTyped(
        route,
        "/v1/configs",
        "post",
        configRead({
          id: "cfg-dataset",
          kind: "dataset",
          itemId: "dataset-1",
          config: { kind: "dataset" },
        }),
        201,
      );
    } else {
      // App/dashboard creation path — persist the posted config so a later
      // GET (e.g. opening the editor right after creation) reflects it,
      // the same way the PUT handler already does for saves.
      savedConfigs.set("9", body.config);
      await fulfillTyped(
        route,
        "/v1/configs",
        "post",
        configRead({
          id: "cfg-9",
          kind: body.config.kind,
          itemId: "9",
          version: 1,
          config: body.config,
        }),
      );
    }
  });

  // Same host-scoping rationale as "/items/1" above — the shell also has a
  // client-side route "/items/9".
  await page.route("https://core.test/v1/items/9", async (route) => {
    if (route.request().method() === "PATCH") {
      const body = await route.request().postDataJSON();
      if (typeof body.isPublished === "boolean") published = body.isPublished;
    }
    await fulfillTyped(
      route,
      "/v1/items/{item_id}",
      "get",
      itemRead({
        pk: "9",
        resourceType: "app",
        title: "Créée",
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: null,
        isPublished: published,
        permissions: { read: true, write: true, delete: true, share: true, publish: true },
      }),
    );
  });

  // P27.05 : un id non listé ici répond 404 bruyamment (console.error) au lieu
  // d'une config « app » plausible — c'est ainsi que le test pipeline-builder
  // a hang des mois (CLAUDE.md). Une spec qui a besoin d'un autre item mocke
  // sa propre route (prioritaire) ou ajoute son id ici.
  const KNOWN_CONFIG_ITEM_IDS = new Set([
    "1",
    "2",
    "3",
    "8",
    "9",
    "77",
    "map-1",
    "map-geojson-red",
    "site-1",
  ]);
  await page.route("https://core.test/fixtures/red.geojson", (route) =>
    fulfillRaw(route, { json: RED_GEOJSON }),
  );
  await page.route("https://core.test/**/configs/by-item/**", async (route) => {
    const method = route.request().method();
    // .split("?")[0] before .pop(): AppRuntimePage appends "?mode=runtime"
    // (SP-10a), which would otherwise leak into the id and miss every
    // savedConfigs lookup keyed by the plain item id.
    const itemId = route.request().url().split("?")[0].split("/").pop() ?? "";

    if (method !== "DELETE" && !KNOWN_CONFIG_ITEM_IDS.has(itemId)) {
      console.error(`[e2e mocks] ${method} /configs/by-item/${itemId} non mocké -> 404`);
      await fulfillRaw(route, {
        status: 404,
        json: { type: "about:blank", title: "Not Found", status: 404, detail: "item non mocké" },
      });
      return;
    }

    if (method === "DELETE") {
      deleted.add(itemId);
      await fulfillNoContent(route);
    } else if (method === "GET") {
      if (itemId === "77") {
        // Map item — return stored config if present, else default map config.
        const stored = savedConfigs.get("77");
        await fulfillTyped(
          route,
          "/v1/configs/by-item/{item_id}",
          "get",
          configRead({
            id: "cfg-1",
            itemId: "77",
            kind: "map",
            config: stored ?? DEFAULT_MAP_CONFIG,
          }),
        );
      } else if (itemId === "map-geojson-red") {
        await fulfillTyped(
          route,
          "/v1/configs/by-item/{item_id}",
          "get",
          configRead({
            id: "cfg-red",
            itemId,
            kind: "map",
            config: RED_MAP_CONFIG,
          }),
        );
      } else if (itemId === "map-1") {
        // Published map with a tiled layer + popup (Task 16, SP-24 output
        // proof) — see map-popup.spec.ts.
        await fulfillTyped(
          route,
          "/v1/configs/by-item/{item_id}",
          "get",
          configRead({
            id: "cfg-map-1",
            itemId: "map-1",
            kind: "map",
            config: TILED_MAP_CONFIG,
          }),
        );
      } else {
        // App/dashboard items (9, 1, …) — return stored config if present, else empty app config.
        // Item "1" carries the config-history/rollback story (Task 18):
        // starts at APP_CONFIG_V2, switches to APP_CONFIG_V1 once
        // rolledBackToVersion1 is set by the rollback route below.
        const stored = savedConfigs.get(itemId);
        const config =
          itemId === "1"
            ? rolledBackToVersion1
              ? APP_CONFIG_V1
              : (stored ?? APP_CONFIG_V2)
            : (stored ?? DEFAULT_APP_CONFIG);
        await fulfillTyped(
          route,
          "/v1/configs/by-item/{item_id}",
          "get",
          configRead({
            id: `cfg-${itemId}`,
            itemId,
            kind: "app",
            config,
          }),
        );
      }
    } else if (method === "PUT") {
      const body = await route.request().postDataJSON();
      if (itemId === "77") {
        savedConfigs.set("77", body);
        await fulfillTyped(
          route,
          "/v1/configs/by-item/{item_id}",
          "put",
          configRead({
            id: "cfg-1",
            itemId: "77",
            kind: "map",
            config: { kind: "map", map: body.map },
          }),
        );
      } else {
        // App/dashboard items — echo the full PUT body back as the config, store for future GETs.
        savedConfigs.set(itemId, body);
        await fulfillTyped(
          route,
          "/v1/configs/by-item/{item_id}",
          "put",
          configRead({
            id: `cfg-${itemId}`,
            itemId,
            kind: "app",
            config: body,
          }),
        );
      }
    } else {
      await route.fallback();
    }
  });

  // Config history (Task 18) — listConfigRevisions/rollbackConfig resolve
  // the config id via GET /configs/by-item/{pk} first (handled above), then
  // hit these two routes keyed by that config id (e.g. "cfg-1"). Two
  // revisions is enough to exercise the "current has no button, the other
  // does" logic in ConfigHistoryPanel.
  await page.route("https://core.test/**/configs/*/revisions", async (route) => {
    await fulfillTyped(route, "/v1/configs/{config_id}/revisions", "get", [
      { version: 2, created_at: "2026-01-02T00:00:00Z" },
      { version: 1, created_at: "2026-01-01T00:00:00Z" },
    ]);
  });

  // F04 : contenu d'une version, pour la comparaison (version 1 / 2 d'item "1").
  await page.route("https://core.test/**/configs/*/revisions/*", async (route) => {
    const version = Number(route.request().url().split("/").pop());
    await fulfillTyped(
      route,
      "/v1/configs/{config_id}/revisions/{version}",
      "get",
      configRead({
        id: "cfg-1",
        itemId: "1",
        kind: "app",
        version,
        config: version === 1 ? APP_CONFIG_V1 : APP_CONFIG_V2,
      }),
    );
  });

  await page.route("https://core.test/**/configs/*/rollback", async (route) => {
    const body = await route.request().postDataJSON();
    if (body?.version === 1) rolledBackToVersion1 = true;
    await fulfillNoContent(route);
  });

  // Cœur OGC API collections — filtered by `q` when present (LayerPicker
  // search, Task 11/12), all visible collections otherwise (real backend
  // behavior: core/app/collections/routes.py's list_collections passes
  // q=None straight through to list_visible_collections, which returns
  // everything unfiltered — it does not gate on q being present).
  //
  // Task 16 (SP-24) found and fixed a stale divergence here: this route used
  // to return `[]` by default ("matching the pre-Task-12 behavior for every
  // spec that never searches the LayerPicker" — back when a since-removed
  // martin-catalog route was the *actual* unconditional source of the
  // "Communes" layer-picker entry). Task 15 ("propose une seule entrée
  // tuilée par collection", commit 57fc36c) dropped that redundant
  // martin-catalog call from listLayerSources (itemClient.ts) — collections
  // now flow through this route alone — but never updated this mock's
  // default to match, silently breaking map-editor.spec.ts's un-searched
  // "click Communes" step. Surfaced by running the full E2E suite here for
  // the first time since that commit, exactly the SP-23 task 18 precedent.
  const ALL_COLLECTIONS = [
    { id: "communes", title: "Communes", featureCount: 12 },
    { id: "incidents", title: "Incidents voirie", featureCount: 3 },
  ];

  // Host-scoped (not "**/collections*"): the shell's own client-side route
  // "/admin/collections" (SP-9 admin page) also matches a path-only glob
  // ending in "collections*" — that would intercept the browser's document
  // navigation to that page and break rendering, same rationale as
  // "**/extensions*" above and "/items/1"/"/items/9" below.
  //
  // Trailing "*" is required: the LayerPicker search issues
  // "/collections?q=…", and a bare pattern anchored at the end of the URL
  // does not match once a query string is appended — it would silently fall
  // through to the real network in the browser. The "*" only matches
  // non-"/" characters, so it still can't swallow the more specific
  // "**/collections/villes/items*" etc. routes below.
  await page.route("https://core.test/v1/collections*", async (route) => {
    const url = new URL(route.request().url());
    const q = url.searchParams.get("q");
    const collections = q
      ? ALL_COLLECTIONS.filter((c) => c.title.toLowerCase().includes(q.toLowerCase()))
      : ALL_COLLECTIONS;
    await fulfillTyped(route, "/v1/collections", "get", { collections });
  });

  // Cœur couches raster externes (SP-12e) — LayerPicker 3ᵉ source. Défaut vide :
  // toute spec pré-existante (qui ne moissonne aucune couche raster) se comporte
  // comme avant. La spec harvest-wms surcharge cette route.
  await page.route("https://core.test/v1/harvest/layers*", async (route) => {
    const url = new URL(route.request().url());
    const q = url.searchParams.get("q");
    const all = [] as { id: string; title: string; kind: "raster"; tilesUrl: string }[];
    const layers = q ? all.filter((l) => l.title.toLowerCase().includes(q.toLowerCase())) : all;
    await fulfillTyped(route, "/v1/harvest/layers", "get", { layers });
  });

  // Cœur items for the "villes" collection — used by regular (non-statistics) data sources.
  await page.route("https://core.test/**/collections/villes/items*", async (route) => {
    await fulfillRaw(route, {
      json: {
        type: "FeatureCollection",
        features: [
          { id: 1, properties: { region: "Nord", annee: "2025", pop: 10 } },
          { id: 2, properties: { region: "Nord", annee: "2026", pop: 12 } },
          { id: 3, properties: { region: "Sud", annee: "2025", pop: 5 } },
          { id: 4, properties: { region: "Sud", annee: "2026", pop: 7 } },
        ],
      },
    });
  });

  // POST /collections/villes/aggregate (SP-11b) — le cœur agrège désormais
  // côté serveur (DuckDB) ; le mock renvoie directement la forme large déjà
  // pivotée (groupBy region, split annee → 2 series), même contrat que
  // l'ancienne agrégation client qu'il remplace.
  await page.route("https://core.test/**/collections/villes/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      categoryKey: "region",
      pending: false,
      rows: [
        { region: "Nord", "2025": 10, "2026": 12 },
        { region: "Sud", "2025": 5, "2026": 7 },
      ],
    });
  });

  // Cœur items endpoint for the "parcs" collection — filters by the `nom`
  // query param so setFilter can be observed end-to-end.
  await page.route("https://core.test/**/collections/parcs/items*", async (route) => {
    const url = new URL(route.request().url());
    const nom = url.searchParams.get("nom");
    const all = [
      { id: 1, properties: { nom: "Parc du Test" } },
      { id: 2, properties: { nom: "Bois Test" } },
    ];
    const features = nom ? all.filter((f) => f.properties.nom === nom) : all;
    await fulfillRaw(route, {
      headers: { "Content-Disposition": 'attachment; filename="parcs.geojson"' },
      json: { type: "FeatureCollection", features },
    });
  });

  // Collection detail + schema for "parcs" (SP-16c) — a genuinely public
  // collection (unlike "incidents", kept private above for the incident-form
  // scenario), reusing the existing "**/collections/parcs/items*" fixture.
  await page.route("https://core.test/**/collections/parcs", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}", "get", {
      id: "parcs",
      title: "Parcs",
      description: "Parcs publics de la ville",
      tableName: "parcs",
      isPublic: true,
      editable: false,
      geometryType: null,
      srid: null,
      pkColumn: "id",
      permissions: { read: true, write: false, delete: false, share: false },
      featureCount: 2,
    });
  });

  await page.route("https://core.test/**/collections/parcs/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "parcs",
      pk: "id",
      geometry: null,
      fields: [{ name: "nom", type: "string", required: true }],
    });
  });

  // Collection "incidents" — schéma introspecté, permission d'écriture, et
  // CRUD complet avec état en mémoire (pour que la Table reflète les écritures
  // du Formulaire au fil du scénario "déclarer un incident").
  const incidentRecords = new Map<
    string,
    { properties: Record<string, unknown>; geometry: unknown }
  >();
  let nextIncidentId = 1;

  await page.route("https://core.test/**/collections/incidents", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}", "get", {
      id: "incidents",
      title: "Incidents",
      description: "",
      tableName: "incidents",
      isPublic: false,
      editable: true,
      geometryType: null,
      srid: null,
      pkColumn: "id",
      permissions: { read: true, write: true, delete: false, share: false },
    });
  });

  await page.route("https://core.test/**/collections/incidents/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "incidents",
      pk: "id",
      geometry: null,
      fields: [
        { name: "titre", type: "string", required: true, maxLength: 120 },
        { name: "gravite", type: "enum", required: true, values: ["faible", "moyenne", "haute"] },
      ],
    });
  });

  await page.route("https://core.test/**/collections/incidents/items*", async (route) => {
    const method = route.request().method();
    if (method === "GET") {
      await fulfillRaw(route, {
        json: {
          type: "FeatureCollection",
          features: [...incidentRecords.entries()].map(([id, r]) => ({
            type: "Feature",
            id: Number(id),
            properties: r.properties,
            geometry: r.geometry,
          })),
        },
      });
    } else if (method === "POST") {
      const body = await route.request().postDataJSON();
      const id = String(nextIncidentId++);
      incidentRecords.set(id, { properties: body.properties, geometry: body.geometry });
      await fulfillTyped(
        route,
        "/v1/collections/{collection_id}/items",
        "post",
        { id: Number(id) },
        201,
      );
    } else {
      await route.fallback();
    }
  });

  await page.route("https://core.test/**/collections/incidents/items/*", async (route) => {
    const method = route.request().method();
    const id = route.request().url().split("/").pop() ?? "";
    if (method === "PUT") {
      const body = await route.request().postDataJSON();
      incidentRecords.set(id, { properties: body.properties, geometry: body.geometry });
      await fulfillNoContent(route);
    } else if (method === "DELETE") {
      incidentRecords.delete(id);
      await fulfillNoContent(route);
    } else {
      await route.fallback();
    }
  });

  // Site portal (SP-16a) — appended last so these precise routes win over
  // the generic "**/items*" / "**/configs" / "**/configs/by-item/**"
  // handlers registered above (Playwright runs the last-registered matching
  // handler first).

  // PATCH publish of the site item — host-scoped like "/items/1"/"/items/9"
  // above: the shell's own client-side route is also "/items/site-1".
  await page.route("https://core.test/v1/items/site-1", async (route) => {
    if (route.request().method() === "PATCH") {
      const body = await route.request().postDataJSON();
      if (typeof body?.isPublished === "boolean") sitePublished = body.isPublished;
    }
    await fulfillTyped(
      route,
      "/v1/items/{item_id}",
      "get",
      itemRead({
        pk: "site-1",
        resourceType: "site",
        slug: siteSlug,
        title: "Mon Portail",
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: null,
        isPublished: sitePublished,
        permissions: { read: true, write: true, delete: true, share: true, publish: true },
      }),
    );
  });

  // Public consultation by slug — 200 only when published and slug matches,
  // 404 otherwise (never 403 — anonymous access is the point).
  await page.route("https://core.test/v1/public/sites/*", async (route) => {
    const wanted = decodeURIComponent(
      new URL(route.request().url()).pathname.split("/").pop() ?? "",
    );
    if (sitePublished && wanted === siteSlug) {
      await fulfillTyped(
        route,
        "/v1/public/sites/{slug}",
        "get",
        itemRead({
          pk: "site-1",
          resourceType: "site",
          slug: siteSlug,
          title: "Mon Portail",
          abstract: "",
          owner: "mockuser",
          thumbnailUrl: null,
          date: "2026-01-01",
          configId: null,
          isPublished: true,
        }),
      );
    } else {
      await fulfillRaw(route, { status: 404, json: { detail: "site not found" } });
    }
  });

  // Public config for the site item — getPublicAppConfig unwraps `data.config`.
  // Serves whatever was actually PUT through the builder (savedConfigs, set by
  // the generic "**/configs/by-item/**" handler above) so that content widgets
  // added via the palette in a test genuinely round-trip to the public view —
  // not a fixture disconnected from what the test actually saved.
  await page.route("https://core.test/v1/public/configs/by-item/site-1", async (route) => {
    await fulfillTyped(
      route,
      "/v1/public/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-site",
        itemId: "site-1",
        kind: "site",
        version: 1,
        config: savedConfigs.get("site-1") ?? SITE_APP_CONFIG,
      }),
    );
  });

  // Public items list (SP-16b) — Gallery's data source. Always returns the
  // one fixed published item; the site itself is not included (the fixture
  // only needs to prove the Gallery→vignette→PublicItemPage path).
  await page.route("https://core.test/v1/public/items*", async (route) => {
    await fulfillTyped(route, "/v1/public/items", "get", {
      items: [GALLERY_ITEM],
      total: 1,
      page: 1,
      pageSize: 12,
    });
  });

  // AUD-075 : PublicItemPage lit l'item par la route anonyme /public/items/{id}.
  await page.route("https://core.test/v1/public/items/8", async (route) => {
    await fulfillTyped(route, "/v1/public/items/{item_id}", "get", itemRead(GALLERY_ITEM));
  });

  await page.route("https://core.test/v1/public/configs/by-item/8", async (route) => {
    await fulfillTyped(
      route,
      "/v1/public/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-8",
        itemId: "8",
        kind: "app",
        version: 1,
        config: GALLERY_ITEM_CONFIG,
      }),
    );
  });
}

// App publiée portant un widget Formulaire (page « formulaire »).
export async function mockFormApp(page: Page) {
  await mockCore(page);
  await page.route("https://core.test/v1/items/form-1*", (route) =>
    fulfillTyped(
      route,
      "/v1/items/{item_id}",
      "get",
      itemRead({
        pk: "form-1",
        resourceType: "app",
        title: "Déclarer un incident",
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: "cfg-form-1",
        isPublished: true,
        keywords: [],
        permissions: { read: true, write: true, delete: false, share: false, publish: false },
      }),
    ),
  );
  await page.route("https://core.test/v1/configs/by-item/form-1*", (route) =>
    fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-form-1",
        itemId: "form-1",
        kind: "app",
        version: 1,
        config: {
          version: 1,
          kind: "app",
          theme: {},
          dataSources: [
            { id: "s1", type: "features", service: "core", layer: "incidents", query: {} },
          ],
          messages: [],
          layout: {
            type: "grid",
            breakpoints: {},
            items: [
              {
                id: "fm",
                widget: "form",
                x: 0,
                y: 0,
                w: 6,
                h: 8,
                props: {
                  dataSourceId: "s1",
                  submitLabel: "Envoyer",
                  geometryType: null,
                  fields: [{ name: "titre", label: "Titre", type: "string", required: true }],
                },
              },
            ],
          },
        },
      }),
    ),
  );
}

/**
 * V11 (parcours « wow ») : routes du parcours de démarrage (`app.starter`), du partage et de
 * la lecture d'un tableau de bord dérivé. À appeler APRÈS `mockCore` (dernière route gagnante).
 */
export async function mockWowStarter(
  page: Page,
  opts: { shared?: { value: boolean }; fixed?: { count: number } } = {},
) {
  const MAP_ITEM = itemRead({
    pk: "map-chantiers",
    resourceType: "map",
    title: "Chantiers",
    abstract: "",
    owner: "mockuser",
    thumbnailUrl: null,
    date: "2026-01-01",
    configId: null,
    isPublished: false,
    keywords: [],
    permissions: DEFAULT_ITEM_PERMISSIONS,
  });
  const DASH_ITEM = {
    ...MAP_ITEM,
    pk: "dash-wow",
    resourceType: "dashboard" as const,
    title: "Chantiers — tableau de bord",
  };
  const DASH_CONFIG: ConfigInput = {
    version: 1,
    kind: "dashboard",
    theme: {},
    dataSources: [],
    messages: [],
    layout: {
      type: "grid",
      breakpoints: {},
      items: [
        {
          id: "k1",
          widget: "text",
          x: 0,
          y: 0,
          w: 4,
          h: 2,
          props: { text: "Chantiers en cours" },
        },
      ],
    },
  };
  const groups = [
    { id: "g-terrain", name: "Équipe terrain", canManage: true, createdBy: "mockuser" },
  ];
  const sharing: Schemas["Sharing"] = { public: false, groups: [] };

  await page.route("https://core.test/v1/samples", (r) =>
    fulfillTyped(r, "/v1/samples", "get", [
      {
        id: "chantiers",
        title: "Chantiers",
        description: "Chantiers de voirie (fictif)",
        geometryType: "Point",
        featureCount: 40,
        loaded: false,
      },
    ]),
  );
  await page.route("https://core.test/v1/samples/chantiers/load", (r) =>
    fulfillTyped(r, "/v1/samples/{sample_id}/load", "post", {
      sampleId: "chantiers",
      collectionId: "chantiers",
      mapItemId: "map-chantiers",
    }),
  );
  await page.route("https://core.test/v1/items/map-chantiers/derived-dashboard", (r) =>
    fulfillTyped(
      r,
      "/v1/items/{item_id}/derived-dashboard",
      "post",
      { itemId: "dash-wow", kind: "dashboard" },
      201,
    ),
  );
  await page.route("https://core.test/v1/templates/*/instances", (r) =>
    fulfillTyped(
      r,
      "/v1/templates/{template_id}/instances",
      "post",
      { itemId: "dash-wow", kind: "dashboard" },
      201,
    ),
  );
  // DEPS (D13b) : après l'enregistrement, la carte est proposée au partage avec le groupe.
  await page.route("https://core.test/v1/items/dash-wow/dependencies", (r) =>
    fulfillTyped(r, "/v1/items/{item_id}/dependencies", "get", {
      target: {
        type: "item",
        id: "dash-wow",
        title: "Chantiers — tableau de bord",
        resourceType: "dashboard",
      },
      nodes: [],
      edges: [],
      hiddenCount: 0,
      sharingChecked: true,
      renderedDependencies: [],
      truncated: false,
      issues:
        opts.fixed && opts.fixed.count > 0
          ? []
          : [
              {
                id: "missing_access:item:map-chantiers:group:g-terrain",
                code: "missing_access",
                consumer: { type: "item", id: "dash-wow" },
                dependency: {
                  type: "item",
                  id: "map-chantiers",
                  title: "Chantiers",
                  resourceType: "map",
                },
                ref: null,
                audience: { type: "group", id: "g-terrain", name: "Équipe terrain" },
                ownerName: null,
                fix: {
                  id: "grant:item:map-chantiers:group:g-terrain",
                  kind: "grant",
                  broader: false,
                  allowed: true,
                  reason: null,
                },
              },
            ],
    }),
  );
  await page.route("https://core.test/v1/items/dash-wow/dependencies/fixes", (r) => {
    if (opts.fixed) opts.fixed.count += 1;
    return fulfillTyped(r, "/v1/items/{item_id}/dependencies/fixes", "post", {
      applied: ["grant:item:map-chantiers:group:g-terrain"],
      skipped: [],
    });
  });
  await page.route("https://core.test/v1/items/dash-wow/sharing", async (r) => {
    if (r.request().method() === "PUT") {
      Object.assign(sharing, r.request().postDataJSON());
      if (opts.shared) opts.shared.value = sharing.groups.length > 0;
    }
    await fulfillTyped(r, "/v1/items/{item_id}/sharing", "get", sharing);
  });
  await page.route("https://core.test/v1/groups*", (r) =>
    fulfillTyped(r, "/v1/groups", "get", groups),
  );
  await page.route("https://core.test/v1/items/dash-wow", (r) =>
    fulfillTyped(r, "/v1/items/{item_id}", "get", itemRead(DASH_ITEM)),
  );
  await page.route("https://core.test/v1/items/map-chantiers", (r) =>
    fulfillTyped(r, "/v1/items/{item_id}", "get", itemRead(MAP_ITEM)),
  );
  await page.route("https://core.test/**/configs/by-item/dash-wow*", (r) =>
    fulfillTyped(
      r,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-dash-wow",
        itemId: "dash-wow",
        kind: "dashboard",
        config: DASH_CONFIG,
      }),
    ),
  );
  await page.route("https://core.test/**/configs/by-item/map-chantiers*", (r) =>
    fulfillTyped(
      r,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-map-chantiers",
        itemId: "map-chantiers",
        kind: "map",
        config: DEFAULT_MAP_CONFIG,
      }),
    ),
  );
  // Le catalogue liste le tableau de bord (sinon la ligne « Partager » n'existe pas).
  await page.route("https://core.test/**/items*", async (r) => {
    const url = new URL(r.request().url());
    const items = url.searchParams.get("scope") === "mine" ? [] : [DASH_ITEM];
    await fulfillTyped(r, "/v1/items", "get", {
      items,
      total: items.length,
      page: 1,
      pageSize: 12,
    });
  });
}

/** GEO-19 : le copilote du shell lit son tour en flux SSE (`POST /v1/copilot/turn/stream`) dès
 * qu'il affiche les étapes ; la route non-flux n'est plus qu'un repli (404/405). */
export async function mockCopilotTurn(
  page: Page,
  reply: (message: string) => Record<string, unknown>,
): Promise<void> {
  await page.route("https://core.test/v1/copilot/turn/stream", async (route) => {
    const { message } = route.request().postDataJSON() as { message: string };
    const result = reply(message);
    // REV-543 : le texte arrive aussi mot à mot (`token`), avant le résultat qui le remplace.
    const tokens = String(result.reply ?? "")
      .split(/(?<= )/)
      .map((text) => `event: token\ndata: ${JSON.stringify({ text })}\n\n`)
      .join("");
    const body =
      'event: step\ndata: {"tool":"search_catalog"}\n\n' +
      tokens +
      `event: result\ndata: ${JSON.stringify(result)}\n\n`;
    await fulfillRaw(route, { status: 200, contentType: "text/event-stream", body });
  });
}

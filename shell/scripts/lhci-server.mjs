#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Lighthouse CI : sert le build (`vite preview`) en HTTP/2, comme Traefik en production (en
// HTTP/1.1, six connexions pour ~80 fichiers ajoutaient plus d'une seconde), avec un faux cœur
// sous `/api` : même origine qu'en production, donc sans preflight ni seconde connexion. Sans lui,
// le LCP mesuré était celui du bandeau « Connexion au serveur perdue », pas du contenu.
// Réponses au contrat OpenAPI du cœur (gardées par lhci-server.test.mjs) pour les quatre pages de
// .lighthouserc.json, capacités allumées ; toute autre route : 404.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { preview } from "vite";

const all = { read: true, write: true, delete: true, share: true, publish: true };
const item = (pk, resourceType, title) => ({
  pk,
  resourceType,
  title,
  abstract: "Jeu de démonstration du banc Lighthouse.",
  owner: "alice",
  thumbnailUrl: null,
  date: "2026-01-01",
  updatedAt: "2026-01-02",
  contentStatus: "none",
  categories: [],
  configId: `cfg-${pk}`,
  isPublished: false,
  keywords: [],
  permissions: all,
  license: "",
  language: "fr",
});
const items = [
  item("lhci", "app", "Tableau de bord"),
  item("lhci-carte", "map", "Carte des sites"),
  ...Array.from({ length: 10 }, (_, i) => item(`i${i}`, "dataset", `Jeu de données ${i + 1}`)),
];
const appConfig = {
  version: 1,
  schemaVersion: 2,
  navigationMode: "tabs",
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  layout: {
    type: "grid",
    breakpoints: {},
    items: [
      { id: "t", widget: "text", x: 0, y: 0, w: 12, h: 2, props: { text: "Tableau de bord" } },
    ],
  },
};
const mapConfig = {
  version: 1,
  schemaVersion: 2,
  navigationMode: "tabs",
  kind: "map",
  map: {
    basemap: { style: "https://127.0.0.1:4173/api/style.json" },
    view: { center: [1.6, 45.3], zoom: 8 },
    layers: [],
  },
};
const config = (itemId, kind, body) => ({
  id: `cfg-${itemId}`,
  itemId,
  kind,
  version: 1,
  warnings: [],
  config: body,
});

const capabilities = {
  readOnly: false,
  etlEnabled: true,
  exportEnabled: true,
  appExportEnabled: true,
  tileset3dEnabled: true,
  terrain3dEnabled: true,
  copilotEnabled: true,
  adminToolsEnabled: true,
  quotasEnabled: true,
  rasterEnabled: true,
  routingEnabled: true,
  externalBasemapsEnabled: true,
  experimentalOpsEnabled: false, // éteinte par défaut en production
};

export const ROUTES = {
  "/style.json": {
    version: 8,
    sources: {},
    layers: [{ id: "fond", type: "background", paint: { "background-color": "#e8eef0" } }],
  },
  "/v1/me": {
    id: "u1",
    username: "alice",
    email: null,
    tenantId: "t1",
    tenantSlug: "default",
    firstName: "Alice",
    lastName: "Martin",
    version: "1.0.0",
    capabilities,
    role: { id: "role-creator", name: "Créateur", slug: "creator" },
    privileges: [
      "catalog.manage",
      "maps.manage",
      "data.view",
      "data.manage",
      "apps.manage",
      "automation.manage",
      "analytics.view",
      "tasks.view",
    ],
  },
  "/v1/instance": capabilities,
  "/v1/extensions": { extensions: [] },
  "/v1/basemaps": [],
  "/v1/schemas/widgets": { widgets: {}, manifests: {} },
  "/v1/collections": { collections: [], total: 0 },
  "/v1/items/facets": {
    owners: [{ username: "alice", count: items.length }],
    keywords: [],
    statuses: [],
  },
  "/v1/items/lhci": items[0],
  "/v1/items/lhci-carte": items[1],
  "/v1/configs/by-item/lhci": config("lhci", "app", appConfig),
  "/v1/configs/by-item/lhci-carte": config("lhci-carte", "map", mapConfig),
  "/v1/notifications": { notifications: [], total: 0, page: 1, pageSize: 20 },
  "/v1/notifications/unread-count": { count: 0 },
  "/v1/notifications/preference": { value: "all" },
};

export function reply(url) {
  const u = new URL(url, "http://core");
  if (u.pathname === "/v1/items") {
    const type = u.searchParams.get("type");
    const list = items.filter((i) => !type || i.resourceType === type);
    return { status: 200, body: { items: list, total: list.length, page: 1, pageSize: 12 } };
  }
  if (Object.hasOwn(ROUTES, u.pathname)) return { status: 200, body: ROUTES[u.pathname] };
  return {
    status: 404,
    body: { type: "about:blank", title: "Not Found", status: 404, detail: "hors banc" },
  };
}

/** Certificat jetable : le navigateur n'offre HTTP/2 qu'en TLS. */
function selfSigned() {
  const dir = mkdtempSync(join(tmpdir(), "lhci-"));
  const [key, cert] = [join(dir, "key.pem"), join(dir, "cert.pem")];
  // prettier-ignore
  execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1", "-keyout", key, "-out", cert], { stdio: "ignore" });
  const https = { key: readFileSync(key), cert: readFileSync(cert) };
  rmSync(dir, { recursive: true });
  return https;
}

/** Le faux cœur, et la configuration que `env-config.js` pose au démarrage du conteneur. */
const fakeCore = {
  name: "lhci-fake-core",
  configurePreviewServer({ middlewares }) {
    middlewares.use("/env-config.js", (_req, res) => {
      res.setHeader("content-type", "text/javascript");
      res.end('window.__GEOSTUDIO_ENV__ = { VITE_CORE_URL: "/api" };');
    });
    middlewares.use("/api", (req, res) => {
      const { status, body } = reply(req.url);
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(body));
    });
  },
};

async function main() {
  const server = await preview({
    plugins: [fakeCore],
    preview: { host: "127.0.0.1", port: 4173, strictPort: true, https: selfSigned() },
  });
  server.printUrls();
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main();

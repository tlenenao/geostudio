#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Lighthouse CI : sert le build (`vite preview`) avec un faux cœur sur :8200. Sans lui, le LCP
// mesuré était celui du bandeau « Connexion au serveur perdue », pas du contenu.
// Réponses minimales au contrat des quatre pages de .lighthouserc.json ; toute autre route : 404.
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

const all = { read: true, write: true, delete: true, share: true, publish: true };
const item = (pk, resourceType, title) => ({
  pk,
  resourceType,
  title,
  abstract: "Jeu de démonstration du banc Lighthouse.",
  owner: "alice",
  thumbnailUrl: null,
  date: "2026-01-01",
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
    basemap: { style: "http://127.0.0.1:8200/style.json" },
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

const ROUTES = {
  "/style.json": {
    version: 8,
    sources: {},
    layers: [{ id: "fond", type: "background", paint: { "background-color": "#e8eef0" } }],
  },
  "/v1/me": {
    id: "u1",
    username: "alice",
    email: null,
    displayName: "Alice",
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
  "/v1/instance": { readOnly: false },
  "/v1/extensions": { extensions: [] },
  "/v1/basemaps": { basemaps: [] },
  "/v1/collections": { collections: [], total: 0 },
  "/v1/items/facets": { owners: ["alice"], keywords: [], statuses: [] },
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

function main() {
  createServer((req, res) => {
    const { status, body } =
      req.method === "OPTIONS" ? { status: 204, body: null } : reply(req.url);
    res.writeHead(status, {
      "content-type": "application/json",
      "access-control-allow-origin": req.headers.origin ?? "*",
      "access-control-allow-credentials": "true",
      "access-control-allow-headers": req.headers["access-control-request-headers"] ?? "*",
      "access-control-allow-methods": "*",
    });
    res.end(body === null ? undefined : JSON.stringify(body));
  }).listen(8200, "127.0.0.1");
  const preview = spawn(
    process.execPath,
    // prettier-ignore
    ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4173", "--strictPort"],
    { stdio: "inherit" },
  );
  for (const s of ["SIGINT", "SIGTERM"]) process.on(s, () => preview.kill(s));
  preview.on("exit", (code) => process.exit(code ?? 0));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main();

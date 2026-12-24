// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { createServer, type Server } from "node:http";
import { readFile, access } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

// Sert shell/dist-export/ (bâti par `npm run build:export-runtime`, Task 10)
// + un geostudio-app-config.json fabriqué à la main pour ce test — aucune
// route https://core.test n'est jamais enregistrée dans ce fichier (à la
// différence de tous les autres specs e2e/*.ts qui appellent mockCore(page)) :
// c'est la preuve que le mode Statique n'a besoin d'aucun backend.
// `shell/package.json` a `"type": "module"` : __dirname n'existe pas ici
// (contrairement au sketch illustratif du plan) — même patron que
// e2e/external-widget-server.mjs pour dériver un chemin absolu en ESM.
const DIST_EXPORT = fileURLToPath(new URL("../dist-export", import.meta.url));

// Refuse toute sortie de DIST_EXPORT (../) : le serveur de test ne sert que le bundle.
function distFile(urlPath: string): string {
  const root = path.resolve(DIST_EXPORT);
  const full = path.resolve(root, urlPath.replace(/^\//, ""));
  if (!full.startsWith(root + path.sep)) throw new Error("path escape");
  return full;
}
const FROZEN_CONFIG = {
  kind: "app",
  theme: {},
  navigationMode: "tabs",
  variables: [],
  messages: [],
  dataSources: [
    {
      id: "s1",
      type: "static",
      service: "core",
      layer: "",
      query: { records: [{ id: 1, properties: { name: "Alpha" } }] },
    },
  ],
  pages: [
    {
      id: "p1",
      name: "P1",
      onEnter: [],
      layout: {
        type: "grid",
        breakpoints: {},
        items: [
          { id: "w1", widget: "table", x: 0, y: 0, w: 6, h: 4, props: { dataSourceId: "s1" } },
        ],
      },
    },
  ],
};

// `prefix` lets a test serve the bundle under a non-root sub-path (e.g.
// "/mon-app") — the case that actually exercises Vite's `base` setting
// (C1): served at "/" every asset URL is indistinguishable whether it's
// absolute-from-root or relative, so a root-only server can't catch a
// regression there.
async function startStaticServer(
  prefix = "",
  config: object = FROZEN_CONFIG,
): Promise<{ server: Server; url: string }> {
  const server = createServer(async (req, res) => {
    const reqUrl = req.url ?? "/";
    if (prefix && !reqUrl.startsWith(prefix)) {
      res.statusCode = 404;
      res.end("not found");
      return;
    }
    const withoutPrefix = prefix ? reqUrl.slice(prefix.length) || "/" : reqUrl;
    if (withoutPrefix === "/geostudio-app-config.json") {
      res.setHeader("Content-Type", "application/json");
      res.end(JSON.stringify(config));
      return;
    }
    const filePath = withoutPrefix === "/" || !withoutPrefix ? "/index.export.html" : withoutPrefix;
    try {
      const body = await readFile(distFile(filePath));
      const contentType = filePath.endsWith(".js")
        ? "application/javascript"
        : filePath.endsWith(".css")
          ? "text/css"
          : "text/html";
      res.setHeader("Content-Type", contentType);
      res.end(body);
    } catch {
      res.statusCode = 404;
      res.end("not found");
    }
  });
  await new Promise<void>((resolve) => server.listen(0, resolve));
  const address = server.address();
  const port = typeof address === "object" && address ? address.port : 0;
  return { server, url: `http://127.0.0.1:${port}` };
}

// Garde-fou partagé : ce fichier dépend d'un artefact bâti localement
// (`npm run build:export-runtime`, Task 10) qui n'est pas commité
// (dist-export/ est gitignored) et n'est pas reconstruit par le
// webServer de playwright.config.ts (qui ne bâtit que l'app normale).
// On saute proprement plutôt que d'échouer de façon opaque si absent —
// même esprit que les specs @pytest.mark.playwright/@pytest.mark.qgis
// du cœur pour une dépendance optionnelle non installée.
async function skipIfNoBuild() {
  await access(path.join(DIST_EXPORT, "index.export.html")).catch(() => {
    test.skip(
      true,
      "dist-export/index.export.html absent — lancer `npm run build:export-runtime` avant ce test",
    );
  });
}

test("static export bundle renders with zero GeoStudio backend", async ({ page }) => {
  await skipIfNoBuild();

  const { server, url } = await startStaticServer();
  try {
    await page.goto(url);
    await expect(page.getByText("Alpha")).toBeVisible({ timeout: 10_000 });
  } finally {
    server.close();
  }
});

// Regression for C1 (vite.export.config.ts had no `base`, so built asset
// URLs were absolute-from-root `/assets/...` — a bundle unzipped anywhere
// but the server root 404s on every asset, blank page). Serving at "/" (the
// test above) can't catch this: absolute-from-root and relative both work
// there. Serving under a sub-path prefix is the only way to prove the fix.
test("static export bundle renders when served under a non-root sub-path", async ({ page }) => {
  await skipIfNoBuild();

  const { server, url } = await startStaticServer("/mon-app");
  try {
    await page.goto(`${url}/mon-app/index.export.html`);
    await expect(page.getByText("Alpha")).toBeVisible({ timeout: 10_000 });
  } finally {
    server.close();
  }
});

// Regression for C3: entry.tsx used to pass a fixed `pageId` prop to
// AppRenderer with no `onNavigate`, which permanently pinned the active
// page — nav widgets/tabs/story buttons rendered but did nothing in a
// multi-page export. `navigationMode: "story"` renders built-in
// Précédent/Suivant buttons (AppRenderer.tsx) driven by the same
// handleNavigate path as any other in-app navigation, so it's a minimal
// way to exercise the bug without authoring a nav widget.
const MULTI_PAGE_CONFIG = {
  kind: "app",
  theme: {},
  navigationMode: "story",
  variables: [],
  messages: [],
  dataSources: [
    {
      id: "s1",
      type: "static",
      service: "core",
      layer: "",
      query: { records: [{ id: 1, properties: { name: "Alpha" } }] },
    },
    {
      id: "s2",
      type: "static",
      service: "core",
      layer: "",
      query: { records: [{ id: 2, properties: { name: "Beta" } }] },
    },
  ],
  layout: {
    type: "grid",
    breakpoints: {},
    items: [{ id: "w1", widget: "table", x: 0, y: 0, w: 6, h: 4, props: { dataSourceId: "s1" } }],
  },
  pages: [
    {
      id: "p1",
      name: "P1",
      onEnter: [],
      layout: {
        type: "grid",
        breakpoints: {},
        items: [
          { id: "w1", widget: "table", x: 0, y: 0, w: 6, h: 4, props: { dataSourceId: "s1" } },
        ],
      },
    },
    {
      id: "p2",
      name: "P2",
      onEnter: [],
      layout: {
        type: "grid",
        breakpoints: {},
        items: [
          { id: "w2", widget: "table", x: 0, y: 0, w: 6, h: 4, props: { dataSourceId: "s2" } },
        ],
      },
    },
  ],
};

// REV-369 : instance souveraine (CORE_EXTERNAL_BASEMAPS_ENABLED=false) — le cœur fige le fond
// vierge sur chaque widget carte exporté (inline_map_widgets) ; servi sous un sous-chemin, le
// bundle doit le rendre sans AUCUNE requête hors de son origine (ni tuiles, ni style, ni glyphs).
const SOVEREIGN_MAP_CONFIG = {
  kind: "app",
  theme: {},
  variables: [],
  messages: [],
  dataSources: [],
  pages: [
    {
      id: "p1",
      name: "P1",
      onEnter: [],
      layout: {
        type: "grid",
        breakpoints: {},
        items: [
          {
            id: "m1",
            widget: "map",
            x: 0,
            y: 0,
            w: 12,
            h: 6,
            props: { basemapStyle: "/basemaps/blank.json", center: [2.4, 46.6], zoom: 5 },
          },
        ],
      },
    },
  ],
};

test("sovereign static export renders the blank basemap under a sub-path, offline", async ({
  page,
}) => {
  await skipIfNoBuild();
  const { server, url } = await startStaticServer("/mon-app", SOVEREIGN_MAP_CONFIG);
  const offOrigin: string[] = [];
  page.on("request", (r) => {
    if (!r.url().startsWith(url) && !r.url().startsWith("blob:") && !r.url().startsWith("data:"))
      offOrigin.push(r.url());
  });
  try {
    await page.goto(`${url}/mon-app/index.export.html`);
    const canvas = page.locator("canvas.maplibregl-canvas");
    await expect(canvas).toBeVisible({ timeout: 15_000 });
    // Pixel central du canevas WebGL, décodé par le navigateur lui-même (sans dépendance PNG) :
    // le fond vierge peint `--gs-map-land`, jamais un canevas transparent ou noir.
    const shot = (await canvas.screenshot()).toString("base64");
    const [r, g, b] = await page.evaluate(async (b64) => {
      const img = new Image();
      img.src = `data:image/png;base64,${b64}`;
      await img.decode();
      const c = document.createElement("canvas");
      c.width = img.width;
      c.height = img.height;
      const ctx = c.getContext("2d")!;
      ctx.drawImage(img, 0, 0);
      return [...ctx.getImageData(img.width >> 1, img.height >> 1, 1, 1).data];
    }, shot);
    const land = await page.evaluate(() =>
      getComputedStyle(document.documentElement).getPropertyValue("--gs-map-land").trim(),
    );
    const hex = `#${[r, g, b].map((v) => v.toString(16).padStart(2, "0")).join("")}`;
    expect(hex).toBe(land.toLowerCase());
    expect(offOrigin).toEqual([]);
  } finally {
    server.close();
  }
});

test("static export bundle can navigate between pages", async ({ page }) => {
  await skipIfNoBuild();

  const server = createServer(async (req, res) => {
    if (req.url === "/geostudio-app-config.json") {
      res.setHeader("Content-Type", "application/json");
      res.end(JSON.stringify(MULTI_PAGE_CONFIG));
      return;
    }
    const filePath = req.url === "/" || !req.url ? "/index.export.html" : req.url;
    try {
      const body = await readFile(distFile(filePath));
      const contentType = filePath.endsWith(".js")
        ? "application/javascript"
        : filePath.endsWith(".css")
          ? "text/css"
          : "text/html";
      res.setHeader("Content-Type", contentType);
      res.end(body);
    } catch {
      res.statusCode = 404;
      res.end("not found");
    }
  });
  await new Promise<void>((resolve) => server.listen(0, resolve));
  const address = server.address();
  const port = typeof address === "object" && address ? address.port : 0;
  const url = `http://127.0.0.1:${port}`;

  try {
    await page.goto(url);
    await expect(page.getByText("Alpha")).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText("Beta")).not.toBeVisible();
    await page.getByRole("button", { name: "Suivant" }).click();
    await expect(page.getByText("Beta")).toBeVisible({ timeout: 10_000 });
  } finally {
    server.close();
  }
});

// ADR 0042 § 6 (amendement du 2026-12-22) : sur le build de production de l'export, un document
// entièrement dans le sous-ensemble du renderer DOM est rendu sans React ; le même document,
// rendu par AppRenderer (une variable inutilisée suffit à l'y renvoyer, chooseRenderer), donne
// le même arbre sémantique widget par widget. Miroir navigateur de renderers/dom/parity.test.tsx.
const SUBSET_CONFIG = {
  kind: "app",
  theme: {},
  messages: [],
  dataSources: [
    {
      id: "s",
      type: "static",
      service: "core",
      layer: "",
      query: {
        records: [
          { id: 1, properties: { nom: "Lyon", pop: 10 } },
          { id: 2, properties: { nom: "Nice", pop: 30 } },
        ],
      },
    },
  ],
  layout: {
    type: "grid",
    breakpoints: {},
    items: [
      { widget: "text", props: { text: "Ville : {{nom}}", dataSourceId: "s" } },
      {
        widget: "indicator",
        props: { label: "Population", agg: "sum", field: "pop", dataSourceId: "s" },
      },
      { widget: "indicator", props: { label: "Nombre", agg: "count", dataSourceId: "s" } },
      { widget: "table", props: { dataSourceId: "s", columns: ["nom", "pop"], pageSize: 10 } },
      { widget: "list", props: { dataSourceId: "s", titleField: "nom" } },
    ].map((w, i) => ({ id: `w${i}`, x: 0, y: i * 2, w: 6, h: 2, ...w })),
  },
};

async function startConfigServer(config: unknown): Promise<{ server: Server; url: string }> {
  const server = createServer(async (req, res) => {
    if (req.url === "/geostudio-app-config.json") {
      res.setHeader("Content-Type", "application/json");
      res.end(JSON.stringify(config));
      return;
    }
    const filePath = req.url === "/" || !req.url ? "/index.export.html" : req.url;
    try {
      const body = await readFile(distFile(filePath));
      res.setHeader(
        "Content-Type",
        filePath.endsWith(".js")
          ? "application/javascript"
          : filePath.endsWith(".css")
            ? "text/css"
            : "text/html",
      );
      res.end(body);
    } catch {
      res.statusCode = 404;
      res.end("not found");
    }
  });
  await new Promise<void>((resolve) => server.listen(0, resolve));
  const address = server.address();
  const port = typeof address === "object" && address ? address.port : 0;
  return { server, url: `http://127.0.0.1:${port}` };
}

type Sem = string | { role: string; name?: string; children: Sem[] };

/** Arbre sémantique par widget (rôles, noms, textes ; boutons et présentation aplatis). */
function semanticTree({ selector, dom }: { selector: string; dom: boolean }): Sem[][] {
  const IMPLICIT: Record<string, string> = {
    TABLE: "table",
    THEAD: "rowgroup",
    TBODY: "rowgroup",
    TR: "row",
    TH: "columnheader",
    TD: "cell",
    UL: "list",
    LI: "listitem",
    P: "paragraph",
    BUTTON: "button",
  };
  const merge = (items: Sem[]): Sem[] => {
    const out: Sem[] = [];
    for (const it of items) {
      const last = out[out.length - 1];
      if (typeof it === "string" && typeof last === "string") out[out.length - 1] = `${last} ${it}`;
      else out.push(it);
    }
    return out;
  };
  const sem = (node: Node): Sem[] => {
    if (node.nodeType === Node.TEXT_NODE) {
      const s = node.textContent?.trim();
      return s ? [s] : [];
    }
    if (!(node instanceof Element)) return [];
    const children = merge([...node.childNodes].flatMap(sem));
    const role = node.getAttribute("role") ?? IMPLICIT[node.tagName];
    const name = node.getAttribute("aria-label") ?? undefined;
    if (role === "button" || role === "presentation" || (!role && !name)) return children;
    return [{ role: role ?? "generic", ...(name ? { name } : {}), children }];
  };
  return [...document.querySelectorAll(selector)].map((cell) => {
    if (!dom) {
      // Écart connu côté React (builder/widgets/indicator.tsx, cf. parity.test.tsx).
      for (const dot of cell.querySelectorAll("span[aria-label]:not([role])"))
        dot.setAttribute("role", "img");
      return sem(cell);
    }
    // Côté DOM, l'enveloppe nommée par le manifeste n'existe pas côté React : retirée.
    const [root, ...after] = [...cell.children];
    const copy = root.cloneNode(true) as Element;
    copy.removeAttribute("aria-label");
    const head =
      root.getAttribute("role") === "region" ? [...copy.childNodes].flatMap(sem) : sem(copy);
    return merge([...head, ...after.flatMap(sem)]);
  });
}

test("export statique : renderer DOM sur le sous-ensemble, même arbre sémantique qu'AppRenderer", async ({
  page,
}) => {
  await skipIfNoBuild();
  const domSrv = await startConfigServer(SUBSET_CONFIG);
  const reactSrv = await startConfigServer({
    ...SUBSET_CONFIG,
    variables: [{ id: "v", name: "inutile", initialValue: null }],
  });
  try {
    await page.goto(domSrv.url);
    await expect(page.locator('#root[data-renderer="dom"]')).toBeVisible({ timeout: 10_000 });
    await expect(page.locator("#root > gs-dom-table")).toHaveCount(1);
    const dom = await page.evaluate(semanticTree, { selector: "#root > *", dom: true });

    await page.goto(reactSrv.url);
    await expect(page.locator("[data-col]")).toHaveCount(5, { timeout: 10_000 });
    await expect(page.locator('#root [aria-busy="true"]')).toHaveCount(0);
    await expect(page.locator("#root")).not.toContainText("Chargement");
    await expect(page.locator("#root[data-renderer]")).toHaveCount(0);
    const react = await page.evaluate(semanticTree, { selector: "[data-col]", dom: false });

    expect(dom).toEqual(react);
    expect(JSON.stringify(dom)).toContain("Nice");
  } finally {
    domSrv.server.close();
    reactSrv.server.close();
  }
});

// Look propre à l'app : le runtime d'export n'appelle pas applyStoredPreferences (aucun look
// d'utilisateur) ; la feuille du look (chunk du bundle, polices comprises) est chargée à la
// demande sous un sous-chemin et posée sur la seule toile, par les deux renderers.
test("static export applies the app's own look with both renderers, under a sub-path", async ({
  page,
}) => {
  await skipIfNoBuild();
  for (const [config, look, family, selector] of [
    [{ ...FROZEN_CONFIG, look: "nordique" }, "nordique", "Outfit Variable", "#root"],
    [
      { ...MULTI_PAGE_CONFIG, look: "terroir" },
      "terroir",
      "Nunito Sans Variable",
      "[data-gs-app-canvas]",
    ],
  ] as const) {
    const { server, url } = await startStaticServer("/mon-app", config);
    try {
      await page.goto(`${url}/mon-app/index.export.html`);
      await expect(page.getByText("Alpha")).toBeVisible({ timeout: 10_000 });
      const canvas = page.locator(selector);
      await expect(canvas).toHaveAttribute("data-look", look);
      await expect(canvas).toHaveCSS("font-family", new RegExp(family));
      await expect(page.locator("html")).not.toHaveAttribute("data-look", /.+/);
      // Police du look réellement téléchargée depuis le bundle (pas un simple nom de famille).
      await expect
        .poll(() =>
          page.evaluate(async (name) => {
            await document.fonts.ready;
            return [...document.fonts].some(
              (f) => f.family.includes(name) && f.status === "loaded",
            );
          }, family),
        )
        .toBe(true);
    } finally {
      server.close();
    }
  }
});

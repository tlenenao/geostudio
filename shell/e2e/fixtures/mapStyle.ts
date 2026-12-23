// SPDX-License-Identifier: Apache-2.0
// Fond de carte hermétique des e2e : style MapLibre, tuiles raster et glyphes servis par
// page.route sur un hôte fictif. Remplace demotiles.maplibre.org, dont le chargement (style,
// tuiles, polices) par Internet retardait le `load` de la carte sous charge — barre de mesure
// absente en 5 s, `networkidle` jamais atteint (map-touch, touch-map, templates-arc26).
import { deflateSync, crc32 } from "node:zlib";
import type { Page } from "@playwright/test";

export const E2E_BASEMAP_ORIGIN = "https://basemap.test";
export const E2E_BASEMAP_STYLE = `${E2E_BASEMAP_ORIGIN}/style.json`;

const STYLE = {
  version: 8,
  // Les couches symboles (étiquettes, clusters, mesures) exigent `glyphs`.
  glyphs: `${E2E_BASEMAP_ORIGIN}/fonts/{fontstack}/{range}.pbf`,
  sources: {
    base: { type: "raster", tiles: [`${E2E_BASEMAP_ORIGIN}/tiles/{z}/{x}/{y}.png`], tileSize: 256 },
  },
  layers: [
    { id: "background", type: "background", paint: { "background-color": "#f2efe9" } },
    { id: "base", type: "raster", source: "base" },
  ],
};

function chunk(type: string, data: Buffer): Buffer {
  const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(body));
  return Buffer.concat([len, body, crc]);
}

/** PNG 1x1 opaque dont la couleur dépend du niveau de zoom : un pan ou un zoom change
 * donc réellement le rendu du canevas, sans aucun réseau. */
export function tilePng(z: number): Buffer {
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(1, 0);
  ihdr.writeUInt32BE(1, 4);
  ihdr.set([8, 6, 0, 0, 0], 8); // 8 bits, RGBA
  const pixel = Buffer.from([0, (z * 37) % 256, (z * 91) % 256, (z * 53) % 256, 255]);
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", ihdr),
    chunk("IDAT", deflateSync(pixel)),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

// Fonds tiers intégrés à l'application (src/map/basemaps.ts : IGN par défaut, « Clair »,
// CARTO, glyphes des fonds xyz) : imités ici, sans réseau, pour que les tests gardent la
// configuration réelle de l'app.
const FAKED_THIRD_PARTY_HOSTS = [
  "data.geopf.fr",
  "demotiles.maplibre.org",
  "basemaps.cartocdn.com",
];

export async function routeE2eBasemap(page: Page) {
  const hosts = new Set(["basemap.test", ...FAKED_THIRD_PARTY_HOSTS]);
  await page.route(
    (url) => hosts.has(url.hostname),
    (route) => {
      const url = new URL(route.request().url());
      const path = url.pathname;
      if (path.endsWith(".json")) return route.fulfill({ json: STYLE });
      // Plage de glyphes vide (protobuf valide) : aucune étiquette dessinée, aucune erreur.
      if (path.endsWith(".pbf"))
        return route.fulfill({ contentType: "application/x-protobuf", body: Buffer.alloc(0) });
      // Tuile XYZ (/z/x/y.png) ou WMTS KVP (TILEMATRIX=z).
      const z = url.searchParams.get("TILEMATRIX") ?? path.match(/\/(\d+)\/\d+\/\d+\.\w+$/)?.[1];
      if (z !== undefined && z !== null)
        return route.fulfill({ contentType: "image/png", body: tilePng(Number(z)) });
      return route.fulfill({ status: 404, body: "" });
    },
  );
}

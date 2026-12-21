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

test("URL complète des tuiles figée (dont STYLE=PCI+vecteur)", () => {
  const base =
    "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&TILEMATRIXSET=PM" +
    "&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}";
  expect(referenceTilesUrl(FRENCH_REFERENCE_LAYERS[0])).toBe(
    `${base}&LAYER=CADASTRALPARCELS.PARCELLAIRE_EXPRESS&STYLE=PCI+vecteur&FORMAT=image%2Fpng`,
  );
  expect(referenceTilesUrl(FRENCH_REFERENCE_LAYERS[1])).toBe(
    `${base}&LAYER=LIMITES_ADMINISTRATIVES_EXPRESS.LATEST&STYLE=normal&FORMAT=image%2Fpng`,
  );
});

test("une couche de référence est une couche raster ordinaire", () => {
  const layer = referenceLayer(FRENCH_REFERENCE_LAYERS[0], "Parcelles (© IGN)");
  expect(layer).toMatchObject({
    kind: "raster",
    title: "Parcelles (© IGN)",
    visible: true,
    opacity: 1,
  });
  expect(layer.kind === "raster" && layer.tilesUrl).toContain(
    "CADASTRALPARCELS.PARCELLAIRE_EXPRESS",
  );
});

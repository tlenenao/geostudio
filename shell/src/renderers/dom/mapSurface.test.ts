// SPDX-License-Identifier: Apache-2.0
import { expect, it, vi } from "vitest";
import { mapInstances } from "../../test/MockMaplibreMap";

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../../test/MockMaplibreMap");
  return { Map: MockMap, setWorkerUrl: () => {} };
});

const { mountMap } = await import("./mapSurface");

it("mêmes options que MapView, fond vierge sans réseau par défaut, lignes de l'hôte en GeoJSON", () => {
  const container = document.createElement("div");
  mountMap(container, { center: [4.8, 45.7], zoom: 9 }, [
    { id: 1, properties: { nom: "Lyon" }, geometry: { type: "Point", coordinates: [4.8, 45.7] } },
    { id: 2, properties: { nom: "Sans géométrie" } },
  ]);
  const map = mapInstances.at(-1)!;
  const opts = map.opts as unknown as Record<string, unknown>;
  expect(opts.style).toMatchObject({ version: 8, sources: {} });
  expect(opts.center).toEqual([4.8, 45.7]);
  expect(opts.zoom).toBe(9);
  expect((opts.locale as Record<string, string>)["Map.Title"]).toBe("Carte");
  expect(map.sources).toMatchObject([
    {
      id: "ds",
      spec: {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: [
            {
              type: "Feature",
              id: 1,
              properties: { nom: "Lyon" },
              geometry: { type: "Point", coordinates: [4.8, 45.7] },
            },
          ],
        },
      },
    },
  ]);
  expect(map.layers).toMatchObject([{ id: "ds", type: "circle", source: "ds", paint: {} }]);
});

it("fond choisi par l'auteur ; aucune couche sans géométrie", () => {
  mountMap(document.createElement("div"), { basemapStyle: "https://tiles.test/style.json" }, [
    { id: 1, properties: {} },
  ]);
  const map = mapInstances.at(-1)!;
  expect(map.opts.style).toBe("https://tiles.test/style.json");
  expect(map.sources).toEqual([]);
});

// SPDX-License-Identifier: Apache-2.0
import { describe, expect, test } from "vitest";
import type { MapConfig, MapLayer } from "../../api/types";
import { activateLocale } from "../../i18n";
import { applyMapClientOp } from "./applyMapClientOp";

const base: MapConfig = { basemap: { style: "s" }, view: { center: [0, 0], zoom: 3 }, layers: [] };
const make = (id: string) =>
  ({
    id: `col-${id}`,
    title: id,
    visible: true,
    kind: "vector",
    tilesUrl: "t",
    sourceLayer: "s",
    collectionId: id,
  }) as MapLayer;

describe("ops client du copilote de carte", () => {
  test("ajoute une couche de collection une seule fois", () => {
    const op = { op: "addCollectionLayer", args: { collectionId: "c1" } };
    const once = applyMapClientOp(base, op, make) as MapConfig;
    const twice = applyMapClientOp(once, op, make) as MapConfig;
    expect(twice.layers.map((l) => l.id)).toEqual(["col-c1"]);
  });

  test("collection inconnue refusée", () => {
    const op = { op: "addCollectionLayer", args: { collectionId: "zz" } };
    expect(applyMapClientOp(base, op, () => null)).toBe("Collection inconnue : zz");
  });

  test("déplace la vue et borne le zoom", () => {
    const op = { op: "setMapView", args: { center: [4.8, 45.7], zoom: 40 } };
    const out = applyMapClientOp(base, op, make) as MapConfig;
    expect(out.view).toMatchObject({ center: [4.8, 45.7], zoom: 22 });
    expect(applyMapClientOp(base, { op: "setMapView", args: { center: [1], zoom: 3 } }, make)).toBe(
      "Vue invalide",
    );
  });

  test("style catégoriel sur une couche existante, refus sinon", () => {
    const withLayer = { ...base, layers: [make("c1")] };
    const op = { op: "setLayerCategoricalStyle", args: { layerId: "col-c1", field: "statut" } };
    const out = applyMapClientOp(withLayer, op, make) as MapConfig;
    expect((out.layers[0] as { symbology?: { color?: unknown } }).symbology?.color).toMatchObject({
      field: "statut",
      mode: "categorical",
      domain: { values: [] },
    });
    const bad = { op: "setLayerCategoricalStyle", args: { layerId: "x", field: "f" } };
    expect(applyMapClientOp(base, bad, make)).toBe("Couche inconnue : x");
  });

  test("les refus suivent la langue active (i18n, revue finale v0.5-F)", async () => {
    await activateLocale("en");
    try {
      const view = { op: "setMapView", args: { center: "x", zoom: 3 } };
      const style = { op: "setLayerCategoricalStyle", args: { layerId: "x", field: "f" } };
      expect(
        applyMapClientOp(
          base,
          { op: "addCollectionLayer", args: { collectionId: "zz" } },
          () => null,
        ),
      ).toBe("Unknown collection: zz");
      expect(applyMapClientOp(base, view, make)).toBe("Invalid view");
      expect(applyMapClientOp(base, style, make)).toBe("Unknown layer: x");
    } finally {
      await activateLocale("fr");
    }
  });
});

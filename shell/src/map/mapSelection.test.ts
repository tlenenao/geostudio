// SPDX-License-Identifier: Apache-2.0
import { expect, test, vi } from "vitest";
import { makeFeatureClickHandler } from "./mapLayerBuild";
import { featureIdOf } from "./mapSelection";

// geojson-vt réduit une clé texte à un nombre : « 01001 » arrive avec l'id 1001.
test("une clé texte portée par les attributs prime sur l'id altéré de MapLibre", () => {
  const f = { id: 1001, properties: { insee: "01001" } };
  expect(featureIdOf(f, "insee")).toBe("01001");
  const onClick = vi.fn();
  makeFeatureClickHandler(
    "insee",
    onClick,
    vi.fn(),
  )({ features: [f], lngLat: { lng: 0, lat: 0 } } as never);
  expect(onClick.mock.calls[0][0].id).toBe("01001");
});

test("une clé entière absente des attributs vient de l'id", () => {
  expect(featureIdOf({ id: 7, properties: {} }, "gid")).toBe("7");
  expect(featureIdOf({ properties: {} }, "gid")).toBeUndefined();
});

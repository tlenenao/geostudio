// SPDX-License-Identifier: Apache-2.0
import { renderHook } from "@testing-library/react";
import type * as maplibregl from "maplibre-gl";
import { expect, test, vi } from "vitest";
import type { MapConfig } from "../api/types";
import { useLayerDataVersion } from "./useLayerDataVersion";

test("une nouvelle version relit les couches de collection en place, jamais au montage", () => {
  const sources: Record<string, { setData: unknown; setTiles: unknown }> = {};
  for (const id of ["f", "v", "ext"]) sources[id] = { setData: vi.fn(), setTiles: vi.fn() };
  const map = { getSource: (id: string) => sources[id] } as unknown as maplibregl.Map;
  const layers = [
    { id: "f", kind: "feature", url: "http://c/v1/collections/c1/items" },
    {
      id: "v",
      kind: "vector",
      tilesUrl: "http://c/v1/collections/c1/tiles/{z}/{x}/{y}.mvt?bin=hex",
    },
    { id: "ext", kind: "vector", tilesUrl: "https://tuiles.test/{z}/{x}/{y}.pbf" },
    { id: "absente", kind: "feature", url: "http://c/x" },
  ] as unknown as MapConfig["layers"];
  const mapRef = { current: map };
  const layersRef = { current: layers };
  const { rerender } = renderHook(({ v }) => useLayerDataVersion(mapRef, layersRef, v), {
    initialProps: { v: 0 },
  });
  expect(sources.f.setData).not.toHaveBeenCalled();
  rerender({ v: 7 });
  expect(sources.f.setData).toHaveBeenCalledExactlyOnceWith("http://c/v1/collections/c1/items");
  expect(sources.v.setTiles).toHaveBeenCalledExactlyOnceWith([
    "http://c/v1/collections/c1/tiles/{z}/{x}/{y}.mvt?bin=hex&_v=7",
  ]);
  expect(sources.ext.setTiles).not.toHaveBeenCalled();
});

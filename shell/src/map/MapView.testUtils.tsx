// SPDX-License-Identifier: Apache-2.0
// Q07 : fixtures partagées par les fichiers MapView.*.test.tsx.
import { waitFor } from "@testing-library/react";
import { expect } from "vitest";
import type { MapConfig, MapLayer } from "../api/types";
import { overlayInstances } from "../test/MockDeckgl";

export const config: MapConfig = {
  basemap: { style: "https://demotiles.maplibre.org/style.json" },
  view: { center: [2.35, 48.85], zoom: 5 },
  layers: [],
};

// SHELL-01 : l'overlay deck.gl est monté après l'import dynamique de mapDeckOverlay.
export async function waitForDeckOverlay() {
  await waitFor(() => expect(overlayInstances).toHaveLength(1));
}

export const tiled = (extra: Partial<Extract<MapLayer, { kind: "vector" }>> = {}) => ({
  ...config,
  layers: [
    {
      id: "communes",
      title: "Communes",
      visible: true,
      kind: "vector" as const,
      tilesUrl: "http://core.test/collections/communes/tiles/{z}/{x}/{y}.mvt",
      sourceLayer: "communes",
      collectionId: "communes",
      ...extra,
    },
  ],
});

export const clickPayload = {
  features: [{ id: 7, properties: { nom: "Tulle", population: 14000 } }],
  lngLat: { lng: 12, lat: 34 },
};

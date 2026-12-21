// SPDX-License-Identifier: Apache-2.0
// Suivi SHELL-01 : un chunk deck.gl qui échoue au chargement ne doit pas produire de rejet non géré.
import { render } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { MapConfig } from "../api/types";
import { mapInstances } from "../test/MockMaplibreMap";

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  class ScaleControl {
    constructor(public opts: unknown) {}
  }
  return { Map: MockMap, ScaleControl, setWorkerUrl: () => {} };
});
vi.mock("./mapDeckOverlay", () => {
  throw new Error("chunk perdu");
});

const { MapView } = await import("./MapView");

test("un import deck rejeté est journalisé, sans rejet non géré", async () => {
  const unhandled = vi.fn();
  process.on("unhandledRejection", unhandled);
  const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
  const cfg: MapConfig = {
    basemap: { style: "https://demotiles.maplibre.org/style.json" },
    view: { center: [2, 46], zoom: 5 },
    layers: [
      { id: "h", title: "H", visible: true, kind: "deck", deckType: "heatmap", dataUrl: "d" },
    ],
  };
  render(<MapView config={cfg} />);
  expect(mapInstances.length).toBeGreaterThan(0);
  await vi.waitFor(() => expect(warn).toHaveBeenCalled());
  await new Promise((r) => setTimeout(r, 20));
  process.off("unhandledRejection", unhandled);
  warn.mockRestore();
  expect(unhandled).not.toHaveBeenCalled();
});

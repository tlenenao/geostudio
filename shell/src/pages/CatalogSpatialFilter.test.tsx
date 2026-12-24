// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { mapInstances } from "../test/MockMaplibreMap";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { ItemClient } from "../api/types";
import { BLANK_BASEMAP, DEFAULT_BASEMAP, resolveBasemapStyle } from "../map/basemaps";

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  return { Map: MockMap, setWorkerUrl: () => {} };
});

const { CatalogSpatialFilter } = await import("./CatalogSpatialFilter");

beforeEach(() => {
  mapInstances.length = 0;
});

test("dessine un rectangle et remonte [minLon, minLat, maxLon, maxLat] à onChange", () => {
  const onChange = vi.fn();
  render(<CatalogSpatialFilter onChange={onChange} />);
  const map = mapInstances[0];

  act(() => {
    map.fire("mousedown", { lngLat: { lng: 1.0, lat: 45.0 } });
    map.fire("mousemove", { lngLat: { lng: 2.0, lat: 46.0 } });
    map.fire("mouseup", { lngLat: { lng: 2.0, lat: 46.0 } });
  });

  expect(onChange).toHaveBeenCalledWith([1.0, 45.0, 2.0, 46.0]);
});

test("normalise le rectangle quel que soit le sens du glisser (coin bas-droit vers haut-gauche)", () => {
  const onChange = vi.fn();
  render(<CatalogSpatialFilter onChange={onChange} />);
  const map = mapInstances[0];

  act(() => {
    map.fire("mousedown", { lngLat: { lng: 5.0, lat: 50.0 } });
    map.fire("mouseup", { lngLat: { lng: 1.0, lat: 45.0 } });
  });

  expect(onChange).toHaveBeenCalledWith([1.0, 45.0, 5.0, 50.0]);
});

test("le bouton Effacer réinitialise le rectangle et appelle onChange(null)", async () => {
  const onChange = vi.fn();
  render(<CatalogSpatialFilter onChange={onChange} />);
  const map = mapInstances[0];

  act(() => {
    map.fire("mousedown", { lngLat: { lng: 1.0, lat: 45.0 } });
    map.fire("mouseup", { lngLat: { lng: 2.0, lat: 46.0 } });
  });
  expect(onChange).toHaveBeenLastCalledWith([1.0, 45.0, 2.0, 46.0]);

  const clearButton = screen.getByRole("button", { name: "Effacer" });
  expect(clearButton).toBeEnabled();
  await userEvent.click(clearButton);

  expect(onChange).toHaveBeenLastCalledWith(null);
  expect(clearButton).toBeDisabled();
});

test("le bouton Effacer est désactivé tant qu'aucun rectangle n'est dessiné", () => {
  render(<CatalogSpatialFilter onChange={() => {}} />);
  expect(screen.getByRole("button", { name: "Effacer" })).toBeDisabled();
});

test("mousemove sans mousedown préalable n'appelle pas onChange", () => {
  const onChange = vi.fn();
  render(<CatalogSpatialFilter onChange={onChange} />);
  const map = mapInstances[0];

  act(() => {
    map.fire("mousemove", { lngLat: { lng: 2.0, lat: 46.0 } });
    map.fire("mouseup", { lngLat: { lng: 2.0, lat: 46.0 } });
  });

  expect(onChange).not.toHaveBeenCalled();
});

test("le rectangle suit la bascule d'ambiance (REV-285 e)", async () => {
  render(<CatalogSpatialFilter onChange={vi.fn()} />);
  const map = mapInstances[0];
  document.documentElement.style.setProperty("--gs-accent", "#010203");
  document.documentElement.dataset.theme = "dark";
  await new Promise((r) => setTimeout(r, 0));
  try {
    const fill = map.getLayer("catalog-spatial-filter-rect-fill") as unknown as {
      paint: { "fill-color": string };
    };
    expect(fill.paint["fill-color"]).toBe("#010203");
  } finally {
    document.documentElement.style.removeProperty("--gs-accent");
    delete document.documentElement.dataset.theme;
  }
});

test("AUD-122 / REV-566 : instance souveraine -> fond vierge d'emblée, jamais de bascule", async () => {
  const client = {
    getInstanceInfo: () => Promise.resolve({ externalBasemapsEnabled: false }),
  } as unknown as ItemClient;
  render(
    <ItemClientProvider client={client}>
      <CatalogSpatialFilter onChange={() => {}} />
    </ItemClientProvider>,
  );
  const map = mapInstances[0] as unknown as { opts: { style: string }; setStyle: () => void };
  const setStyle = vi.fn();
  map.setStyle = setStyle;
  expect(map.opts.style).toEqual(resolveBasemapStyle(BLANK_BASEMAP.style));
  await new Promise((r) => setTimeout(r, 20));
  expect(setStyle).not.toHaveBeenCalled();
});

test("AUD-122 : fond tiers autorisé -> bascule après /instance, rectangle dessine conserve", async () => {
  const client = {
    getInstanceInfo: () => Promise.resolve({ externalBasemapsEnabled: true }),
  } as unknown as ItemClient;
  const setStyle = vi.fn();
  render(
    <ItemClientProvider client={client}>
      <CatalogSpatialFilter onChange={() => {}} />
    </ItemClientProvider>,
  );
  const map = mapInstances[0] as unknown as { opts: { style: string }; setStyle: typeof setStyle };
  map.setStyle = setStyle;
  expect(map.opts.style).toEqual(resolveBasemapStyle(BLANK_BASEMAP.style));
  await vi.waitFor(() => expect(setStyle).toHaveBeenCalledTimes(1));
  const [style, { transformStyle }] = setStyle.mock.calls[0];
  expect(style).toEqual(resolveBasemapStyle(DEFAULT_BASEMAP.style));
  const rect = { type: "geojson", data: {} };
  const prev = {
    sources: { "catalog-spatial-filter-rect": rect, other: {} },
    layers: [
      { id: "bg" },
      { id: "catalog-spatial-filter-rect-fill" },
      { id: "catalog-spatial-filter-rect-outline" },
    ],
  };
  const next = transformStyle(prev, { version: 8, sources: {}, layers: [{ id: "background" }] });
  expect(next.sources).toEqual({ "catalog-spatial-filter-rect": rect });
  expect(next.layers.map((l: { id: string }) => l.id)).toEqual([
    "background",
    "catalog-spatial-filter-rect-fill",
    "catalog-spatial-filter-rect-outline",
  ]);
});

// Q09 : alternative clavier (WCAG 2.1.1, P33.14) — validation des quatre champs.
async function typeBbox(values: [string, string, string, string]) {
  const labels = [/Ouest/, /Sud/, /Est/, /Nord/];
  for (const [i, v] of values.entries()) {
    const input = screen.getByLabelText(labels[i]);
    await userEvent.clear(input);
    if (v) await userEvent.type(input, v);
  }
  await userEvent.click(screen.getByRole("button", { name: "Appliquer l'emprise" }));
}

test("champs clavier : une emprise valide est appliquée, le rectangle de la carte suit", async () => {
  const onChange = vi.fn();
  render(<CatalogSpatialFilter onChange={onChange} />);
  await typeBbox(["1", "45", "2.5", "46"]);
  expect(onChange).toHaveBeenLastCalledWith([1, 45, 2.5, 46]);
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByRole("button", { name: "Effacer" })).toBeEnabled();
});

test.each([
  ["champ vide", ["1", "45", "", "46"]],
  ["ouest >= est", ["3", "45", "2", "46"]],
  ["sud >= nord", ["1", "47", "2", "46"]],
  ["longitude hors bornes", ["-181", "45", "2", "46"]],
  ["latitude hors bornes", ["1", "45", "2", "91"]],
] as const)("champs clavier : %s => alerte, onChange non appelé", async (_l, values) => {
  const onChange = vi.fn();
  render(<CatalogSpatialFilter onChange={onChange} />);
  await typeBbox([...values]);
  expect(onChange).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toBeInTheDocument();
});

test("le rectangle dessiné remplit les champs (arrondis à 1e-4)", () => {
  render(<CatalogSpatialFilter onChange={() => {}} />);
  act(() => {
    mapInstances[0].fire("mousedown", { lngLat: { lng: 1.123456, lat: 45 } });
    mapInstances[0].fire("mouseup", { lngLat: { lng: 2, lat: 46 } });
  });
  expect(screen.getByLabelText(/Ouest/)).toHaveValue(1.1235);
});

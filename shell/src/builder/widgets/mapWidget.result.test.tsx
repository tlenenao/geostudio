// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { forwardRef } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { DataSourceState, ItemClient, MapConfig, MapLayer } from "../../api/types";
import { ActionBus } from "../ActionBus";
import { _resetRegistry, getWidget, type WidgetContext } from "../registry";
import { registerDataWidgets } from "./data";
import { registerChartWidget } from "./chart";
import { registerMapWidget } from "./mapWidget";

let shown: MapLayer | undefined;
let config: MapConfig;
vi.mock("../../map/MapView", () => ({
  MapView: forwardRef((p: { config: MapConfig; resultLayer?: MapLayer }, _ref) => {
    shown = p.resultLayer;
    config = p.config;
    return <div data-testid="mapview" />;
  }),
}));

beforeEach(() => {
  _resetRegistry();
  registerMapWidget();
  registerDataWidgets();
  registerChartWidget();
  shown = undefined;
});

async function setup(data?: Partial<DataSourceState>, widget = "map") {
  const bus = new ActionBus();
  bus.configure([
    { id: "1", from: "an", event: "resultComputed", to: "map", action: "showResult" },
    { id: "2", from: "an", event: "resultCleared", to: "map", action: "clearResult" },
  ]);
  const Map = getWidget(widget)!.Component;
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ItemClientProvider client={{} as ItemClient}>
        <Map
          props={{ dataSourceId: "an" }}
          ctx={{ mode: "runtime", bus, widgetId: "map", data } as WidgetContext}
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  if (widget === "map" && !data?.error) await screen.findByTestId("mapview");
  return (event: string, payload: unknown = {}) => act(() => bus.emit("an", event, payload));
}

const point = (properties: Record<string, unknown>) => ({
  type: "Feature",
  properties,
  geometry: { type: "Point", coordinates: [1, 2] },
});

test("showResult pose une couche temporaire légendée, clearResult la retire", async () => {
  const emit = await setup();
  emit("resultComputed", {
    tool: "cluster",
    params: {},
    truncated: true,
    featureCollection: { features: [point({ cluster_id: 0 }), point({ cluster_id: null })] },
  });
  expect(shown).toMatchObject({ kind: "feature", renderAs: "circle" });
  expect(config.layers).toEqual([]); // jamais dans la config
  expect(screen.getByText("Hors groupe")).toBeInTheDocument();
  expect(screen.getByText(/tronqu|limit/i)).toBeInTheDocument();
  emit("resultCleared");
  expect(shown).toBeUndefined();
  expect(screen.queryByText("Hors groupe")).toBeNull();
});

test("un aperçu d'isochrone partiel dit qu'il ne porte que sur les premières entités", async () => {
  const emit = await setup();
  emit("resultComputed", {
    tool: "isochrone",
    truncated: true,
    featureCollection: { features: [point({ contour_minutes: 5 })] },
  });
  expect(screen.getByText(/5 premières entités/)).toBeInTheDocument();
  expect(screen.getByText("5 min")).toBeInTheDocument();
});

test("chaque résultat a son propre id ; un itinéraire s'affiche en ligne", async () => {
  const emit = await setup();
  const geometry = {
    type: "LineString",
    coordinates: [
      [0, 0],
      [1, 1],
    ],
  };
  emit("resultComputed", { geometry });
  const first = shown;
  expect(first).toMatchObject({ renderAs: "line" });
  emit("resultComputed", { geometry });
  expect(shown!.id).not.toBe(first!.id);
});

test("un résultat vide ou mal formé retire le précédent sans erreur", async () => {
  const emit = await setup();
  emit("resultComputed", { featureCollection: { features: [point({})] } });
  expect(shown).toBeDefined();
  emit("resultComputed", { featureCollection: { features: [{}, null] } });
  expect(shown).toBeUndefined();
  emit("resultComputed", "n'importe quoi");
  expect(shown).toBeUndefined();
});

test("la légende d'un regroupement s'arrête à 12 groupes", async () => {
  const emit = await setup();
  emit("resultComputed", {
    tool: "cluster",
    featureCollection: { features: Array.from({ length: 15 }, (_, i) => point({ cluster_id: i })) },
  });
  expect(screen.getAllByRole("listitem")).toHaveLength(13);
  expect(screen.getByText("Autres catégories : 3")).toBeInTheDocument();
});

const analysisState = (truncated = false): Partial<DataSourceState> => {
  const features = [0, 1].map((id) => ({ ...point({ cluster_id: id, nom: `n${id}` }), id }));
  return {
    loading: false,
    error: false,
    total: truncated ? null : 2,
    records: features as unknown as DataSourceState["records"],
    analysis: {
      tool: "cluster",
      params: {},
      truncated,
      featureCollection: {
        type: "FeatureCollection",
        features: features as unknown as GeoJSON.Feature[],
      },
    },
  };
};

test("une source d'analyse se dessine comme couche de la carte, avec sa légende", async () => {
  const emit = await setup(analysisState());
  expect(config.layers).toEqual([expect.objectContaining({ kind: "feature", renderAs: "circle" })]);
  expect(shown).toBeUndefined();
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  // Le résultat d'un widget Analyse s'y superpose sans la remplacer.
  emit("resultComputed", { featureCollection: { features: [point({ contour_minutes: 5 })] } });
  expect(shown).toBeDefined();
  expect(config.layers).toHaveLength(1);
});

test("un tableau affiche les lignes d'une analyse et dit si elle est partielle", async () => {
  await setup(analysisState(true), "table");
  expect(screen.getByText("n1")).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("2");
});

test.each(["map", "table", "chart"])("%s : visiteur anonyme invité à se connecter", async (w) => {
  await setup({ loading: false, error: true, records: [], needsLogin: true }, w);
  expect(await screen.findByText(/Connectez-vous pour voir cette analyse/)).toBeInTheDocument();
});

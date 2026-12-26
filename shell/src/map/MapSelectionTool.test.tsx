// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type * as maplibregl from "maplibre-gl";
import { useState } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import { MapFeatureList } from "./MapFeatureList";
import { capSelection, idsInBox, MAX_SELECTION, toggleId } from "./mapSelection";
import { MapTopLeftTools } from "./MapTopLeftTools";
// Chargés à la demande par MapTopLeftTools : importés ici pour ne pas dépendre de la vitesse du poste.
import "./MapMeasureSketchToolbar";
import "./MapSelectionTool";

// Radix Checkbox appelle ResizeObserver, absent de jsdom.
beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});

type Handler = (e: unknown) => void;
function fakeMap(features: unknown[] = []) {
  const handlers = new Map<string, Set<Handler>>();
  const toggle = (enabled = true) => ({
    enabled,
    isEnabled() {
      return this.enabled;
    },
    enable() {
      this.enabled = true;
    },
    disable() {
      this.enabled = false;
    },
  });
  const container = document.createElement("div");
  const canvas = document.createElement("canvas");
  container.append(canvas);
  return {
    on: (ev: string, h: Handler) => {
      if (!handlers.has(ev)) handlers.set(ev, new Set());
      handlers.get(ev)!.add(h);
    },
    off: (ev: string, h: Handler) => handlers.get(ev)?.delete(h),
    fire: (ev: string, e: unknown) => act(() => [...(handlers.get(ev) ?? [])].forEach((h) => h(e))),
    count: (ev: string) => handlers.get(ev)?.size ?? 0,
    dragPan: toggle(),
    boxZoom: toggle(),
    getContainer: () => container,
    getCanvasContainer: () => container,
    getCanvas: () => canvas,
    getCenter: () => ({ lng: 0, lat: 0 }),
    getLayer: (id: string) => ({ id }),
    getSource: () => undefined,
    isStyleLoaded: () => false,
    queryRenderedFeatures: vi.fn(() => features),
  };
}
const asMap = (m: ReturnType<typeof fakeMap>) => m as unknown as maplibregl.Map;
const feat = (id: number | undefined, pk?: string) => ({
  id,
  layer: { id: "ds" },
  properties: { ...(pk ? { code: pk } : {}), nom: `E${id ?? pk}` },
  geometry: { type: "Point", coordinates: [0, 0] },
});

test("toggleId ajoute puis retire", () => {
  expect(toggleId(["1"], "2")).toEqual(["1", "2"]);
  expect(toggleId(["1", "2"], "1")).toEqual(["2"]);
});

test("idsInBox : seule couche liée, sans doublon ni agrégat, repli sur la clé primaire", () => {
  const map = fakeMap([
    feat(1),
    feat(1),
    feat(undefined, "abc"),
    { ...feat(3), properties: { point_count: 4 } },
  ]);
  const box: [[number, number], [number, number]] = [
    [0, 0],
    [9, 9],
  ];
  expect(idsInBox(asMap(map), "ds", "code", box)).toEqual(["1", "abc"]);
  expect(map.queryRenderedFeatures).toHaveBeenCalledWith(box, { layers: ["ds"] });
});

test("capSelection borne à 1 000 et le signale", () => {
  const ids = Array.from({ length: MAX_SELECTION + 1 }, (_, i) => String(i));
  expect(capSelection(ids)).toEqual({ ids: ids.slice(0, 1000), truncated: true });
  expect(capSelection(["1"])).toEqual({ ids: ["1"], truncated: false });
});

function Harness({
  map,
  initial = [],
  onIds,
  onTool = () => {},
}: {
  map: ReturnType<typeof fakeMap>;
  initial?: string[];
  onIds?: (ids: string[]) => void;
  onTool?: (tool: unknown) => void;
}) {
  const [ids, setIds] = useState(initial);
  return (
    <div data-map-view>
      <MapTopLeftTools
        map={asMap(map)}
        layers={[]}
        interactiveTools
        selection={{
          layerId: "ds",
          ids,
          pkColumn: "code",
          onChange: (next) => {
            setIds(next);
            onIds?.(next);
          },
        }}
        onSelect={() => {}}
        onToolChange={onTool}
      />
    </div>
  );
}

const down = (x: number, y: number, extra = {}) => ({
  point: { x, y },
  originalEvent: { button: 0, shiftKey: false, ...extra },
});

test("rectangle : sélectionne les entités, dragPan suspendu puis rétabli au démontage", async () => {
  const map = fakeMap([feat(1), feat(2)]);
  const onIds = vi.fn();
  const { unmount } = render(<Harness map={map} initial={["9"]} onIds={onIds} />);
  await userEvent.click(await screen.findByRole("button", { name: "Sélectionner une zone" }));
  expect(map.boxZoom.enabled).toBe(false); // sinon MapLibre avale Maj+clic
  expect(map.dragPan.enabled).toBe(false);
  map.fire("mousedown", down(50, 60));
  map.fire("mousemove", { point: { x: 10, y: 20 } });
  expect(map.getContainer().querySelector(".maplibregl-boxzoom")).not.toBeNull();
  fireEvent.mouseUp(window);
  expect(map.queryRenderedFeatures).toHaveBeenCalledWith(
    [
      [10, 20],
      [50, 60],
    ],
    { layers: ["ds"] },
  );
  expect(onIds).toHaveBeenLastCalledWith(["1", "2"]);
  expect(map.getContainer().querySelector(".maplibregl-boxzoom")).toBeNull();
  // Maj : ajoute à la sélection existante.
  map.queryRenderedFeatures.mockReturnValue([feat(2), feat(3)]);
  map.fire("mousedown", down(0, 0, { shiftKey: true }));
  map.fire("mousemove", { point: { x: 10, y: 20 } });
  fireEvent.mouseUp(window);
  expect(onIds).toHaveBeenLastCalledWith(["1", "2", "3"]);
  // Un simple clic n'est pas un rectangle.
  onIds.mockClear();
  map.fire("mousedown", down(0, 0));
  fireEvent.mouseUp(window);
  expect(onIds).not.toHaveBeenCalled();
  // Démontage en plein geste : rien ne reste accroché.
  map.fire("mousedown", down(0, 0));
  map.fire("mousemove", { point: { x: 10, y: 20 } });
  unmount();
  expect(map.dragPan.enabled).toBe(true);
  expect(map.boxZoom.enabled).toBe(true);
  expect(map.count("mousedown")).toBe(0);
  expect(map.getContainer().querySelector(".maplibregl-boxzoom")).toBeNull();
  fireEvent.mouseUp(window);
  expect(onIds).not.toHaveBeenCalled();
});

test("« Effacer la sélection » et Échap vident la sélection", async () => {
  const onIds = vi.fn();
  const map = fakeMap();
  const { unmount } = render(<Harness map={map} initial={["1", "2"]} onIds={onIds} />);
  expect(await screen.findByRole("status")).toHaveTextContent("Entités sélectionnées : 2");
  await userEvent.click(screen.getByRole("button", { name: "Effacer la sélection" }));
  expect(onIds).toHaveBeenLastCalledWith([]);
  expect(screen.queryByRole("button", { name: "Effacer la sélection" })).toBeNull();
  unmount();
  onIds.mockClear();
  render(<Harness map={map} initial={["1"]} onIds={onIds} />);
  fireEvent.keyDown(document.body, { key: "Escape" }); // hors de la carte : ignoré
  expect(onIds).not.toHaveBeenCalled();
  (await screen.findByRole("button", { name: "Sélectionner une zone" })).focus();
  await userEvent.keyboard("{Escape}");
  expect(onIds).toHaveBeenLastCalledWith([]);
});

test("sélection de zone et mesure s'excluent", async () => {
  const onTool = vi.fn();
  render(<Harness map={fakeMap()} onTool={onTool} />);
  const zone = await screen.findByRole("button", { name: "Sélectionner une zone" });
  const measure = await screen.findByRole("button", { name: "Mesurer" });
  await userEvent.click(measure);
  expect(onTool).toHaveBeenLastCalledWith("measure");
  await userEvent.click(zone);
  expect(measure).toHaveAttribute("aria-pressed", "false");
  expect(zone).toHaveAttribute("aria-pressed", "true");
  expect(onTool).toHaveBeenLastCalledWith("select");
  await userEvent.click(measure);
  expect(zone).toHaveAttribute("aria-pressed", "false");
  expect(measure).toHaveAttribute("aria-pressed", "true");
  expect(onTool).toHaveBeenLastCalledWith("measure");
});

test("cases à cocher de la liste d'entités, au clavier", async () => {
  const onChange = vi.fn();
  render(
    <MapFeatureList
      map={asMap(fakeMap([feat(1), feat(undefined, "abc")]))}
      popupLayerIds={["ds"]}
      onSelect={vi.fn()}
      selection={{ layerId: "ds", ids: ["1"], pkColumn: "code", onChange }}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Entités de la vue" }));
  expect(screen.getByRole("checkbox", { name: "Sélectionner E1" })).toBeChecked();
  screen.getByRole("checkbox", { name: "Sélectionner Eabc" }).focus();
  await userEvent.keyboard(" ");
  expect(onChange).toHaveBeenCalledWith(["1", "abc"]);
});

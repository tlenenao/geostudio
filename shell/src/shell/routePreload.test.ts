// SPDX-License-Identifier: Apache-2.0
import { beforeEach, describe, expect, test, vi } from "vitest";

const loads = vi.hoisted(() => ({
  item: 0,
  editor: 0,
  mapView: 0,
  builder: 0,
  runtime: 0,
  items: 0,
  apps: 0,
}));
vi.mock("../pages/ItemDetailPage", () => (loads.item++, { ItemDetailPage: () => null }));
vi.mock("../pages/MapEditorPage", () => (loads.editor++, { MapEditorPage: () => null }));
vi.mock("../map/MapView", () => (loads.mapView++, { MapView: () => null }));
vi.mock("../pages/AppBuilderPage", () => (loads.builder++, { AppBuilderPage: () => null }));
vi.mock("../pages/AppRuntimePage", () => (loads.runtime++, { AppRuntimePage: () => null }));
vi.mock("../api/domains/items", () => (loads.items++, {}));
vi.mock("../api/domains/apps", () => (loads.apps++, {}));

const { preloadPath } = await import("./routePreload");
const flush = () => new Promise((r) => setTimeout(r, 0));

beforeEach(() => Object.keys(loads).forEach((k) => (loads[k as keyof typeof loads] = 0)));

// Ordre voulu : le cache de modules est partagé, un module déjà chargé ne se recompte pas.
describe("preloadPath", { shuffle: false }, () => {
  test("une app précharge aussi l'API qu'elle appelle à coup sûr", async () => {
    preloadPath("/apps/p1");
    await flush();
    expect(loads).toMatchObject({ runtime: 1, items: 1, apps: 1 });
  });

  test("une carte précharge l'éditeur ET MapView en parallèle (plus de cascade)", async () => {
    preloadPath("/maps/abc?x=1");
    await flush();
    expect(loads.editor).toBe(1);
    expect(loads.mapView).toBe(1);
  });

  test("/apps/:pk/edit précharge le builder, pas le runtime", async () => {
    preloadPath("/apps/p1/edit");
    await flush();
    expect(loads.builder).toBe(1);
    expect(loads.runtime).toBe(0);
  });

  test("un chemin inconnu ne charge rien", async () => {
    preloadPath("/settings");
    await flush();
    expect(Object.values(loads).every((n) => n === 0)).toBe(true);
  });

  test("/items/:pk précharge la fiche item", async () => {
    preloadPath("/items/abc");
    await flush();
    expect(loads.item).toBe(1);
  });
});

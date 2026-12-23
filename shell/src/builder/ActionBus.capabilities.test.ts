// SPDX-License-Identifier: Apache-2.0
// B07 (spec C0 § 6) : le bus n'accepte que les noms déclarés par le manifeste et valide le payload déclaré.
import { afterEach, expect, test, vi } from "vitest";
import { ActionBus } from "./ActionBus";

afterEach(() => vi.restoreAllMocks());

const typed = {
  type: "object",
  properties: { id: { type: "integer" } },
  required: ["id"],
  additionalProperties: false,
};

function wiredBus() {
  const bus = new ActionBus();
  bus.configure([
    { id: "m1", from: "list1", event: "itemSelected", to: "map1", action: "flyTo" },
    { id: "m2", from: "list1", event: "secret", to: "map1", action: "flyTo" },
    { id: "m3", from: "list1", event: "itemSelected", to: "map1", action: "wipe" },
  ]);
  return bus;
}

test("an event declared by the emitter's manifest is delivered", () => {
  const bus = wiredBus();
  const fly = vi.fn();
  bus.declare("list1", { events: [{ name: "itemSelected" }], actions: [] });
  bus.register("map1", "flyTo", fly);
  bus.emit("list1", "itemSelected", { id: 1 });
  expect(fly).toHaveBeenCalledWith({ id: 1 });
});

test("an event not declared by the emitter's manifest is not delivered and warns in dev", () => {
  const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
  const bus = wiredBus();
  const fly = vi.fn();
  bus.declare("list1", { events: [{ name: "itemSelected" }], actions: [] });
  bus.register("map1", "flyTo", fly);
  bus.emit("list1", "secret", { id: 1 });
  expect(fly).not.toHaveBeenCalled();
  expect(warn).toHaveBeenCalled();
});

test("registering an action the widget's manifest does not declare is refused", () => {
  vi.spyOn(console, "warn").mockImplementation(() => {});
  const bus = wiredBus();
  const wipe = vi.fn();
  bus.declare("map1", { events: [], actions: [{ name: "flyTo" }] });
  bus.register("map1", "wipe", wipe);
  bus.emit("list1", "itemSelected", { id: 1 });
  expect(wipe).not.toHaveBeenCalled();
});

test("an undeclared action registered before the manifest arrived is still not delivered", () => {
  vi.spyOn(console, "warn").mockImplementation(() => {});
  const bus = wiredBus();
  const wipe = vi.fn();
  const fly = vi.fn();
  bus.register("map1", "wipe", wipe);
  bus.register("map1", "flyTo", fly);
  bus.declare("map1", { events: [], actions: [{ name: "flyTo" }] });
  bus.emit("list1", "itemSelected", { id: 1 });
  expect(wipe).not.toHaveBeenCalled();
  expect(fly).toHaveBeenCalledWith({ id: 1 });
});

test("an invalid payload for a declared event is dropped and logged in dev; a valid one is delivered", () => {
  const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
  const bus = wiredBus();
  const fly = vi.fn();
  bus.declare("list1", { events: [{ name: "itemSelected", payload: typed }], actions: [] });
  bus.register("map1", "flyTo", fly);
  bus.emit("list1", "itemSelected", { id: "1" });
  expect(fly).not.toHaveBeenCalled();
  expect(warn).toHaveBeenCalled();
  bus.emit("list1", "itemSelected", { id: 1 });
  expect(fly).toHaveBeenCalledWith({ id: 1 });
});

test("an action's declared payload schema is checked before its handler runs", () => {
  vi.spyOn(console, "warn").mockImplementation(() => {});
  const bus = new ActionBus();
  const handler = vi.fn();
  bus.declare("map1", { events: [], actions: [{ name: "flyTo", payload: typed }] });
  bus.register("map1", "flyTo", handler);
  bus.dispatch([{ id: "p", from: "", event: "", to: "map1", action: "flyTo", payload: { x: 1 } }]);
  expect(handler).not.toHaveBeenCalled();
  bus.dispatch([{ id: "p", from: "", event: "", to: "map1", action: "flyTo", payload: { id: 3 } }]);
  expect(handler).toHaveBeenCalledWith({ id: 3 });
});

test("a widget without manifest keeps the historical, unfiltered behaviour", () => {
  const bus = wiredBus();
  const fly = vi.fn();
  const wipe = vi.fn();
  bus.register("map1", "flyTo", fly);
  bus.register("map1", "wipe", wipe);
  bus.emit("list1", "secret", "anything");
  expect(fly).toHaveBeenCalledWith("anything");
  bus.emit("list1", "itemSelected", 1);
  expect(wipe).toHaveBeenCalledWith(1);
});

test("the undeclare callback restores the unfiltered behaviour", () => {
  const bus = wiredBus();
  const fly = vi.fn();
  bus.register("map1", "flyTo", fly);
  const undeclare = bus.declare("list1", { events: [], actions: [] });
  undeclare();
  bus.emit("list1", "secret", 1);
  expect(fly).toHaveBeenCalledWith(1);
});

// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import {
  posFor,
  positionsFor,
  styleForPos,
  moveItemAt,
  resizeItemAt,
  duplicateItem,
  nextOrdinal,
  breakpointForWidth,
  DEVICE_FRAME_WIDTH,
  deviceFrameStyle,
  type Breakpoint,
} from "./grid";

const baseItem = { id: "a", widget: "text", x: 2, y: 3, w: 4, h: 2, props: {} };

test("posFor returns the base position at lg", () => {
  expect(posFor(baseItem, "lg")).toEqual({ x: 2, y: 3, w: 4, h: 2 });
});

test("posFor falls back to the base position when a breakpoint has no override", () => {
  expect(posFor(baseItem, "sm")).toEqual({ x: 2, y: 3, w: 4, h: 2 });
});

test("posFor uses the per-breakpoint override when present", () => {
  const item = { ...baseItem, layouts: { sm: { x: 0, y: 5, w: 12, h: 2 } } };
  expect(posFor(item, "sm")).toEqual({ x: 0, y: 5, w: 12, h: 2 });
  expect(posFor(item, "lg")).toEqual({ x: 2, y: 3, w: 4, h: 2 });
});

test("styleForPos maps a position to grid CSS", () => {
  expect(styleForPos({ x: 2, y: 3, w: 4, h: 2 })).toEqual({
    gridColumn: "3 / span 4",
    gridRow: "4 / span 2",
  });
});

test("moveItemAt writes the base position at lg", () => {
  const moved = moveItemAt(baseItem, "lg", 1, -1);
  expect(moved.x).toBe(3);
  expect(moved.y).toBe(2);
  expect(moved.layouts).toBeUndefined();
});

test("moveItemAt writes a per-breakpoint override at sm and keeps the base intact", () => {
  const moved = moveItemAt(baseItem, "sm", 1, 0);
  expect(moved.x).toBe(2); // base untouched
  expect(moved.layouts?.sm).toEqual({ x: 3, y: 3, w: 4, h: 2 });
});

test("moveItemAt preserves other breakpoints' overrides", () => {
  const item = { ...baseItem, layouts: { md: { x: 1, y: 1, w: 6, h: 2 } } };
  const moved = moveItemAt(item, "sm", 1, 0);
  expect(moved.layouts?.md).toEqual({ x: 1, y: 1, w: 6, h: 2 });
  expect(moved.layouts?.sm).toEqual({ x: 3, y: 3, w: 4, h: 2 });
});

test("moveItemAt clamps within the grid", () => {
  const moved = moveItemAt(baseItem, "lg", 100, -100);
  expect(moved.x).toBe(12 - 4); // GRID_COLS - w
  expect(moved.y).toBe(0);
});

test("breakpointForWidth maps widths to breakpoints", () => {
  expect(breakpointForWidth(1280)).toBe<Breakpoint>("lg");
  expect(breakpointForWidth(1024)).toBe<Breakpoint>("lg");
  expect(breakpointForWidth(800)).toBe<Breakpoint>("md");
  expect(breakpointForWidth(640)).toBe<Breakpoint>("md");
  expect(breakpointForWidth(500)).toBe<Breakpoint>("sm");
});

test("resizeItemAt writes w/h at lg, clamped to the grid and to >= 1", () => {
  expect(resizeItemAt(baseItem, "lg", 2, 1)).toMatchObject({ w: 6, h: 3, x: 2 });
  expect(resizeItemAt(baseItem, "lg", 99, 0).w).toBe(10); // 12 - x
  expect(resizeItemAt(baseItem, "lg", -99, -99)).toMatchObject({ w: 1, h: 1 });
});

test("resizeItemAt writes an override at sm and leaves the base untouched", () => {
  const r = resizeItemAt(baseItem, "sm", 1, 0);
  expect(r.layouts?.sm).toEqual({ x: 2, y: 3, w: 5, h: 2 });
  expect(r.w).toBe(4);
});

test("duplicateItem copies with a new id, below existing items, without overrides", () => {
  const src = { ...baseItem, layouts: { sm: { x: 0, y: 0, w: 12, h: 2 } } };
  const copy = duplicateItem(src, [src]);
  expect(copy.id).not.toBe("a");
  expect(copy).toMatchObject({ widget: "text", x: 0, y: 5, w: 4, h: 2 });
  expect(copy.layouts).toBeUndefined();
});

test("positionsFor stacks items full width at sm unless they have an explicit sm layout (P10.16)", () => {
  const a = { id: "a", widget: "text", x: 6, y: 0, w: 6, h: 3, props: {} };
  const b = { id: "b", widget: "text", x: 0, y: 0, w: 6, h: 2, props: {} };
  const c = { ...baseItem, id: "c", layouts: { sm: { x: 1, y: 9, w: 3, h: 1 } } };
  const sm = positionsFor([a, b, c], "sm");
  expect(sm.get("b")).toEqual({ x: 0, y: 0, w: 12, h: 2 });
  expect(sm.get("a")).toEqual({ x: 0, y: 2, w: 12, h: 3 });
  expect(sm.get("c")).toEqual({ x: 1, y: 9, w: 3, h: 1 });
  expect(positionsFor([a, b], "md").get("a")).toEqual({ x: 6, y: 0, w: 6, h: 3 });
});

test("nextOrdinal : 1 + max des ordinaux du même type, jamais dérivé de l'ordre", () => {
  const items = [
    { ...baseItem, id: "a", widget: "table", ordinal: 1 },
    { ...baseItem, id: "b", widget: "table", ordinal: 3 },
    { ...baseItem, id: "c", widget: "chart" },
  ];
  expect(nextOrdinal(items, "table")).toBe(4);
  expect(nextOrdinal(items, "chart")).toBe(2); // seul chart sans ordinal = rang 1
  expect(nextOrdinal([], "table")).toBe(1);
});

test("nextOrdinal : config mixte (widgets sans ordinal) part du rang effectif", () => {
  const items = [
    { ...baseItem, id: "a", widget: "table" },
    { ...baseItem, id: "b", widget: "table" },
  ];
  expect(nextOrdinal(items, "table")).toBe(3);
  const mixed = [...items, { ...baseItem, id: "c", widget: "table", ordinal: 3 }];
  expect(nextOrdinal(mixed, "table")).toBe(4);
  expect(duplicateItem(items[0]!, items).ordinal).toBe(3);
});

test("UX-15 : le cadre d'aperçu a la largeur d'un téléphone et d'une tablette", () => {
  expect(DEVICE_FRAME_WIDTH).toEqual({ sm: 390, md: 820, lg: null });
  expect(deviceFrameStyle("sm")).toEqual({ maxWidth: 390, marginInline: "auto" });
  expect(deviceFrameStyle("lg")).toEqual({});
  // La largeur du cadre retombe bien dans le palier qu'il prétend montrer.
  expect(breakpointForWidth(DEVICE_FRAME_WIDTH.sm!)).toBe("sm");
  expect(breakpointForWidth(DEVICE_FRAME_WIDTH.md!)).toBe("md");
});

// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { bboxFromFeatureCollection, bboxFromGeometry, normalizeWgs84Bbox } from "./geometryBbox";

test("returns a degenerate bbox for a Point", () => {
  expect(bboxFromGeometry({ type: "Point", coordinates: [2.4, 46.6] })).toEqual([
    2.4, 46.6, 2.4, 46.6,
  ]);
});

test("returns the enclosing bbox for a Polygon", () => {
  const polygon = {
    type: "Polygon",
    coordinates: [
      [
        [2.0, 48.0],
        [3.0, 48.0],
        [3.0, 49.0],
        [2.0, 49.0],
        [2.0, 48.0],
      ],
    ],
  };
  expect(bboxFromGeometry(polygon)).toEqual([2.0, 48.0, 3.0, 49.0]);
});

test("returns the enclosing bbox across a MultiPolygon's parts", () => {
  const multi = {
    type: "MultiPolygon",
    coordinates: [
      [
        [
          [0, 0],
          [1, 0],
          [1, 1],
          [0, 1],
          [0, 0],
        ],
      ],
      [
        [
          [10, 10],
          [11, 10],
          [11, 11],
          [10, 11],
          [10, 10],
        ],
      ],
    ],
  };
  expect(bboxFromGeometry(multi)).toEqual([0, 0, 11, 11]);
});

test("returns null for undefined, null, or a non-geometry value", () => {
  expect(bboxFromGeometry(undefined)).toBeNull();
  expect(bboxFromGeometry(null)).toBeNull();
  expect(bboxFromGeometry({ foo: "bar" })).toBeNull();
});

test("bboxFromFeatureCollection computes the union bbox of several features", () => {
  const features: GeoJSON.Feature[] = [
    { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [1, 10] } },
    { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [3, 20] } },
  ];
  expect(bboxFromFeatureCollection(features)).toEqual([1, 10, 3, 20]);
});

test("bboxFromFeatureCollection returns null when no feature has a geometry", () => {
  const features: GeoJSON.Feature[] = [
    { type: "Feature", properties: {}, geometry: null as unknown as GeoJSON.Geometry },
  ];
  expect(bboxFromFeatureCollection(features)).toBeNull();
});

// I1 (revue finale v1/data) : emprise de carte non repliée → 400 du cœur (`core/app/bbox.py`).
test.each([
  ["in-bounds bbox unchanged", [4, 45, 5, 46], [4, 45, 5, 46]],
  [
    "zoomed-out world view (>= 360°) → full longitude range, latitudes kept",
    [-212, -60, 212, 80],
    [-180, -60, 180, 80],
  ],
  ["exactly 360° wide shifted", [0, -85, 360, 85], [-180, -85, 180, 85]],
  ["wider than 360°", [-180.5, -85, 180, 85], [-180, -85, 180, 85]],
  ["crossing the antimeridian eastward → west > east", [170, 0, 190, 10], [170, 0, -170, 10]],
  ["crossing the antimeridian westward → west > east", [-190, 0, -170, 10], [170, 0, -170, 10]],
  ["whole view shifted by one world", [190, 0, 200, 10], [-170, 0, -160, 10]],
  ["east edge exactly 180 kept", [170, 0, 180, 10], [170, 0, 180, 10]],
  ["latitudes clamped to ±90", [4, -95, 5, 91], [4, -90, 5, 90]],
  ["legit configured antimeridian bbox kept", [170, 0, -170, 10], [170, 0, -170, 10]],
  ["non-finite → no bbox", [NaN, 0, 1, 1], null],
])("normalizeWgs84Bbox: %s", (_label, input, expected) => {
  expect(normalizeWgs84Bbox(input as [number, number, number, number])).toEqual(expected);
});

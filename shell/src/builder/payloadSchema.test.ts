// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { validatePayload } from "./payloadSchema";

const schema = {
  type: "object",
  properties: {
    name: { type: "string", description: "nom" },
    n: { type: "number" },
    i: { type: "integer" },
    ok: { type: "boolean" },
  },
  required: ["name"],
  additionalProperties: false,
};

test("a null or absent schema accepts any payload (v1, natifs C0)", () => {
  expect(validatePayload(null, 42)).toBe(true);
  expect(validatePayload(undefined, { anything: [1] })).toBe(true);
});

test("accepts a payload matching the flat scalar subset", () => {
  expect(validatePayload(schema, { name: "a", n: 1.5, i: 2, ok: false })).toBe(true);
  expect(validatePayload(schema, { name: "a" })).toBe(true);
});

test("refuses a missing required property", () => {
  expect(validatePayload(schema, { n: 1 })).toBe(false);
});

test("refuses an extra property (additionalProperties: false)", () => {
  expect(validatePayload(schema, { name: "a", extra: 1 })).toBe(false);
});

test("refuses wrong scalar types", () => {
  expect(validatePayload(schema, { name: 1 })).toBe(false);
  expect(validatePayload(schema, { name: "a", n: "1" })).toBe(false);
  expect(validatePayload(schema, { name: "a", n: Number.NaN })).toBe(false);
  expect(validatePayload(schema, { name: "a", i: 1.5 })).toBe(false);
  expect(validatePayload(schema, { name: "a", ok: "true" })).toBe(false);
});

test("inherited Object keys never pass for a declared property or type", () => {
  expect(validatePayload(schema, { name: "a", constructor: 1 })).toBe(false);
  const odd = { properties: { x: { type: "toString" } } };
  expect(validatePayload(odd, { x: 1 })).toBe(false);
});

test("refuses a non-object payload", () => {
  expect(validatePayload(schema, undefined)).toBe(false);
  expect(validatePayload(schema, null)).toBe(false);
  expect(validatePayload(schema, ["a"])).toBe(false);
  expect(validatePayload(schema, "a")).toBe(false);
});

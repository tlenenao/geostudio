// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { stripOperationExtensions } from "./strip-openapi-extensions.mjs";

describe("stripOperationExtensions", () => {
  it("retire x-required-privilege des opérations, garde le reste", () => {
    const doc = {
      paths: {
        "/a": {
          get: { "x-required-privilege": { allOf: ["a.manage", "b.manage"] }, responses: {} },
          post: { "x-required-privilege": "dynamic", responses: {} },
        },
      },
    };
    expect(stripOperationExtensions(doc)).toEqual({
      paths: { "/a": { get: { responses: {} }, post: { responses: {} } } },
    });
  });

  it("l'OpenAPI réel du cœur n'en garde aucune occurrence (openapi-typescript plante dessus)", () => {
    const doc = JSON.parse(
      readFileSync(new URL("../../core/openapi.json", import.meta.url), "utf8"),
    );
    expect(JSON.stringify(doc)).toContain("x-required-privilege");
    expect(JSON.stringify(stripOperationExtensions(doc))).not.toContain("x-required-privilege");
  });
});

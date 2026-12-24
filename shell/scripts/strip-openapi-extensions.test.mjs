// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  dropInputOnlyDefaults,
  restoreExtensibleEnums,
  stripOperationExtensions,
} from "./strip-openapi-extensions.mjs";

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
    assert.deepEqual(stripOperationExtensions(doc), {
      paths: { "/a": { get: { responses: {} }, post: { responses: {} } } },
    });
  });

  it("l'OpenAPI réel du cœur n'en garde aucune occurrence (openapi-typescript plante dessus)", () => {
    const doc = JSON.parse(
      readFileSync(new URL("../../core/openapi.json", import.meta.url), "utf8"),
    );
    assert.ok(JSON.stringify(doc).includes("x-required-privilege"));
    assert.ok(!JSON.stringify(stripOperationExtensions(doc)).includes("x-required-privilege"));
  });
});

describe("dropInputOnlyDefaults (REV-464)", () => {
  const ref = (n) => ({ $ref: `#/components/schemas/${n}` });
  const doc = () => ({
    paths: {
      "/a": {
        post: {
          requestBody: { content: { "application/json": { schema: ref("In") } } },
          responses: { 200: { content: { "application/json": { schema: ref("Out") } } } },
        },
        put: { requestBody: { content: { "application/json": { schema: ref("Both") } } } },
        get: { responses: { 200: { content: { "application/json": { schema: ref("Both") } } } } },
      },
    },
    components: {
      schemas: {
        In: { properties: { a: { type: "string", default: "x" }, n: ref("Nested") } },
        Nested: { properties: { b: { type: "integer", default: 1 } } },
        Out: { properties: { c: { type: "boolean", default: false } } },
        Both: { properties: { d: { type: "string", default: "y" } } },
      },
    },
  });

  it("retire les défauts des schémas atteints par les seuls corps de requête, transitivement", () => {
    const s = dropInputOnlyDefaults(doc()).components.schemas;
    assert.deepEqual(s.In.properties.a, { type: "string" });
    assert.deepEqual(s.Nested.properties.b, { type: "integer" });
  });

  it("garde les défauts d'un schéma lu en réponse, même s'il est aussi envoyé", () => {
    const s = dropInputOnlyDefaults(doc()).components.schemas;
    assert.equal(s.Out.properties.c.default, false);
    assert.equal(s.Both.properties.d.default, "y");
  });

  it("donne au schéma lu et envoyé un jumeau <Nom>Input sans défauts, références réécrites", () => {
    const d = doc();
    d.components.schemas.Both.properties.e = ref("Both");
    d.components.schemas.Both.discriminator = {
      propertyName: "k",
      mapping: { b: ref("Both").$ref },
    };
    const s = dropInputOnlyDefaults(d).components.schemas;
    assert.deepEqual(s.BothInput.properties.d, { type: "string" });
    assert.deepEqual(s.BothInput.properties.e, ref("BothInput"));
    assert.deepEqual(s.Both.properties.e, ref("Both"));
    assert.deepEqual(s.BothInput.discriminator.mapping, { b: ref("BothInput").$ref });
    assert.equal(s.InInput, undefined);
  });
});

describe("restoreExtensibleEnums", () => {
  it("rend ErrorCode à openapi-typescript sous forme d'enum", () => {
    const doc = { components: { schemas: { E: { type: "string", "x-extensible-enum": ["a"] } } } };
    assert.deepEqual(restoreExtensibleEnums(doc).components.schemas.E, {
      type: "string",
      enum: ["a"],
    });
  });
});

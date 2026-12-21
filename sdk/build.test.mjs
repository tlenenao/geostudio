// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { build } from "./build.mjs";

test("GEO-21 : le paquet expose le contrat DOM du widget", () => {
  build();
  const shipped = readFileSync(new URL("./index.d.ts", import.meta.url), "utf-8");
  assert.match(shipped, /export interface GeoStudioWidgetElement/);
});

test("version alignée sur le dépôt (V3), contenu et licence", () => {
  const sdk = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf-8"));
  const shell = JSON.parse(readFileSync(new URL("../shell/package.json", import.meta.url), "utf-8"));
  assert.equal(sdk.name, "@geostudio/sdk");
  assert.equal(sdk.version, shell.version);
  assert.deepEqual(sdk.files, ["index.d.ts", "README.md"]);
  assert.equal(sdk.license, "Apache-2.0");
});

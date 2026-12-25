// SPDX-License-Identifier: Apache-2.0
// Le banc Lighthouse doit mesurer du contenu : chaque page de .lighthouserc.json a ses données.
import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { reply } from "./lhci-server.mjs";

const { ci } = JSON.parse(readFileSync(new URL("../.lighthouserc.json", import.meta.url), "utf-8"));

test("chaque page d'item mesurée a un item et une config", () => {
  const pks = ci.collect.url.map((u) => new URL(u).pathname.split("/")[2]).filter(Boolean);
  expect(pks).toHaveLength(3);
  for (const pk of pks) {
    expect(reply(`/v1/items/${pk}`).body.pk).toBe(pk);
    expect(reply(`/v1/configs/by-item/${pk}?mode=runtime`).status).toBe(200);
  }
});

test("chaque motif d'assertion couvre au moins une page mesurée", () => {
  for (const { matchingUrlPattern } of ci.assert.assertMatrix)
    expect(ci.collect.url.some((u) => new RegExp(matchingUrlPattern).test(u))).toBe(true);
});

test("le catalogue filtre par type et une route inconnue rend 404", () => {
  expect(reply("/v1/items?type=map").body.total).toBe(1);
  expect(reply("/v1/inconnue").status).toBe(404);
});

// SPDX-License-Identifier: Apache-2.0
//
// T01 : les références visuelles ne valent que dans l'image où elles ont été générées
// (polices système de repli, anticrénelage). La spec tourne donc hors de `npm run e2e`, dans
// l'image Playwright épinglée sur la version du lockfile, en local comme en CI.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
const version = JSON.parse(read("../package-lock.json")).packages["node_modules/@playwright/test"]
  .version;
const image = `mcr.microsoft.com/playwright:v${version}-noble`;

test("la spec visuelle est exclue du projet chromium de npm run e2e", () => {
  const chromium = read("../playwright.config.ts").match(/name: "chromium",[\s\S]*?\}/)[0];
  assert.ok(
    chromium.includes("/visual-regression\\.spec\\.ts/"),
    "testIgnore sans la spec visuelle",
  );
});

test("la CI exécute la spec visuelle dans l'image Playwright du lockfile", () => {
  const job = read("../../.github/workflows/ci.yml").match(
    /\n {2}shell-visual:[\s\S]*?(?=\n {2}\S)/,
  );
  assert.ok(job, "job shell-visual absent de ci.yml");
  assert.ok(job[0].includes(`image: ${image}`), `image attendue : ${image}`);
  assert.match(job[0], /npm run e2e:visual/);
});

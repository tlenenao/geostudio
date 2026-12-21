// SPDX-License-Identifier: Apache-2.0
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "vitest";
import { CONFIG_SCHEMA_VERSION } from "./configSchemaVersion";

// vitest tourne avec cwd = shell/.
const OPENAPI = resolve(process.cwd(), "../core/openapi.json");
const DOMAINS = resolve(process.cwd(), "src/api/domains");

test("la version de schéma du shell est celle du contrat du cœur (GEO-04)", () => {
  const schemas = JSON.parse(readFileSync(OPENAPI, "utf-8")).components.schemas as Record<
    string,
    { properties?: Record<string, { default?: unknown }> }
  >;
  const defaults = Object.entries(schemas)
    .filter(([name]) => name.startsWith("BuilderConfig"))
    .map(([, s]) => s.properties?.schemaVersion?.default);
  expect(defaults.length).toBeGreaterThan(0);
  expect(new Set(defaults)).toEqual(new Set([CONFIG_SCHEMA_VERSION]));
});

test("aucun domaine n'écrit encore la clé `version: 1` de la 0.2", () => {
  const offenders = readdirSync(DOMAINS)
    .filter((f) => f.endsWith(".ts") && !f.endsWith(".test.ts"))
    .filter((f) => /\bversion: 1\b/.test(readFileSync(resolve(DOMAINS, f), "utf-8")));
  expect(offenders).toEqual([]);
});

// SPDX-License-Identifier: Apache-2.0
// La déclaration publique ne doit pas dériver de l'audit axe réellement joué (piège n°12).
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { DECLARATION } from "./declaration";

const spec = readFileSync("e2e/a11y-audit.spec.ts", "utf8");
const gotos = [...spec.matchAll(/page\.goto\("([^"?]+)/g)].map((m) => m[1]);

describe("DECLARATION.sample", () => {
  it("n'annonce que des pages réellement auditées par e2e/a11y-audit.spec.ts", () => {
    expect(gotos.length).toBeGreaterThan(10);
    for (const route of DECLARATION.sample) {
      const re = new RegExp(`^${route.replace(/:[a-z]+/g, "[^/]+")}$`);
      expect(
        gotos.some((g) => re.test(g)),
        route,
      ).toBe(true);
    }
  });
});

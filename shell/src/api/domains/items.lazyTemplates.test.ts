// SPDX-License-Identifier: Apache-2.0
// t03-006 : les gabarits (templates.data.json) ne servent qu'à créer un item ; un import
// statique les mettait dans la charge initiale de toutes les pages.
import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

test("items.ts n'importe pas builder/templates statiquement", () => {
  const src = readFileSync("src/api/domains/items.ts", "utf8");
  expect(src).not.toMatch(/^import [^;]*builder\/templates/m);
  expect(src).toMatch(/await import\("\.\.\/\.\.\/builder\/templates"\)/);
});

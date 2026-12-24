// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { cn } from "./utils";

// G7 (refonte UI) : tailwind-merge 2.x ignore les échelles nommées du thème (--spacing-control…) ;
// sans déclaration, `h-control h-9` gardait les deux et l'ordre du CSS décidait en silence.
test.each([
  ["h-control h-9", "h-9"],
  ["h-9 h-control", "h-control"],
  ["h-control h-8", "h-8"],
  ["w-control w-9", "w-9"],
  ["px-control-x px-3", "px-3"],
  ["p-panel p-2", "p-2"],
  ["gap-stack gap-1", "gap-1"],
  // T9 : couche composant et titres
  ["rounded-button rounded-full", "rounded-full"],
  ["rounded-none rounded-card", "rounded-card"],
  ["shadow-card shadow-none", "shadow-none"],
  ["shadow-sm shadow-dialog", "shadow-dialog"],
  ["font-heading font-bold", "font-bold"],
  ["font-display font-heading", "font-display font-heading"], // famille ≠ graisse
  ["tracking-heading tracking-wide", "tracking-wide"],
])("cn(%s) -> %s", (input, out) => {
  expect(cn(input)).toBe(out);
});

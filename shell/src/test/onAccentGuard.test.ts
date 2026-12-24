// SPDX-License-Identifier: Apache-2.0
// Refonte UI, lot 1 / T5 : le texte posé sur l'accent ou le danger lit --gs-on-accent /
// --gs-on-danger, l'anneau de focus lit --gs-focus. `bg-accent text-surface` ne marchait que par
// chance : un look dont la surface est sombre en clair rendrait le libellé illisible.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) walk(f, out);
    else if (/\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f) && !f.endsWith(".d.ts")) out.push(f);
  }
  return out;
}

const lines = walk("src").flatMap((f) =>
  readFileSync(f, "utf8")
    .split("\n")
    .map((l, i) => ({ where: `${f}:${i + 1}`, l })),
);

test("aucun anneau de focus sur --gs-accent : il lit --gs-focus", () => {
  expect(
    lines.filter(({ l }) => /focus-visible:ring-accent\b/.test(l)).map((x) => x.where),
  ).toEqual([]);
});

test("aucun texte en couleur de surface posé sur l'accent ou le danger", () => {
  const onFill = /(^|[\s"`:])bg-(accent|danger)(\s|"|`|$)/;
  expect(
    lines.filter(({ l }) => onFill.test(l) && /\btext-surface\b/.test(l)).map((x) => x.where),
  ).toEqual([]);
});

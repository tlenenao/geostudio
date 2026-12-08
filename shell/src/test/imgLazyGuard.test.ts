// SPDX-License-Identifier: Apache-2.0
// SHELL-22 : toute image d'écran est paresseuse et dimensionnée ; l'impression charge tout.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

const EAGER_OK = new Set(["src/builder/print/PrintOverlays.tsx"]); // impression : tout doit être chargé

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) walk(f, out);
    else if (f.endsWith(".tsx") && !f.endsWith(".test.tsx")) out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

test('chaque <img> d\'écran porte loading="lazy", decoding et des dimensions', () => {
  const bad: string[] = [];
  for (const f of walk("src")) {
    if (EAGER_OK.has(f)) continue;
    for (const m of readFileSync(f, "utf8").matchAll(/<img\b[^>]*>/gs)) {
      const tag = m[0];
      if (
        !/loading="lazy"/.test(tag) ||
        !/decoding="async"/.test(tag) ||
        !/width=/.test(tag) ||
        !/height=/.test(tag)
      )
        bad.push(f);
    }
  }
  expect(bad).toEqual([]);
});

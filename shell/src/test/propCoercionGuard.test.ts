// SPDX-License-Identifier: Apache-2.0
// SHELL-10 : une prop de widget se lit typée (WidgetPropsOf<"x">), pas par coercition. Le nombre
// de `String(props.`/`Number(props.`/`Boolean(props.` par fichier ne peut ni croître ni apparaître.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

const DIR = "src/builder/widgets";
function counts(): Record<string, number> {
  const out: Record<string, number> = {};
  // récursif : le widget formulaire vit dans widgets/form/ (SHELL-16)
  for (const e of readdirSync(DIR, { recursive: true, encoding: "utf8" })) {
    if (!e.endsWith(".tsx") || e.endsWith(".test.tsx")) continue;
    const f = join(DIR, e).replaceAll("\\", "/");
    const n = (readFileSync(f, "utf8").match(/\b(String|Number|Boolean)\(props(\?\.|\.|\[)/g) ?? [])
      .length;
    if (n > 0) out[f] = n;
  }
  return out;
}
const BASELINE: Record<string, number> = JSON.parse(
  readFileSync("src/test/propCoercionBaseline.json", "utf8"),
);

test("aucune coercition de prop nouvelle", () => {
  const grown = Object.entries(counts()).filter(([f, n]) => n > (BASELINE[f] ?? 0));
  expect(grown, "lire la prop typée via WidgetPropsOf<…>").toEqual([]);
});
test("la baseline suit les migrations (cliquet)", () => {
  const now = counts();
  const stale = Object.entries(BASELINE).filter(([f, n]) => (now[f] ?? 0) < n);
  expect(stale, "baseline périmée : abaisser/retirer ces entrées").toEqual([]);
});

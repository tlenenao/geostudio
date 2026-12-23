// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";
import { DOM_MANIFESTS } from "./manifests";
import { DOM_SUBSET } from "./renderDocument";

const CAPS = JSON.parse(
  readFileSync(
    join(__dirname, "../../../../core/app/configs/builtin_widget_capabilities.json"),
    "utf-8",
  ),
) as Record<
  string,
  { label: unknown; capabilities: { effects: unknown }; a11y: Record<string, unknown> }
>;

it("un manifeste embarqué par type du sous-ensemble, égal au fichier de capacités du cœur", () => {
  expect(Object.keys(DOM_MANIFESTS).sort()).toEqual([...DOM_SUBSET].sort());
  for (const [id, m] of Object.entries(DOM_MANIFESTS)) {
    const c = CAPS[id];
    expect(m.label, id).toEqual(c.label);
    expect(m.capabilities.effects, id).toEqual(c.capabilities.effects);
    expect(m.a11y, id).toEqual(c.a11y);
    expect(m.runtime.kind, id).toBe("builtin");
  }
});

// SPDX-License-Identifier: Apache-2.0
// Tests vitest des scripts (exclus de vitest.config.ts, où scripts/** relève de node:test) :
// tout scripts/*.test.mjs qui importe vitest est ramassé ici, les autres passent par node --test (ci.yml).
import { readdirSync, readFileSync } from "node:fs";

const dir = new URL(".", import.meta.url);
const include = readdirSync(dir)
  .filter(
    (f) => f.endsWith(".test.mjs") && /from "vitest"/.test(readFileSync(new URL(f, dir), "utf8")),
  )
  .map((f) => `scripts/${f}`);

export default { test: { include } };

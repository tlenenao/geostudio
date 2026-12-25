// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { afterEach, describe, expect, test, vi } from "vitest";
import { getWidget } from "../registry";
import { registerExampleWidgets } from ".";

afterEach(() => vi.unstubAllEnvs());

test("SHELL-13 : aucun import statique des widgets d'exemple (Lit hors bundle de prod)", () => {
  const src = readFileSync("src/builder/examples/index.ts", "utf8");
  expect(src).not.toMatch(/^import [^;]*counterWidget/m);
});

// L'ordre compte : le registre est global au module, un widget enregistré y reste.
describe("registerExampleWidgets", { shuffle: false }, () => {
  test("les widgets d'exemple ne sont pas enregistrés hors mode mock (P10.06)", async () => {
    vi.stubEnv("VITE_AUTH_MODE", "oidc");
    await registerExampleWidgets();
    expect(getWidget("example.counter")).toBeUndefined();
  });

  test("ils sont enregistrés en mode mock (dev/E2E), une fois la promesse résolue", async () => {
    vi.stubEnv("VITE_AUTH_MODE", "mock");
    await registerExampleWidgets();
    expect(getWidget("example.counter")).toBeDefined();
  });
});

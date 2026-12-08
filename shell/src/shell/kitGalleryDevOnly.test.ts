// SPDX-License-Identifier: Apache-2.0
import type { RouteObject } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  return { Map: MockMap, setWorkerUrl: () => {} };
});

function paths(routes: RouteObject[]): string[] {
  return routes.flatMap((r) => [...(r.path ? [r.path] : []), ...paths(r.children ?? [])]);
}

async function routerPaths(): Promise<string[]> {
  vi.resetModules();
  const { createAppRouter } = await import("./routes");
  return paths(createAppRouter({ initialEntries: ["/"] }).routes);
}

afterEach(() => {
  vi.unstubAllEnvs();
});

test("la galerie du kit existe en développement", async () => {
  vi.stubEnv("DEV", true);
  expect(await routerPaths()).toContain("/internal/kit-gallery");
});

test("la galerie du kit est absente du build de production (UX-10)", async () => {
  vi.stubEnv("DEV", false);
  expect(await routerPaths()).not.toContain("/internal/kit-gallery");
});

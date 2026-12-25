// SPDX-License-Identifier: Apache-2.0
import { expect, test, vi } from "vitest";
import { ANALYSIS_COLLECTION_TIMEOUT_MS, ANALYTICS_TIMEOUT_MS } from "../timeouts";
import { createAnalysisMethods } from "./analysis";

test("le délai client dépasse la borne du cœur, aperçu comme collection", async () => {
  const request = vi.fn().mockResolvedValue({});
  const { runAnalysis } = createAnalysisMethods({ request });
  await runAnalysis("c1", { tool: "buffer", params: {}, output: "ephemeral" });
  expect(request.mock.lastCall?.[3]).toBe(ANALYTICS_TIMEOUT_MS);
  await runAnalysis("c1", { tool: "buffer", params: {}, output: "collection", title: "Z" });
  expect(request.mock.lastCall?.[3]).toBe(ANALYSIS_COLLECTION_TIMEOUT_MS);
});

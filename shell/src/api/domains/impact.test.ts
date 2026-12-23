// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../../test/msw/server";
import { createItemClient } from "../itemClient";

const client = () => createItemClient({ coreUrl: "https://core.test", getToken: () => "tok" });

test("DEPS : getDependencies lit GET /v1/items/{id}/dependencies", async () => {
  server.use(
    http.get("https://core.test/v1/items/a%2F1/dependencies", () =>
      HttpResponse.json({
        target: { type: "item", id: "a/1", title: "App", resourceType: "app" },
        nodes: [],
        edges: [],
        hiddenCount: 0,
        sharingChecked: true,
        renderedDependencies: [],
        truncated: false,
        issues: [],
      }),
    ),
  );
  const report = await client().getDependencies("a/1");
  expect(report.sharingChecked).toBe(true);
});

test("DEPS : applyDependencyFixes poste les identifiants cochés", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/items/a1/dependencies/fixes", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ applied: ["f1"], skipped: [] });
    }),
  );
  const res = await client().applyDependencyFixes("a1", ["f1"]);
  expect(body).toEqual({ fixIds: ["f1"] });
  expect(res.applied).toEqual(["f1"]);
});

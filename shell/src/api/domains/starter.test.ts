// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { expect, test } from "vitest";
import { createItemClient } from "../itemClient";
import { server } from "../../test/msw/server";

const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });

test("loadSample et instantiateTemplate appellent les routes du cœur", async () => {
  const seen: string[] = [];
  server.use(
    http.post("https://core.test/v1/samples/incidents/load", () => {
      seen.push("load");
      return HttpResponse.json({ sampleId: "incidents", collectionId: "c1", mapItemId: "m1" });
    }),
    http.post(
      "https://core.test/v1/templates/application-de-saisie/instances",
      async ({ request }) => {
        seen.push(JSON.stringify(await request.json()));
        return HttpResponse.json({ itemId: "a1", kind: "app" }, { status: 201 });
      },
    ),
  );
  expect((await client.loadSample("incidents")).mapItemId).toBe("m1");
  const created = await client.instantiateTemplate("application-de-saisie", {
    title: "T",
    withSample: true,
  });
  expect(created).toEqual({ itemId: "a1", kind: "app" });
  expect(seen).toEqual(["load", '{"title":"T","withSample":true}']);
});

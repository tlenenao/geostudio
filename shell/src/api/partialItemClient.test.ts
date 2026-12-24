// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { partialItemClient, unsupported } from "./partialItemClient";

const client = partialItemClient(
  {
    invalidateDatasetCache() {},
    featuresUrl: () => "about:blank",
    attachmentFileUrl: () => "about:blank",
    async getAppConfig() {
      return { version: 1, kind: "app" } as never;
    },
  },
  () => "indisponible ici",
);

test("une méthode fournie est appelée", async () => {
  await expect(client.getAppConfig("x")).resolves.toMatchObject({ kind: "app" });
});
test("une méthode requise absente rejette avec le message", async () => {
  await expect(client.listItems({})).rejects.toThrow("indisponible ici");
});
test("une méthode optionnelle absente reste absente (garde `client.x ? … : …`)", () => {
  expect(client.queryDataSourcePage).toBeUndefined();
  expect(client.getAuthToken).toBeUndefined();
});
test("le client n'est jamais un thenable ni un objet piégé pour les outils", async () => {
  await expect(Promise.resolve(client)).resolves.toBe(client);
  expect((client as unknown as Record<string, unknown>).toJSON).toBeUndefined();
  expect((client as unknown as Record<string, unknown>).$$typeof).toBeUndefined();
});

test("unsupported : repli partagé, rejette avec le message fourni", async () => {
  await expect(unsupported(() => "non pris en charge")).rejects.toThrow("non pris en charge");
});

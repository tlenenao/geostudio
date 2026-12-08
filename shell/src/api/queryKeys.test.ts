// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import { qk } from "./queryKeys";

describe("qk", () => {
  it("garde le préfixe littéral historique (le cache ne change pas)", () => {
    expect(qk.items()).toEqual(["items"]);
    expect(qk.items({ page: 2 })).toEqual(["items", { page: 2 }]);
    expect(qk.items(undefined)).toEqual(["items", undefined]);
    expect(qk.item("p1")).toEqual(["item", "p1"]);
    expect(qk.collectionSchema("c")).toEqual(["collection-schema", "c"]);
    expect(qk.collectionSharing()).toEqual(["collection-sharing"]);
    expect(qk.collectionSharing("c")).toEqual(["collection-sharing", "c"]);
    expect(qk.dataset("d")).toEqual(["dataset", "d"]);
    expect(qk.dependencies()).toEqual(["dependencies"]);
    expect(qk.dependencies("i")).toEqual(["dependencies", "i"]);
    expect(qk.map("m")).toEqual(["map", "m"]);
    expect(qk.notifications()).toEqual(["notifications"]);
    expect(qk.notifications("unread-count")).toEqual(["notifications", "unread-count"]);
  });
});

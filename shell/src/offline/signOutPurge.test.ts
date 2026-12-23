// SPDX-License-Identifier: Apache-2.0
// ADR 0038 option 3 : purge locale à la déconnexion (jsdom pour localStorage).
import "fake-indexeddb/auto";
import { afterEach, expect, test, vi } from "vitest";
import { closeDb } from "./db";
import { enqueue, listEntries, updateEntry } from "./outbox";
import { purgeOfflineOnSignOut } from "./useOutbox";

const payload = { properties: {}, geometry: null };

afterEach(async () => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  localStorage.clear();
  await closeDb();
});

test("oublie le dernier propriétaire et purge sa file entièrement envoyée", async () => {
  const owner = "t1:alice";
  localStorage.setItem("gs-collect-owner", owner);
  const id = crypto.randomUUID();
  await enqueue(owner, { opId: id, collectionId: "c", payload });
  await updateEntry(owner, id, { state: "sent" });
  await purgeOfflineOnSignOut();
  expect(localStorage.getItem("gs-collect-owner")).toBeNull();
  expect(await listEntries(owner)).toEqual([]);
});

test("une base IndexedDB qui ne répond pas ne bloque pas la déconnexion", async () => {
  vi.useFakeTimers();
  const outbox = await import("./outbox");
  vi.spyOn(outbox, "purgeOnSignOut").mockReturnValue(new Promise(() => {}));
  localStorage.setItem("gs-collect-owner", "t1:bob");
  const done = vi.fn();
  void purgeOfflineOnSignOut().then(done);
  await vi.advanceTimersByTimeAsync(2000);
  expect(done).toHaveBeenCalled();
});

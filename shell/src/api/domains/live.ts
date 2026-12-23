// SPDX-License-Identifier: Apache-2.0
// Z07 / ADR 0026 : collections en direct. Le cœur ne pousse que des versions, jamais de données :
// le shell relit ses requêtes habituelles (droits, filtres) quand une version change.
import type { ItemClient } from "../types";
import { ensureOk, type ItemClientBase } from "../base";
import { readSse } from "../sse";

type LiveMethods = Required<Pick<ItemClient, "subscribeCollectionVersions">>;

export function createLiveMethods(base: ItemClientBase): LiveMethods {
  return {
    async subscribeCollectionVersions(collectionIds, onVersions, signal) {
      const query = new URLSearchParams(collectionIds.map((id) => ["ids", id]));
      const res = await base.authFetch(
        `${base.coreUrl}/live/collections?${query.toString()}`,
        { signal, headers: { Accept: "text/event-stream" } },
        70_000,
      );
      await ensureOk(res);
      await readSse(res, ({ event, data }) => {
        if (event === "changes")
          onVersions((JSON.parse(data) as { versions: Record<string, string | null> }).versions);
      });
    },
  };
}

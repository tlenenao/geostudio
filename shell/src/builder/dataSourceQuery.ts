// SPDX-License-Identifier: Apache-2.0
import type { QueryClient } from "@tanstack/react-query";
import type { DataSource } from "../api/types";

/** Dernière réponse en cache, toutes requêtes confondues, sous un préfixe de clé. */
export function lastDataOf(qc: QueryClient, prefix: readonly unknown[]) {
  let best: { at: number; data: unknown } | undefined;
  for (const q of qc.getQueryCache().findAll({ queryKey: prefix })) {
    if (q.state.data !== undefined && (!best || q.state.dataUpdatedAt > best.at))
      best = { at: q.state.dataUpdatedAt, data: q.state.data };
  }
  return best?.data as never;
}

const LIVE_FALLBACK_MS = 60_000;

/** AUD-131 (D7) : intervalle de rafraîchissement planifié d'une source (borné à 5 s), partagé
 * par la source et ses requêtes dérivées (page serveur du tableau, agrégat exact — revue I2).
 * Source en direct (Z07) : sondage lent de repli si le flux est coupé (proxy, plafond). */
export function refreshIntervalMs(source: DataSource | undefined): number | false {
  if (source?.refreshSeconds) return Math.max(5, source.refreshSeconds) * 1000;
  return source?.live ? LIVE_FALLBACK_MS : false;
}

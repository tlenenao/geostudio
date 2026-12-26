// SPDX-License-Identifier: Apache-2.0
import { useQuery } from "@tanstack/react-query";
import { qk } from "../../api/queryKeys";
import type { DataSource } from "../../api/types";
import { refreshIntervalMs } from "../dataSourceQuery";

/** REV-603 : date des données d'une carte. Ne se relit que sur invalidation (écriture, événement
 *  en direct) ou au rythme de rafraîchissement de la source ; la carte recharge alors ses sources. */
export function useMapDataVersion(sourceId: string, source?: DataSource): number {
  return useQuery({
    queryKey: qk.mapDataVersion(sourceId),
    queryFn: () => Date.now(),
    initialData: 0,
    staleTime: Infinity,
    refetchInterval: refreshIntervalMs(source),
  }).data;
}

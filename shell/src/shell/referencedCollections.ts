// SPDX-License-Identifier: Apache-2.0
import { useQueries } from "@tanstack/react-query";
import { useAppConfig, useMapConfig } from "../api/hooks";
import { useItemClient } from "../api/ItemClientProvider";
import type { Item, MapConfig } from "../api/types";
import { mapItemIdsOf } from "../builder/widgets/mapWidgetConfig";
import { qk } from "../api/queryKeys";

const APP_KINDS = new Set(["app", "dashboard", "site"]);

function collectionIdsOfMap(map: MapConfig | undefined, ids: Set<string>) {
  for (const layer of map?.layers ?? []) {
    if (layer.kind === "vector" && layer.collectionId) ids.add(layer.collectionId);
  }
}

/** Ids des items carte référencés par les widgets carte d'une app/dashboard/site (D13). */
export function useReferencedMapIds(item: Item, enabled = true): string[] {
  const app = useAppConfig(item.pk, { enabled: enabled && APP_KINDS.has(item.resourceType) });
  return mapItemIdsOf(app.data);
}

/** Identifiants des collections que la config d'une carte/app/dashboard/site lit
 *  (couches vectorielles de carte, y compris celles des cartes référencées par un
 *  widget, sources `features` d'app). Les sources passant par un dataset
 *  (`datasetId`) sont des items à part, hors de ce calcul. Sert aux avertissements
 *  de partage/publication (j13-008, j03-012) : partager ou publier la config ne
 *  partage pas les données qu'elle lit. */
export function useReferencedCollectionIds(item: Item, enabled = true): string[] {
  const client = useItemClient();
  const isMap = item.resourceType === "map";
  const isApp = APP_KINDS.has(item.resourceType);
  const map = useMapConfig(item.pk, { enabled: enabled && isMap });
  const app = useAppConfig(item.pk, { enabled: enabled && isApp });
  // Clé `["map", pk]` = cache du widget carte (cf. AppRuntimePage).
  const referencedMaps = useQueries({
    queries: mapItemIdsOf(app.data).map((pk) => ({
      queryKey: qk.map(pk),
      queryFn: () => client.getMapConfig(pk),
      enabled,
    })),
  });
  const ids = new Set<string>();
  collectionIdsOfMap(map.data, ids);
  referencedMaps.forEach((q) => collectionIdsOfMap(q.data, ids));
  for (const ds of app.data?.dataSources ?? []) {
    if (ds.type !== "static" && !ds.datasetId && ds.layer) ids.add(ds.layer);
    if (ds.analysis?.otherCollectionId) ids.add(ds.analysis.otherCollectionId);
  }
  return [...ids];
}

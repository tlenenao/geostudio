// SPDX-License-Identifier: Apache-2.0
import { CONFIG_SCHEMA_VERSION } from "../configSchemaVersion";
import type {
  FeatureLayerSource,
  InstanceInfo,
  Item,
  ItemClient,
  LayerSource,
  MapConfig,
  MapIconOut,
  MapTimePlayerConfig,
  PrintLayoutConfig,
  QgisProjectImport,
  TenantBasemapOut,
} from "../types";
import type { ItemClientBase } from "../base";
import { toFrontLayer, type RawMapLayer } from "../mapLayerMapping";
import { ensureOk, parseErrorResponse, requestBlob } from "../base";
import { ifMatchHeader } from "../ifMatch";
import { ApiError } from "../ApiError";
import { ANALYTICS_TIMEOUT_MS } from "../timeouts";
import { defaultBasemapStyle } from "../../map/basemaps";
import { OWNER_PERMISSIONS } from "../../auth/permissions";

type LayersMethods = Pick<
  ItemClient,
  | "createMapItem"
  | "getMapConfig"
  | "saveMapConfig"
  | "listLayerSources"
  | "listFeatureLayers"
  | "sampleCollectionField"
  | "uploadMapIcon"
  | "listMapIcons"
  | "listTenantBasemaps"
  | "deleteMapIcon"
  | "fetchMapIconBlob"
  | "importSldPaint"
  | "exportMapGpkg"
  | "importQgisProject"
>;

export function createLayersMethods(base: ItemClientBase): LayersMethods {
  const {
    request,
    coreUrl,
    authFetch,
    fetchCoreCollections,
    fetchExternalRasterSources,
    fetchHostedTileset3dSources,
  } = base;
  return {
    async createMapItem(input: { title: string; owner: string }): Promise<Item> {
      // AUD-122 : le fond par défaut suit la capacité de l'instance (fond vierge si coupée).
      const info = await request<InstanceInfo>("GET", "/instance").catch(() => null);
      const map: MapConfig = {
        basemap: { style: defaultBasemapStyle(info?.externalBasemapsEnabled !== false) },
        view: { center: [2.4, 46.6], zoom: 5 },
        layers: [],
      };
      const config = { schemaVersion: CONFIG_SCHEMA_VERSION, kind: "map", map };
      const data = await request<{ id: string | number; kind: string; itemId: string | null }>(
        "POST",
        `/configs`,
        { title: input.title, config },
      );
      if (!data.itemId) throw new Error("createMapItem: core returned no itemId");
      return {
        pk: String(data.itemId),
        resourceType: "map",
        title: input.title,
        abstract: "",
        owner: input.owner,
        thumbnailUrl: null,
        date: "",
        configId: String(data.id),
        isPublished: false,
        license: "",
        language: "fr",
        // On vient de créer cet objet : on en est le propriétaire.
        permissions: OWNER_PERMISSIONS,
      };
    },

    async getMapConfig(pk: string): Promise<MapConfig> {
      // ConfigRead nests the builder config under "config"; the map is config.map,
      // printLayout is a sibling top-level field (core/app/configs/schemas.py::BuilderConfig).
      const data = await request<{
        version?: number;
        config?: {
          map?: {
            basemap: { style: string };
            view: {
              center: [number, number];
              zoom: number;
              pitch?: number | null;
              bearing?: number | null;
            };
            layers: RawMapLayer[];
            terrain?: {
              tilesUrl: string;
              encoding: "terrarium";
              exaggeration?: number | null;
            } | null;
            timePlayer?: MapTimePlayerConfig | null;
          } | null;
          printLayout?: PrintLayoutConfig | null;
        };
      }>("GET", `/configs/by-item/${pk}`);
      const map = data.config?.map;
      if (!map) throw new Error("getMapConfig: config has no map payload");
      return {
        basemap: map.basemap,
        view: {
          center: map.view.center,
          zoom: map.view.zoom,
          ...(map.view.pitch != null ? { pitch: map.view.pitch } : {}),
          ...(map.view.bearing != null ? { bearing: map.view.bearing } : {}),
        },
        layers: (map.layers ?? []).map(toFrontLayer),
        printLayout: data.config?.printLayout ?? null,
        baseVersion: data.version,
        ...(map.timePlayer ? { timePlayer: map.timePlayer } : {}),
        terrain: map.terrain
          ? {
              tilesUrl: map.terrain.tilesUrl,
              encoding: map.terrain.encoding,
              ...(map.terrain.exaggeration != null
                ? { exaggeration: map.terrain.exaggeration }
                : {}),
            }
          : null,
      };
    },

    async saveMapConfig(pk: string, config: MapConfig): Promise<number | undefined> {
      const { printLayout, baseVersion, ...map } = config;
      const saved = await request<{ version?: number }>(
        "PUT",
        `/configs/by-item/${pk}`,
        {
          schemaVersion: CONFIG_SCHEMA_VERSION,
          kind: "map",
          map,
          printLayout: printLayout ?? null,
        },
        undefined,
        ifMatchHeader(baseVersion),
      );
      return saved?.version;
    },

    async listLayerSources(params?: { q?: string }): Promise<LayerSource[]> {
      const results = await Promise.allSettled([
        fetchCoreCollections(params?.q),
        fetchExternalRasterSources(params?.q),
        fetchHostedTileset3dSources(params?.q),
      ]);
      const fulfilled = results.filter(
        (r): r is PromiseFulfilledResult<LayerSource[]> => r.status === "fulfilled",
      );
      if (fulfilled.length === 0) {
        throw new Error("listLayerSources: all layer services failed");
      }
      return fulfilled.flatMap((r) => r.value);
    },

    async listFeatureLayers(params: { q?: string } = {}): Promise<FeatureLayerSource[]> {
      const query = params.q ? `?q=${encodeURIComponent(params.q)}` : "";
      const res = await authFetch(`${coreUrl}/harvest/feature-layers${query}`);
      await ensureOk(res);
      const data = (await res.json()) as { layers?: FeatureLayerSource[] };
      return data.layers ?? [];
    },

    async sampleCollectionField(
      collectionId: string,
      field: string,
      limit: number,
    ): Promise<number[]> {
      const data = await request<{ categoryKey: string | string[]; rows: { value: number }[] }>(
        "POST",
        `/collections/${collectionId}/aggregate`,
        { field, sample: limit },
        ANALYTICS_TIMEOUT_MS,
      );
      return data.rows.map((r) => Number(r.value));
    },

    async uploadMapIcon(file: File, title: string, category: string) {
      // Multipart, patron copié de uploadThumbnail : `request()` sérialise en
      // JSON, donc fetch direct. On ne pose PAS Content-Type à la main — la
      // plateforme ajoute le boundary.
      const form = new FormData();
      form.append("file", file);
      form.append("title", title);
      form.append("category", category);
      const res = await authFetch(`${coreUrl}/map-icons`, {
        method: "POST",
        body: form,
      });
      if (!res.ok) {
        // Le cœur répond en RFC 7807 avec un membre `errors` de premier
        // niveau quand un SVG est refusé : on le promeut en `detail` pour que
        // l'auteur voie POURQUOI, au lieu d'un code nu.
        const e = await parseErrorResponse(res);
        throw new ApiError(e.status, {
          title: e.title,
          detail: e.errors?.[0]?.message ?? e.detail,
          retryAfter: e.retryAfter,
          errors: e.errors,
          code: e.code,
          problemType: e.problemType,
          quota: e.quota,
        });
      }
      return (await res.json()) as MapIconOut;
    },

    async listMapIcons() {
      return request<MapIconOut[]>("GET", "/map-icons");
    },

    async listTenantBasemaps() {
      return request<TenantBasemapOut[]>("GET", "/basemaps");
    },

    async deleteMapIcon(iconId: string) {
      await request<void>("DELETE", `/map-icons/${encodeURIComponent(iconId)}`);
    },

    importSldPaint: (sld: string, geometryKind: "point" | "line" | "polygon") =>
      request<{ paint: Record<string, unknown>; skipped: string[] }>("POST", "/styles/sld/import", {
        sld,
        geometryKind,
      }),
    exportMapGpkg: (itemId: string) =>
      requestBlob(
        coreUrl,
        base.getToken,
        "GET",
        `/maps/${encodeURIComponent(itemId)}/export/gpkg`,
        undefined,
        undefined,
        base.renewToken,
      ),
    importQgisProject: (qgs: string) =>
      request<QgisProjectImport>("POST", "/styles/qgs/import", { qgs }),
    async fetchMapIconBlob(iconId: string) {
      // `request()` fait toujours res.json() : cette route renvoie des
      // octets, donc fetch direct, avec le même en-tête d'autorisation.
      const res = await authFetch(`${coreUrl}/map-icons/${encodeURIComponent(iconId)}/file`);
      await ensureOk(res);
      return res.blob();
    },
  };
}

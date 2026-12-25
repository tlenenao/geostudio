// SPDX-License-Identifier: Apache-2.0
import { CONFIG_SCHEMA_VERSION } from "../configSchemaVersion";
import { getTimeZone } from "../../lib/format";
import { ifMatchHeader } from "../ifMatch";
import type {
  AnalysisRequest,
  CollectionProfile,
  CollectionSchema,
  CreateDatasetInput,
  DataRecord,
  LakeFreshness,
  DataSource,
  DatasetConfig,
  Item,
  ItemClient,
} from "../types";
import type { ItemClientBase } from "../base";
import { ANALYTICS_TIMEOUT_MS } from "../timeouts";
import { requestBlob, type ExportedFile, type ExportJobHandler } from "../base";
import { OWNER_PERMISSIONS } from "../../auth/permissions";
import { applyDatasetFilters, resolveDatasetQuery } from "../../lib/datasetMetrics";
import { normalizeWgs84Bbox } from "../../lib/geometryBbox";

// Statistics config keys carried in DataSource.query; excluded from the fetch
// URL (they configure aggregation, not the feature request).
type StatTerm = { field?: string; agg: string; p?: number };
type StatMeasure = StatTerm & {
  label?: string;
  metric?: string;
  numerator?: StatTerm;
  denominator?: StatTerm;
};

// Construit le corps JSON de POST /collections/{id}/aggregate depuis
// DataSource.query (SP-11b) — même vocabulaire que l'agrégation client
// supprimée par cette migration (groupBy/split/agg/field/measures), plus
// toute autre clé de query non reconnue traitée comme un filtre attributaire
// (même convention que buildFeaturesUrl pour une source "features").
export const STAT_KEYS: ReadonlySet<string> = new Set([
  "groupBy",
  "split",
  "agg",
  "field",
  "measures",
  "bbox",
  "bucket",
  "bins",
  "sample",
  "p",
  "dimensions",
]);

function parseBboxQueryValue(
  query: Record<string, unknown>,
): [number, number, number, number] | undefined {
  const value = query.bbox;
  if (typeof value !== "string" || !value) return undefined;
  const parts = value.split(",").map(Number);
  if (parts.length !== 4 || parts.some((n) => !Number.isFinite(n))) return undefined;
  // `bbox-crs` (projeté) : coordonnées hors degrés, transmises telles quelles.
  if (query["bbox-crs"]) return parts as [number, number, number, number];
  // I1 : point unique (page, total, agrégat exact, export, ArcGIS) — jamais de bbox hors
  // bornes WGS84 envoyé au cœur (400 sur /items), cf. normalizeWgs84Bbox.
  return normalizeWgs84Bbox(parts as [number, number, number, number]) ?? undefined;
}

// Pagination, tri et format : sans effet sur l'entrée d'une analyse. `bbox-crs` n'y est pas : le
// cœur le refuse, ce qui vaut mieux qu'une emprise ignorée en silence.
const NOT_FILTERS = new Set(["limit", "offset", "sortby", "cursor", "f", "format"]);

/** Requête effective d'une source `features` → champs de filtre de POST /collections/{id}/analysis. */
export function analysisFiltersOf(
  query: Record<string, unknown>,
): Pick<AnalysisRequest, "filters" | "bbox" | "geomIntersects"> {
  const { filters, bbox, geomIntersects } = buildAggregateBody(
    Object.fromEntries(Object.entries(query).filter(([k]) => !NOT_FILTERS.has(k))),
  );
  return { filters, bbox, geomIntersects } as Pick<
    AnalysisRequest,
    "filters" | "bbox" | "geomIntersects"
  >;
}

function buildAggregateBody(query: Record<string, unknown>): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  if (Array.isArray(query.groupBy)) body.groupBy = query.groupBy.map(String);
  else if (query.groupBy) body.groupBy = String(query.groupBy);
  if (query.split) body.split = String(query.split);
  if (query.agg) body.agg = String(query.agg);
  if (query.field) body.field = String(query.field);
  if (query.bucket) {
    body.bucket = String(query.bucket);
    body.timeZone = getTimeZone(); // AUD-115 : jours/semaines/mois au fuseau d'affichage
  }
  if (query.bins) body.bins = Number(query.bins);
  if (query.sample) body.sample = Number(query.sample);
  if (query.p !== undefined && query.p !== null) body.p = Number(query.p);
  if (Array.isArray(query.measures) && query.measures.length) {
    body.measures = (query.measures as StatMeasure[]).map((m) => ({
      field: m.field || undefined,
      agg: m.agg,
      label: m.label || undefined,
      p: m.p !== undefined ? m.p : undefined,
      numerator: m.numerator, // DATA-13 : agg "ratio"
      denominator: m.denominator,
    }));
  }
  const bbox = parseBboxQueryValue(query);
  if (bbox) body.bbox = bbox;
  if (query.geomIntersects && typeof query.geomIntersects === "object") {
    body.geomIntersects = query.geomIntersects;
  }
  const filters: Record<string, string> = {};
  for (const [k, v] of Object.entries(query)) {
    if (STAT_KEYS.has(k)) continue;
    if (v === null || v === undefined || v === "") continue;
    if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") {
      filters[k] = String(v);
    }
  }
  if (Object.keys(filters).length) body.filters = filters;
  return body;
}

// Multi-field groupBy responses carry no single categorical key — this joins
// the group columns' values into a stable per-row id (single-field case
// unchanged: same as `String(row[categoryKey])` today).
function statRowId(row: Record<string, unknown>, categoryKey: string | string[]): string {
  if (Array.isArray(categoryKey)) return categoryKey.map((k) => String(row[k] ?? "")).join("|");
  return String(row[categoryKey] ?? "");
}

function _queryParams(query: Record<string, unknown>): string {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query).sort(([a], [b]) => a.localeCompare(b))) {
    if (STAT_KEYS.has(k)) continue;
    if (v === null || v === undefined || v === "") continue;
    if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") {
      params.set(k, String(v));
    }
  }
  // DATA-06 : `bbox` (emprise, cross-filter spatial) est dans STAT_KEYS pour l'agrégat
  // (corps JSON) — il doit AUSSI filtrer les lectures GET (/items, ArcGIS, export/items),
  // sinon la page, l'export et le total ignorent l'emprise que l'agrégat applique.
  const bbox = parseBboxQueryValue(query);
  if (bbox) params.set("bbox", bbox.join(","));
  params.sort();
  return params.toString();
}

function buildFeaturesUrl(coreUrl: string, source: DataSource): string {
  const base = `${coreUrl}/collections/${source.layer}/items`;
  const qs = _queryParams(source.query);
  return qs ? `${base}?${qs}` : base;
}

function buildArcgisItemsUrl(
  coreUrl: string,
  datasetItemId: string,
  query: Record<string, unknown>,
): string {
  const base = `${coreUrl}/datasets/${datasetItemId}/arcgis/items`;
  const qs = _queryParams(query);
  return qs ? `${base}?${qs}` : base;
}

type DatasetsMethods = Pick<
  ItemClient,
  | "createDatasetItem"
  | "getDatasetConfig"
  | "saveDatasetConfig"
  | "queryDataSource"
  | "queryDataSourcePage"
  | "sampleDataSourceField"
  | "invalidateDatasetCache"
  | "featuresUrl"
  | "exportDataSource"
  | "getCollectionSchema"
  | "getCollectionProfile"
>;

export function createDatasetsMethods(base: ItemClientBase): DatasetsMethods {
  const {
    request,
    coreUrl,
    getToken,
    renewToken,
    resolveDataset,
    datasetCache,
    invalidateDatasetCache,
    fetchGeoJsonFeatures,
    fetchGeoJsonPage,
  } = base;
  // P29.05 : une seule logique de lecture ; `total` = numberMatched du cœur.
  async function queryPage(source: DataSource): Promise<{
    records: DataRecord[];
    total: number | null;
    lake?: LakeFreshness;
    totalIsLowerBound?: boolean;
  }> {
    const asPage = (records: DataRecord[]) => ({ records, total: null });
    const cachedDataset = source.datasetId ? await resolveDataset(source.datasetId) : null;
    // DATA-13 : le filtre du dataset s'applique partout où ses métriques le font.
    const query = applyDatasetFilters(source.query, cachedDataset?.filters);
    if (cachedDataset?.source === "arcgis" && source.datasetId) {
      if (source.type === "statistics") {
        const body = buildAggregateBody(resolveDatasetQuery(query, cachedDataset));
        const data = await request<{
          categoryKey: string | string[];
          rows: Record<string, unknown>[];
        }>("POST", `/datasets/${source.datasetId}/arcgis/aggregate`, body);
        return asPage(
          data.rows.map((row) => ({
            id: statRowId(row, data.categoryKey),
            properties: row,
          })),
        );
      }
      return asPage(
        await fetchGeoJsonFeatures(buildArcgisItemsUrl(coreUrl, source.datasetId, query)),
      );
    }
    const resolved = source.datasetId
      ? { ...source, query, layer: cachedDataset?.collectionId ?? source.layer }
      : source;
    if (resolved.type === "analysis") throw new Error("analysis sources have no page of their own");
    if (resolved.type === "static") {
      return asPage((resolved.query.records as DataRecord[] | undefined) ?? []);
    }
    if (resolved.type === "statistics") {
      const body = buildAggregateBody(resolveDatasetQuery(resolved.query, cachedDataset));
      const data = await request<{
        categoryKey: string | string[];
        rows: Record<string, unknown>[];
        asOf?: string | null;
        pending?: boolean;
      }>("POST", `/collections/${resolved.layer}/aggregate`, body, ANALYTICS_TIMEOUT_MS);
      // AUD-061 : le retard du lac (réplication CDC) remonte jusqu'au widget.
      return {
        ...asPage(
          data.rows.map((row) => ({ id: statRowId(row, data.categoryKey), properties: row })),
        ),
        lake: { asOf: data.asOf ?? null, pending: data.pending ?? false },
      };
    }
    return fetchGeoJsonPage(buildFeaturesUrl(coreUrl, resolved));
  }

  return {
    async createDatasetItem(input: CreateDatasetInput): Promise<Item> {
      const dataset: DatasetConfig =
        input.source === "arcgis"
          ? { source: "arcgis", arcgisItemId: input.arcgisItemId, columns: {} }
          : { source: "collection", collectionId: input.collectionId, columns: {} };
      const config = { schemaVersion: CONFIG_SCHEMA_VERSION, kind: "dataset", dataset };
      const data = await request<{ id: string | number; kind: string; itemId: string | null }>(
        "POST",
        `/configs`,
        { title: input.title, config },
      );
      if (!data.itemId) throw new Error("createDatasetItem: core returned no itemId");
      datasetCache.set(String(data.itemId), {
        source: dataset.source,
        collectionId: dataset.source === "collection" ? dataset.collectionId : null,
        arcgisItemId: dataset.source === "arcgis" ? dataset.arcgisItemId : null,
        columns: {},
        timeField: null,
        reactsToExtent: false,
        crossFilterLinks: [],
        metrics: {},
        dimensions: {},
        filters: {},
        sourcePipelineId: null,
      });
      return {
        pk: String(data.itemId),
        resourceType: "dataset",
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

    async getDatasetConfig(pk: string): Promise<DatasetConfig> {
      const resolved = await resolveDataset(pk);
      if (resolved.source === "arcgis" && resolved.arcgisItemId) {
        return {
          source: "arcgis",
          arcgisItemId: resolved.arcgisItemId,
          columns: resolved.columns,
          timeField: resolved.timeField,
          reactsToExtent: resolved.reactsToExtent,
          crossFilterLinks: resolved.crossFilterLinks,
          metrics: resolved.metrics,
          dimensions: resolved.dimensions,
          filters: resolved.filters,
          sourcePipelineId: resolved.sourcePipelineId ?? null,
          baseVersion: resolved.version,
        };
      }
      return {
        source: "collection",
        collectionId: resolved.collectionId ?? "",
        columns: resolved.columns,
        timeField: resolved.timeField,
        reactsToExtent: resolved.reactsToExtent,
        crossFilterLinks: resolved.crossFilterLinks,
        metrics: resolved.metrics,
        dimensions: resolved.dimensions,
        filters: resolved.filters,
        sourcePipelineId: resolved.sourcePipelineId ?? null,
        baseVersion: resolved.version,
      };
    },

    async saveDatasetConfig(pk: string, config: DatasetConfig): Promise<number | undefined> {
      const { baseVersion, ...dataset } = config;
      const saved = await request<{ version?: number }>(
        "PUT",
        `/configs/by-item/${pk}`,
        { schemaVersion: CONFIG_SCHEMA_VERSION, kind: "dataset", dataset },
        undefined,
        ifMatchHeader(baseVersion),
      );
      datasetCache.set(pk, {
        source: config.source,
        collectionId: config.source === "collection" ? config.collectionId : null,
        arcgisItemId: config.source === "arcgis" ? config.arcgisItemId : null,
        columns: config.columns,
        timeField: config.timeField ?? null,
        reactsToExtent: config.reactsToExtent ?? false,
        crossFilterLinks: config.crossFilterLinks ?? [],
        metrics: config.metrics ?? {},
        dimensions: config.dimensions ?? {},
        filters: config.filters ?? {},
        sourcePipelineId: config.sourcePipelineId ?? null,
        version: saved?.version,
      });
      return saved?.version;
    },

    featuresUrl(source: DataSource): string {
      if (source.datasetId) {
        const cached = datasetCache.get(source.datasetId);
        const query = applyDatasetFilters(source.query, cached?.filters); // DATA-13
        if (cached?.source === "arcgis") {
          return buildArcgisItemsUrl(coreUrl, source.datasetId, query);
        }
        return buildFeaturesUrl(coreUrl, {
          ...source,
          query,
          layer: cached?.collectionId ?? source.layer,
        });
      }
      return buildFeaturesUrl(coreUrl, source);
    },

    async queryDataSource(source: DataSource): Promise<DataRecord[]> {
      return (await queryPage(source)).records;
    },

    queryDataSourcePage: queryPage,

    invalidateDatasetCache(pk?: string): void {
      invalidateDatasetCache(pk);
    },

    async sampleDataSourceField(
      source: { layer: string; datasetId?: string },
      field: string,
      limit: number,
    ): Promise<number[]> {
      const resolved = source.datasetId ? await resolveDataset(source.datasetId) : null;
      const collectionId = resolved?.collectionId ?? source.layer;
      const filters = resolved?.filters ?? {}; // DATA-13
      const data = await request<{ categoryKey: string | string[]; rows: { value: number }[] }>(
        "POST",
        `/collections/${collectionId}/aggregate`,
        Object.keys(filters).length ? { field, sample: limit, filters } : { field, sample: limit },
        ANALYTICS_TIMEOUT_MS,
      );
      return data.rows.map((r) => Number(r.value));
    },

    async exportDataSource(
      source: DataSource,
      format: string,
      signal?: AbortSignal,
      onJob?: ExportJobHandler,
    ): Promise<ExportedFile> {
      const cachedDataset = source.datasetId ? await resolveDataset(source.datasetId) : null;
      const isArcgis = cachedDataset?.source === "arcgis" && Boolean(source.datasetId);
      const query = applyDatasetFilters(source.query, cachedDataset?.filters); // DATA-13
      if (source.type === "statistics") {
        // Métriques nommées résolues aussi à l'export (jumelle de queryPage, REV-119).
        const body = buildAggregateBody(resolveDatasetQuery(query, cachedDataset));
        const path = isArcgis
          ? `/datasets/${source.datasetId}/arcgis/export?format=${format}`
          : `/collections/${cachedDataset?.collectionId ?? source.layer}/export?format=${format}`;
        return requestBlob(
          coreUrl,
          getToken,
          "POST",
          path,
          body,
          undefined,
          renewToken,
          signal,
          onJob,
        );
      }
      const resolved = source.datasetId
        ? { ...source, query, layer: cachedDataset?.collectionId ?? source.layer }
        : source;
      const qs = _queryParams(resolved.query);
      const suffix = qs ? `&${qs}` : "";
      const path = isArcgis
        ? `/datasets/${source.datasetId}/arcgis/export/items?format=${format}${suffix}`
        : `/collections/${resolved.layer}/export/items?format=${format}${suffix}`;
      return requestBlob(
        coreUrl,
        getToken,
        "GET",
        path,
        undefined,
        undefined,
        renewToken,
        signal,
        onJob,
      );
    },

    async getCollectionSchema(collectionId: string): Promise<CollectionSchema> {
      return request<CollectionSchema>("GET", `/collections/${collectionId}/schema`);
    },

    async getCollectionProfile(collectionId: string): Promise<CollectionProfile> {
      return request<CollectionProfile>(
        "GET",
        `/collections/${collectionId}/profile`,
        undefined,
        ANALYTICS_TIMEOUT_MS,
      );
    },
  };
}

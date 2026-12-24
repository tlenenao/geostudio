// SPDX-License-Identifier: Apache-2.0
// Catalogue d'items : types de ressource, pages, facettes, métadonnées, impact et dépendances.
import type { ItemPermissions } from "../../auth/permissions";
import type { components } from "../generated/core-schema";

export type ResourceType =
  | "app"
  | "dashboard"
  | "map"
  | "site"
  | "dataset"
  | "external"
  | "bookmark"
  | "pipeline"
  | "alert"
  | "report"
  | "tileset3d"
  | "terrain3d"
  | "raster";

// "apps" = app + dashboard + site (UX-09), résolu en liste de kinds par listItems.
export type ResourceTypeFilter = ResourceType | "apps";

export type RasterInfo = {
  itemId: string;
  srid: number;
  bounds: [number, number, number, number];
  width: number;
  height: number;
  dtype: string;
  nodata: number | null;
  bands: {
    index: number;
    min: number | null;
    max: number | null;
    mean: number | null;
    std: number | null;
  }[];
};

export type CreateKind = "app" | "dashboard" | "site";

/** Cible d'une vue d'impact (ARC4-F15). */
export type ImpactTarget = { type: "item" | "collection"; id: string };

export type ImpactDependent = components["schemas"]["DependentRead"];

export type Impact = components["schemas"]["ImpactRead"];

/** AUD-086 : miroir de `LineageRead` (core/app/lineage/routes.py). */
export type LineageNode = components["schemas"]["LineageNodeRead"];

export type Lineage = components["schemas"]["LineageRead"];

/** DEPS (v0.6-M, D13b) : miroir de `DependencyReportRead` (core/app/lineage/routes.py). */
export type DependencyAudience = components["schemas"]["AudienceRead"];

export type DependencyFix = components["schemas"]["FixRead"];

export type DependencyIssue = components["schemas"]["IssueRead"];

export type DependencyReport = Lineage & {
  sharingChecked: boolean;
  /** Dépendances de rendu atteintes : les seules dont l'audience est contrôlée par le cœur. */
  renderedDependencies: ImpactTarget[];
  /** Analyse arrêtée à la profondeur 5 : à ne jamais confondre avec une référence indisponible. */
  truncated: boolean;
  issues: DependencyIssue[];
};

export type DependencyFixResult = {
  applied: string[];
  skipped: { fixId: string; reason: string }[];
};

export type Item = {
  pk: string;
  resourceType: ResourceType;
  title: string;
  abstract: string;
  owner: string;
  thumbnailUrl: string | null;
  date: string;
  // SP-42 F-shell-api-07 : `date` reste `created_at` (rétrocompatibilité) ;
  // `updatedAt` est le champ à lire pour un « Modifié » qui change
  // réellement après une édition (core/app/items/repository.py::_to_read).
  updatedAt?: string;
  configId: string | null;
  isPublished: boolean;
  slug?: string | null;
  keywords?: string[];
  license: string;
  language: string;
  // ARC-05 : statut de contenu et catégories (optionnels : absents des items
  // construits localement, "none"/[] côté cœur).
  contentStatus?: ContentStatus;
  categories?: string[];
  // D18 : emprise spatiale de l'item (SP-55), consommée par l'auto-cadrage
  // de l'éditeur de carte autonome (MapEditorPage) — cf. `fitBounds`.
  bbox?: [number, number, number, number] | null;
  permissions: ItemPermissions;
};

export type ContentStatus = "none" | "authoritative" | "deprecated";

export type ItemPage = {
  items: Item[];
  total: number;
  page: number;
  pageSize: number;
};

export type LicenseCatalogEntry = components["schemas"]["LicenseCatalogEntry"];

export type FrequencyCatalogEntry = components["schemas"]["FrequencyCatalogEntry"];

export type LanguageCatalogEntry = components["schemas"]["LanguageCatalogEntry"];

export type MetadataCatalog = {
  licenses: LicenseCatalogEntry[];
  frequencies: FrequencyCatalogEntry[];
  languages: LanguageCatalogEntry[];
  inspireThemes?: { id: string; label: string; uri: string }[];
};

export type ItemScope = "all" | "mine" | "shared" | "public";

export type ItemSort =
  "relevance" | "date_desc" | "date_asc" | "updated_desc" | "title_asc" | "title_desc";

export type ListItemsParams = {
  q?: string;
  type?: ResourceTypeFilter;
  page?: number;
  pageSize?: number;
  scope?: ItemScope;
  me?: string;
  sort?: ItemSort;
  owner?: string;
  keywords?: string[];
  bbox?: string; // "minLon,minLat,maxLon,maxLat"
  status?: ContentStatus;
};

export type OwnerFacet = components["schemas"]["OwnerFacet"];

export type KeywordFacet = components["schemas"]["KeywordFacet"];

export type StatusFacet = components["schemas"]["StatusFacet"];

export type ItemFacets = {
  owners: OwnerFacet[];
  keywords: KeywordFacet[];
  statuses?: StatusFacet[];
};

export type UpdatePatch = {
  title?: string;
  abstract?: string;
  keywords?: string[];
  isPublished?: boolean;
  slug?: string;
  license?: string;
  language?: string;
  contentStatus?: ContentStatus;
  categories?: string[];
  // REV-317 : `updatedAt` lu par l'éditeur ; envoyé en `If-Match` (jamais dans
  // le corps) -> 412 si l'item a changé depuis.
  baseUpdatedAt?: string;
};

export type ConfigRevisionInfo = { version: number; createdAt: string };

// Pagination générique pour les endpoints déjà paginés côté serveur mais dont
// les fonctions shell n'envoyaient jusqu'ici jamais `limit`/`offset` (SP-50,
// constat non corrigé côté shell) : GET /collections, GET /reports/{id}/runs,
// GET /pipelines/{id}/runs, GET /alerts/{id}/evaluations.
export type PageParams = { limit?: number; offset?: number };

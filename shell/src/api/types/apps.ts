// SPDX-License-Identifier: Apache-2.0
// Documents d'application (AppConfig) : widgets, pages, variables, sources de données, datasets, signets, thèmes.
import type { components } from "../generated/core-schema";
import type { LookChoice } from "../../lib/theme";
import type { PrintLayoutConfig } from "./maps";

export type RenderMode = "edit" | "preview" | "runtime";

export type WidgetItem = {
  id: string;
  widget: string;
  x: number;
  y: number;
  w: number;
  h: number;
  props: Record<string, unknown>;
  layouts?: Partial<Record<"sm" | "md" | "lg", { x: number; y: number; w: number; h: number }>>;
  visibleWhen?: string;
  // REV-285(h) : rang stable parmi les widgets du même type (nom accessible).
  ordinal?: number | null;
};

export type AppLayout = {
  type: "grid";
  breakpoints: Record<string, unknown>;
  items: WidgetItem[];
};

export type Page = {
  id: string;
  name: string;
  layout: AppLayout;
  // Messages déclenchés à l'entrée du chapitre en mode story (SP storytelling).
  onEnter?: ActionMessage[];
};

export type VariableType = "string" | "number" | "bool" | "date" | "record" | "list";

export type Variable = {
  id: string;
  name: string;
  type?: VariableType;
  initialValue: string | number | boolean | Record<string, unknown> | unknown[] | null;
};

export type DataSource = {
  id: string;
  type: "features" | "static" | "statistics" | "analysis";
  service: string;
  layer: string; // résolu automatiquement si datasetId est présent
  datasetId?: string;
  query: Record<string, unknown>;
  // AUD-131 : rafraîchissement planifié en secondes (5 à 3600), absent = jamais.
  refreshSeconds?: number;
  // Z07 / ADR 0026 : mise à jour en direct (collection du cœur seulement).
  live?: boolean;
  // Seulement pour `type: "analysis"` : outil serveur appliqué à une source `features` du cœur.
  analysis?: {
    inputSourceId: string;
    tool: string;
    params: Record<string, unknown>;
    otherCollectionId?: string;
  };
};

export type DatasetColumnMeta = {
  label?: string;
  description?: string;
  format?: string;
};

// REV-119 : métrique nommée d'un dataset (miroir de core DatasetMetric).
export type DatasetMetric = components["schemas"]["DatasetMetric"];
// DATA-13 : dimension nommée, requêtée par `dimensions`.
export type DatasetDimension = components["schemas"]["DatasetDimension"];

export type CrossFilterLink =
  | { targetDatasetId: string; mode: "attribute"; sourceField: string; targetField: string }
  | { targetDatasetId: string; mode: "spatial"; precision: "bbox" | "exact" };

export type DatasetConfig = (
  { source: "collection"; collectionId: string } | { source: "arcgis"; arcgisItemId: string }
) & {
  columns: Record<string, DatasetColumnMeta>;
  timeField?: string | null;
  reactsToExtent?: boolean;
  crossFilterLinks?: CrossFilterLink[];
  metrics?: Record<string, DatasetMetric>;
  dimensions?: Record<string, DatasetDimension>;
  // DATA-13 : filtre de présentation (pas une frontière d'accès).
  filters?: Record<string, string>;
  sourcePipelineId?: string | null;
  // Version serveur lue au chargement (REV-271) — jamais persistée.
  baseVersion?: number;
};

export type FeatureLayerSource = { id: string; title: string };

export type CreateDatasetInput =
  | { title: string; owner: string; source: "collection"; collectionId: string }
  | { title: string; owner: string; source: "arcgis"; arcgisItemId: string };

// Écho documenté de AnalyticsContextState (shell/src/builder/AnalyticsContext.tsx)
// — même forme, dupliquée ici plutôt qu'importée : api/ ne dépend jamais de
// builder/. Si AnalyticsContextState change de forme, répercuter le
// changement ici aussi.
export type BookmarkCrossFilterValue = string | string[] | { from: string; to: string };

export type BookmarkCrossFilterEntry = components["schemas"]["BookmarkCrossFilterEntry"];

export type BookmarkPayload = {
  appId: string;
  pageId: string;
  timeRange: { from: string; to: string } | null;
  extent: [number, number, number, number] | null;
  crossFilter: Record<string, Record<string, BookmarkCrossFilterEntry>>;
};

export type CreateBookmarkInput = { title: string; owner: string } & BookmarkPayload;

export type DataRecord = {
  id: string | number;
  properties: Record<string, unknown>;
  geometry?: unknown;
};

// AUD-061 : fraîcheur du lac derrière un agrégat (`asOf` = dernier état répliqué,
// `pending` = collection pas encore répliquée : l'agrégat est vide, pas nul).
export type LakeFreshness = { asOf: string | null; pending: boolean };

export type DataSourceState = {
  loading: boolean;
  error: boolean;
  /** UX-08 : statut HTTP de l'échec (403/404 = données non partagées au lecteur). */
  errorStatus?: number;
  records: DataRecord[];
  // Total réel côté cœur (numberMatched), null/absent si inconnu.
  total?: number | null;
  lake?: LakeFreshness;
  layer?: string;
  url?: string;
  datasetId?: string;
  pkColumn?: string;
  collectionId?: string;
  resolvedSource?: DataSource;
  hasGeometry?: boolean;
  // Lignes d'un contexte précédent gardées pendant le rechargement : pas définitives.
  stale?: boolean;
  /** Source « Analyse » : résultat et réglages qui l'ont produit (ils fixent son style). */
  analysis?: {
    tool: string;
    params: Record<string, unknown>;
    featureCollection: GeoJSON.FeatureCollection;
    truncated: boolean;
  };
  /** Source « Analyse » lue sans compte : aucune requête n'est envoyée. */
  needsLogin?: boolean;
};

export type ActionMessage = {
  id: string;
  from: string;
  event: string;
  to: string;
  action: string;
  when?: string;
  // Payload statique porté par un message onEnter de page (SP storytelling) :
  // un chapitre configure ici l'emprise cible de son map.flyTo. Ignoré par les
  // messages de wiring classiques, dont le payload vient de l'émetteur runtime.
  payload?: Record<string, unknown>;
};

export type ThemeColors = {
  primary?: string;
  background?: string;
  surface?: string;
  text?: string;
  muted?: string;
  border?: string;
};

export type Theme = {
  colors?: ThemeColors;
  font?: string;
  radius?: string;
  space?: string;
};

export type AppConfig = {
  kind: "app" | "dashboard";
  theme: Theme;
  dataSources: DataSource[];
  messages: ActionMessage[];
  layout: AppLayout;
  pages?: Page[];
  variables?: Variable[];
  navigationMode?: "tabs" | "story";
  interactions?: "auto" | "manual"; // absent = "manual"
  printLayout?: PrintLayoutConfig | null;
  // Look propre à l'app, posé sur sa seule toile (builder/theme.ts, useAppLook) ; absent = thème
  // d'auteur sur le look de l'utilisateur.
  look?: LookChoice | null;
  // Version serveur lue au chargement (P09.05) : renvoyée en `If-Match` à
  // l'enregistrement pour que le cœur refuse (412) une écriture périmée.
  // Jamais persistée dans le corps de la config.
  baseVersion?: number;
  // Avertissements du cœur sur une config relue devenue invalide (REV-305).
  // Jamais renvoyés à l'enregistrement.
  warnings?: string[];
};

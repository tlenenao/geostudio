// SPDX-License-Identifier: Apache-2.0
// Services transverses : requêtes SQL enregistrées, jeux d'exemple, notifications, copilote, géocodage, itinéraires, analyses.
import type { components } from "../generated/core-schema";
import type { ResourceType } from "./items";

export type SavedSqlQuery = components["schemas"]["SavedQueryRead"];

// v0.5-F (UX-05) : parcours de démarrage, routes app.starter du cœur.
export type SampleInfo = components["schemas"]["SampleInfo"];

export type LoadedSample = components["schemas"]["LoadedSample"];

export type CreatedItemRef = { itemId: string; kind: ResourceType };

export type NotificationSummary = {
  id: string;
  kind:
    | "ingestion"
    | "pipeline"
    | "export"
    | "appexport"
    | "report"
    | "alert"
    | "harvest"
    | "tileset3d"
    | "terrain3d"
    | "raster"
    | "data_export"
    | "submission"
    | "webhook_disabled";
  status: "success" | "failure";
  itemId: string | null;
  itemResourceType: ResourceType | null;
  itemTitle: string;
  errorMessage: string | null;
  createdAt: string;
  readAt: string | null;
};

export type NotificationPreferenceValue = "all" | "failuresOnly" | "none";

export type CopilotMessage = components["schemas"]["CopilotMessage"];

export type CopilotClientOp = { op: string; args: Record<string, unknown> };

export type CopilotTurnResult = { reply: string; clientOps: CopilotClientOp[] };

export type CopilotToolSchema = {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
};

export type CopilotSurface =
  | "app_builder"
  | "sql_lab"
  | "visual_query"
  | "visible_when"
  | "computed_column"
  | "action_condition"
  | "binding"
  | "create"
  | "map_editor"
  | "reader";

// REV-102 : un résultat de GET /v1/geocode.
export type GeocodeResult = components["schemas"]["GeocodeResult"];

// ARC-34 : widget « Directions » — POST /v1/routing/route (Valhalla derrière le cœur, 503 si absent).
export type RouteCosting = "auto" | "bicycle" | "pedestrian" | "truck" | "bus" | "motor_scooter";

export type RoutePoint = { lon: number; lat: number };

export type RouteResult = {
  distance_km: number;
  duration_s: number;
  geometry: { type: "LineString"; coordinates: [number, number][] };
  legs: {
    distance_km: number;
    duration_s: number;
    maneuvers: { instruction: string; distance_km: number; duration_s: number }[];
  }[];
  // K07 : mention ODbL des données OpenStreetMap, à afficher avec le résultat.
  attribution?: string;
};

// ARC-25 : widget « Analyse » — outils d'analyse spatiale (GET /v1/analysis/tools).
export type AnalysisTool = {
  name: string;
  label: string;
  help: string;
  needsOtherCollection: boolean;
  paramsSchema: {
    properties?: Record<
      string,
      {
        type?: string;
        anyOf?: { type?: string }[];
        title?: string;
        description?: string;
        enum?: string[];
        default?: unknown;
      }
    >;
    required?: string[];
  };
};

export type AnalysisRequest = {
  tool: string;
  params: Record<string, unknown>;
  otherCollectionId?: string;
  output: "ephemeral" | "collection";
  title?: string;
  limit?: number;
  // Limitent l'entrée de l'analyse, mêmes suffixes que /aggregate (`<champ>__in`…).
  filters?: Record<string, string>;
  bbox?: [number, number, number, number]; // WGS84
  geomIntersects?: Record<string, unknown>;
};

export type AnalysisResult = {
  tool: string;
  output: "ephemeral" | "collection";
  srid: number;
  rowCount?: number;
  collectionId?: string;
  truncated?: boolean;
  featureCollection?: { type: "FeatureCollection"; features: unknown[] };
};

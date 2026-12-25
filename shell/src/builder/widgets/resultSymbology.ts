// SPDX-License-Identifier: Apache-2.0
// Style et couche locale d'un résultat d'analyse : jamais enregistrés dans une config.
import type { MapLayer } from "../../api/types";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { truncatedText } from "../analysisParams";
import {
  buildLegend,
  buildMapPaint,
  detectGeometryKind,
  paintExtrasOf,
  renderAsFor,
  symbologyToPaintInputs,
  type ColorDomain,
  type LayerSymbology,
  type LegendSpec,
} from "./mapSymbology";
import { CURATED_PALETTES, type PaletteId } from "./palette";

/** Borne du cœur pour un résultat éphémère. */
export const MAX_RESULT_FEATURES = 5000;

type Params = Record<string, unknown>;

/** Outils à catégories : champ, palette et libellé d'une valeur. */
const CATEGORICAL: Record<
  string,
  { field: string; palette: PaletteId; label: (value: unknown) => string }
> = {
  isochrone: {
    field: "contour_minutes",
    palette: "sequential-warm",
    label: (v) => `${String(v)} min`,
  },
  cluster: {
    field: "cluster_id",
    palette: "categorical-a",
    label: (v) => (v == null ? t("widgetMap.noCluster") : String(v)),
  },
};

function rampField(tool: string, params: Params): string | null {
  if (tool === "nearest") return "nearest_distance";
  if (tool === "density") return "count";
  if (tool === "countWithin")
    return typeof params.countColumn === "string" && params.countColumn
      ? params.countColumn
      : "count";
  return null;
}

export function resultSymbology(
  tool: string,
  features: GeoJSON.Feature[],
  params: Params = {},
): LayerSymbology {
  const kind = detectGeometryKind(features.find((f) => f.geometry)?.geometry);
  const color = (
    field: string,
    mode: "categorical" | "numeric",
    palette: PaletteId,
    domain: ColorDomain,
  ): LayerSymbology => ({
    color: { field, mode, palette, domain, computedAt: "" },
    stroke: { color: { fixed: strokeColor(palette) }, width: { fixed: 1 }, style: "solid" },
    opacity: kind === "polygon" ? 50 : 90,
  });

  const category = CATEGORICAL[tool];
  if (category) {
    const raw = [...new Set(features.map((f) => f.properties?.[category.field] ?? null))];
    const known = raw.filter((v) => v !== null).sort((a, b) => Number(a) - Number(b));
    const neutral = raw.includes(null) ? category.label(null) : undefined;
    const values = known.map(category.label);
    if (known.length > 0 || tool === "cluster")
      return color(category.field, "categorical", category.palette, {
        kind: "categorical",
        values: neutral === undefined ? values : [...values, neutral],
        ...(neutral === undefined ? {} : { neutral }),
      });
  }

  const field = rampField(tool, params);
  if (field) {
    const numbers = features.flatMap((f) => {
      const v = f.properties?.[field];
      return typeof v === "number" && Number.isFinite(v) ? [v] : [];
    });
    if (numbers.length > 0) {
      const min = numbers.reduce((a, b) => Math.min(a, b));
      const max = numbers.reduce((a, b) => Math.max(a, b));
      return color(field, "numeric", tool === "nearest" ? "sequential-warm" : "sequential-blue", {
        kind: "numeric",
        min,
        max,
        ...(numbers.length < features.length ? { neutral: t("widgetMap.noValue") } : {}),
      });
    }
  }

  // Couleur unie : une seule catégorie, dont le libellé sert de légende.
  return color("__result__", "categorical", "categorical-b", {
    kind: "categorical",
    values: [t("widgetMap.resultLayer")],
  });
}

function strokeColor(palette: PaletteId): string {
  const resolved =
    CURATED_PALETTES[
      palette === "theme-primary" || palette === "categorical-a" ? "sequential-blue" : palette
    ];
  return resolved.kind === "sequential" ? resolved.high : resolved.colors[0];
}

type FeatureLayer = Extract<MapLayer, { kind: "feature" }>;

/** Couche locale (données en mémoire) d'un résultat ; `null` s'il n'a aucune géométrie. */
export function resultMapLayer(
  id: string,
  tool: string,
  features: readonly unknown[],
  params: Params = {},
): { layer: FeatureLayer; symbology: LayerSymbology } | null {
  const usable = features
    .slice(0, MAX_RESULT_FEATURES)
    .filter((f): f is GeoJSON.Feature => Boolean((f as GeoJSON.Feature | null)?.geometry));
  if (usable.length === 0) return null;
  const symbology = resultSymbology(tool, usable, params);
  const category = CATEGORICAL[tool];
  // Le style compare des libellés ; la plus grande durée d'abord, sinon elle couvre les autres.
  const styled = category
    ? usable
        .map((f) => ({
          ...f,
          properties: {
            ...f.properties,
            [category.field]: category.label(f.properties?.[category.field] ?? null),
          },
        }))
        .sort((a, b) =>
          tool === "isochrone"
            ? parseFloat(b.properties[category.field]) - parseFloat(a.properties[category.field])
            : 0,
        )
    : usable;
  // ponytail: un seul type de couche, celui de la première géométrie ; trois sous-couches si un
  // outil rend un jour des géométries mêlées.
  const kind = detectGeometryKind(usable[0].geometry);
  const common = {
    id,
    title: t("widgetMap.resultLayer"),
    visible: true,
    kind: "feature" as const,
    url: "",
    data: { type: "FeatureCollection" as const, features: styled },
    renderAs: renderAsFor(kind),
  };
  if (kind !== "line") return { layer: { ...common, symbology }, symbology };
  // La symbologie n'a pas de largeur de ligne fixe : peinture compilée ici.
  const { encodings, colorDomain, palette, stroke } = symbologyToPaintInputs(symbology, undefined);
  const { paint } = buildMapPaint(
    encodings,
    colorDomain,
    null,
    kind,
    palette,
    paintExtrasOf(symbology, stroke),
  );
  return { layer: { ...common, paint: { ...paint, "line-width": 4 } }, symbology };
}

export type ShownResult = NonNullable<ReturnType<typeof resultMapLayer>> & {
  /** Message si le résultat est partiel. */
  notice?: string;
};

let resultCount = 0;

/** Charge de l'action `showResult` : `featureCollection` (analyse) ou `geometry` (itinéraire). */
export function resultFromPayload(payload: unknown): ShownResult | null {
  const p = payload as
    | {
        tool?: unknown;
        params?: unknown;
        featureCollection?: { features?: unknown };
        geometry?: unknown;
        truncated?: unknown;
      }
    | null
    | undefined;
  const features = Array.isArray(p?.featureCollection?.features)
    ? (p.featureCollection.features as unknown[])
    : p?.geometry
      ? [{ type: "Feature", properties: {}, geometry: p.geometry }]
      : [];
  const tool = typeof p?.tool === "string" ? p.tool : "";
  const result = resultMapLayer(
    `__analysis_result__-${++resultCount}`,
    tool,
    features,
    (p?.params ?? {}) as Params,
  );
  return result && { ...result, notice: p?.truncated === true ? truncatedText(tool) : undefined };
}

/** Au-delà, une légende de groupes ne se lit plus et couvre la carte. */
const MAX_LEGEND_ENTRIES = 12;

export function resultLegend({ symbology, layer }: Pick<ShownResult, "symbology" | "layer">): {
  legend: LegendSpec;
  hidden: number;
} {
  const { encodings, colorDomain, palette } = symbologyToPaintInputs(symbology, undefined);
  const kind =
    layer.renderAs === "circle" ? "point" : layer.renderAs === "line" ? "line" : "polygon";
  const legend = buildLegend(encodings, colorDomain, null, kind, palette) ?? {};
  if (legend.color?.kind !== "categorical" || legend.color.entries.length <= MAX_LEGEND_ENTRIES)
    return { legend, hidden: 0 };
  const { entries } = legend.color;
  return {
    legend: {
      ...legend,
      color: { ...legend.color, entries: entries.slice(0, MAX_LEGEND_ENTRIES) },
    },
    hidden: entries.length - MAX_LEGEND_ENTRIES,
  };
}

// SPDX-License-Identifier: Apache-2.0
import { colorsForClasses, resolvePalette } from "./palette";
import type { ResolvedPalette } from "./palette";
import type { ThemeColors } from "../../api/types";
import {
  DOT_BASE_FILL,
  advancedColorExpression,
  advancedLegend,
  type AdvancedSymbology,
} from "./advancedSymbology";
import { normalizeDomain } from "./mapClassification";

export {
  computeColorDomain,
  computeSizeDomain,
  equalIntervalBreaks,
  jenksBreaks,
  normalizeDomain,
  quantileBreaksFromRow,
  quantileMeasures,
} from "./mapClassification";
export type { SampleFieldFn, StatQueryFn } from "./mapClassification";

export * from "./mapSymbologyTypes";
import { iconImageId } from "./mapSymbologyTypes";
import type {
  ColorDomain,
  GeometryKind,
  LayerIcon,
  LayerSymbology,
  LegendSpec,
  MapEncodings,
  MapPaintResult,
  SizeDomain,
  StrokePaintInput,
  StrokeWidthEncoding,
} from "./mapSymbologyTypes";

// gs-raw-color-ok-begin: palette catégorielle et rampe numérique par défaut de la symbologie (SP-25)
const CATEGORICAL_PALETTE = [
  "#2563eb",
  "#dc2626",
  "#16a34a",
  "#d97706",
  "#7c3aed",
  "#0891b2",
  "#db2777",
  "#65a30d",
];
const NUMERIC_COLOR_LOW = "#dbeafe";
const NUMERIC_COLOR_HIGH = "#1e3a8a";
const NEUTRAL_COLOR = "#9ca3af";
// gs-raw-color-ok-end
const SIZE_RADIUS_MIN = 4;
const SIZE_RADIUS_MAX = 24;

function paletteColor(index: number): string {
  return CATEGORICAL_PALETTE[index % CATEGORICAL_PALETTE.length];
}

function categoricalColors(
  domain: Extract<ColorDomain, { kind: "categorical" }>,
  palette: ResolvedPalette | undefined,
): string[] {
  const colors = palette
    ? colorsForClasses(palette, domain.values.length)
    : domain.values.map((_, i) => paletteColor(i));
  return domain.neutral === undefined
    ? colors
    : colors.map((c, i) => (domain.values[i] === domain.neutral ? NEUTRAL_COLOR : c));
}

// GeoJSON geometry.type → the MapLibre layer type that can render it and
// carry a data-driven symbology (spec §3): points get circles (the only
// geometry a size encoding can apply to), lines/polygons keep the existing
// line/fill rendering. Absent/unrecognized geometry defaults to "polygon"
// (identical to today's hard-coded "fill" behavior — see Task 2).
export function detectGeometryKind(geometry: unknown): GeometryKind {
  const type = (geometry as { type?: string } | null | undefined)?.type;
  if (type === "Point" || type === "MultiPoint") return "point";
  if (type === "LineString" || type === "MultiLineString") return "line";
  return "polygon";
}

// Même table que `renderAs` dans buildMapPaint : un seul endroit où
// "géométrie → type de couche MapLibre" est écrit.
export function renderAsFor(geometryKind: GeometryKind): "fill" | "circle" | "line" {
  return geometryKind === "point" ? "circle" : geometryKind === "line" ? "line" : "fill";
}

function colorPaintProperty(renderAs: "fill" | "circle" | "line"): string {
  if (renderAs === "circle") return "circle-color";
  if (renderAs === "line") return "line-color";
  return "fill-color";
}

// Largeurs de contour : 1 px à 8 px sur le domaine, distinctes des rayons de
// cercle (SIZE_RADIUS_MIN/MAX = 4/24) — un contour de 24 px mangerait le
// polygone. Constantes locales, pas de réutilisation trompeuse.
const STROKE_WIDTH_MIN = 1;
const STROKE_WIDTH_MAX = 8;

// Cœur commun aux deux sites qui construisent une expression MapLibre de
// couleur data-driven — le bloc `color` de buildMapPaint et strokeColorValue
// ci-dessous (constat Important de la revue Task 2, tranché par Tanguy en
// faveur de la factorisation). `domain` DOIT déjà être passé par
// `normalizeDomain` par l'appelant : cette fonction ne fait plus ce garde,
// elle suppose un domaine utilisable (comme le faisaient déjà les deux sites
// une fois leur propre normalisation faite).
function colorExpression(
  field: string,
  domain: ColorDomain,
  palette: ResolvedPalette | undefined,
): unknown {
  if (domain.kind === "categorical") {
    const colors = categoricalColors(domain, palette);
    const match: unknown[] = ["match", ["get", field]];
    domain.values.forEach((v, i) => match.push(v, colors[i % colors.length]));
    match.push(colors[0]);
    return match;
  }
  if (domain.kind === "numeric-classed") {
    const nClasses = domain.breaks.length - 1;
    const colors = palette
      ? colorsForClasses(palette, nClasses)
      : Array.from({ length: nClasses }, (_, i) => paletteColor(i));
    const step: unknown[] = ["step", ["get", field], colors[0]];
    for (let i = 1; i < nClasses; i++) step.push(domain.breaks[i], colors[i]);
    return step;
  }
  // numeric continu : même interpolation que fill-color/circle-color.
  const low = palette?.kind === "sequential" ? palette.low : NUMERIC_COLOR_LOW;
  const high = palette?.kind === "sequential" ? palette.high : NUMERIC_COLOR_HIGH;
  const ramp =
    domain.min === domain.max
      ? low
      : ["interpolate", ["linear"], ["get", field], domain.min, low, domain.max, high];
  return domain.neutral === undefined
    ? ramp
    : ["case", ["==", ["typeof", ["get", field]], "number"], ramp, NEUTRAL_COLOR];
}

function strokeColorValue(color: StrokePaintInput["color"]): unknown {
  if ("fixed" in color) return color.fixed;
  const normalized = normalizeDomain(color.domain);
  if (!normalized) return undefined;
  return colorExpression(color.field, normalized, color.palette);
}

function strokeWidthValue(width: StrokeWidthEncoding): unknown {
  if ("fixed" in width) return width.fixed;
  if (width.domain.min === width.domain.max) return STROKE_WIDTH_MIN;
  return [
    "interpolate",
    ["linear"],
    ["get", width.field],
    width.domain.min,
    STROKE_WIDTH_MIN,
    width.domain.max,
    STROKE_WIDTH_MAX,
  ];
}

export type PaintExtras = {
  stroke?: StrokePaintInput;
  opacity?: number; // 0-100
  icon?: LayerIcon;
  advanced?: AdvancedSymbology;
};

// Un seul endroit qui projette une symbologie sur les extras de rendu — la
// couche, la légende de l'éditeur et celle du widget l'appellent.
export function paintExtrasOf(
  symbology: LayerSymbology | undefined,
  stroke: StrokePaintInput | undefined,
): PaintExtras {
  return {
    stroke,
    opacity: symbology?.opacity,
    icon: symbology?.icon,
    advanced: symbology?.advanced,
  };
}

export function buildMapPaint(
  encodings: MapEncodings | undefined,
  colorDomain: ColorDomain | null,
  sizeDomain: SizeDomain | null,
  geometryKind: GeometryKind,
  palette?: ResolvedPalette,
  extras?: PaintExtras,
): MapPaintResult {
  const renderAs = renderAsFor(geometryKind);
  const paint: Record<string, unknown> = {};
  const result: MapPaintResult = { renderAs, paint, iconImages: [] };
  const normalizedColorDomain = normalizeDomain(colorDomain);

  if (encodings?.color && normalizedColorDomain) {
    const prop = colorPaintProperty(renderAs);
    paint[prop] = colorExpression(encodings.color.field, normalizedColorDomain, palette);
  }

  if (encodings?.size && sizeDomain && renderAs === "circle") {
    paint["circle-radius"] =
      sizeDomain.min === sizeDomain.max
        ? SIZE_RADIUS_MIN
        : [
            "interpolate",
            ["linear"],
            ["get", encodings.size.field],
            sizeDomain.min,
            SIZE_RADIUS_MIN,
            sizeDomain.max,
            SIZE_RADIUS_MAX,
          ];
  }

  const adv = extras?.advanced;
  if (adv?.kind === "dotDensity") {
    if (geometryKind === "polygon" && adv.field && adv.valuePerDot > 0) {
      paint["fill-color"] = DOT_BASE_FILL.color;
      paint["fill-opacity"] = DOT_BASE_FILL.opacity;
      result.dots = { field: adv.field, valuePerDot: adv.valuePerDot, color: adv.color };
    }
  } else if (adv) {
    const expr = advancedColorExpression(adv, CATEGORICAL_PALETTE);
    if (expr !== undefined) paint[colorPaintProperty(renderAs)] = expr;
  }

  const stroke = extras?.stroke;
  if (stroke) {
    const colorValue = strokeColorValue(stroke.color);
    const widthValue = strokeWidthValue(stroke.width);
    const dasharray =
      stroke.style === "dashed" ? [2, 2] : stroke.style === "dotted" ? [1, 2] : undefined;

    if (geometryKind === "point" && colorValue !== undefined) {
      paint["circle-stroke-color"] = colorValue;
      paint["circle-stroke-width"] = widthValue;
      // `line-dasharray` n'a pas d'équivalent sur un cercle : le style est
      // volontairement ignoré pour les points (aucune propriété MapLibre).
    } else if (geometryKind === "polygon" && colorValue !== undefined) {
      // Les DEUX sont posés à dessein, et c'est un arbitrage assumé (constat
      // N7 du 2026-08-28, gravité Mineur) : `fill-outline-color` dessine un
      // filet de 1 px soumis à `fill-opacity` (v8.paint_fill exige
      // `fill-antialias: true`, qui est le défaut), donc à `opacity: 30` on
      // superpose un filet à α=0,3 et la couche `line` à α=0,3 — une couture
      // d'1 px sensiblement plus sombre à l'intérieur du contour. Purement
      // cosmétique. On le garde parce que c'est le seul contour qui survive
      // si `addOutlineLayer` échoue (le rollback de Task 3 retire la couche
      // `line`, pas la peinture du remplissage) et parce que les assertions
      // data-driven de cette tâche et de Task 5 portent dessus. Consigné dans
      // les suivis non bloquants.
      paint["fill-outline-color"] = colorValue;
      result.outlinePaint = {
        "line-color": colorValue,
        "line-width": widthValue,
        ...(dasharray ? { "line-dasharray": dasharray } : {}),
      };
    }
    // geometryKind === "line" : no-op délibéré (déviation 2). Une ligne a
    // déjà line-color/line-width via les encodages color/size ; un second
    // contour sur une ligne n'a aucun sens cartographique.
  }

  if (extras?.opacity !== undefined) {
    const alpha = extras.opacity / 100;
    paint[
      renderAs === "circle"
        ? "circle-opacity"
        : renderAs === "line"
          ? "line-opacity"
          : "fill-opacity"
    ] = alpha;
    // Le contour est une couche à part : sans ça, un polygone à 30 %
    // gardait un contour parfaitement opaque (constat 3.11 du pré-vol).
    if (result.outlinePaint) result.outlinePaint["line-opacity"] = alpha;
  }

  const icon = extras?.icon;
  if (icon && geometryKind === "point") {
    const normalized = normalizeDomain(icon.domain);
    if (normalized?.kind === "categorical") {
      const match: unknown[] = ["match", ["get", icon.field]];
      const images: string[] = [];
      for (const value of normalized.values) {
        const ref = icon.mapping[value];
        if (!ref) continue;
        const id = iconImageId(ref);
        match.push(value, id);
        images.push(id);
      }
      if (images.length > 0) {
        // `match` exige un défaut. L'ordre de `iconImages` est significatif :
        // valeurs mappées puis fallback (les tests l'asserent).
        const fallbackId = icon.fallback ? iconImageId(icon.fallback) : images[0];
        match.push(fallbackId);
        if (!images.includes(fallbackId)) images.push(fallbackId);
        // icon-image est LAYOUT : jamais dans `paint`, sous peine de voir la
        // couche entière rejetée par le validateur, en silence.
        result.iconLayout = {
          "icon-image": match,
          "icon-size": 1,
          "icon-allow-overlap": true,
        };
        // Dédoublonné : deux catégories peuvent pointer vers la même icône
        // (constat 2 de la revue Task 7, SP-27) — `Set` préserve l'ordre de
        // première apparition, donc l'invariant "valeurs mappées puis
        // fallback" ci-dessus reste respecté.
        result.iconImages = Array.from(new Set(images));
      }
    }
  }

  return result;
}

export function buildLegend(
  encodings: MapEncodings | undefined,
  colorDomain: ColorDomain | null,
  sizeDomain: SizeDomain | null,
  geometryKind: GeometryKind,
  palette?: ResolvedPalette,
  extras?: PaintExtras,
): LegendSpec | null {
  const legend: LegendSpec = {};
  const normalizedColorDomain = normalizeDomain(colorDomain);

  if (encodings?.color && normalizedColorDomain) {
    const colorDomain = normalizedColorDomain;
    if (colorDomain.kind === "categorical") {
      const colors = categoricalColors(colorDomain, palette);
      legend.color = {
        kind: "categorical",
        field: encodings.color.field,
        entries: colorDomain.values.map((value, i) => ({ value, color: colors[i] })),
      };
    } else if (colorDomain.kind === "numeric-classed") {
      const nClasses = colorDomain.breaks.length - 1;
      const colors = palette
        ? colorsForClasses(palette, nClasses)
        : Array.from({ length: nClasses }, (_, i) => paletteColor(i));
      legend.color = {
        kind: "classed",
        field: encodings.color.field,
        classes: Array.from({ length: nClasses }, (_, i) => ({
          color: colors[i],
          from: colorDomain.breaks[i],
          to: colorDomain.breaks[i + 1],
        })),
      };
    } else {
      legend.color = {
        kind: "numeric",
        field: encodings.color.field,
        min: colorDomain.min,
        max: colorDomain.max,
        colorLow: palette?.kind === "sequential" ? palette.low : NUMERIC_COLOR_LOW,
        colorHigh: palette?.kind === "sequential" ? palette.high : NUMERIC_COLOR_HIGH,
      };
    }
  }

  // Size legend only makes sense where size is actually rendered (points).
  if (encodings?.size && sizeDomain && geometryKind === "point") {
    legend.size = {
      field: encodings.size.field,
      min: sizeDomain.min,
      max: sizeDomain.max,
      radiusMin: SIZE_RADIUS_MIN,
      radiusMax: SIZE_RADIUS_MAX,
    };
  }

  const stroke = extras?.stroke;
  if (stroke && "field" in stroke.color) {
    const normalized = normalizeDomain(stroke.color.domain);
    if (normalized?.kind === "categorical") {
      const colors = stroke.color.palette
        ? colorsForClasses(stroke.color.palette, normalized.values.length)
        : normalized.values.map((_, i) => paletteColor(i));
      legend.stroke = {
        kind: "categorical",
        field: stroke.color.field,
        entries: normalized.values.map((v, i) => ({ value: v, color: colors[i % colors.length] })),
      };
    } else if (normalized?.kind === "numeric-classed") {
      // Miroir de la branche `classed` de `legend.color` ci-dessus : mêmes
      // classes/couleurs, calculées sur le domaine du CONTOUR (sa propre
      // palette, potentiellement distincte de celle du remplissage).
      const nClasses = normalized.breaks.length - 1;
      const colors = stroke.color.palette
        ? colorsForClasses(stroke.color.palette, nClasses)
        : Array.from({ length: nClasses }, (_, i) => paletteColor(i));
      legend.stroke = {
        kind: "classed",
        field: stroke.color.field,
        classes: Array.from({ length: nClasses }, (_, i) => ({
          color: colors[i],
          from: normalized.breaks[i],
          to: normalized.breaks[i + 1],
        })),
      };
    } else if (normalized?.kind === "numeric") {
      // Miroir de la branche `numeric` (continu) de `legend.color`.
      legend.stroke = {
        kind: "numeric",
        field: stroke.color.field,
        min: normalized.min,
        max: normalized.max,
        colorLow:
          stroke.color.palette?.kind === "sequential"
            ? stroke.color.palette.low
            : NUMERIC_COLOR_LOW,
        colorHigh:
          stroke.color.palette?.kind === "sequential"
            ? stroke.color.palette.high
            : NUMERIC_COLOR_HIGH,
      };
    }
  }

  // Garde symétrique à celui de buildMapPaint (`geometryKind === "point"`) :
  // sans lui, une couche non ponctuelle ne peint aucune icône (correct) mais
  // affichait quand même une entrée de légende icône — une légende qui
  // promet un rendu inexistant (constat 1 de la revue Task 7, SP-27).
  const icon = extras?.icon;
  if (icon && geometryKind === "point") {
    const normalized = normalizeDomain(icon.domain);
    if (normalized?.kind === "categorical") {
      const entries = normalized.values
        .filter((v) => icon.mapping[v])
        .map((v) => ({ value: v, imageId: iconImageId(icon.mapping[v]) }));
      if (entries.length > 0) legend.icon = { field: icon.field, entries };
    }
  }

  if (extras?.advanced) {
    const adv = advancedLegend(extras.advanced, CATEGORICAL_PALETTE);
    // Dot Density : légende seulement là où des points sont réellement posés.
    if (adv && (adv.kind !== "dotDensity" || geometryKind === "polygon")) legend.advanced = adv;
  }

  return legend.color || legend.size || legend.stroke || legend.icon || legend.advanced
    ? legend
    : null;
}

// Adaptateur pur : `LayerSymbology` est l'enveloppe de stockage/édition
// (domaine + palette déjà calculés, `computedAt`) ; `buildMapPaint`/
// `buildLegend` attendent des entrées séparées (encodings/domain/palette).
// Ce pont évite de dupliquer la logique de rendu pour la forme figée.
export function symbologyToPaintInputs(
  symbology: LayerSymbology | undefined,
  themeColors: ThemeColors | undefined,
): {
  encodings: MapEncodings;
  colorDomain: ColorDomain | null;
  sizeDomain: SizeDomain | null;
  palette: ResolvedPalette | undefined;
  stroke: StrokePaintInput | undefined;
} {
  if (!symbology)
    return {
      encodings: {},
      colorDomain: null,
      sizeDomain: null,
      palette: undefined,
      stroke: undefined,
    };
  const encodings: MapEncodings = {};
  let colorDomain: ColorDomain | null = null;
  let palette: ResolvedPalette | undefined;
  if (symbology.color) {
    encodings.color = {
      field: symbology.color.field,
      mode: symbology.color.mode,
      classification: symbology.color.classification,
    };
    colorDomain = symbology.color.domain;
    palette = resolvePalette(symbology.color.palette, themeColors) ?? undefined;
  }
  if (symbology.size) encodings.size = { field: symbology.size.field };
  const sizeDomain = symbology.size?.domain ?? null;
  const stroke: StrokePaintInput | undefined = symbology.stroke
    ? {
        ...symbology.stroke,
        color:
          "fixed" in symbology.stroke.color
            ? symbology.stroke.color
            : {
                field: symbology.stroke.color.field,
                domain: symbology.stroke.color.domain,
                palette: resolvePalette(symbology.stroke.color.palette, themeColors) ?? undefined,
              },
      }
    : undefined;
  return { encodings, colorDomain, sizeDomain, palette, stroke };
}

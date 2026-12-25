// SPDX-License-Identifier: Apache-2.0
// Types (et iconImageId) de la symbologie de carte. Extraits de mapSymbology.ts (REV-582, sans
// changement de comportement) ; mapSymbology.ts les réexporte : les imports existants restent valides.
import type { PaletteId, ResolvedPalette } from "./palette";
import type { AdvancedLegend, AdvancedSymbology, LayerEffects } from "./advancedSymbology";

export type { AdvancedSymbology, LayerEffects };

export type GeometryKind = "point" | "line" | "polygon";

export type { PaletteId, ResolvedPalette };

export type ColorClassification =
  | { method: "quantile"; classes: number }
  | { method: "equalInterval"; classes: number }
  | { method: "jenks"; classes: number };

export type ColorDomain =
  // `neutral` (résultat d'analyse seulement, jamais enregistré) : « sans valeur », en gris. Une des
  // `values` pour un domaine catégoriel, un simple libellé pour un domaine numérique.
  | { kind: "categorical"; values: string[]; neutral?: string }
  | { kind: "numeric"; min: number; max: number; neutral?: string }
  | { kind: "numeric-classed"; breaks: number[] };

export type SizeDomain = { min: number; max: number };

export type IconRef = { source: "lucide"; name: string } | { source: "custom"; id: string };

export type LayerIcon = {
  field: string;
  domain: { kind: "categorical"; values: string[] };
  mapping: Record<string, IconRef>;
  fallback?: IconRef;
};

// L'id d'image MapLibre auquel un IconRef résout — vocabulaire partagé entre
// ce module (qui ne connaît que l'ID) et MapView.tsx (Task 8, qui charge les
// pixels via map.addImage).
export function iconImageId(ref: IconRef): string {
  return ref.source === "lucide" ? `lucide:${ref.name}` : `custom:${ref.id}`;
}

export type StrokeStyle = "solid" | "dashed" | "dotted";

// Contrat commun à TOUT encodage couleur classé — couleur de remplissage et
// couleur de contour : un champ, un mode, une palette persistée (un
// identifiant, jamais des couleurs résolues), une classification facultative,
// et le domaine FIGÉ avec son horodatage (invariant SP-25 — le rendu ne
// recalcule jamais un domaine). Union concrète plutôt que la gymnastique de
// type conditionnel dérivé de `LayerSymbology["color"]` — plus lisible et
// garantie de compiler sous tsc. Déclarée UNE SEULE fois ici (constat de
// revue Task 5, SP-27 : ce contrat existait avant en trois exemplaires —
// `LayerSymbology["color"]`, la variante `field` de `StrokeColorEncoding` et
// `ClassifiedEncoding` dans FieldClassificationPicker.tsx — qui divergeaient
// silencieusement plutôt que d'échouer à la compilation) ; les trois la
// référencent désormais au lieu de la redéclarer.
export type ClassifiedColorEncoding = {
  field: string;
  mode: "categorical" | "numeric";
  palette: PaletteId;
  classification?: ColorClassification;
  domain: ColorDomain;
  computedAt: string;
};

// Forme PERSISTÉE : la palette est un identifiant, jamais des couleurs
// résolues — même règle que LayerSymbology.color (cf. déviation 5 du plan).
export type StrokeColorEncoding = { fixed: string } | ClassifiedColorEncoding;

export type StrokeWidthEncoding = { fixed: number } | { field: string; domain: SizeDomain };

export type LayerStroke = {
  color: StrokeColorEncoding;
  width: StrokeWidthEncoding;
  style: StrokeStyle;
};

export type LayerLabel = {
  // Gabarit CEL, vocabulaire `record.*` — même moteur que le popup (SP-24).
  template: string;
  size: number;
  color: string;
  haloColor: string;
  haloWidth: number;
};

// Forme d'ENTRÉE de buildMapPaint/buildLegend : palette déjà résolue par
// symbologyToPaintInputs, exactement comme le paramètre `palette` existant.
export type StrokePaintInput = {
  color:
    | { fixed: string }
    | { field: string; domain: ColorDomain; palette: ResolvedPalette | undefined };
  width: StrokeWidthEncoding;
  style: StrokeStyle;
};

export type MapEncodings = {
  // Dérivé de `ClassifiedColorEncoding` (pas redéclaré) : la version d'avant
  // ce resserrage déclarait ces trois champs une seconde fois, sans relation
  // de type avec le contrat classé — un champ ajouté à l'un ne cassait pas
  // l'autre, ils pouvaient diverger silencieusement (constat B de la revue
  // finale Task 5, SP-27 — la même classe de défaut que l'unification à six
  // champs visait à éliminer, simplement déplacée sur cette intersection à
  // trois). `Pick` garde le même type effectif (vérifié : aucun site
  // d'affectation n'a changé de forme) tout en forçant le compilateur à
  // signaler toute divergence future.
  color?: Pick<ClassifiedColorEncoding, "field" | "mode" | "classification">;
  size?: { field: string };
};

// L'enveloppe de stockage/édition d'une symbologie de couche : la version
// figée (domaine + palette résolus au moment du calcul, `computedAt` pour un
// futur affichage "recalculer ?") que `symbologyToPaintInputs` adapte vers
// les entrées existantes de `buildMapPaint`/`buildLegend`.
export type LayerSymbology = {
  color?: ClassifiedColorEncoding;
  size?: NonNullable<MapEncodings["size"]> & { domain: SizeDomain; computedAt: string };
  stroke?: LayerStroke;
  opacity?: number; // 0-100
  icon?: LayerIcon;
  label?: LayerLabel;
  // ARC-17 : mode avancé (remplace la couleur de remplissage) et effets.
  advanced?: AdvancedSymbology;
  effects?: LayerEffects;
};

export type MapPaintResult = {
  renderAs: "fill" | "circle" | "line";
  // JAMAIS une propriété layout : `icon-image`/`text-field` sont layout-only
  // dans le style-spec, et Style.addLayer fait `if (this._validate(...))
  // return;` — une clé layout posée ici ferait disparaître la couche
  // ENTIÈRE, silencieusement, sans exception pour le try/catch d'applyLayers.
  paint: Record<string, unknown>;
  // Contour de polygone : seconde couche `line` (fill-outline-color n'a
  // aucune largeur stylable). Absent quand il n'y a pas de contour.
  outlinePaint?: Record<string, unknown>;
  // Ids d'images MapLibre référencées par iconLayout ; l'appelant doit les
  // charger via map.addImage (Task 8). Toujours présent, vide sans icône.
  iconImages: string[];
  // Layout de la couche `symbol` appariée (Task 7/7). Absent sans icône.
  iconLayout?: Record<string, unknown>;
  // ARC-17 Dot Density : points générés côté client (source `__dotsrc`).
  dots?: { field: string; valuePerDot: number; color: string };
};

export type LegendSpec = {
  color?:
    | { kind: "categorical"; field: string; entries: { value: string; color: string }[] }
    | { kind: "classed"; field: string; classes: { color: string; from: number; to: number }[] }
    | {
        kind: "numeric";
        field: string;
        min: number;
        max: number;
        colorLow: string;
        colorHigh: string;
      };
  size?: { field: string; min: number; max: number; radiusMin: number; radiusMax: number };
  // Même union à trois variantes que `color` ci-dessus (fix I2 de la revue
  // finale SP-27) : le contour a rejoint le remplissage sur la classification
  // numérique côté éditeur (déviation D5, Task 5) et côté rendu
  // (`buildMapPaint`, branche `step`/`interpolate` du contour), mais la
  // légende n'avait jamais suivi — un contour classé ou continu se peignait
  // correctement et n'apparaissait jamais dans la légende.
  stroke?:
    | { kind: "categorical"; field: string; entries: { value: string; color: string }[] }
    | { kind: "classed"; field: string; classes: { color: string; from: number; to: number }[] }
    | {
        kind: "numeric";
        field: string;
        min: number;
        max: number;
        colorLow: string;
        colorHigh: string;
      };
  icon?: { field: string; entries: { value: string; imageId: string }[] };
  advanced?: AdvancedLegend;
};

// SPDX-License-Identifier: Apache-2.0
// Marque blanche du tenant (refonte UI, T14) : résolution côté navigateur pour l'APERÇU en direct
// de l'éditeur (CSSOM sur un sous-arbre). La vérité reste le cœur : il valide (contraste AA
// compris) et sert le CSS statique du look `tenant-<id>` (core/app/looks/brand.py). Mêmes tables
// (brandScales.json, parité vérifiée côté cœur) et même base (look geostudio de resolved.json).
import type { components } from "../api/generated/core-schema";
import { geostudio as base } from "../styles/tokens/build/resolved.json";
import scales from "./brandScales.json";

export type TenantBrand = components["schemas"]["TenantBrand"];
export type AccentPalette = components["schemas"]["AccentPalette"];
export type NeutralPalette = components["schemas"]["NeutralPalette"];
export type BrandMode = "light" | "dark";
export type ResolvedBrand = Record<BrandMode, Record<string, string>>;

const MODES: BrandMode[] = ["light", "dark"];

/** Valeurs résolues de chaque jeton `--gs-*` en clair et en sombre (miroir de `resolve()`). */
export function resolveBrand(brand: TenantBrand): ResolvedBrand {
  const out = {} as ResolvedBrand;
  MODES.forEach((mode, i) => {
    const v: Record<string, string> = { ...base[mode] };
    const put = (name: string, value: string) => (v[`--gs-${name}`] = value);
    const palettes: [Record<string, string> | null | undefined, Record<string, string[]>][] = [
      [brand.accent as unknown as Record<string, string>, scales.accentMap],
      [brand.neutral as unknown as Record<string, string> | null | undefined, scales.neutralMap],
    ];
    for (const [palette, mapping] of palettes) {
      if (!palette) continue;
      for (const [name, steps] of Object.entries(mapping)) put(name, palette[steps[i]]);
    }
    for (const [alias, target] of Object.entries(scales.aliases)) put(alias, v[`--gs-${target}`]);
    const [sm, md, lg] = scales.radius[brand.radius];
    put("radius-sm", sm);
    put("radius-md", md);
    put("radius-lg", lg);
    put("button-radius", md);
    put("field-radius", md);
    put("card-radius", lg);
    put("dialog-radius", lg);
    const [ssm, smd, slg] = scales.shadow[brand.shadow][mode];
    put("shadow-sm", ssm);
    put("shadow-md", smd);
    put("shadow-lg", slg);
    put("card-shadow", ssm);
    put("dialog-shadow", slg);
    const [h, px, gap, pad] = scales.density[brand.density];
    put("control-h", `max(var(--gs-touch-min), ${h} * var(--gs-density))`);
    put("control-px", `calc(${px} * var(--gs-density))`);
    put("gap", `calc(${gap} * var(--gs-density))`);
    put("panel-pad", `calc(${pad} * var(--gs-density))`);
    const [fast, mid, slow, ease, emphasized] = scales.motion[brand.motion];
    put("duration-fast", `max(0.01ms, ${fast} * var(--gs-motion))`);
    put("duration-base", `max(0.01ms, ${mid} * var(--gs-motion))`);
    put("duration-slow", `max(0.01ms, ${slow} * var(--gs-motion))`);
    put("ease-standard", ease);
    put("ease-emphasized", emphasized);
    put("font-ui", scales.fonts[brand.fontUi]);
    put("font-display", scales.fonts[brand.fontDisplay]);
    out[mode] = v;
  });
  return out;
}

/** Pose les valeurs résolues d'un mode sur un élément (aperçu ; le CSSOM n'est pas soumis à la
 *  CSP `style-src`). */
export function applyBrandPreview(el: HTMLElement, values: Record<string, string>): void {
  for (const [name, value] of Object.entries(values)) el.style.setProperty(name, value);
}

export type ContrastFailure = {
  mode: BrandMode;
  fg: string;
  bg: string;
  ratio: string;
  min: string;
};

const PAIR = /(light|dark) : (--gs-[\w-]+) sur (--gs-[\w-]+) = ([\d.]+):1 \(< ([\d.]+)\)/g;

/** Paires fautives d'un refus 422 du cœur (`contraste WCAG AA insuffisant : light : --gs-x sur
 *  --gs-y = 2.10:1 (< 4.5) ; …`), pour un affichage traduit. */
export function contrastFailures(messages: readonly string[]): ContrastFailure[] {
  return messages.flatMap((m) =>
    [...m.matchAll(PAIR)].map(([, mode, fg, bg, ratio, min]) => ({
      mode: mode as BrandMode,
      fg,
      bg,
      ratio,
      min,
    })),
  );
}

// SPDX-License-Identifier: Apache-2.0
import type { CSSProperties } from "react";
import type { Theme, ThemeColors } from "../api/types";
import { bento as defaultLookTokens } from "../styles/tokens/build/resolved.json";

// gs-raw-color-ok-begin: couleurs par défaut du thème d'APP (choisies par l'auteur, pas l'ambiance du studio)
export const DEFAULT_THEME_COLORS: Required<ThemeColors> = {
  primary: "#2563eb",
  background: "#ffffff",
  surface: "#f8fafc",
  text: "#0f172a",
  muted: "#64748b",
  border: "#e2e8f0",
};
// gs-raw-color-ok-end
// i18n-ok: pile de polices CSS (« sans-serif »), pas du français
export const DEFAULT_FONT = "system-ui, sans-serif";
export const DEFAULT_RADIUS = "0.375rem";
export const DEFAULT_SPACE = "0.5rem";

// Maps a sparse Theme onto the fixed set of --gs-* custom properties the
// renderer applies on its root container, filling any absent field with its
// documented default so widgets can always resolve every variable.
// T15 : les couleurs d'auteur portent les noms sémantiques du contrat (--gs-primary, --gs-text…),
// lus par les utilitaires Tailwind (bg-primary, text-text…). Les --gs-color-* restent posés comme
// alias dépréciés du contrat SDK v1 (extensions tierces) ; plus aucun code du shell ne les lit
// (gsColorGuard.test.ts).
export function themeToCssVars(theme: Theme): CSSProperties {
  const colors = { ...DEFAULT_THEME_COLORS, ...theme.colors };
  const names = Object.keys(DEFAULT_THEME_COLORS) as (keyof ThemeColors)[];
  const semantic = Object.fromEntries(names.map((n) => [`--gs-${n}`, colors[n]]));
  const legacy = Object.fromEntries(names.map((n) => [`--gs-color-${n}`, colors[n]]));
  return {
    ...semantic,
    ...legacy,
    "--gs-font": theme.font ?? DEFAULT_FONT,
    "--gs-radius": theme.radius ?? DEFAULT_RADIUS,
    "--gs-space": theme.space ?? DEFAULT_SPACE,
  } as CSSProperties;
}

// AUD-126 : les états ok/warn/danger/accent/ai (et le texte qui s'y pose, l'anneau de focus)
// suivent le fond de l'APP, pas l'ambiance du studio — sinon en studio sombre un message
// d'erreur rose pâle tombait sur fond blanc (~2,6:1). Valeurs lues dans la sortie du générateur
// (T10 : fin des 22 hex recopiés), pour le look par défaut : le look de la toile ne dépend pas
// du réglage de l'utilisateur qui la regarde. Import nommé (en tête) : seul ce look entre dans le
// bundle ; theme.test vérifie qu'il reste DEFAULT_LOOK.

const APP_SEMANTIC = [
  ...["accent", "accent-soft", "accent-ink", "on-accent", "focus"],
  ...["ai", "ai-soft", "ok", "ok-soft", "warn", "warn-soft"],
  ...["danger", "danger-soft", "on-danger"],
].map((n) => `--gs-${n}` as const);
const pick = (mode: Record<string, string>) =>
  Object.fromEntries(APP_SEMANTIC.map((n) => [n, mode[n]]));
const SEMANTIC_LIGHT = pick(defaultLookTokens.light);
const SEMANTIC_DARK = pick(defaultLookTokens.dark);

// P33.02 : la toile d'une app porte son propre thème (clair par défaut) ; les
// classes sémantiques du shell (text-ink-2, bg-surface…) qui s'y trouvent
// doivent le suivre, sinon un shell en thème sombre y dépose du texte clair
// sur fond clair. On rebranche donc les jetons du shell sur ceux de l'app.
export function themeToShellTokens(theme: Theme): CSSProperties {
  const colors = { ...DEFAULT_THEME_COLORS, ...theme.colors };
  const luminance = relativeLuminance(colors.background);
  const semantic = luminance !== null && luminance < 0.4 ? SEMANTIC_DARK : SEMANTIC_LIGHT;
  return {
    ...semantic,
    "--gs-background": colors.background,
    "--gs-surface": colors.surface,
    "--gs-raised": colors.background,
    "--gs-ink": colors.text,
    "--gs-ink-2": colors.muted,
    "--gs-ink-3": colors.muted,
    "--gs-muted": colors.muted,
    "--gs-rule": colors.border,
    "--gs-rule-2": colors.border,
    "--gs-control": colors.muted,
    color: colors.text,
  } as CSSProperties;
}

// REV-284(e) : ratio de contraste WCAG 2.x entre deux couleurs #rgb/#rrggbb
// (format de <input type="color">) ; null pour tout autre format.
export function contrastRatio(a: string, b: string): number | null {
  const la = relativeLuminance(a);
  const lb = relativeLuminance(b);
  if (la === null || lb === null) return null;
  const [hi, lo] = la > lb ? [la, lb] : [lb, la];
  return (hi + 0.05) / (lo + 0.05);
}

function relativeLuminance(color: string): number | null {
  const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(color.trim());
  if (!m) return null;
  const hex = m[1].length === 3 ? [...m[1]].map((c) => c + c).join("") : m[1];
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

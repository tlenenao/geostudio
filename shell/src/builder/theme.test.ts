// SPDX-License-Identifier: Apache-2.0
import resolved from "../styles/tokens/build/resolved.json";
import { DEFAULT_LOOK } from "../lib/theme";
import { expect, test } from "vitest";
import {
  themeToCssVars,
  themeToShellTokens,
  contrastRatio,
  DEFAULT_THEME_COLORS,
  DEFAULT_FONT,
  DEFAULT_RADIUS,
  DEFAULT_SPACE,
} from "./theme";

test("an empty theme resolves to all documented defaults", () => {
  const vars = themeToCssVars({});
  expect(vars).toMatchObject({
    "--gs-primary": DEFAULT_THEME_COLORS.primary,
    "--gs-background": DEFAULT_THEME_COLORS.background,
    "--gs-surface": DEFAULT_THEME_COLORS.surface,
    "--gs-text": DEFAULT_THEME_COLORS.text,
    "--gs-muted": DEFAULT_THEME_COLORS.muted,
    "--gs-border": DEFAULT_THEME_COLORS.border,
    "--gs-font": DEFAULT_FONT,
    "--gs-radius": DEFAULT_RADIUS,
    "--gs-space": DEFAULT_SPACE,
  });
});

test("a partial theme overrides only the fields it sets", () => {
  const vars = themeToCssVars({ colors: { primary: "#ff0000" }, radius: "1rem" });
  expect(vars).toMatchObject({
    "--gs-primary": "#ff0000",
    "--gs-background": DEFAULT_THEME_COLORS.background, // untouched
    "--gs-radius": "1rem",
    "--gs-space": DEFAULT_SPACE, // untouched
  });
});

test("a fully specified theme is passed through verbatim", () => {
  const theme = {
    colors: {
      primary: "#111111",
      background: "#222222",
      surface: "#333333",
      text: "#444444",
      muted: "#555555",
      border: "#666666",
    },
    font: "Georgia, serif",
    radius: "0px",
    space: "1rem",
  };
  expect(themeToCssVars(theme)).toEqual({
    "--gs-primary": "#111111",
    "--gs-background": "#222222",
    "--gs-surface": "#333333",
    "--gs-text": "#444444",
    "--gs-muted": "#555555",
    "--gs-border": "#666666",
    "--gs-font": "Georgia, serif",
    "--gs-radius": "0px",
    "--gs-space": "1rem",
    // T15 : alias dépréciés du contrat SDK, mêmes valeurs que les noms sémantiques.
    "--gs-color-primary": "#111111",
    "--gs-color-background": "#222222",
    "--gs-color-surface": "#333333",
    "--gs-color-text": "#444444",
    "--gs-color-muted": "#555555",
    "--gs-color-border": "#666666",
  });
});

test("contrastRatio : ratios WCAG de référence", () => {
  expect(contrastRatio("#ffffff", "#000000")).toBeCloseTo(21, 5);
  expect(contrastRatio("#000", "#fff")).toBeCloseTo(21, 5);
  expect(contrastRatio("#ffffff", "#ffffff")).toBe(1);
  expect(contrastRatio("red", "#ffffff")).toBeNull();
});

test("contrastRatio : la couleur atténuée par défaut passe AA sur le fond par défaut", () => {
  expect(
    contrastRatio(DEFAULT_THEME_COLORS.muted, DEFAULT_THEME_COLORS.background),
  ).toBeGreaterThanOrEqual(4.5);
});

test("AUD-126 : états sémantiques de l'app, contraste >= 4,5 sur son propre fond (clair et sombre)", () => {
  const light = themeToShellTokens({}) as Record<string, string>;
  expect(contrastRatio(light["--gs-danger"], DEFAULT_THEME_COLORS.background)).toBeGreaterThan(4.5);
  expect(contrastRatio(light["--gs-warn"], DEFAULT_THEME_COLORS.background)).toBeGreaterThan(4.5);
  const dark = themeToShellTokens({ colors: { background: "#0b0f14" } }) as Record<string, string>;
  expect(contrastRatio(dark["--gs-danger"], "#0b0f14")).toBeGreaterThan(4.5);
  expect(contrastRatio(dark["--gs-ok"], "#0b0f14")).toBeGreaterThan(4.5);
});

// Revue T1-T7 : on-accent, on-danger et focus héritaient de l'ambiance du STUDIO (ou de l'OS
// en export statique) — studio sombre + app claire : bouton 3,14:1, anneau de focus 2,47:1.
test.each([
  ["app claire", {}, DEFAULT_THEME_COLORS.surface],
  ["app sombre", { colors: { background: "#0b0f14", surface: "#111827" } }, "#111827"],
])(
  "%s : texte sur accent/danger et anneau de focus suivent l'app, pas le studio",
  (_label, theme, surface) => {
    const v = themeToShellTokens(theme) as Record<string, string>;
    expect(contrastRatio(v["--gs-on-accent"], v["--gs-accent"])).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio(v["--gs-on-danger"], v["--gs-danger"])).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio(v["--gs-focus"], surface)).toBeGreaterThanOrEqual(3);
  },
);

// T10 : les jetons sémantiques de la toile viennent de la sortie du générateur (look par défaut),
// plus de copie en dur qui dériverait.
test("parité : états sémantiques de la toile = resolved.json du look par défaut, clair et sombre", () => {
  const light = themeToShellTokens({}) as Record<string, string>;
  const dark = themeToShellTokens({ colors: { background: "#0b0f14" } }) as Record<string, string>;
  const names = ["accent", "accent-soft", "accent-ink", "on-accent", "focus", "ai", "ai-soft"]
    .concat(["ok", "ok-soft", "warn", "warn-soft", "danger", "danger-soft", "on-danger"])
    .map((n) => `--gs-${n}`);
  const tokens = resolved as Record<string, Record<"light" | "dark", Record<string, string>>>;
  for (const n of names) {
    expect(light[n], n).toBe(tokens[DEFAULT_LOOK].light[n]);
    expect(dark[n], n).toBe(tokens[DEFAULT_LOOK].dark[n]);
  }
});

// --- Look propre à l'app ---

test("appLookAttr : look connu tel quel, inconnu ignoré, marque absente → look par défaut", async () => {
  const { appLookAttr } = await import("./theme");
  expect(appLookAttr("nordique")).toBe("nordique");
  expect(appLookAttr("bento")).toBe("bento");
  expect(appLookAttr(null)).toBeNull();
  expect(appLookAttr(undefined)).toBeNull();
  expect(appLookAttr("aurore" as never)).toBeNull();
  expect(appLookAttr("tenant")).toBe(DEFAULT_LOOK);
});

test("canvasStyle sous un look : aucun jeton masqué, variables d'app rebranchées sur le look", async () => {
  const { canvasStyle, effectiveTheme } = await import("./theme");
  const theme = { colors: { primary: "#ff0000", background: "#000000" }, space: "1rem" };
  const style = canvasStyle(theme, true) as Record<string, string>;
  for (const masked of ["--gs-primary", "--gs-background", "--gs-ink", "--gs-accent"])
    expect(style).not.toHaveProperty(masked);
  expect(style).toMatchObject({
    "--gs-color-primary": "var(--gs-primary)",
    "--gs-font": "var(--gs-font-ui)",
    "--gs-radius": "var(--gs-radius-md)",
    "--gs-space": "1rem",
    color: "var(--gs-ink)",
  });
  expect(effectiveTheme(theme, true)).toEqual({ space: "1rem" });
  // Sans look : thème d'auteur inchangé.
  expect(canvasStyle(theme, false)).toMatchObject({ "--gs-primary": "#ff0000" });
  expect(effectiveTheme(theme, false)).toBe(theme);
});

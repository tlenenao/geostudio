// SPDX-License-Identifier: Apache-2.0
/**
 * Contrat des jetons, vérifié sur la sortie du générateur (`tokens/build/resolved.json`,
 * cf. scripts/build-tokens.mjs) pour CHAQUE look.
 *
 * Le bug classique d'une page à deux thèmes est un jeton défini dans une seule ambiance : la
 * page rend alors du texte d'une ambiance sur le fond de l'autre. Le générateur émet les mêmes
 * jetons dans les trois blocs par construction ; ce test le garde mécaniquement, avec le
 * contraste WCAG (REV-176, P33.07, P33.08), plutôt que de compter sur la relecture.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import resolvedJson from "./tokens/build/resolved.json";
import { DEFAULT_LOOK } from "../lib/theme";

// NOTE : ne pas résoudre ces chemins via `new URL("./x", import.meta.url)` : sous jsdom, Vitest
// substitue à `URL` une classe qui résout contre `http://localhost:3000` (fileURLToPath lève).
const here = dirname(fileURLToPath(import.meta.url));
const read = (p: string) => readFileSync(join(here, p), "utf8");
const css = read("tokens.css");

type Mode = Record<string, string>;
const resolved = resolvedJson as Record<string, { light: Mode; dark: Mode }>;
const LOOKS = Object.entries(resolved);

function relativeLuminance(hex: string): number {
  const [r, g, b] = [hex.slice(1, 3), hex.slice(3, 5), hex.slice(5, 7)].map(
    (h) => parseInt(h, 16) / 255,
  );
  const linearize = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * linearize(r) + 0.7152 * linearize(g) + 0.0722 * linearize(b);
}

function contrastRatio(a: string, b: string): number {
  const [lA, lB] = [relativeLuminance(a), relativeLuminance(b)];
  const [hi, lo] = lA >= lB ? [lA, lB] : [lB, lA];
  return (hi + 0.05) / (lo + 0.05);
}

function block(source: string, selector: string): string {
  const start = source.indexOf(selector);
  expect(start, `bloc introuvable : ${selector}`).toBeGreaterThan(-1);
  const open = source.indexOf("{", start);
  let depth = 0;
  for (let i = open; i < source.length; i += 1) {
    if (source[i] === "{") depth += 1;
    if (source[i] === "}") {
      depth -= 1;
      if (depth === 0) return source.slice(open + 1, i);
    }
  }
  throw new Error(`bloc non fermé : ${selector}`);
}

const names = (source: string) =>
  new Set([...source.matchAll(/(--gs-[a-z0-9-]+)\s*:/g)].map((m) => m[1]));

describe("contrat des jetons", () => {
  it("le look par défaut existe, l'héritage « geostudio » reste disponible", () => {
    expect(Object.keys(resolved[DEFAULT_LOOK].light).length).toBeGreaterThan(20);
    expect(resolved.geostudio).toBeDefined();
  });

  it.each(LOOKS)("%s : les deux ambiances déclarent exactement les mêmes jetons", (_l, v) => {
    expect(Object.keys(v.dark).sort()).toEqual(Object.keys(v.light).sort());
  });

  it("le CSS du look par défaut redéfinit en sombre (système ET explicite) chaque jeton qui change", () => {
    // DEFAULT_LOOK de lib/theme.ts et celui du générateur doivent coïncider : seul le CSS du
    // look par défaut porte :root:not([data-look]).
    const generated = read(`tokens/build/${DEFAULT_LOOK}.css`);
    for (const other of Object.keys(resolved).filter((l) => l !== DEFAULT_LOOK))
      expect(read(`tokens/build/${other}.css`)).not.toContain(":root:not([data-look])");
    const { light, dark } = resolved[DEFAULT_LOOK];
    const changed = Object.keys(dark).filter((k) => dark[k] !== light[k]);
    expect(changed.length).toBeGreaterThan(20);
    const lightNames = names(block(generated, ":root:not([data-look]),"));
    const system = names(block(generated, ':root:not([data-look]):not([data-theme="light"])'));
    const explicit = names(block(generated, ':root:not([data-look])[data-theme="dark"]'));
    expect([...lightNames].sort()).toEqual(Object.keys(light).sort());
    expect([...system].sort()).toEqual(changed.sort());
    expect([...explicit].sort()).toEqual(changed.sort());
  });

  it("porte les six noms du contrat partagé avec le Theme des apps, la carte et l'élévation", () => {
    // spec §5.1 — c'est ce qui rend la marque blanche possible sans second système
    const required = [
      ...["primary", "background", "surface", "text", "muted", "border"],
      ...["map-land", "map-alt", "map-water", "map-road"],
      ...["shadow-sm", "shadow-md", "shadow-lg"],
    ];
    for (const [look, v] of LOOKS)
      for (const name of required)
        expect(v.light[`--gs-${name}`], `${look} : --gs-${name} absent`).toBeDefined();
  });

  it("tokens.css ne déclare plus aucune valeur : il importe la sortie générée", () => {
    expect(css).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
    expect(css).not.toMatch(/--gs-[a-z0-9-]+\s*:/);
    for (const f of [`${DEFAULT_LOOK}.css`, "modes.css", "tailwind-theme.css"])
      expect(css).toContain(`@import "./tokens/build/${f}"`);
  });

  it("seul le look par défaut est dans la feuille initiale ; les autres, chargés à la demande", () => {
    const theme = read("../lib/theme.ts");
    for (const [look] of LOOKS.filter(([l]) => l !== DEFAULT_LOOK)) {
      expect(css, look).not.toContain(`tokens/build/${look}.css`);
      expect(theme, look).toContain(`import("../styles/tokens/build/${look}.css")`);
    }
  });
});

describe.each(LOOKS)("contraste WCAG — look %s", (_look, v) => {
  const AMBIANCES: [string, Mode][] = [
    ["clair", v.light],
    ["sombre", v.dark],
  ];
  const ratio = (m: Mode, fg: string, bg: string) =>
    contrastRatio(m[`--gs-${fg}`], m[`--gs-${bg}`]);
  const SURFACES = ["background", "surface", "raised", "sunken"];

  it.each(AMBIANCES)("%s : ink/ink-2/ink-3 >= 4.5:1 sur toutes les surfaces", (_a, m) => {
    for (const fg of ["ink", "ink-2", "ink-3"])
      for (const bg of SURFACES)
        expect(ratio(m, fg, bg), `--gs-${fg} sur --gs-${bg}`).toBeGreaterThanOrEqual(4.5);
  });

  it.each(AMBIANCES)("%s : ink-3 et warn >= 4.5:1 sur les surfaces teintées", (_a, m) => {
    for (const fg of ["ink-3", "warn"])
      for (const bg of [
        "accent-soft",
        ...(fg === "warn" ? ["warn-soft"] : ["warn-soft", "danger-soft", "ok-soft", "ai-soft"]),
      ])
        expect(ratio(m, fg, bg), `--gs-${fg} sur --gs-${bg}`).toBeGreaterThanOrEqual(4.5);
  });

  it.each(AMBIANCES)("%s : texte sur accent/danger (on-accent, on-danger) >= 4.5:1", (_a, m) => {
    expect(ratio(m, "on-accent", "accent")).toBeGreaterThanOrEqual(4.5);
    expect(ratio(m, "on-danger", "danger")).toBeGreaterThanOrEqual(4.5);
  });

  it.each(AMBIANCES)("%s : contour des champs (--gs-control) >= 3:1 sur les surfaces", (_a, m) => {
    for (const bg of SURFACES)
      expect(ratio(m, "control", bg), `--gs-control sur --gs-${bg}`).toBeGreaterThanOrEqual(3);
  });
});

describe.each(LOOKS)("contraste vérifié par jeton (F06) — look %s", (_look, v) => {
  // Chaque jeton qui sert d'encre est vérifié sur chaque fond où il peut tomber, et chaque
  // remplissage plein (boutons, pastilles) sous l'encre qui le porte. L'égalité des blocs sombres
  // système et explicite est gardée par « contrat des jetons » ci-dessus.
  const AMBIANCES: [string, Mode][] = [
    ["clair", v.light],
    ["sombre", v.dark],
  ];
  const INKS = [
    ...["ink", "ink-2", "ink-3", "text", "muted", "primary", "accent", "accent-ink"],
    ...["ai", "ok", "warn", "danger"],
  ];
  const GROUNDS = [
    ...["background", "surface", "raised", "sunken"],
    ...["accent-soft", "ai-soft", "ok-soft", "warn-soft", "danger-soft"],
  ];
  // Remplissage plein -> encre posée dessus par le kit (Button, Badge, pastilles).
  const FILLS: [string, string][] = [
    ["accent", "on-accent"],
    ["primary", "on-accent"],
    ["danger", "on-danger"],
    ["ok", "surface"],
    ["ai", "surface"],
  ];

  it.each(AMBIANCES)("%s : toute encre >= 4.5:1 sur tout fond", (_a, m) => {
    for (const fg of INKS)
      for (const bg of GROUNDS) {
        const r = contrastRatio(m[`--gs-${fg}`], m[`--gs-${bg}`]);
        expect(r, `--gs-${fg} sur --gs-${bg} : ${r.toFixed(2)}:1`).toBeGreaterThanOrEqual(4.5);
      }
  });

  it.each(AMBIANCES)("%s : encre >= 4.5:1 sur tout remplissage plein", (_a, m) => {
    for (const [bg, fg] of FILLS) {
      const r = contrastRatio(m[`--gs-${fg}`], m[`--gs-${bg}`]);
      expect(r, `--gs-${fg} sur --gs-${bg} : ${r.toFixed(2)}:1`).toBeGreaterThanOrEqual(4.5);
    }
  });
});

// Distinction accent/danger (dette « écart de teinte », ARCHITECTURE-ABSTRACTION §8.1 de l'étude
// du 2026-12-24) : le contraste WCAG ne dit rien de la ressemblance entre « Créer » et « Supprimer ».
// Mesuré en OKLab (Ottosson), vision normale et vision dichromate simulée (Machado 2009,
// sévérité 1, en RGB linéaire). Sans cette garde, Terroir (sauge contre brique à luminance égale)
// tombait à ΔE 0,013 en sombre pour un deutéranope (seuil de perception ~0,02).
const toLinear = (hex: string) =>
  [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
const mul = (m: number[][], v: number[]) =>
  m.map((row) => row.reduce((s, x, j) => s + x * v[j], 0));
function oklab(rgb: number[]): number[] {
  const [r, g, b] = rgb.map((c) => Math.min(Math.max(c, 0), 1));
  const lms = mul(
    [
      [0.4122214708, 0.5363325363, 0.0514459929],
      [0.2119034982, 0.6806995451, 0.1073969566],
      [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    [r, g, b],
  ).map(Math.cbrt);
  return mul(
    [
      [0.2104542553, 0.793617785, -0.0040720468],
      [1.9779984951, -2.428592205, 0.4505937099],
      [0.0259040371, 0.7827717662, -0.808675766],
    ],
    lms,
  );
}
const DICHROMACY: Record<string, number[][]> = {
  deutéranopie: [
    [0.367322, 0.860646, -0.227968],
    [0.280085, 0.672501, 0.047413],
    [-0.01182, 0.04294, 0.968881],
  ],
  protanopie: [
    [0.152286, 1.052583, -0.204868],
    [0.114503, 0.786281, 0.099216],
    [-0.003882, -0.048116, 1.051998],
  ],
};
const deltaE = (a: number[], b: number[]) => Math.hypot(...a.map((x, i) => x - b[i]));
const hueAngle = ([, a, b]: number[]) => (Math.atan2(b, a) * 180) / Math.PI;

describe.each(LOOKS)("distinction accent/danger — look %s", (_look, v) => {
  // ponytail: seuils calibrés sur les looks livrés et le cas d'école Aurore (prototype, ΔH 20°
  // « se ressemblent ») ; à revoir si un look légitime les rate (revue humaine, pas baisse aveugle).
  const MIN_HUE_DEG = 60;
  const MIN_DICHROMAT_DE = 0.06; // ~3 seuils de perception ; geostudio hérité : 0,069 en sombre
  it.each([
    ["clair", v.light],
    ["sombre", v.dark],
  ] as [string, Mode][])("%s : teintes éloignées et distinctes en vision dichromate", (_a, m) => {
    const [acc, dng] = [toLinear(m["--gs-accent"]), toLinear(m["--gs-danger"])];
    const dh = Math.abs(hueAngle(oklab(acc)) - hueAngle(oklab(dng))) % 360;
    expect(Math.min(dh, 360 - dh), "écart de teinte OKLCH").toBeGreaterThanOrEqual(MIN_HUE_DEG);
    for (const [name, matrix] of Object.entries(DICHROMACY)) {
      const de = deltaE(oklab(mul(matrix, acc)), oklab(mul(matrix, dng)));
      expect(de, `ΔE OKLab en ${name} : ${de.toFixed(3)}`).toBeGreaterThanOrEqual(MIN_DICHROMAT_DE);
    }
  });
});

describe("réduction de mouvement (D42, prefers-reduced-motion)", () => {
  it("neutralise globalement animations et transitions quand le visiteur préfère un mouvement réduit", () => {
    const mediaBlock = block(css, "@media (prefers-reduced-motion: reduce)");
    expect(mediaBlock).toMatch(/animation-duration:\s*0\.01ms\s*!important/);
    expect(mediaBlock).toMatch(/transition-duration:\s*0\.01ms\s*!important/);
  });

  it("le choix explicite data-motion l'emporte sur l'OS dans les deux sens (T6)", () => {
    expect(block(css, "@media (prefers-reduced-motion: reduce)")).toContain(
      ':root:not([data-motion="full"])',
    );
    expect(block(css, ':root[data-motion="reduced"] *')).toMatch(
      /animation-duration:\s*0\.01ms\s*!important/,
    );
  });

  it("l'entrée animée et la transition par défaut lisent les jetons de mouvement", () => {
    expect(css).toMatch(/--animate-gs-enter:\s*gs-enter var\(--gs-duration-base\)/);
    const tw = read("tokens/build/tailwind-theme.css");
    expect(tw).toContain("--default-transition-duration: var(--gs-duration-base);");
    expect(tw).toContain("--default-transition-timing-function: var(--gs-ease-standard);");
  });
});

describe("contraste forcé", () => {
  it("rétablit un contour de focus visible sous forced-colors: active", () => {
    const forced = block(css, "@media (forced-colors: active)");
    expect(forced).toMatch(/:focus-visible\s*\{[^}]*outline:\s*2px solid Highlight/);
  });
});

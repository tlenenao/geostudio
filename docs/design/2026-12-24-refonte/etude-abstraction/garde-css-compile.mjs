#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Prototype de garde-fou n°2 : audit du CSS RÉELLEMENT produit par Tailwind pour le shell.
// Il ne lit pas les classes (cva, gabarits, concaténations : un grep les rate) mais la
// sortie compilée : toute déclaration de couleur / rayon / ombre / police / durée dont la
// valeur n'est pas un var(--gs-*) (ou un mot-clé neutre) est une fuite de style codé en dur.
//
// Usage : node docs/design/2026-12-24-refonte/etude-abstraction/garde-css-compile.mjs
//         (depuis la racine du dépôt ; utilise @tailwindcss/node et oxide de shell/node_modules)
// Sortie : un décompte par propriété ; code 1 si un décompte dépasse le cliquet BASELINE.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SHELL = join(dirname(fileURLToPath(import.meta.url)), "../../../../shell");
const require = createRequire(join(SHELL, "package.json"));
const { compile } = require("@tailwindcss/node");
const { Scanner } = require("@tailwindcss/oxide");

const src = join(SHELL, "src");
const compiler = await compile(readFileSync(join(src, "index.css"), "utf8"), { base: src, onDependency() {} });
const candidates = new Scanner({ sources: [{ base: src, pattern: "**/*", negated: false }] }).scan();
// GS_EXTRA=bg-red-500,rounded-xl : injecte des classes pour vérifier que la garde mord (falsification).
const css = compiler.build([...candidates, ...(process.env.GS_EXTRA?.split(",") ?? [])]);

const WATCHED = /^(color|background-color|border(-[a-z]+)*-color|outline-color|fill|stroke|--tw-shadow|border(-[a-z]+)*-radius|font-family|transition-duration|--tw-duration|transition-timing-function|--tw-ease)$/;
// Accepté : un jeton --gs-*, une couleur Tailwind rebranchée sur un --gs-*, la mécanique interne
// de Tailwind, un mot-clé neutre, color-mix() d'un --gs-* (modificateur d'opacité /40).
const GS_COLORS = "primary|background|surface|raised|sunken|ink|rule|control|accent|on-accent|focus|scrim|ai|ok|warn|danger|on-danger|map";
const OK = new RegExp(
  `^(var\\(--(gs-|tw-|default-|font-)|color-mix\\(in oklab, currentcolor|var\\(--color-(${GS_COLORS})\\b|color-mix\\(in oklab, var\\(--(gs-|color-(${GS_COLORS})\\b))` +
    `|^(inherit|currentcolor|transparent|none|0|initial|unset|calc\\(infinity \\* 1px\\))$`,
  "i",
);

const leaks = {};
for (const m of css.matchAll(/([^{};]+)\{([^{}]*)\}/g)) {
  const selector = m[1].trim();
  if (selector.startsWith("@font-face") || selector.startsWith("@media (prefers-reduced-motion")) continue;
  for (const decl of m[2].split(";")) {
    const i = decl.indexOf(":");
    if (i < 0) continue;
    const prop = decl.slice(0, i).trim();
    const value = decl.slice(i + 1).trim().replace(/\s*!important$/, "");
    if (!WATCHED.test(prop) || OK.test(value) || selector.startsWith("*")) continue;
    (leaks[prop] ??= []).push(`${selector.slice(0, 50)} → ${value.slice(0, 60)}`);
  }
}

// Cliquet : relevé du 2026-12-23 sur dev (40f94a50d). Ne peut que baisser.
const BASELINE = { "border-radius": 5, "font-family": 1, color: 2, "background-color": 4, "--tw-shadow": 1, "outline-color": 1 };
let failed = false;
console.log(`CSS compilé : ${(css.length / 1024).toFixed(1)} Ko, ${candidates.length} candidats scannés`);
for (const prop of new Set([...Object.keys(leaks), ...Object.keys(BASELINE)])) {
  const n = leaks[prop]?.length ?? 0;
  const max = BASELINE[prop] ?? 0;
  const flag = n > max ? "✗ RÉGRESSION" : n < max ? "↓ abaisser le cliquet" : "=";
  if (n > max) failed = true;
  console.log(`${prop.padEnd(18)} ${String(n).padStart(3)} fuite(s) (cliquet ${max}) ${flag}`);
  for (const l of leaks[prop] ?? []) console.log(`    ${l}`);
}
process.exit(failed ? 1 : 0);

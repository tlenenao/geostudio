#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Garde G2 de la refonte UI (étude ARCHITECTURE-ABSTRACTION §6) : audit du CSS RÉELLEMENT produit
// par Tailwind pour le shell. Il ne lit pas les classes (cva, gabarits, concaténations : un grep
// les rate) mais la sortie compilée : toute déclaration de couleur, rayon, ombre, police, durée ou
// courbe dont la valeur n'est pas un var(--gs-*) (ou un mot-clé neutre) est un style codé en dur
// qui ne suivra pas le look.
//
// Cliquet : BASELINE fige le nombre de fuites par propriété. Une hausse échoue (régression) ;
// une baisse échoue aussi tant que BASELINE n'est pas abaissée (le cliquet ne recule pas).
// Falsification : GS_EXTRA=bg-red-500,rounded-xl node scripts/check-compiled-css.mjs → code 1.
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { DEFAULT_LOOK } from "./build-tokens.mjs";

// Relevé du 2026-12-24 après T5. Fuites motivées par un pragma gs-raw-color-ok côté source :
// - color/background-color : `text-white`/`bg-white`/`bg-black` (impression, texte posé sur
//   --gs-primary de la toile, couleur d'auteur d'app et non ambiance du studio) ;
export const BASELINE = {
  "background-color": 2,
  color: 2,
};

const WATCHED =
  /^(color|background-color|border(-[a-z]+)*-color|outline-color|fill|stroke|--tw-shadow|--tw-shadow-color|--tw-ring-color|--tw-ring-offset-color|--tw-gradient-(from|via|to)|caret-color|accent-color|text-decoration-color|border(-[a-z]+)*-radius|font-family|transition-duration|--tw-duration|transition-timing-function|--tw-ease)$/;
// Accepté : un jeton --gs-*, une couleur Tailwind rebranchée sur un --gs-*, la mécanique interne
// de Tailwind, un mot-clé neutre (0.01ms = plancher du mouvement réduit), color-mix() d'un --gs-* (modificateur d'opacité /40).
const GS_COLORS =
  "primary|background|surface|raised|sunken|ink|rule|control|accent|on-accent|focus|scrim|ai|ok|warn|danger|on-danger|map|text|muted|border";
const OK = new RegExp(
  `^(var\\(--(gs-|tw-|default-|font-)|color-mix\\(in oklab, currentcolor|var\\(--color-(${GS_COLORS})\\b|color-mix\\(in oklab, var\\(--(gs-|color-(${GS_COLORS})\\b))` +
    `|^(inherit|currentcolor|transparent|none|0|0\\.01ms|initial|unset|calc\\(infinity \\* 1px\\))$`,
  "i",
);

/** Fuites par propriété : { prop: ["sélecteur → valeur", …] }. */
export function auditCss(css) {
  const leaks = {};
  for (const m of css.matchAll(/([^{};]+)\{([^{}]*)\}/g)) {
    const selector = m[1].trim();
    if (selector.startsWith("@font-face") || selector.startsWith("*")) continue;
    for (const decl of m[2].split(";")) {
      const i = decl.indexOf(":");
      if (i < 0) continue;
      const prop = decl.slice(0, i).trim();
      const value = decl
        .slice(i + 1)
        .trim()
        .replace(/\s*!important$/, "");
      if (!WATCHED.test(prop) || OK.test(value)) continue;
      (leaks[prop] ??= []).push(`${selector.slice(0, 60)} → ${value.slice(0, 60)}`);
    }
  }
  return leaks;
}

/** Compare au cliquet : { regressions: [prop…], stale: [prop…] }. */
export function compare(leaks, baseline) {
  const props = new Set([...Object.keys(leaks), ...Object.keys(baseline)]);
  const regressions = [];
  const stale = [];
  for (const p of props) {
    const n = leaks[p]?.length ?? 0;
    const max = baseline[p] ?? 0;
    if (n > max) regressions.push(p);
    if (n < max) stale.push(p);
  }
  return { regressions, stale };
}

async function compileShellCss() {
  const shell = join(dirname(fileURLToPath(import.meta.url)), "..");
  const src = join(shell, "src");
  // Dépendances de @tailwindcss/vite, donc toujours installées avec lui.
  const { compile } = await import("@tailwindcss/node");
  const { Scanner } = await import("@tailwindcss/oxide");
  const compiler = await compile(readFileSync(join(src, "index.css"), "utf8"), {
    base: src,
    onDependency() {},
  });
  // Mêmes sources que @tailwindcss/vite : racine du projet Vite (shell/) + directives @source.
  const root =
    compiler.root === "none"
      ? []
      : compiler.root === null
        ? [{ base: shell, pattern: "**/*", negated: false }]
        : [{ ...compiler.root, negated: false }];
  const candidates = new Scanner({ sources: [...root, ...compiler.sources] }).scan();
  // Les looks non défaut (et leurs polices) sont hors de index.css, chargés à la demande par
  // src/lib/theme.ts : audités aussi, sinon une fuite y échapperait au cliquet.
  const lazy = readdirSync(join(src, "styles/tokens/build"))
    .filter((f) => f.endsWith(".css") && !["modes.css", "tailwind-theme.css"].includes(f))
    .filter((f) => f !== `${DEFAULT_LOOK}.css`)
    .map((f) => join(src, "styles/tokens/build", f))
    .concat(readdirSync(join(src, "styles/fonts")).map((f) => join(src, "styles/fonts", f)));
  return (
    compiler.build([...candidates, ...(process.env.GS_EXTRA?.split(",") ?? [])]) +
    lazy.map((f) => readFileSync(f, "utf8").replace(/\/\*[\s\S]*?\*\//g, "")).join("\n")
  );
}

export async function main() {
  const leaks = auditCss(await compileShellCss());
  const { regressions, stale } = compare(leaks, BASELINE);
  for (const p of regressions) {
    console.error(`✗ ${p} : ${leaks[p].length} fuite(s), cliquet ${BASELINE[p] ?? 0}`);
    for (const l of leaks[p]) console.error(`    ${l}`);
  }
  for (const p of stale)
    console.error(
      `✗ ${p} : ${leaks[p]?.length ?? 0} fuite(s) < cliquet ${BASELINE[p]} — abaisser BASELINE`,
    );
  if (regressions.length || stale.length) {
    console.error(
      "Style codé en dur dans le CSS compilé : passer par un jeton --gs-* (cf. src/styles/tokens/).",
    );
    return 1;
  }
  const total = Object.values(leaks).reduce((n, l) => n + l.length, 0);
  console.log(`OK : CSS compilé sans nouvelle fuite de style (${total} fuite(s) au cliquet).`);
  return 0;
}

const isMain = process.argv[1] && import.meta.url === `file://${process.argv[1]}`;
if (isMain) process.exit(await main());

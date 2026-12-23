#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Prototype — générateur de jetons GeoStudio, sans dépendance (Node >= 20).
//
//   node build-tokens.mjs           écrit build/*.css, build/resolved.json
//   node build-tokens.mjs --check   n'écrit rien ; échoue si build/ est périmé
//                                   (même patron que la dérive OpenAPI -> types TS)
//
// Entrées : tokens.json (look par défaut « geostudio ») + themes/*.json (surcharges).
// Sorties :
//   build/<look>.css          un bloc par look : clair + sombre (système et explicite)
//   build/modes.css           densité et mouvement (indépendants du look)
//   build/tailwind-theme.css  @theme inline : NE CHANGE PAS quand on ajoute un look
//   build/resolved.json       valeurs résolues (tests de contraste, MapLibre, theme.ts, cœur)
// Échoue si : clé sémantique/composant inconnue dans un thème (faute de frappe),
// référence cassée ou circulaire, contraste WCAG sous le seuil, littéral dans components.css.
import { readFileSync, readdirSync, writeFileSync, mkdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const CHECK = process.argv.includes("--check");
const errors = [];
const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));
const isLeaf = (n) => n && typeof n === "object" && "$value" in n;

// --- 1. Charger et fusionner -------------------------------------------------
const base = readJson(join(HERE, "tokens.json"));

function merge(target, patch, path, look) {
  for (const [k, v] of Object.entries(patch)) {
    if (k.startsWith("$") && k !== "$value" && k !== "$extensions") continue;
    const p = [...path, k];
    // Un thème peut AJOUTER des primitives, jamais inventer un jeton sémantique/composant.
    if (!(k in target) && p[0] !== "primitive" && !k.startsWith("$"))
      errors.push(`${look} : jeton inconnu ${p.join(".")} (le contrat est défini par tokens.json)`);
    if (v && typeof v === "object" && !Array.isArray(v) && target[k] && typeof target[k] === "object")
      merge(target[k], v, p, look);
    else target[k] = structuredClone(v);
  }
}

const looks = { geostudio: base };
for (const f of readdirSync(join(HERE, "themes")).filter((f) => f.endsWith(".json")).sort()) {
  const name = f.replace(/\.json$/, "");
  const tree = structuredClone(base);
  const patch = readJson(join(HERE, "themes", f));
  // Une palette primitive surchargée doit l'être EN ENTIER : sinon le look hérite en silence
  // de teintes du look par défaut (vécu sur ce prototype : carte sarcelle dans « Aurore » sombre).
  for (const [g, keys] of Object.entries(patch.primitive?.color ?? {}))
    for (const k of Object.keys(base.primitive.color[g] ?? {}))
      if (!(k in keys)) errors.push(`${name} : palette primitive.color.${g} incomplète (manque ${k})`);
  merge(tree, patch, [], name);
  looks[name] = tree;
}

// --- 2. Aplatir et résoudre ---------------------------------------------------
function flatten(node, path = [], out = new Map()) {
  for (const [k, v] of Object.entries(node)) {
    if (k.startsWith("$")) continue;
    if (isLeaf(v)) out.set([...path, k].join("."), v);
    else if (v && typeof v === "object") flatten(v, [...path, k], out);
  }
  return out;
}

function resolver(flat, look) {
  return function resolve(path, mode, seen = []) {
    if (seen.includes(path)) throw new Error(`${look} : référence circulaire ${[...seen, path].join(" -> ")}`);
    const leaf = flat.get(path);
    if (!leaf) throw new Error(`${look} : référence cassée {${path}} (depuis ${seen.at(-1)})`);
    const dark = leaf.$extensions?.["org.geostudio"]?.dark;
    const raw = String(mode === "dark" && dark !== undefined ? dark : leaf.$value);
    return raw.replace(/\{([^}]+)\}/g, (_, ref) => resolve(ref, mode, [...seen, path]));
  };
}

// semantic.color.ink -> --gs-ink ; semantic.radius.md -> --gs-radius-md ; component.button.radius -> --gs-button-radius
const FLAT_GROUPS = new Set(["color", "type", "motion", "density"]);
function cssName(path) {
  const [layer, group, ...rest] = path.split(".");
  if (layer === "semantic" && FLAT_GROUPS.has(group)) return `--gs-${rest.join("-")}`;
  return `--gs-${group}-${rest.join("-")}`;
}
// Seuls leviers volontairement calculés à l'exécution : densité et mouvement.
function runtimeValue(path, value) {
  // Cible tactile : au doigt, un contrôle ne descend jamais sous 44 px, quelle que soit la densité.
  if (path === "semantic.density.control-h") return `max(var(--gs-touch-min), ${value} * var(--gs-density))`;
  if (path.startsWith("semantic.density.")) return `calc(${value} * var(--gs-density))`;
  // Plancher 0.01ms, pas 0 : une transition de durée nulle n'émet pas `transitionend`, et le code
  // qui l'attend (sortie de Radix Presence, etc.) resterait bloqué — même raison que le 0.01ms
  // de la règle prefers-reduced-motion actuelle de tokens.css.
  if (/^semantic\.motion\.duration-/.test(path)) return `max(0.01ms, ${value} * var(--gs-motion))`;
  return value;
}

const resolved = {};
for (const [look, tree] of Object.entries(looks)) {
  const flat = flatten(tree);
  const resolve = resolver(flat, look);
  resolved[look] = { light: {}, dark: {} };
  for (const path of flat.keys()) {
    if (path.startsWith("primitive.")) continue; // les primitives ne sortent JAMAIS en CSS
    try {
      for (const mode of ["light", "dark"])
        resolved[look][mode][cssName(path)] = runtimeValue(path, resolve(path, mode));
    } catch (e) {
      errors.push(e.message);
    }
  }
}

// --- 3. Garde-fous : contraste WCAG ------------------------------------------
function lum(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const ratio = (a, b) => {
  const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
};
const SURFACES = ["background", "surface", "raised", "sunken"];
const PAIRS = [
  ...["ink", "ink-2", "ink-3", "accent", "danger"].flatMap((fg) => SURFACES.map((bg) => [fg, bg, 4.5])),
  ["accent-ink", "accent-soft", 4.5], ["on-accent", "accent", 4.5], ["on-danger", "danger", 4.5],
  ["ok", "ok-soft", 4.5], ["warn", "warn-soft", 4.5], ["danger", "danger-soft", 4.5], ["ai", "ai-soft", 4.5],
  ...SURFACES.map((bg) => ["control", bg, 3]), ["focus", "background", 3], ["focus", "surface", 3],
];
for (const [look, modes] of Object.entries(resolved))
  for (const [mode, v] of Object.entries(modes))
    for (const [fg, bg, min] of PAIRS) {
      const r = ratio(v[`--gs-${fg}`], v[`--gs-${bg}`]);
      if (!(r >= min)) errors.push(`${look}/${mode} : --gs-${fg} sur --gs-${bg} = ${r.toFixed(2)}:1 (< ${min})`);
    }

// --- 4. Garde-fou : components.css ne contient AUCUN littéral de style --------
const comp = readFileSync(join(HERE, "components.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const STYLE_PROPS = /^(color|background(-color)?|border(-[a-z]+)*|outline(-[a-z]+)*|box-shadow|border-radius|font(-[a-z]+)*|letter-spacing|text-transform|transition(-[a-z]+)*|animation(-[a-z]+)*|padding(-[a-z]+)*|gap|height|min-height)$/;
const LITERAL = /#[0-9a-f]{3,8}\b|\brgba?\(|\bhsla?\(|\boklch\(|cubic-bezier|\b\d*\.?\d+(px|rem|em|ms|s)\b/i;
for (const m of comp.matchAll(/([a-z-]+)\s*:\s*([^;{}]+);/g)) {
  const [, prop, value] = m;
  if (STYLE_PROPS.test(prop) && LITERAL.test(value.replace(/var\([^()]*\)/g, "")))
    errors.push(`components.css : littéral interdit « ${prop}: ${value.trim()} » (passer par un jeton --gs-*)`);
}

if (errors.length) {
  console.error(`✗ ${errors.length} erreur(s) :\n  ` + errors.join("\n  "));
  process.exit(1);
}

// --- 5. Émettre ----------------------------------------------------------------
const decls = (obj, pad = "  ") => Object.entries(obj).map(([k, v]) => `${pad}${k}: ${v};`).join("\n");
const HEADER = "/* GÉNÉRÉ par build-tokens.mjs — ne pas éditer : modifier tokens.json ou themes/*.json */\n";
const files = {};

for (const [look, { light, dark }] of Object.entries(resolved)) {
  const sel = `[data-look="${look}"]`;
  const lightSel = look === "geostudio" ? `:root:not([data-look]),\n${sel}` : sel;
  const darkOnly = Object.fromEntries(Object.entries(dark).filter(([k, v]) => light[k] !== v));
  const sysDark = look === "geostudio"
    ? `:root:not([data-look]):not([data-theme="light"]),\n  ${sel}:not([data-theme="light"])`
    : `${sel}:not([data-theme="light"])`;
  const expDark = look === "geostudio" ? `:root:not([data-look])[data-theme="dark"],\n${sel}[data-theme="dark"]` : `${sel}[data-theme="dark"]`;
  files[`${look}.css`] =
    HEADER +
    `${lightSel} {\n  color-scheme: light;\n${decls(light)}\n}\n\n` +
    `@media (prefers-color-scheme: dark) {\n  ${sysDark} {\n    color-scheme: dark;\n${decls(darkOnly, "    ")}\n  }\n}\n\n` +
    `${expDark} {\n  color-scheme: dark;\n${decls(darkOnly)}\n}\n`;
}

files["modes.css"] = HEADER + `:root {
  --gs-density: 1;
  --gs-motion: 1;
  --gs-touch-min: 0px;
}
@media (pointer: coarse) {
  :root { --gs-touch-min: 44px; }
}
[data-density="compact"] { --gs-density: 0.85; }
[data-density="spacious"] { --gs-density: 1.2; }
[data-motion="reduced"] { --gs-motion: 0; }
@media (prefers-reduced-motion: reduce) {
  :root:not([data-motion="full"]) { --gs-motion: 0; }
}
`;

// Tailwind v4 : `inline` => l'utilitaire référence var(--gs-*) et suit le look/mode à l'exécution,
// y compris sur un sous-arbre (toile d'app). Rayons, ombres, polices et transitions par défaut
// sont REBRANCHÉS : les 182 usages rounded/rounded-sm/-md/-lg du shell deviennent thémables sans
// toucher un composant.
const sem = Object.keys(resolved.geostudio.light);
const colorNames = sem.filter((n) => flatten(base.semantic.color).has(n.slice(5)));
files["tailwind-theme.css"] = HEADER + `@theme inline {\n` +
  colorNames.map((n) => `  --color-${n.slice(5)}: var(${n});`).join("\n") + "\n\n" +
  `  --radius: var(--gs-radius-md);\n` +
  ["sm", "md", "lg"].map((s) => `  --radius-${s}: var(--gs-radius-${s});`).join("\n") + "\n" +
  `  --shadow: var(--gs-shadow-sm);\n` +
  ["sm", "md", "lg"].map((s) => `  --shadow-${s}: var(--gs-shadow-${s});`).join("\n") + "\n" +
  ["ui", "display", "mono"].map((s) => `  --font-${s}: var(--gs-font-${s});`).join("\n") + "\n" +
  ["xs", "sm", "base", "lg", "xl", "2xl"].map((s) => `  --text-${s}: var(--gs-text-${s});`).join("\n") + "\n" +
  `  --default-transition-duration: var(--gs-duration-base);\n` +
  `  --default-transition-timing-function: var(--gs-ease-standard);\n` +
  `  --spacing-control: var(--gs-control-h);    /* h-control */\n` +
  `  --spacing-control-x: var(--gs-control-px); /* px-control-x */\n` +
  `  --spacing-panel: var(--gs-panel-pad);      /* p-panel */\n` +
  `  --spacing-stack: var(--gs-gap);            /* gap-stack */\n}\n`;

files["resolved.json"] = JSON.stringify(resolved, null, 2) + "\n";

const OUT = join(HERE, "build");
mkdirSync(OUT, { recursive: true });
const stale = [];
for (const [name, content] of Object.entries(files)) {
  const p = join(OUT, name);
  let current = null;
  try { current = readFileSync(p, "utf8"); } catch { /* absent */ }
  if (current === content) continue;
  if (CHECK) stale.push(name);
  else writeFileSync(p, content);
}
if (stale.length) {
  console.error(`✗ build/ périmé : ${stale.join(", ")} — relancer node build-tokens.mjs`);
  process.exit(1);
}
const n = Object.keys(resolved.geostudio.light).length;
console.log(`✓ ${Object.keys(looks).length} looks × 2 modes × ${n} jetons ; ${PAIRS.length * 2 * Object.keys(looks).length} paires de contraste vérifiées${CHECK ? " ; build/ à jour" : ""}`);

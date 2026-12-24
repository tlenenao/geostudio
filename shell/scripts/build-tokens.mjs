#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Générateur des jetons de design GeoStudio, sans dépendance.
// Étude : docs/design/2026-12-24-refonte/etude-abstraction/ARCHITECTURE-ABSTRACTION.md (§2-§3).
//
//   npm run tokens                           écrit src/styles/tokens/build/*
//   node scripts/build-tokens.mjs --check    n'écrit rien ; échoue si build/ est périmé
//                                            (câblé dans npm run lint, comme la dérive OpenAPI)
//
// Entrées : src/styles/tokens/tokens.json (look de base « geostudio ») + themes/*.json
// (surcharges partielles). Sorties dans src/styles/tokens/build/ :
//   <look>.css           un fichier par look : clair + sombre (système et explicite), valeurs résolues ;
//                        le défaut entre dans la feuille initiale, les autres sont chargés à la demande
//   modes.css            densité, mouvement, cible tactile (indépendants du look)
//   tailwind-theme.css   @theme inline : ne change PAS quand on ajoute un look
//   resolved.json        valeurs résolues par look et par mode (tests, MapLibre, cœur…)
// Échoue si : jeton sémantique/composant inconnu dans un look (faute de frappe), contrat
// incomplet (jeton sémantique non déclaré, ou sans valeur sombre), palette primitive surchargée
// à moitié, référence cassée ou circulaire, contraste WCAG sous le seuil, look par défaut
// inconnu, look mal câblé (loaderErrors : le défaut dans src/styles/tokens.css, les autres
// importés dynamiquement par src/lib/theme.ts) ; avec --check aussi : sortie périmée, fichier
// orphelin dans build/.
import { readFileSync, readdirSync, writeFileSync, mkdirSync, rmSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

// Look appliqué sans attribut data-look (premier rendu, réglage par défaut). Doit rester égal à
// DEFAULT_LOOK de src/lib/theme.ts (vérifié par src/lib/theme.test.ts sur la sortie générée).
export const DEFAULT_LOOK = "bento";

const isLeaf = (n) => n && typeof n === "object" && "$value" in n;

function merge(target, patch, path, look, errors) {
  for (const [k, v] of Object.entries(patch)) {
    if (k.startsWith("$") && k !== "$value" && k !== "$extensions") continue;
    const p = [...path, k];
    // Un look peut AJOUTER des primitives, jamais inventer un jeton sémantique/composant.
    if (!(k in target) && p[0] !== "primitive" && !k.startsWith("$"))
      errors.push(`${look} : jeton inconnu ${p.join(".")} (le contrat est défini par tokens.json)`);
    if (
      v &&
      typeof v === "object" &&
      !Array.isArray(v) &&
      target[k] &&
      typeof target[k] === "object"
    )
      merge(target[k], v, p, look, errors);
    else target[k] = structuredClone(v);
  }
}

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
    if (seen.includes(path))
      throw new Error(`${look} : référence circulaire ${[...seen, path].join(" -> ")}`);
    const leaf = flat.get(path);
    if (!leaf) throw new Error(`${look} : référence cassée {${path}} (depuis ${seen.at(-1)})`);
    const dark = leaf.$extensions?.["org.geostudio"]?.dark;
    const raw = String(mode === "dark" && dark !== undefined ? dark : leaf.$value);
    return raw.replace(/\{([^}]+)\}/g, (_, ref) => resolve(ref, mode, [...seen, path]));
  };
}

// semantic.color.ink -> --gs-ink ; semantic.radius.md -> --gs-radius-md ;
// component.button.radius -> --gs-button-radius
const FLAT_GROUPS = new Set(["color", "type", "motion", "density"]);
function cssName(path) {
  const [layer, group, ...rest] = path.split(".");
  if (layer === "semantic" && FLAT_GROUPS.has(group)) return `--gs-${rest.join("-")}`;
  return `--gs-${group}-${rest.join("-")}`;
}

// Seuls leviers volontairement calculés à l'exécution : densité et mouvement.
function runtimeValue(path, value) {
  // Cible tactile : au doigt, un contrôle ne descend jamais sous 44 px, quelle que soit la densité.
  if (path === "semantic.density.control-h")
    return `max(var(--gs-touch-min), ${value} * var(--gs-density))`;
  if (path.startsWith("semantic.density.")) return `calc(${value} * var(--gs-density))`;
  // Plancher 0.01ms, pas 0 : une transition de durée nulle n'émet pas `transitionend`, et le code
  // qui l'attend (sortie de Radix Presence…) resterait bloqué — même raison que le 0.01ms de la
  // règle prefers-reduced-motion de tokens.css.
  if (/^semantic\.motion\.duration-/.test(path)) return `max(0.01ms, ${value} * var(--gs-motion))`;
  return value;
}

function lum(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
export function contrast(a, b) {
  const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
}
const SURFACES = ["background", "surface", "raised", "sunken"];
export const CONTRAST_PAIRS = [
  ...["ink", "ink-2", "ink-3", "accent", "danger"].flatMap((fg) =>
    SURFACES.map((bg) => [fg, bg, 4.5]),
  ),
  ["ink-3", "accent-soft", 4.5],
  ...["warn-soft", "danger-soft", "ok-soft", "ai-soft"].map((bg) => ["ink-3", bg, 4.5]),
  ...[...SURFACES, "accent-soft", "warn-soft"].map((bg) => ["warn", bg, 4.5]),
  ["accent-ink", "accent-soft", 4.5],
  ["on-accent", "accent", 4.5],
  ["on-accent", "accent-ink", 4.5], // survol du bouton principal (hover:bg-accent-ink)
  ["on-danger", "danger", 4.5],
  ["ok", "ok-soft", 4.5],
  ["danger", "danger-soft", 4.5],
  ["ai", "ai-soft", 4.5],
  ...SURFACES.map((bg) => ["control", bg, 3]),
  ["focus", "background", 3],
  ["focus", "surface", 3],
];

const HEADER =
  "/* SPDX-License-Identifier: Apache-2.0\n * GÉNÉRÉ par scripts/build-tokens.mjs — ne pas éditer : modifier\n" +
  " * src/styles/tokens/tokens.json ou themes/*.json puis lancer `npm run tokens`. */\n";

/**
 * Fusionne, résout, vérifie et met en forme. Pur : aucune lecture ni écriture disque.
 * @param base contenu de tokens.json
 * @param themes { [look]: surcharge } ; « geostudio » est la base elle-même
 * @returns {{ files: Record<string, string>, errors: string[], resolved: object }}
 */
export function buildTokens(base, themes = {}, { defaultLook = "geostudio" } = {}) {
  const errors = [];
  const looks = { geostudio: base };
  const baseFlat = flatten(base);
  for (const [name, patch] of Object.entries(themes).sort(([a], [b]) => a.localeCompare(b))) {
    if (name === "geostudio") continue;
    // Contrat strict : un look déclare TOUTE la couche sémantique (palette clair ET sombre,
    // ombres, rayons, polices, tailles, casse, durées, courbes, densité, bordure). Sinon il
    // hériterait en silence d'une partie du look de base : un look hybride (§8.2 de l'étude).
    // Seuls les alias purs ({semantic.*} dans la base : focus, primary, text…) sont optionnels.
    const patchFlat = flatten(patch);
    for (const [path, leaf] of baseFlat) {
      if (!path.startsWith("semantic.") || /^\{semantic\.[^}]+\}$/.test(leaf.$value)) continue;
      const own = patchFlat.get(path);
      if (!own) errors.push(`${name} : contrat incomplet, ${path} non déclaré`);
      else if (leaf.$extensions?.["org.geostudio"]?.dark !== undefined)
        if (own.$extensions?.["org.geostudio"]?.dark === undefined)
          errors.push(`${name} : ${path} sans valeur sombre (hériterait du look de base)`);
    }
    const tree = structuredClone(base);
    // Une palette primitive surchargée doit l'être EN ENTIER : sinon le look hérite en silence
    // de teintes du look par défaut (vécu sur le prototype : carte sarcelle dans un look sombre).
    for (const [g, keys] of Object.entries(patch.primitive?.color ?? {}))
      for (const k of Object.keys(base.primitive.color[g] ?? {}))
        if (!(k in keys))
          errors.push(`${name} : palette primitive.color.${g} incomplète (manque ${k})`);
    merge(tree, patch, [], name, errors);
    looks[name] = tree;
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

  for (const [look, modes] of Object.entries(resolved))
    for (const [mode, v] of Object.entries(modes))
      for (const [fg, bg, min] of CONTRAST_PAIRS) {
        const [a, b] = [v[`--gs-${fg}`], v[`--gs-${bg}`]];
        const r = /^#[0-9a-f]{6}$/i.test(a) && /^#[0-9a-f]{6}$/i.test(b) ? contrast(a, b) : 0;
        if (!(r >= min))
          errors.push(
            `${look}/${mode} : --gs-${fg} sur --gs-${bg} = ${r.toFixed(2)}:1 (< ${min}, ou pas #rrggbb)`,
          );
      }

  if (!resolved[defaultLook]) errors.push(`look par défaut inconnu : ${defaultLook}`);
  if (errors.length) return { files: {}, errors, resolved };

  const decls = (obj, pad = "  ") =>
    Object.entries(obj)
      .map(([k, v]) => `${pad}${k}: ${v};`)
      .join("\n");
  const files = {};
  for (const [look, { light, dark }] of Object.entries(resolved)) {
    const sel = `[data-look="${look}"]`;
    const isDefault = look === defaultLook;
    const lightSel = isDefault ? `:root:not([data-look]),\n${sel}` : sel;
    const darkOnly = Object.fromEntries(Object.entries(dark).filter(([k, v]) => light[k] !== v));
    const sysDark = isDefault
      ? `:root:not([data-look]):not([data-theme="light"]),\n  ${sel}:not([data-theme="light"])`
      : `${sel}:not([data-theme="light"])`;
    const expDark = isDefault
      ? `:root:not([data-look])[data-theme="dark"],\n${sel}[data-theme="dark"]`
      : `${sel}[data-theme="dark"]`;
    files[`${look}.css`] =
      HEADER +
      `${lightSel} {\n  color-scheme: light;\n${decls(light)}\n}\n\n` +
      `@media (prefers-color-scheme: dark) {\n  ${sysDark} {\n    color-scheme: dark;\n${decls(darkOnly, "    ")}\n  }\n}\n\n` +
      `${expDark} {\n  color-scheme: dark;\n${decls(darkOnly)}\n}\n`;
  }

  // Densité et mouvement : sur <html> SEULEMENT. Les dérivés (--gs-control-h, --gs-duration-*)
  // se calculent là où ils sont déclarés (:root / [data-look]) : un data-density posé sur un
  // sous-arbre sans data-look n'y changerait rien, on ne prétend donc pas le gérer.
  files["modes.css"] =
    HEADER +
    `:root {
  --gs-density: 1;
  --gs-motion: 1;
  --gs-touch-min: 0px;
}
@media (pointer: coarse) {
  :root {
    --gs-touch-min: 44px;
  }
}
:root[data-density="compact"] {
  --gs-density: 0.85;
}
:root[data-density="spacious"] {
  --gs-density: 1.2;
}
:root[data-motion="reduced"] {
  --gs-motion: 0;
}
@media (prefers-reduced-motion: reduce) {
  :root:not([data-motion="full"]) {
    --gs-motion: 0;
  }
}
`;

  // Tailwind v4 : `inline` => l'utilitaire référence var(--gs-*) et suit le look et le mode à
  // l'exécution, y compris sur un sous-arbre. Rayons, polices et tailles sont rebranchés : les
  // `rounded`, `font-mono`, `text-sm`… du shell deviennent thémables sans toucher un composant.
  const colorNames = Object.keys(resolved.geostudio.light).filter((n) =>
    flatten(base.semantic.color).has(n.slice(5)),
  );
  const line = (k, v) => `  ${k}: ${v};`;
  files["tailwind-theme.css"] =
    HEADER +
    "@theme inline {\n" +
    [
      ...colorNames.map((n) => line(`--color-${n.slice(5)}`, `var(${n})`)),
      "",
      line("--radius", "var(--gs-radius-md)"),
      ...["sm", "md", "lg"].map((s) => line(`--radius-${s}`, `var(--gs-radius-${s})`)),
      // `shadow` nu : ombre Tailwind par défaut (noire, aveugle au mode sombre) -> jeton sm.
      line("--shadow", "var(--gs-shadow-sm)"),
      ...["sm", "md", "lg"].map((s) => line(`--shadow-${s}`, `var(--gs-shadow-${s})`)),
      // Couche composant : la forme qu'un look peut faire diverger (boutons pilule de Terroir,
      // cartes de 24 px de Bento…). rounded-button, rounded-field, rounded-card, shadow-card…
      ...["button", "field", "card", "dialog"].map((c) =>
        line(`--radius-${c}`, `var(--gs-${c}-radius)`),
      ),
      ...["card", "dialog"].map((c) => line(`--shadow-${c}`, `var(--gs-${c}-shadow)`)),
      ...["ui", "display", "mono", "prose"].map((s) => line(`--font-${s}`, `var(--gs-font-${s})`)),
      // Titres : graisse et approche du look (font-heading, tracking-heading).
      line("--font-weight-heading", "var(--gs-heading-weight)"),
      line("--tracking-heading", "var(--gs-heading-tracking)"),
      ...["2xs", "xs", "sm", "base", "lg", "xl", "2xl"].map((s) =>
        line(`--text-${s}`, `var(--gs-text-${s})`),
      ),
      // `transition`, `transition-colors`… sans durée explicite suivent le mouvement du look.
      line("--default-transition-duration", "var(--gs-duration-base)"),
      line("--default-transition-timing-function", "var(--gs-ease-standard)"),
      line("--spacing-control", "var(--gs-control-h)") + " /* h-control */",
      line("--spacing-control-x", "var(--gs-control-px)") + " /* px-control-x */",
      line("--spacing-panel", "var(--gs-panel-pad)") + " /* p-panel */",
      line("--spacing-stack", "var(--gs-gap)") + " /* gap-stack */",
    ].join("\n") +
    "\n}\n";

  files["resolved.json"] = JSON.stringify(resolved, null, 2) + "\n";
  return { files, errors, resolved };
}

/**
 * Câblage des looks à l'exécution : le look par défaut dans la feuille initiale (tokens.css), les
 * autres chargés à la demande par le chargeur (LOOK_SHEETS de src/lib/theme.ts), jamais les deux
 * (un look non défaut dans tokens.css regonflerait le bundle initial ; absent du chargeur, il
 * n'existerait pas à l'exécution).
 */
export function loaderErrors(looks, tokensCss, themeTs, defaultLook = DEFAULT_LOOK) {
  const errors = [];
  for (const look of looks) {
    const initial = tokensCss.includes(`@import "./tokens/build/${look}.css";`);
    const lazy = themeTs.includes(`import("../styles/tokens/build/${look}.css")`);
    if (look === defaultLook) {
      if (!initial) errors.push(`src/styles/tokens.css n'importe pas le look par défaut ${look}`);
      if (lazy) errors.push(`src/lib/theme.ts charge à la demande le look par défaut ${look}`);
    } else {
      if (initial)
        errors.push(`src/styles/tokens.css importe ${look} (look non défaut : à la demande)`);
      if (!lazy) errors.push(`look ${look} non importé par le chargeur (src/lib/theme.ts)`);
    }
  }
  return errors;
}

export function main(argv = process.argv.slice(2)) {
  const shell = join(dirname(fileURLToPath(import.meta.url)), "..");
  const dir = join(shell, "src/styles/tokens");
  const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));
  const themes = Object.fromEntries(
    readdirSync(join(dir, "themes"))
      .filter((f) => f.endsWith(".json"))
      .map((f) => [f.replace(/\.json$/, ""), readJson(join(dir, "themes", f))]),
  );
  const { files, errors, resolved } = buildTokens(readJson(join(dir, "tokens.json")), themes, {
    defaultLook: DEFAULT_LOOK,
  });
  errors.push(
    ...loaderErrors(
      Object.keys(resolved),
      readFileSync(join(shell, "src/styles/tokens.css"), "utf8"),
      readFileSync(join(shell, "src/lib/theme.ts"), "utf8"),
    ),
  );
  if (errors.length) {
    console.error(`✗ ${errors.length} erreur(s) :\n  ` + errors.join("\n  "));
    return 1;
  }
  const check = argv.includes("--check");
  const out = join(dir, "build");
  mkdirSync(out, { recursive: true });
  const stale = [];
  for (const [name, content] of Object.entries(files)) {
    let current = null;
    try {
      current = readFileSync(join(out, name), "utf8");
    } catch {
      /* absent */
    }
    if (current === content) continue;
    if (check) stale.push(name);
    else writeFileSync(join(out, name), content);
  }
  // Orphelin (look supprimé ou renommé) : servi par erreur ou importé en silence.
  for (const name of readdirSync(out))
    if (!(name in files)) {
      if (check) stale.push(`${name} (orphelin)`);
      else rmSync(join(out, name));
    }
  if (stale.length) {
    console.error(`✗ build/ périmé : ${stale.join(", ")} — lancer npm run tokens`);
    return 1;
  }
  const looks = Object.keys(resolved);
  const n = Object.keys(resolved.geostudio.light).length;
  console.log(
    `✓ ${looks.length} look(s) × 2 modes × ${n} jetons ; ${CONTRAST_PAIRS.length * 2 * looks.length} paires de contraste${check ? " ; build/ à jour" : ""}`,
  );
  return 0;
}

const isMain = process.argv[1] && import.meta.url === `file://${process.argv[1]}`;
if (isMain) process.exit(main());

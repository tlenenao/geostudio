#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export function initialChunkFiles(manifest, entryKey) {
  const seen = new Set();
  const files = new Set();
  function walk(key) {
    if (seen.has(key)) return;
    seen.add(key);
    const entry = manifest[key];
    if (!entry) return;
    files.add(entry.file);
    for (const css of entry.css ?? []) files.add(css);
    for (const imp of entry.imports ?? []) walk(imp);
    // volontairement : PAS entry.dynamicImports — c'est tout l'intérêt du
    // découpage par route (Task 8), un chunk atteint seulement par un
    // import dynamique ne doit jamais compter dans la charge initiale.
  }
  walk(entryKey);
  return files;
}

// SHELL-02 : budget brut par chunk (nom Rollup ou clé du manifeste). Un budget orphelin est
// une erreur : un renommage de chunk ne doit pas désarmer le filet en silence.
export function chunkBudgetViolations(manifest, sizeOf, budgets) {
  const out = [];
  for (const [name, budgetKb] of Object.entries(budgets)) {
    const files = Object.entries(manifest)
      .filter(([key, e]) => (key === name || e.name === name) && e.file.endsWith(".js"))
      .map(([, e]) => e.file);
    if (files.length === 0) {
      out.push(`${name} : aucun chunk de ce nom dans le manifeste (budget orphelin)`);
      continue;
    }
    const kb = Math.max(...files.map((f) => sizeOf(f) / 1024));
    if (kb > budgetKb) out.push(`${name} : ${kb.toFixed(1)} Ko > budget ${budgetKb} Ko`);
  }
  return out;
}

// t03-006 / SHELL-02 : le seuil n'est pas une cible. Sous 5 % de marge, le prochain ajout
// casse la CI ou fait relever le seuil : on déplace du code vers un import dynamique avant.
export function marginViolation(totalKb, thresholdKb, minMargin = 0.05) {
  const margin = thresholdKb - totalKb;
  if (margin >= thresholdKb * minMargin) return null;
  return `marge ${margin.toFixed(1)} Ko < ${minMargin * 100} % (${(thresholdKb * minMargin).toFixed(1)} Ko) — déplacer du code vers un import dynamique plutôt que relever le seuil`;
}

function main(manifestPath, thresholdPath, budgetsPath) {
  const manifest = JSON.parse(readFileSync(manifestPath, "utf-8"));
  const distDir = dirname(dirname(manifestPath)); // dist/.vite/manifest.json -> dist/
  const entryKey = Object.keys(manifest).find((k) => manifest[k].isEntry);
  if (!entryKey) {
    console.error("Aucune entrée trouvée dans le manifeste Vite.");
    process.exit(1);
  }
  // L8 : le service worker est émis hors du graphe de l'entrée (jamais compté ci-dessous) ; on
  // garantit seulement qu'il existe et que l'injection du plugin a bien eu lieu.
  let sw = "";
  try {
    sw = readFileSync(join(distDir, "sw.js"), "utf-8");
  } catch {
    console.error(
      "ÉCHEC : dist/sw.js absent (vite.serviceWorker.ts n'a pas émis le service worker).",
    );
    process.exit(1);
  }
  if (sw.includes("__BUILD_ID__") || sw.includes("__PRECACHE_")) {
    console.error("ÉCHEC : dist/sw.js contient des marqueurs d'injection non remplacés.");
    process.exit(1);
  }
  const files = initialChunkFiles(manifest, entryKey);
  let totalBytes = 0;
  const sizes = [];
  for (const file of files) {
    const bytes = readFileSync(join(distDir, file)).length;
    totalBytes += bytes;
    sizes.push([file, bytes]);
  }
  const totalKb = totalBytes / 1024;
  const thresholdKb = Number(readFileSync(thresholdPath, "utf-8").trim());
  console.log(
    `Charge JS/CSS initiale mesurée : ${totalKb.toFixed(1)} Ko (seuil : ${thresholdKb} Ko)`,
  );
  // AUD-138 : sans contributeurs nommés, un dépassement est un nombre sans piste ; la marge
  // restante signale un seuil devenu fragile avant qu'il ne casse.
  const top = sizes
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5)
    .map(([f, b]) => `${(b / 1024).toFixed(1)} Ko ${f}`);
  console.log(`Plus gros contributeurs :\n  ${top.join("\n  ")}`);
  const margin = marginViolation(totalKb, thresholdKb);
  if (totalKb <= thresholdKb && margin) {
    console.error(`ÉCHEC : ${margin}`);
    process.exit(1);
  }
  if (totalKb > thresholdKb) {
    console.error(`ÉCHEC : charge initiale ${totalKb.toFixed(1)} Ko > seuil ${thresholdKb} Ko`);
    process.exit(1);
  }
  if (budgetsPath) {
    const budgets = JSON.parse(readFileSync(budgetsPath, "utf-8"));
    const violations = chunkBudgetViolations(
      manifest,
      (f) => readFileSync(join(distDir, f)).length,
      budgets,
    );
    if (violations.length) {
      console.error(`ÉCHEC : budgets par chunk dépassés :\n  ${violations.join("\n  ")}`);
      process.exit(1);
    }
    console.log(`Budgets par chunk : ${Object.keys(budgets).length} vérifiés`);
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main(process.argv[2], process.argv[3], process.argv[4]);
}

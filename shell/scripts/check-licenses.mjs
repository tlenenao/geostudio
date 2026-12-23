// SPDX-License-Identifier: Apache-2.0
// AUD-111 : refuse les dépendances npm installées (node_modules imbriqués compris) sous
// GPL/AGPL/LGPL ou licence non open source (SSPL, BUSL, Elastic, Commons Clause), sauf entrée
// de scripts/license-exceptions.json ({"<paquet>": "raison"}). Imprime d'abord un rapport
// (décompte par licence, paquets sans licence). Usage : node scripts/check-licenses.mjs
import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const BAD = /\b(A|L)?GPL\b|\bSSPL\b|\bBUSL\b|\bElastic-|Commons.Clause/i;

export function licenseOf(pkg) {
  const l = pkg.license ?? pkg.licenses;
  if (Array.isArray(l)) return l.map((x) => x.type ?? x).join(" OR ");
  return typeof l === "object" && l ? (l.type ?? "") : (l ?? "");
}

export function violations(pkgs, exceptions) {
  return (
    pkgs
      // « MIT OR GPL » : on peut choisir l'alternative permissive, donc bad = toutes les branches.
      .filter(
        (p) => p.license.split(/\s+OR\s+/i).every((l) => BAD.test(l)) && !(p.name in exceptions),
      )
      .map((p) => `${p.name}: ${p.license}`)
      .sort()
  );
}

export function report(pkgs) {
  const counts = new Map();
  for (const p of pkgs)
    counts.set(p.license || "inconnue", (counts.get(p.license || "inconnue") ?? 0) + 1);
  const lines = [...counts]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([l, n]) => `${n}  ${l}`);
  const unknown = pkgs
    .filter((p) => !p.license)
    .map((p) => p.name)
    .sort();
  if (unknown.length) lines.push(`sans licence déclarée : ${unknown.join(", ")}`);
  return lines.join("\n");
}

export function installed(root, out = []) {
  for (const d of readdirSync(root)) {
    const dirs = d.startsWith("@") ? readdirSync(join(root, d)).map((s) => join(d, s)) : [d];
    for (const dir of dirs) {
      const f = join(root, dir, "package.json");
      if (!existsSync(f)) continue;
      const pkg = JSON.parse(readFileSync(f, "utf8"));
      out.push({ name: pkg.name ?? dir, license: String(licenseOf(pkg)) });
      const nested = join(root, dir, "node_modules");
      if (existsSync(nested)) installed(nested, out);
    }
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const exceptions = JSON.parse(readFileSync(join(here, "license-exceptions.json"), "utf8"));
  const pkgs = installed(join(here, "..", "node_modules"));
  console.log(report(pkgs));
  const bad = violations(pkgs, exceptions);
  console.log(bad.join("\n") || `licences npm : ${pkgs.length} paquets, aucune violation`);
  process.exit(bad.length ? 1 : 0);
}

// QDC-05 : la nocturne (e2e/journeys/nightly.txt) couvre au moins 30 % des fichiers de parcours,
// et chaque spec listée existe ; chaque dossier de parcours est classé dans
// scripts/audit/run-suite.sh (sinon ni run.sh ni la nocturne ne le rejouent, REV-468).
// Lancé par `npm run lint`.
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

export const MIN_RATIO = 0.3;

export function nightlyViolations({ listed, all, exists }) {
  const unique = [...new Set(listed)];
  const out = unique.filter((f) => !exists(f)).map((f) => `${f} : listée mais absente`);
  const ratio = unique.filter(exists).length / all.length;
  if (ratio < MIN_RATIO)
    out.push(`nocturne : ${Math.round(ratio * 100)} % < ${MIN_RATIO * 100} % des parcours`);
  return out;
}

export function unclassifiedDirs(dirs, suite) {
  const lanes = ["PARALLEL", "SERIAL"].flatMap((v) =>
    (suite.match(new RegExp(`^${v}="([^"]*)"`, "m"))?.[1] ?? "").split(/\s+/),
  );
  return dirs
    .filter((d) => !lanes.includes(d))
    .map(
      (d) =>
        `e2e/journeys/${d} : absent de PARALLEL/SERIAL (scripts/audit/run-suite.sh), jamais rejoué`,
    );
}

function walk(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory()
      ? e.name.startsWith("_")
        ? []
        : walk(join(dir, e.name))
      : e.name.endsWith(".spec.ts")
        ? [join(dir, e.name)]
        : [],
  );
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = join(fileURLToPath(new URL(".", import.meta.url)), "..");
  const all = walk(join(root, "e2e/journeys")).map((f) => relative(root, f));
  const listed = readFileSync(join(root, "e2e/journeys/nightly.txt"), "utf8")
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"));
  const dirs = readdirSync(join(root, "e2e/journeys"), { withFileTypes: true })
    .filter((e) => e.isDirectory() && !e.name.startsWith("_"))
    .map((e) => e.name);
  const suite = readFileSync(join(root, "../scripts/audit/run-suite.sh"), "utf8");
  const v = [
    ...nightlyViolations({ listed, all, exists: (f) => existsSync(join(root, f)) }),
    ...unclassifiedDirs(dirs, suite),
  ];
  if (v.length) {
    console.error(v.join("\n"));
    process.exit(1);
  }
  console.log(`nocturne : ${new Set(listed).size}/${all.length} parcours`);
}

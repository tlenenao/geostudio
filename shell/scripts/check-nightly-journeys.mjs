// QDC-05 : la nocturne (e2e/journeys/nightly.txt) couvre au moins 30 % des fichiers de parcours,
// et chaque spec listée existe. Lancé par `npm run lint`.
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
  const v = nightlyViolations({ listed, all, exists: (f) => existsSync(join(root, f)) });
  if (v.length) {
    console.error(v.join("\n"));
    process.exit(1);
  }
  console.log(`nocturne : ${new Set(listed).size}/${all.length} parcours`);
}

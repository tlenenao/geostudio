// SPDX-License-Identifier: Apache-2.0
// QDC-07 : titres en quarantaine (e2e/quarantine.json), exclus des trois configurations
// Playwright. Règle de durée : scripts/check-e2e-quarantine.mjs (14 jours).
import { readFileSync } from "node:fs";
import { posix } from "node:path";
import { fileURLToPath } from "node:url";

export interface QuarantineEntry {
  file: string;
  title: string;
  owner: string;
  since: string;
  ticket: string;
  reason: string;
}

export function loadQuarantine(): QuarantineEntry[] {
  const path = fileURLToPath(new URL("./quarantine.json", import.meta.url));
  return (JSON.parse(readFileSync(path, "utf8")) as { entries: QuarantineEntry[] }).entries;
}

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

// Playwright (1.62) greppe « <projet> <fichier relatif au testDir> <describe…> <titre> <tags…> » :
// on n'exclut que ce titre, en fin de chemin (tags près), dans ce fichier. `testDir` et
// `file` sont relatifs à shell/ ; une entrée hors du testDir de la config est ignorée.
// ponytail: « describe X » + « test Y » se confond avec un test titré « X Y » du même fichier.
export function quarantineGrepInvert(
  testDir: string,
  entries = loadQuarantine(),
): RegExp | undefined {
  const alts = entries.flatMap((e) => {
    const rel = posix.relative(posix.normalize(testDir), posix.normalize(e.file));
    if (rel.startsWith("..")) return [];
    return [`(?:^| )${escape(rel)} (?:.* )?${escape(e.title)}(?: @\\S+)*$`];
  });
  return alts.length ? new RegExp(alts.join("|")) : undefined;
}

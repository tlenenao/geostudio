// SPDX-License-Identifier: Apache-2.0
// QDC-07 : titres en quarantaine (e2e/quarantine.json), exclus des trois configurations
// Playwright. Règle de durée : scripts/check-e2e-quarantine.mjs (14 jours).
import { readFileSync } from "node:fs";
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

export function quarantineGrepInvert(entries = loadQuarantine()): RegExp | undefined {
  return entries.length ? new RegExp(entries.map((e) => escape(e.title)).join("|")) : undefined;
}

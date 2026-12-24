import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { nightlyViolations, unclassifiedDirs } from "./check-nightly-journeys.mjs";

const all = Array.from({ length: 10 }, (_, i) => `e2e/journeys/j0${i}/a.spec.ts`);

test("3 sur 10 suffit", () => {
  assert.deepEqual(nightlyViolations({ listed: all.slice(0, 3), all, exists: () => true }), []);
});

test("2 sur 10 est sous le plancher", () => {
  const [v] = nightlyViolations({ listed: all.slice(0, 2), all, exists: () => true });
  assert.match(v, /20 % < 30 %/);
});

test("une spec listée absente est signalée", () => {
  const listed = [...all.slice(0, 3), "e2e/journeys/zz/gone.spec.ts"];
  const v = nightlyViolations({ listed, all, exists: (f) => !f.includes("gone") });
  assert.ok(v.some((m) => m.includes("gone.spec.ts")));
});

test("un doublon ne compte qu'une fois", () => {
  const listed = [all[0], all[0], all[1]];
  const [v] = nightlyViolations({ listed, all, exists: () => true });
  assert.match(v, /20 % < 30 %/);
});

test("run-suite --specs-file refuse une spec hors des dossiers PARALLEL/SERIAL", () => {
  const dir = mkdtempSync(join(tmpdir(), "nightly-"));
  const file = join(dir, "specs.txt");
  writeFileSync(
    file,
    "# commentaire\ne2e/journeys/j01/anonymous.spec.ts\ne2e/journeys/j99/x.spec.ts\n",
  );
  const r = spawnSync(
    "bash",
    [
      fileURLToPath(new URL("../../scripts/audit/run-suite.sh", import.meta.url)),
      "--specs-file",
      file,
    ],
    { encoding: "utf8" },
  );
  rmSync(dir, { recursive: true });
  assert.equal(r.status, 2);
  assert.match(r.stderr, /j99\/x\.spec\.ts hors des dossiers PARALLEL\/SERIAL/);
});

test("un dossier de parcours absent de PARALLEL/SERIAL est signalé (REV-468)", () => {
  const suite = 'PARALLEL="j01 j02"\nSERIAL="j08"\n';
  assert.deepEqual(unclassifiedDirs(["j01", "j08"], suite), []);
  assert.deepEqual(unclassifiedDirs(["j01", "j14", "j08"], suite), [
    "e2e/journeys/j14 : absent de PARALLEL/SERIAL (scripts/audit/run-suite.sh), jamais rejoué",
  ]);
});

test("tous les dossiers de parcours du dépôt sont classés dans run-suite.sh", () => {
  const r = spawnSync(
    "node",
    [fileURLToPath(new URL("./check-nightly-journeys.mjs", import.meta.url))],
    { encoding: "utf8" },
  );
  assert.equal(r.status, 0, r.stderr);
});

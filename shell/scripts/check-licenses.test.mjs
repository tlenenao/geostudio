// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { installed, report, violations } from "./check-licenses.mjs";

test("GPL seule refusée, double licence avec branche permissive acceptée, exception honorée", () => {
  const pkgs = [
    { name: "a", license: "MIT" },
    { name: "b", license: "GPL-3.0-only" },
    { name: "c", license: "(MIT OR GPL-3.0-or-later)" },
    { name: "d", license: "LGPL-2.1" },
  ];
  assert.deepEqual(violations(pkgs, {}), ["b: GPL-3.0-only", "d: LGPL-2.1"]);
  assert.deepEqual(violations(pkgs, { b: "x" }), ["d: LGPL-2.1"]);
});

test("licences non open source refusées (SSPL, BUSL, Elastic, Commons Clause)", () => {
  const pkgs = ["SSPL-1.0", "BUSL-1.1", "Elastic-2.0", "Apache-2.0 WITH Commons-Clause"].map(
    (license, i) => ({ name: `p${i}`, license }),
  );
  assert.equal(violations(pkgs, {}).length, 4);
});

test("les node_modules imbriqués sont inspectés", () => {
  const root = mkdtempSync(join(tmpdir(), "lic-"));
  const put = (dir, pkg) => {
    mkdirSync(join(root, dir), { recursive: true });
    writeFileSync(join(root, dir, "package.json"), JSON.stringify(pkg));
  };
  put("a", { name: "a", license: "MIT" });
  put("a/node_modules/@s/b", { name: "@s/b", license: "AGPL-3.0" });
  assert.deepEqual(violations(installed(root), {}), ["@s/b: AGPL-3.0"]);
});

test("rapport : décompte par licence et paquets sans licence", () => {
  const text = report([
    { name: "a", license: "MIT" },
    { name: "b", license: "MIT" },
    { name: "c", license: "" },
  ]);
  assert.deepEqual(text.split("\n").slice(0, 2), ["2  MIT", "1  inconnue"]);
  assert.match(text, /sans licence déclarée : c/);
});

import { test } from "node:test";
import assert from "node:assert/strict";
import { chunkBudgetViolations, initialChunkFiles, marginViolation } from "./check-bundle-size.mjs";

const manifest = {
  "index.html": {
    file: "assets/index.js",
    isEntry: true,
    imports: ["_vendor.js"],
    dynamicImports: ["src/map/MapView.tsx"],
  },
  "_vendor.js": { file: "assets/vendor.js", name: "vendor" },
  "src/map/MapView.tsx": { file: "assets/MapView.js", name: "MapView", isDynamicEntry: true },
};
const sizes = {
  "assets/index.js": 100 * 1024,
  "assets/vendor.js": 50 * 1024,
  "assets/MapView.js": 310 * 1024,
};
const sizeOf = (f) => sizes[f];

test("la charge initiale ignore les imports dynamiques", () => {
  assert.deepEqual([...initialChunkFiles(manifest, "index.html")].sort(), [
    "assets/index.js",
    "assets/vendor.js",
  ]);
});
test("un chunk au-delà de son budget est signalé avec sa taille", () => {
  const [v] = chunkBudgetViolations(manifest, sizeOf, { MapView: 300 });
  assert.match(v, /MapView : 310\.0 Ko > budget 300 Ko/);
});
test("un chunk dans son budget passe", () => {
  assert.deepEqual(chunkBudgetViolations(manifest, sizeOf, { MapView: 320, vendor: 60 }), []);
});
test("un budget qui ne désigne aucun chunk est une erreur (budget orphelin)", () => {
  const [v] = chunkBudgetViolations(manifest, sizeOf, { SqlLabPage: 450 });
  assert.match(v, /SqlLabPage : aucun chunk/);
});
test("la clé du manifeste est acceptée en plus du nom", () => {
  assert.deepEqual(chunkBudgetViolations(manifest, sizeOf, { "src/map/MapView.tsx": 320 }), []);
});

test("t03-006 : moins de 5 % de marge sous le seuil est une erreur", () => {
  assert.match(marginViolation(635.4, 640), /marge 4\.6 Ko < 5 % \(32\.0 Ko\)/);
});
test("5 % de marge ou plus passe", () => {
  assert.equal(marginViolation(600, 640), null);
});

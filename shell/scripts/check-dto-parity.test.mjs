import { test } from "node:test";
import assert from "node:assert/strict";
import { dtoParityViolations } from "./check-dto-parity.mjs";

const base = {
  typeNames: ["Item", "RenderMode", "Job"],
  verified: new Set(["Item"]),
  shellOnly: { RenderMode: "état UI" },
  pending: ["Job"],
};

test("classification complète : rien à signaler", () => {
  assert.deepEqual(dtoParityViolations(base), []);
});
test("un nouveau type sans parité ni classement est refusé", () => {
  const [v] = dtoParityViolations({ ...base, typeNames: [...base.typeNames, "Neuf"] });
  assert.match(v, /Neuf : type exporté sans parité/);
});
test("un type vérifié encore listé en attente doit sortir de la liste (cliquet)", () => {
  const [v] = dtoParityViolations({ ...base, verified: new Set(["Item", "Job"]) });
  assert.match(v, /Job : vérifié, à retirer de pending/);
});
test("une raison vide pour un type local est refusée", () => {
  const [v] = dtoParityViolations({ ...base, shellOnly: { RenderMode: "" } });
  assert.match(v, /RenderMode : raison manquante/);
});
test("une entrée qui ne correspond à aucun type est obsolète", () => {
  const [v] = dtoParityViolations({ ...base, pending: ["Job", "Disparu"] });
  assert.match(v, /Disparu : absent de api\/types\.ts/);
});

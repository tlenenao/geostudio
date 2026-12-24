import { test } from "node:test";
import assert from "node:assert/strict";
import { dtoParityViolations, exportedTypeNames, verifiedTypes } from "./check-dto-parity.mjs";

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
  assert.match(v, /Disparu : absent de api\/types\//);
});
test("un import sans Received<X,/Sent<X, n'est pas une preuve de parité", () => {
  const src = `import type { A, B } from "./types";\nexport type _A = Received<A, G["A"]>;\nexport type _B = Sent<\n  Other,\n  G["B"]\n>;`;
  assert.deepEqual(verifiedTypes(src), ["A"]);
});
test("un générique quelconque (Record<X,, Array<X,) n'est pas une preuve ; Omit<X, dans une assertion l'est", () => {
  const src = `import type { A, B, C } from "./types";\nexport type _A = Record<A, string>;\nexport type _B = Sent<Omit<B, "x">, G["B"]>;\nexport type _C = Array<C, 1>;`;
  assert.deepEqual(verifiedTypes(src), ["B"]);
});
test("le plafond maxPending interdit d'allonger pending", () => {
  const [v] = dtoParityViolations({ ...base, maxPending: 0 });
  assert.match(v, /maxPending 0/);
  assert.deepEqual(dtoParityViolations({ ...base, maxPending: 1 }), []);
});
test("les noms exportés sont collectés sur tous les modules de src/api/types/ (REV-464)", () => {
  const a = `export type A = { x: string };\nexport interface B {}\n  export type Indente = 1;`;
  const b = `import type { A } from "./a";\nexport type C = components["schemas"]["C"];`;
  assert.deepEqual(exportedTypeNames([a, b]), ["A", "B", "C"]);
});

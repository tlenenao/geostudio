// SPDX-License-Identifier: Apache-2.0
// Prépare core/openapi.json pour openapi-typescript (npm run gen:api-types) : la valeur
// `x-required-privilege` (ADR 0044 § 3 bis : {"anyOf"/"allOf": [chaînes]}) est prise pour un
// schéma par openapi-typescript 7 (scanDiscriminators), qui plante. L'extension ne produit aucun
// type TS : on la retire du flux, le fichier committé reste intact.
import { readFileSync } from "node:fs";

const STRIPPED = "x-required-privilege";

export function stripOperationExtensions(doc) {
  for (const item of Object.values(doc.paths ?? {})) {
    for (const op of Object.values(item)) {
      if (op && typeof op === "object") delete op[STRIPPED];
    }
  }
  return doc;
}

const isMain = process.argv[1] && import.meta.url === `file://${process.argv[1]}`;
if (isMain) {
  const doc = JSON.parse(readFileSync(process.argv[2], "utf8"));
  process.stdout.write(JSON.stringify(stripOperationExtensions(doc)));
}

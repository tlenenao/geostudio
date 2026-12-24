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

// REV-464 : openapi-typescript 7 rend requis tout champ porteur d'un `default` (defaultNonNullable),
// sauf sous un requestBody en ligne. Un schéma de composant envoyé par le shell (CollectionCreate,
// BuilderConfig…) aurait donc ses champs facultatifs typés requis, et le shell qui les omet à raison
// ne pourrait pas être vérifié en sens « envoyé ». Schéma atteint par les seuls corps de requête :
// on retire `default` de ses propriétés. Schéma aussi lu en réponse (documents de config) : il garde
// ses défauts (le cœur les sérialise toujours) et gagne un jumeau `<Nom>Input` sans défauts, dont
// les références vers d'autres jumeaux sont réécrites — c'est lui que vise une assertion Sent<>.
const REF = /^#\/components\/schemas\/(.+)$/;

function refsReachable(roots, schemas) {
  const seen = new Set();
  const walk = (node) => {
    if (Array.isArray(node)) return node.forEach(walk);
    if (!node || typeof node !== "object") return;
    const ref = typeof node.$ref === "string" && node.$ref.match(REF);
    if (ref && !seen.has(ref[1])) {
      seen.add(ref[1]);
      walk(schemas[ref[1]]);
    }
    Object.values(node).forEach(walk);
  };
  walk(roots);
  return seen;
}

function withoutDefaults(schema, twins) {
  const rewrite = (node) => {
    if (Array.isArray(node)) return node.map(rewrite);
    if (!node || typeof node !== "object") return node;
    const out = {};
    for (const [k, v] of Object.entries(node)) {
      if (k === "$ref") out[k] = twinRef(v);
      // discriminator.mapping : sans réécriture, openapi-typescript déduirait la valeur du
      // discriminant du nom du jumeau (« AlertChannelWebhookInput » au lieu de « webhook »).
      else if (k === "mapping" && v && typeof v === "object")
        out[k] = Object.fromEntries(Object.entries(v).map(([tag, r]) => [tag, twinRef(r)]));
      else out[k] = rewrite(v);
    }
    return out;
  };
  const twinRef = (v) => {
    const ref = typeof v === "string" && v.match(REF);
    return ref && twins.has(ref[1]) ? `#/components/schemas/${ref[1]}Input` : v;
  };
  const copy = rewrite(schema);
  for (const prop of Object.values(copy.properties ?? {})) delete prop.default;
  return copy;
}

export function dropInputOnlyDefaults(doc) {
  const schemas = doc.components?.schemas ?? {};
  const ops = Object.values(doc.paths ?? {}).flatMap((item) =>
    Object.values(item).filter((op) => op && typeof op === "object"),
  );
  const read = refsReachable(
    ops.map((op) => op.responses),
    schemas,
  );
  const sent = refsReachable(
    ops.map((op) => op.requestBody),
    schemas,
  );
  const twins = new Set([...sent].filter((name) => read.has(name)));
  for (const name of twins)
    if (`${name}Input` in schemas) throw new Error(`${name}Input existe déjà dans l'OpenAPI`);
  for (const name of sent) {
    if (twins.has(name)) schemas[`${name}Input`] = withoutDefaults(schemas[name], twins);
    else schemas[name] = withoutDefaults(schemas[name], twins);
  }
  return doc;
}

// ADR 0030 : le cœur publie ErrorCode en `x-extensible-enum` (ajout de code sans rupture oasdiff) ;
// côté TS on veut toujours l'union littérale, donc on la rend à openapi-typescript en `enum`.
export function restoreExtensibleEnums(doc) {
  for (const schema of Object.values(doc.components?.schemas ?? {})) {
    if (schema && Array.isArray(schema["x-extensible-enum"])) {
      schema.enum = schema["x-extensible-enum"];
      delete schema["x-extensible-enum"];
    }
  }
  return doc;
}

const isMain = process.argv[1] && import.meta.url === `file://${process.argv[1]}`;
if (isMain) {
  const doc = JSON.parse(readFileSync(process.argv[2], "utf8"));
  process.stdout.write(
    JSON.stringify(dropInputOnlyDefaults(restoreExtensibleEnums(stripOperationExtensions(doc)))),
  );
}

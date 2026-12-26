// SPDX-License-Identifier: Apache-2.0
// Le banc Lighthouse doit mesurer du contenu : chaque page de .lighthouserc.json a ses données.
import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { reply, ROUTES } from "./lhci-server.mjs";

const { ci } = JSON.parse(readFileSync(new URL("../.lighthouserc.json", import.meta.url), "utf-8"));

test("chaque page d'item mesurée a un item et une config", () => {
  const pks = ci.collect.url.map((u) => new URL(u).pathname.split("/")[2]).filter(Boolean);
  expect(pks).toHaveLength(3);
  for (const pk of pks) {
    expect(reply(`/v1/items/${pk}`).body.pk).toBe(pk);
    expect(reply(`/v1/configs/by-item/${pk}?mode=runtime`).status).toBe(200);
  }
});

test("chaque motif d'assertion couvre au moins une page mesurée", () => {
  for (const { matchingUrlPattern } of ci.assert.assertMatrix)
    expect(ci.collect.url.some((u) => new RegExp(matchingUrlPattern).test(u))).toBe(true);
});

// #366 : une réponse hors contrat mesure une page dégradée. Sous-ensemble de JSON Schema utilisé par
// le cœur ; un champ inventé est une erreur, comme un champ requis absent.
const { paths, components } = JSON.parse(
  readFileSync(new URL("../../core/openapi.json", import.meta.url), "utf-8"),
);
const typeOf = (v) => (v === null ? "null" : Array.isArray(v) ? "array" : typeof v);
function errors(schema, value, at = "$") {
  if (schema.$ref) return errors(components.schemas[schema.$ref.split("/").pop()], value, at);
  const union = schema.anyOf ?? schema.oneOf;
  if (union) {
    const all = union.map((s) => errors(s, value, at));
    return all.some((e) => !e.length) ? [] : all.flat();
  }
  const type = typeOf(value);
  const want = schema.type === "integer" ? "number" : schema.type;
  if (want && want !== type) return [`${at} : ${type} au lieu de ${want}`];
  if (schema.enum && !schema.enum.includes(value)) return [`${at} : ${value} hors énumération`];
  if (type === "array" && schema.items)
    return value.flatMap((v, i) => errors(schema.items, v, `${at}[${i}]`));
  if (type !== "object" || !schema.properties) return [];
  return [
    ...(schema.required ?? []).filter((k) => !(k in value)).map((k) => `${at}.${k} absent`),
    ...Object.entries(value).flatMap(([k, v]) => {
      if (schema.properties[k]) return errors(schema.properties[k], v, `${at}.${k}`);
      return schema.additionalProperties ? [] : [`${at}.${k} inventé`];
    }),
  ];
}
const contract = (path) => {
  const template =
    paths[path] ??
    Object.entries(paths).find(([p]) =>
      new RegExp(`^${p.replace(/\{[^}]+\}/g, "[^/]+")}$`).test(path),
    )?.[1];
  return template?.get.responses["200"].content["application/json"].schema;
};

test.each([...Object.keys(ROUTES).filter((p) => p !== "/style.json"), "/v1/items"])(
  "%s respecte le contrat du cœur",
  (path) => {
    const schema = contract(path);
    expect(schema).toBeTruthy();
    expect(errors(schema, reply(path).body)).toEqual([]);
  },
);

test("la garde voit un champ manquant, inventé ou du mauvais type", () => {
  const facets = contract("/v1/items/facets");
  const good = reply("/v1/items/facets").body;
  expect(errors(facets, { ...good, owners: ["alice"] })).not.toEqual([]);
  expect(errors(facets, { ...good, owners: undefined })).not.toEqual([]);
  expect(errors(contract("/v1/me"), { ...reply("/v1/me").body, displayName: "A" })).toEqual([
    "$.displayName inventé",
  ]);
});

test("les capacités servies sont celles de l'utilisateur mesuré", () => {
  expect(reply("/v1/instance").body).toEqual(reply("/v1/me").body.capabilities);
  expect(reply("/v1/instance").body.etlEnabled).toBe(true);
});

test("le catalogue filtre par type et une route inconnue rend 404", () => {
  expect(reply("/v1/items?type=map").body.total).toBe(1);
  expect(reply("/v1/inconnue").status).toBe(404);
});

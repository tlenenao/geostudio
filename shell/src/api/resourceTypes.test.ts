// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { CATALOG_TYPE_FILTERS, RESOURCE_TYPE_LABELS, RESOURCE_TYPE_ORDER } from "./resourceTypes";

// Le vrai garde-fou d'exhaustivité est le type `Record<ResourceType, string>`
// lui-même : ajouter une valeur à ResourceType sans son libellé casse la
// compilation. Ce test verrouille en plus que l'ordre d'affichage couvre
// exactement les mêmes clés — un oubli qui, lui, compilerait.
test("l'ordre d'affichage couvre exactement les types étiquetés", () => {
  expect([...RESOURCE_TYPE_ORDER].sort()).toEqual(Object.keys(RESOURCE_TYPE_LABELS).sort());
});

test("les treize types de ressource sont étiquetés", () => {
  expect(RESOURCE_TYPE_ORDER).toHaveLength(13);
});

test("app, dashboard et site portent le même libellé visible « App »", () => {
  expect(RESOURCE_TYPE_LABELS.dashboard).toBe(RESOURCE_TYPE_LABELS.app);
  expect(RESOURCE_TYPE_LABELS.site).toBe(RESOURCE_TYPE_LABELS.app);
});

test("le filtre du catalogue propose « App » une seule fois et aucun kind interne d'app", () => {
  const values = CATALOG_TYPE_FILTERS.map((f) => f.value);
  expect(values[0]).toBe("apps");
  expect(values).not.toContain("dashboard");
  expect(values).not.toContain("site");
  expect(values).not.toContain("app");
});

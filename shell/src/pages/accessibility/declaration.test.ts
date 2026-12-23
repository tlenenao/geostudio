// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { DECLARATION, rgaaStatus } from "./declaration";

test("RGAA : sans audit, la déclaration est « non conforme »", () => {
  expect(rgaaStatus(null)).toBe("nonConforme");
  expect(rgaaStatus(49.9)).toBe("nonConforme");
});
test("RGAA : 50 % à 99,99 % → partiellement, 100 % → totalement", () => {
  expect(rgaaStatus(50)).toBe("partiellementConforme");
  expect(rgaaStatus(99.99)).toBe("partiellementConforme");
  expect(rgaaStatus(100)).toBe("totalementConforme");
});
test("un taux sans date d'audit est incohérent", () => {
  expect(DECLARATION.conformityRate === null || DECLARATION.auditDate !== null).toBe(true);
});
test("REV-466 : un taux publié exige auditeur, date et environnement manuel réel", () => {
  if (DECLARATION.conformityRate === null) return;
  expect(DECLARATION.auditDate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  expect(DECLARATION.auditor).toBeTruthy();
  expect(DECLARATION.environment).not.toContain("NoManual");
  expect(DECLARATION.environment.some((e) => e !== "Automated" && e !== "NoManual")).toBe(true);
});
test("REV-466 : sans taux, la déclaration ne prétend aucun audit manuel", () => {
  if (DECLARATION.conformityRate !== null) return;
  expect(DECLARATION.auditor).toBeNull();
  expect(DECLARATION.environment).toContain("NoManual");
  expect(DECLARATION.nonConformities).toEqual([]);
});

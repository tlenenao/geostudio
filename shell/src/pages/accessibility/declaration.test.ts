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

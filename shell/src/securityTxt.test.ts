// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

// vitest tourne depuis shell/ (jsdom : import.meta.url n'est pas un URL file:).
const body = readFileSync("public/.well-known/security.txt", "utf-8");

test("security.txt porte les champs obligatoires de la RFC 9116", () => {
  expect(body).toMatch(
    /^Contact: https:\/\/github\.com\/tlenenao\/geostudio\/security\/advisories\/new$/m,
  );
  expect(body).toMatch(/^Expires: \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/m);
  expect(body).toMatch(
    /^Policy: https:\/\/github\.com\/tlenenao\/geostudio\/blob\/main\/SECURITY\.md$/m,
  );
});

test("security.txt garde un contact e-mail tant que le signalement GitHub peut être désactivé", () => {
  expect(body).toMatch(/^Contact: mailto:\S+@\S+$/m);
});

test("security.txt n'expire pas dans les 60 prochains jours (à renouveler)", () => {
  const expires = new Date(/^Expires: (\S+)$/m.exec(body)![1]);
  expect(expires.getTime() - Date.now()).toBeGreaterThan(60 * 24 * 3600 * 1000);
});

// SPDX-License-Identifier: Apache-2.0
// F02 : l'index de la palette ne doit pas dériver de docs/guides (piège n°12).
import { readFileSync, readdirSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { GUIDE_FILES, guideTitleKey } from "./docsIndex";
import { fr } from "../i18n/catalog.fr";
import { coreEn } from "../i18n/en/core";

const DIR = "../docs/guides";

describe("docsIndex", () => {
  it("indexe chaque guide français, une seule fois", () => {
    const files = readdirSync(DIR)
      .filter((f) => f.endsWith(".md") && !f.endsWith(".en.md"))
      .map((f) => f.slice(0, -3))
      .sort();
    expect([...GUIDE_FILES].sort()).toEqual(files);
  });

  it("titre FR = titre H1 du guide, titre EN présent", () => {
    const frMessages = fr as Record<string, string>;
    const enMessages = coreEn as Record<string, string>;
    for (const file of GUIDE_FILES) {
      const h1 = /^# (.+)$/m.exec(readFileSync(`${DIR}/${file}.md`, "utf8"))?.[1];
      expect(frMessages[guideTitleKey(file)], file).toBe(h1);
      expect(enMessages[guideTitleKey(file)], file).toBeTruthy();
    }
  });
});

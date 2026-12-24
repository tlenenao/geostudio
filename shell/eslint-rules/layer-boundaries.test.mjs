// SPDX-License-Identifier: Apache-2.0
// @vitest-environment node
// Q08 (CLAUDE.md règle 4, ADR 0042 § 6) : frontières de couches du shell, portées par
// eslint.config.js. Lint réel de la configuration du dépôt sur des fichiers fictifs.
import { ESLint } from "eslint";
import { describe, expect, it } from "vitest";

const RULE = "@typescript-eslint/no-restricted-imports";
const eslint = new ESLint({
  cwd: `${import.meta.dirname}/..`,
  // Pas de programme TypeScript (fichiers fictifs, absents du disque) : règles typées coupées.
  overrideConfig: {
    languageOptions: { parserOptions: { project: null } },
    rules: {
      "@typescript-eslint/no-floating-promises": "off",
      "@typescript-eslint/no-misused-promises": "off",
    },
  },
});

async function violations(filePath, code) {
  const [result] = await eslint.lintText(code, { filePath });
  return result.messages.filter((m) => m.ruleId === RULE).length;
}

const cases = [
  // [fichier, import, interdit ?]
  ["src/api/domains/x.ts", "../../builder/expr", true],
  ["src/api/x.ts", "../map/basemaps", true],
  ["src/api/x.ts", "../pages/CatalogPage", true],
  ["src/api/x.ts", "../shell/editorPath", true],
  ["src/api/x.ts", "@/builder/expr", true],
  ["src/api/x.ts", "../auth/permissions", false],
  ["src/api/x.ts", "./domains/items", false],
  ["src/builder/widgets/x.tsx", "../../pages/CatalogPage", true],
  ["src/builder/x.ts", "../map/basemaps", false],
  ["src/builder/x.ts", "../api/base", false],
  ["src/map/x.ts", "../pages/CatalogPage", true],
  ["src/map/copilot/x.tsx", "../../shell/editorPath", true],
  ["src/map/x.ts", "../builder/expr", false],
  ["src/pages/x.tsx", "../builder/AppRenderer", false],
  ["src/pages/x.tsx", "../shell/editorPath", false],
];

describe("frontières de couches du shell", () => {
  it.each(cases)("%s importe %s (interdit : %s)", async (file, source, forbidden) => {
    expect(await violations(file, `import { a } from "${source}";\nexport { a };\n`)).toBe(
      forbidden ? 1 : 0,
    );
  });

  it("un import de type seul reste permis (aucun couplage à l'exécution)", async () => {
    const code = 'import type { A } from "../builder/expr";\nexport type { A };\n';
    expect(await violations("src/api/x.ts", code)).toBe(0);
  });

  it("les tests (intégration entre couches) sont hors frontière", async () => {
    const code = 'import { a } from "../builder/widgets/exactAggregate";\nexport { a };\n';
    expect(await violations("src/api/x.test.ts", code)).toBe(0);
  });
});

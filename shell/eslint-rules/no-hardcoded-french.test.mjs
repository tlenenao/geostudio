// SPDX-License-Identifier: Apache-2.0
import { RuleTester } from "eslint";
import { describe, it } from "vitest";
import rule from "./no-hardcoded-french.mjs";

RuleTester.describe = describe;
RuleTester.it = it;
RuleTester.itOnly = it.only;

const tester = new RuleTester({
  languageOptions: {
    ecmaVersion: 2022,
    sourceType: "module",
    parserOptions: { ecmaFeatures: { jsx: true } },
  },
});

tester.run("no-hardcoded-french", rule, {
  valid: [
    'const a = t("common.retry");',
    'const a = <p>{t("common.errorTitle")}</p>;',
    'const a = "Loading error";',
    '// Commentaire français : ignoré\nconst a = "ok";',
    'const a = "base verrouillée"; // i18n-ok: message développeur',
    '// i18n-ok-file: invite LLM\nconst a = "Une erreur est survenue.";',
  ],
  invalid: [
    {
      code: "const a = <p>Une erreur est survenue.</p>;",
      errors: [{ messageId: "french", line: 1 }],
    },
    {
      code: 'const a = 1;\nconst b = "Supprimer le calque";',
      errors: [{ messageId: "french", line: 2 }],
    },
    {
      code: 'const a = <button aria-label="Fermer" />;',
      errors: [{ messageId: "french" }],
    },
  ],
});

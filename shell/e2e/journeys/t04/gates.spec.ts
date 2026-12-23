import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readLines, rel, sourceFiles } from "./helpers";

// Les deux scripts de garde de tokens du dépôt passent bien : preuve que le « vert » de
// `npm run lint` est réel avant de chercher ce qu'ils ne voient pas. Le garde i18n n'est
// plus un script CLI (C09) : c'est la règle ESLint geostudio/no-hardcoded-french, jouée
// par `npm run lint` lui-même.
test.describe("garde-fous de tokens et d'i18n (sources)", () => {
  test("les deux scripts de garde sortent en succès et aucune couleur arbitraire ne subsiste hors kit/map", () => {
    for (const script of ["check-raw-colors.mjs", "check-arbitrary-text-size.mjs"]) {
      const out = execFileSync("node", [`scripts/${script}`], { cwd: process.cwd() }).toString();
      expect(out, script).toMatch(/^OK/);
    }
    const bad: string[] = [];
    for (const f of sourceFiles([".tsx"])) {
      if (/src\/(ui\/kit|map)\//.test(f)) continue;
      readLines(f).forEach((l, i) => {
        if (l.includes("gs-raw-color-ok")) return;
        if (/\b(bg|text|border|ring|fill|stroke)-\[#[0-9a-fA-F]{3,8}\]/.test(l)) {
          bad.push(`${rel(f)}:${i + 1}`);
        }
      });
    }
    expect(bad).toEqual([]);
  });

  // Finding t04-018 : l'ancien script check-i18n-coverage.mjs ne lisait que les .tsx et ne
  // reconnaissait pas les gabarits (backticks) : du français d'interface vivait hors catalogue
  // sans alerter la CI. Depuis C09, son détecteur est joué par la règle ESLint
  // geostudio/no-hardcoded-french sur tout src/ ; ce balayage plus large reste le filet.
  test("t04-018 : aucun libellé français d'interface hors du catalogue i18n", () => {
    const accent = /[àâäéèêëïîôöùûüçÀÂÉÈÊÎÔÙÛÇ]/;
    const skip = /console\.|throw new Error|^\s*(\/\/|\*|\/\*)|localStorage|description:/;
    const offenders: string[] = [];
    for (const f of sourceFiles([".ts", ".tsx"])) {
      // src/i18n/ : le catalogue lui-même (découpé en domaines/*.ts, qui ne portent plus de marqueur).
      // TriptychLayout (prose de commentaire JSX) et SqlLabPage (console.warn multiligne) : faux positifs.
      if (/src\/(builder\/copilot|test|i18n)\/|TriptychLayout|SqlLabPage/.test(f)) continue;
      const lines = readLines(f);
      // Exemptions justifiées du détecteur (`i18n-ok-file` / `i18n-ok`), comme geostudio/no-hardcoded-french.
      if (lines.some((x) => x.includes("i18n-ok-file"))) continue;
      lines.forEach((l, i) => {
        if (
          skip.test(l) ||
          /throw new Error/.test(lines[i - 1] ?? "") ||
          /i18n-ok/.test(l) ||
          /i18n-ok/.test(lines[i - 1] ?? "")
        )
          return;
        const literals = [...l.matchAll(/`([^`]*)`|"([^"\\]*)"/g)].map((m) => m[1] ?? m[2] ?? "");
        if (literals.some((v) => accent.test(v))) offenders.push(`${rel(f)}:${i + 1}`);
      });
    }
    // Observé : aggregates.ts, chartOption.ts, resourceTypes.ts, templates.ts, pipeline/validation.ts,
    // GridCanvas.tsx, api/domains/*.ts, CoreUnreachableError.ts...
    expect(offenders, offenders.join("\n")).toEqual([]);
  });
});

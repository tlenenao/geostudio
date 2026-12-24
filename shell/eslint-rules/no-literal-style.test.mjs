// SPDX-License-Identifier: Apache-2.0
import { RuleTester } from "eslint";
import { describe, it } from "vitest";
import rule from "./no-literal-style.mjs";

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

const err = [{ messageId: "literal" }];

tester.run("no-literal-style", rule, {
  valid: [
    // valeurs calculées : couleur de donnée, géométrie, valeur d'auteur
    "const a = <span style={{ backgroundColor: e.color }} />;",
    "const a = <div style={{ background: `linear-gradient(to right, ${lo}, ${hi})` }} />;",
    "const a = <div style={{ width: 120, left: `${x}px`, transform: 'translateX(4px)' }} />;",
    "const a = <div style={{ borderRadius: r }} />;",
    // jetons
    "const a = <div style={{ color: 'var(--gs-ink)', border: '1px solid var(--gs-rule)' }} />;",
    "const a = <div style={{ boxShadow: 'var(--gs-shadow-md)' }} />;",
    // mots-clés neutres
    "const a = <div style={{ background: 'transparent', boxShadow: 'none', borderRadius: 0 }} />;",
    // propriété personnalisée calculée, spread, objet nommé (limite connue)
    "const a = <div style={{ '--gs-accent': brand.accent, ...themeVars }} />;",
    "const a = <div style={S} />;",
    // un autre attribut que style n'est pas visé
    "const a = <Chart options={{ color: '#ff0000' }} />;",
  ],
  invalid: [
    { code: "const a = <div style={{ color: '#ff0000' }} />;", errors: err },
    { code: "const a = <div style={{ borderRadius: 6 }} />;", errors: err },
    { code: "const a = <div style={{ borderRadius: '6px' }} />;", errors: err },
    { code: "const a = <div style={{ boxShadow: '0 1px 2px black' }} />;", errors: err },
    { code: "const a = <div style={{ fontFamily: 'Inter, sans-serif' }} />;", errors: err },
    { code: "const a = <div style={{ border: '1px solid #ccc' }} />;", errors: err },
    { code: "const a = <div style={{ transition: 'opacity 200ms' }} />;", errors: err },
    // branches d'un ternaire / d'un ??
    {
      code: "const a = <div style={{ color: on ? '#fff' : 'var(--gs-ink)' }} />;",
      errors: err,
    },
    { code: "const a = <div style={{ fill: c ?? 'rgb(0,0,0)' }} />;", errors: err },
    // couleur littérale dans un gabarit avec expression, ou sous une propriété non surveillée
    { code: "const a = <div style={{ outline: `${w}px solid #00f` }} />;", errors: err },
    { code: "const a = <div style={{ '--x': '#123456' }} />;", errors: err },
  ],
});

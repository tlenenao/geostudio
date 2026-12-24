// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildTokens } from "./build-tokens.mjs";

const base = JSON.parse(readFileSync("src/styles/tokens/tokens.json", "utf8"));
const neutral = base.primitive.color.neutral;

describe("buildTokens", () => {
  it("le look par défaut se construit sans erreur", () => {
    const { errors, resolved } = buildTokens(base);
    expect(errors).toEqual([]);
    expect(Object.keys(resolved.geostudio.dark)).toEqual(Object.keys(resolved.geostudio.light));
  });

  it("refuse un jeton sémantique inconnu dans un look (faute de frappe)", () => {
    const { errors } = buildTokens(base, {
      x: { semantic: { color: { acent: { $value: "#000000" } } } },
    });
    expect(errors.join("\n")).toMatch(/x : jeton inconnu semantic\.color\.acent/);
  });

  it("refuse une palette primitive surchargée à moitié", () => {
    const { errors } = buildTokens(base, {
      x: { primitive: { color: { neutral: { 0: { $value: "#ffffff" } } } } },
    });
    expect(errors.join("\n")).toMatch(/palette primitive\.color\.neutral incomplète \(manque 25\)/);
  });

  it("refuse une référence cassée et une référence circulaire", () => {
    const broken = buildTokens(base, {
      x: { semantic: { radius: { sm: { $value: "{primitive.radius.zz}" } } } },
    });
    expect(broken.errors.join("\n")).toMatch(/référence cassée \{primitive\.radius\.zz\}/);
    const loop = buildTokens(base, {
      x: {
        semantic: {
          radius: {
            sm: { $value: "{semantic.radius.md}" },
            md: { $value: "{semantic.radius.sm}" },
          },
        },
      },
    });
    expect(loop.errors.join("\n")).toMatch(/référence circulaire/);
  });

  it("refuse un contraste insuffisant", () => {
    const pale = Object.fromEntries(Object.keys(neutral).map((k) => [k, { $value: "#eeeeee" }]));
    const { errors } = buildTokens(base, { x: { primitive: { color: { neutral: pale } } } });
    expect(errors.join("\n")).toMatch(/x\/light : --gs-ink sur --gs-background = 1\.00:1/);
  });

  it("tailwind-theme.css ne dépend pas du nombre de looks", () => {
    const one = buildTokens(base).files["tailwind-theme.css"];
    const two = buildTokens(base, {
      x: { semantic: { radius: { md: { $value: "{primitive.radius.lg}" } } } },
    });
    expect(two.errors).toEqual([]);
    expect(two.files["tailwind-theme.css"]).toBe(one);
    expect(two.files["x.css"]).toMatch(/\[data-look="x"\] \{[^}]*--gs-radius-md: 12px;/);
  });

  it("une primitive ne sort jamais en CSS", () => {
    const css = buildTokens(base).files["geostudio.css"];
    expect(css).not.toMatch(/--gs-(neutral|brand|terrain)-/);
  });
});

describe("look geostudio = tokens.css historique (lot 0 : aucun changement visuel)", () => {
  const css = readFileSync("src/styles/tokens.css", "utf8");
  const values = (sel) => {
    const start = css.indexOf("{", css.indexOf(sel));
    const body = css.slice(start, css.indexOf("}", start));
    return Object.fromEntries(
      [...body.matchAll(/(--gs-[a-z0-9-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]),
    );
  };
  const { resolved } = buildTokens(base);
  it.each([
    ["light", ":root {"],
    ["dark", ':root[data-theme="dark"]'],
  ])("%s : chaque --gs-* historique garde sa valeur", (mode, sel) => {
    const legacy = values(sel);
    expect(Object.keys(legacy).length).toBeGreaterThan(30);
    for (const [k, v] of Object.entries(legacy)) expect(resolved.geostudio[mode][k], k).toBe(v);
  });
});

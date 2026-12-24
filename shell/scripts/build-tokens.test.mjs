// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildTokens, loaderErrors } from "./build-tokens.mjs";

const base = JSON.parse(readFileSync("src/styles/tokens/tokens.json", "utf8"));
const neutral = base.primitive.color.neutral;
const deepMerge = (a, b) => {
  for (const [k, v] of Object.entries(b)) {
    if (k === "__proto__" || k === "constructor" || k === "prototype") continue;
    a[k] = v && typeof v === "object" && a[k] ? deepMerge(a[k], v) : v;
  }
  return a;
};
// Un look qui respecte le contrat strict (toute la couche sémantique), plus une surcharge.
const full = (extra = {}) => deepMerge(structuredClone({ semantic: base.semantic }), extra);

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
      x: full({ semantic: { radius: { md: { $value: "{primitive.radius.lg}" } } } }),
    });
    expect(two.errors).toEqual([]);
    expect(two.files["tailwind-theme.css"]).toBe(one);
    expect(two.files["x.css"]).toMatch(/\[data-look="x"\] \{[^}]*--gs-radius-md: 12px;/);
  });

  it("une primitive ne sort jamais en CSS", () => {
    const css = buildTokens(base).files["geostudio.css"];
    expect(css).not.toMatch(/--gs-(neutral|brand|terrain)-/);
  });

  it("rebranche le `shadow` nu et les rayons sur les jetons", () => {
    const tw = buildTokens(base).files["tailwind-theme.css"];
    expect(tw).toMatch(/--shadow: var\(--gs-shadow-sm\);/);
    expect(tw).toMatch(/--radius: var\(--gs-radius-md\);/);
  });

  it("contrat strict : refuse un look qui n'a pas déclaré toute la couche sémantique", () => {
    const { errors } = buildTokens(base, { x: full() });
    expect(errors).toEqual([]);
    const partial = full();
    delete partial.semantic.motion["ease-standard"];
    delete partial.semantic.radius.lg;
    const msg = buildTokens(base, { x: partial }).errors.join("\n");
    expect(msg).toMatch(/x : contrat incomplet, semantic\.motion\.ease-standard non déclaré/);
    expect(msg).toMatch(/x : contrat incomplet, semantic\.radius\.lg non déclaré/);
  });

  it("contrat strict : une couleur ou une ombre sans valeur sombre est refusée", () => {
    const look = full({ semantic: { color: { accent: { $value: "#123456" } } } });
    delete look.semantic.color.accent.$extensions;
    delete look.semantic.shadow.md.$extensions;
    const msg = buildTokens(base, { x: look }).errors.join("\n");
    expect(msg).toMatch(/x : semantic\.color\.accent sans valeur sombre/);
    expect(msg).toMatch(/x : semantic\.shadow\.md sans valeur sombre/);
  });

  it("les alias purs (focus, primary…) restent optionnels", () => {
    const look = full();
    delete look.semantic.color.focus;
    delete look.semantic.color.primary;
    expect(buildTokens(base, { x: look }).errors).toEqual([]);
  });

  it("le look par défaut porte :root:not([data-look]) ; les autres seulement leur attribut", () => {
    const { files, errors } = buildTokens(base, { x: full() }, { defaultLook: "x" });
    expect(errors).toEqual([]);
    expect(files["x.css"]).toMatch(/^:root:not\(\[data-look\]\),\n\[data-look="x"\] \{/m);
    expect(files["geostudio.css"]).not.toContain(":root:not([data-look])");
    expect(buildTokens(base, {}, { defaultLook: "zz" }).errors).toEqual([
      "look par défaut inconnu : zz",
    ]);
  });
});

describe("loaderErrors : câblage des looks à l'exécution", () => {
  const tokensCss = '@import "./tokens/build/a.css";\n';
  const themeTs = 'b: () => import("../styles/tokens/build/b.css"),';

  it("défaut dans la feuille initiale, les autres importés par le chargeur : rien à dire", () => {
    expect(loaderErrors(["a", "b"], tokensCss, themeTs, "a")).toEqual([]);
  });

  it("look non défaut absent du chargeur, ou importé dans la feuille initiale : refusé", () => {
    expect(loaderErrors(["a", "b", "c"], tokensCss, themeTs, "a")).toEqual([
      "look c non importé par le chargeur (src/lib/theme.ts)",
    ]);
    expect(
      loaderErrors(["a", "b"], tokensCss + '@import "./tokens/build/b.css";', themeTs, "a"),
    ).toEqual(["src/styles/tokens.css importe b (look non défaut : à la demande)"]);
  });

  it("look par défaut absent de la feuille initiale, ou chargé à la demande : refusé", () => {
    expect(loaderErrors(["a"], "", 'import("../styles/tokens/build/a.css")', "a")).toEqual([
      "src/styles/tokens.css n'importe pas le look par défaut a",
      "src/lib/theme.ts charge à la demande le look par défaut a",
    ]);
  });
});

// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import { findOffendersInSource, isExcludedDir } from "./check-raw-colors.mjs";

describe("findOffendersInSource", () => {
  it("signale un hexadécimal littéral sans pragma", () => {
    expect(findOffendersInSource('const C = "#2563eb";', "a.ts")).toEqual([
      'a.ts:1: const C = "#2563eb";',
    ]);
  });

  it("accepte le pragma de ligne sur la ligne précédente", () => {
    const src = ["// gs-raw-color-ok: trait d'icône figé", 'const C = "#1e293b";'].join("\n");
    expect(findOffendersInSource(src, "a.ts")).toEqual([]);
  });

  it("une région begin/end couvre un bloc, la détection reprend après end", () => {
    const src = [
      "// gs-raw-color-ok-begin: palette de dataviz",
      'const A = ["#2563eb",',
      '  "#dc2626"];',
      "// gs-raw-color-ok-end",
      'const B = "#ffffff";',
    ].join("\n");
    expect(findOffendersInSource(src, "p.ts")).toEqual(['p.ts:5: const B = "#ffffff";']);
  });

  it("signale une région jamais fermée", () => {
    const src = ["// gs-raw-color-ok-begin: palette", 'const A = "#2563eb";'].join("\n");
    expect(findOffendersInSource(src, "p.ts")).toEqual([
      "p.ts:1: région gs-raw-color-ok-begin jamais fermée par gs-raw-color-ok-end",
    ]);
  });

  it("signale toujours une classe Tailwind de couleur littérale", () => {
    expect(findOffendersInSource('<p className="text-white" />', "b.tsx")).toEqual([
      'b.tsx:1: <p className="text-white" />',
    ]);
  });

  // F06 : outline-blue-500 (GridCanvas) échappait au garde-fou, qui ne
  // connaissait que text/bg/border — et restait bleu vif en ambiance sombre.
  it.each(["outline-blue-500", "ring-red-600", "fill-white", "stroke-black", "divide-gray-200"])(
    "signale aussi le préfixe %s",
    (cls) => {
      expect(findOffendersInSource(`<p className="${cls}" />`, "c.tsx")).toHaveLength(1);
    },
  );

  it("ne confond pas un jeton avec une couleur brute", () => {
    expect(findOffendersInSource('<p className="outline-accent ring-accent" />', "d.tsx")).toEqual(
      [],
    );
  });
});

describe("G3 (refonte UI) : préfixes et valeurs arbitraires élargis", () => {
  it.each([
    "outline-blue-500",
    "ring-offset-red-500",
    "shadow-black/20",
    "bg-fuchsia-500",
    "ring-red-600",
    "fill-white",
    "stroke-slate-700",
    "divide-gray-200",
    "from-sky-400",
    "via-white",
    "to-black",
    "decoration-rose-500",
    "caret-blue-500",
    "accent-teal-600",
    "placeholder-gray-400",
    "bg-[#0b6e77]",
    "rounded-[6px]",
    "shadow-[0_1px_2px_black]",
    "duration-300",
    "ease-[cubic-bezier(0.2,0,0,1)]",
  ])("signale %s", (cls) => {
    expect(findOffendersInSource(`<i className="${cls}" />`, "c.tsx")).toHaveLength(1);
  });

  it.each([
    "outline-accent",
    "ring-focus",
    "rounded-[var(--gs-radius)]",
    "shadow-[var(--gs-shadow-sm)]",
    "text-ink-2",
    "rounded-md",
    "transition-colors",
  ])("accepte %s (jeton)", (cls) => {
    expect(findOffendersInSource(`<i className="${cls}" />`, "c.tsx")).toEqual([]);
  });
});

it("map/ est scanné : seul ui/kit/ reste exclu (REV-285 d)", () => {
  expect(isExcludedDir("map")).toBe(false);
  expect(isExcludedDir("map/MapView.tsx")).toBe(false);
  expect(isExcludedDir("ui/kit")).toBe(true);
  expect(isExcludedDir("ui/kit/Button")).toBe(true);
});

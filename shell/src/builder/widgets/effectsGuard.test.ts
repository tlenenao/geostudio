// SPDX-License-Identifier: Apache-2.0
// B06 (spec C0 § 6) : garde d'effets HEURISTIQUE. Un appel `client.(create|update|delete|run|save|
// upload)…(` atteignable depuis le `Component` d'un widget natif (pas son `PropsPanel` : édition
// d'auteur, hors runtime) exige un effet déclaré dans builtin_widget_capabilities.json.
// Atteignable = le texte du `Component`, les déclarations de premier niveau du fichier qu'il nomme
// (transitivement) et, en entier, les modules frères `./x` dont il importe un nom.
// ponytail: analyse textuelle (indentation prettier), pas d'AST ; un appel via un module hors du
// dossier des widgets ou un alias de `client` échappe à la garde.
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { expect, test } from "vitest";

const WIDGETS = resolve(process.cwd(), "src/builder/widgets");
const CAPS = JSON.parse(
  readFileSync(
    resolve(process.cwd(), "../core/app/configs/builtin_widget_capabilities.json"),
    "utf8",
  ),
) as Record<string, { capabilities: { effects: string[] } }>;
const CALL = /client\.(create|update|delete|run|save|upload)\w*\(/g;

function moduleFile(from: string, spec: string): string | undefined {
  const base = resolve(dirname(from), spec);
  return [".tsx", ".ts", "/index.tsx", "/index.ts"].map((e) => base + e).find(existsSync);
}

/** Pour chaque `registerWidget({ type: "t", … Component: … })` du fichier : t -> texte atteignable. */
function componentTexts(file: string): Map<string, string> {
  const lines = readFileSync(file, "utf8").split("\n");
  const decls = new Map<string, string>();
  const starts: [number, string][] = [];
  lines.forEach((l, i) => {
    const m = /^(?:export )?(?:async )?(?:function|const|let|class) (\w+)/.exec(l);
    if (m) starts.push([i, m[1]]);
  });
  starts.forEach(([s, name], k) => {
    decls.set(name, lines.slice(s, starts[k + 1]?.[0] ?? lines.length).join("\n"));
  });
  const imports = new Map<string, string>();
  for (const m of readFileSync(file, "utf8").matchAll(
    /import\s+(?:type\s+)?\{([^}]*)\}\s+from\s+"(\.\/[^"]+)"/g,
  )) {
    const target = moduleFile(file, m[2]);
    if (!target) continue;
    for (const n of m[1].split(",")) {
      const name = n
        .trim()
        .split(/\s+as\s+/)
        .pop();
      if (name) imports.set(name, readFileSync(target, "utf8"));
    }
  }

  const out = new Map<string, string>();
  lines.forEach((l, i) => {
    const reg = /^(\s*)registerWidget(?:<.*>)?\(\{/.exec(l);
    if (!reg) return;
    const key = reg[1] + "  ";
    let end = i + 1;
    while (end < lines.length && !lines[end].startsWith(`${reg[1]}});`)) end++;
    const block = lines.slice(i + 1, end);
    const type = block.map((b) => new RegExp(`^${key}type: "(\\w+)"`).exec(b)?.[1]).find(Boolean);
    const at = block.findIndex((b) => b.startsWith(`${key}Component:`));
    if (!type || at < 0) return;
    let stop = at + 1;
    while (stop < block.length && !new RegExp(`^${key}\\w+:`).test(block[stop])) stop++;
    const seen = new Set<string>();
    const queue = [block.slice(at, stop).join("\n")];
    const texts: string[] = [];
    while (queue.length) {
      const text = queue.pop()!;
      texts.push(text);
      for (const w of text.match(/\b[A-Za-z_]\w*\b/g) ?? []) {
        if (seen.has(w)) continue;
        seen.add(w);
        const next = decls.get(w) ?? imports.get(w);
        if (next) queue.push(next);
      }
    }
    out.set(type, texts.join("\n"));
  });
  return out;
}

function effectfulCalls(): Map<string, string[]> {
  const files = readdirSync(WIDGETS, { recursive: true })
    .map(String)
    .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f))
    .map((f) => resolve(WIDGETS, f))
    .filter((f) => /registerWidget(<.*>)?\(\{/.test(readFileSync(f, "utf8")));
  const calls = new Map<string, string[]>();
  for (const f of files) {
    for (const [type, text] of componentTexts(f)) {
      if (type in CAPS)
        calls.set(
          type,
          [...text.matchAll(CALL)].map((m) => m[0]),
        );
    }
  }
  return calls;
}

test("the guard sees every native widget and the known effectful components", () => {
  const calls = effectfulCalls();
  expect(new Set(calls.keys())).toEqual(new Set(Object.keys(CAPS)));
  expect(calls.get("analysis")).toContain("client.runAnalysis(");
  expect(calls.get("form")).toContain("client.createFeature(");
  // mapWidget n'écrit que depuis son PropsPanel (saveMapConfig, uploadMapIcon).
  expect(calls.get("map")).toEqual([]);
});

test("a component that calls a mutating client method declares an effect", () => {
  const undeclared = [...effectfulCalls()]
    .filter(([type, found]) => found.length > 0 && CAPS[type].capabilities.effects.length === 0)
    .map(([type, found]) => `${type}: ${found.join(", ")}`);
  expect(undeclared).toEqual([]);
});

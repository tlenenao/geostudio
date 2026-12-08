// SPDX-License-Identifier: Apache-2.0
// SHELL-10 : chaque prop qu'un widget natif déclare (defaultProps) ou lit (`props.x`) est
// déclarée dans son schéma côté cœur (core/openapi.json, WidgetPropsCatalog). vitest tourne
// avec cwd = shell/ (même patron que builtinWidgetTypes.test.ts).
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { beforeEach, expect, test } from "vitest";
import { _resetRegistry, listWidgets } from "../registry";
import { registerBuiltinWidgets } from "./index";

const UNSCHEMATIZED = new Set<string>();
type Schema = { properties?: Record<string, unknown>; $ref?: string; anyOf?: Schema[] };
const openapi = JSON.parse(readFileSync(resolve(process.cwd(), "../core/openapi.json"), "utf8"));
const comps: Record<string, Schema> = openapi.components.schemas;
const catalog = comps.WidgetPropsCatalog.properties as Record<string, Schema>;

function propsOf(type: string): Set<string> {
  const entry = catalog[type];
  const ref = (entry.$ref ?? entry.anyOf?.find((s) => s.$ref)?.$ref ?? "").split("/").pop()!;
  return new Set(Object.keys(comps[ref].properties ?? {}));
}

beforeEach(() => _resetRegistry());

test("chaque widget natif a un schéma de props", () => {
  registerBuiltinWidgets();
  const missing = listWidgets()
    .map((w) => w.type)
    .filter((t) => !UNSCHEMATIZED.has(t) && !(t in catalog));
  expect(missing).toEqual([]);
});

test("defaultProps de chaque widget ⊆ schéma", () => {
  registerBuiltinWidgets();
  const extra = listWidgets()
    .filter((w) => !UNSCHEMATIZED.has(w.type))
    .flatMap((w) =>
      Object.keys(w.defaultProps)
        .filter((k) => !propsOf(w.type).has(k))
        .map((k) => `${w.type}.${k}`),
    );
  expect(extra).toEqual([]);
});

test("toute lecture `props.x` d'un fichier de widget est déclarée dans un schéma de ce fichier", () => {
  registerBuiltinWidgets();
  const dir = resolve(process.cwd(), "src/builder/widgets");
  const undeclared: string[] = [];
  for (const f of readdirSync(dir).filter((f) => f.endsWith(".tsx") && !f.endsWith(".test.tsx"))) {
    const src = readFileSync(resolve(dir, f), "utf8");
    // `registerWidget<WidgetPropsOf<"x">>({` après la tâche 13 : le générique est sauté.
    const types = [...src.matchAll(/registerWidget[^(]*\(\{\s*type: "(\w+)"/g)].map((m) => m[1]);
    const schematized = types.filter((t) => !UNSCHEMATIZED.has(t));
    if (schematized.length === 0) continue;
    const declared = new Set(schematized.flatMap((t) => [...propsOf(t)]));
    // `item.props.x` (widgets imbriqués d'un tiroir/onglet) n'est pas une prop de CE widget.
    for (const m of src.matchAll(/(?<![.\w])props\??\.([a-zA-Z_]+)/g))
      if (!declared.has(m[1])) undeclared.push(`${f}: props.${m[1]}`);
  }
  expect([...new Set(undeclared)]).toEqual([]);
});

// Classe « type plus étroit que le shell » : `TableColumn = string | CalculatedColumn` (data.tsx)
// exige que le schéma accepte les colonnes chaîne ; la parité de noms seule ne le voit pas.
test("table.columns accepte les colonnes chaîne et les colonnes calculées", () => {
  const items = (
    comps.TableWidgetProps.properties as Record<
      string,
      { items?: { anyOf?: { type?: string; $ref?: string }[] } }
    >
  ).columns.items;
  const kinds = (items?.anyOf ?? []).map((s) => s.type ?? s.$ref);
  expect(kinds).toEqual(
    expect.arrayContaining(["string", "#/components/schemas/CalculatedColumn"]),
  );
});

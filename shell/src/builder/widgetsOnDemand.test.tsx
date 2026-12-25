// SPDX-License-Identifier: Apache-2.0
import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { AppConfig } from "../api/types";

const app = (item: Record<string, unknown>, extra: Partial<AppConfig> = {}) =>
  ({
    kind: "app",
    theme: {},
    dataSources: [],
    messages: [],
    layout: { type: "grid", breakpoints: {}, items: [{ id: "a", widget: "text", ...item }] },
    ...extra,
  }) as unknown as AppConfig;

// Registre et moteur neufs à chaque test : on observe ce que la page a réellement chargé.
beforeEach(() => vi.resetModules());

test("app de base : prête tout de suite, sans les autres widgets ni le moteur d'expressions", async () => {
  const { useWidgetsFor } = await import("./widgetsOnDemand");
  const { listWidgets } = await import("./registry");
  const { evaluateExpression } = await import("./exprEvaluator");
  const { result } = renderHook(() => useWidgetsFor(app({ props: { text: "Bonjour" } })));
  expect(result.current).toBe(true);
  expect(listWidgets().map((w) => w.type)).toEqual(["text", "image", "button"]);
  expect(() => evaluateExpression("true", { vars: {}, user: { name: "" } })).toThrow(/not loaded/);
});

test.each([
  ["widget hors du palier de base", app({ widget: "table", props: {} })],
  [
    "widget imbriqué",
    app({ props: { tabs: [{ items: [{ id: "b", widget: "chart", props: {} }] }] } }),
  ],
  ["visibilité conditionnelle", app({ props: {}, visibleWhen: "vars.x == 1" })],
  ["prop liée", app({ props: { text: { $expr: "vars.x" } } })],
  [
    "message conditionnel",
    app(
      { props: {} },
      {
        messages: [{ id: "m", from: "a", event: "clicked", to: "b", action: "open", when: "true" }],
      },
    ),
  ],
])("%s : attend tous les widgets et le moteur", async (_label, config) => {
  const { useWidgetsFor } = await import("./widgetsOnDemand");
  const { getWidget } = await import("./registry");
  const { evaluateExpression } = await import("./exprEvaluator");
  const { result } = renderHook(() => useWidgetsFor(config));
  expect(result.current).toBe(false);
  await waitFor(() => expect(result.current).toBe(true), { timeout: 20_000 });
  expect(getWidget("table")).toBeDefined();
  expect(evaluateExpression("1 + 1", { vars: {}, user: { name: "" } })).toBe(2);
});

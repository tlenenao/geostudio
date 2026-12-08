// SPDX-License-Identifier: Apache-2.0
import { render } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, vi } from "vitest";
import { DOM_CONTRACT_V1 } from "./domContract";
import type { WidgetContext } from "../registry";
import { makeWcHost } from "./WcHost";

// GEO-20 : contrat DOM v1 GELÉ. Ce test casse si l'hôte in-DOM, le pont de sandbox ou le d.ts
// publié aux auteurs d'extensions dérivent l'un de l'autre. Un ajout = mise à jour des trois et
// du guide ; un retrait = contrat v2 (ADR 0031).
const expected = [...DOM_CONTRACT_V1.properties].sort();

test("l'hôte in-DOM pose exactement le contrat v1", () => {
  customElements.define("contract-probe-a", class extends HTMLElement {});
  const Host = makeWcHost({
    type: "x",
    tag: "contract-probe-a",
    label: "x",
    props: [],
    defaultSize: { w: 1, h: 1 },
  });
  const { container } = render(<Host props={{}} ctx={{ mode: "runtime" } as WidgetContext} />);
  const el = container.querySelector("contract-probe-a")!;
  expect(Object.keys(el).sort()).toEqual(expected);
});

test("le pont de sandbox pose exactement le contrat v1", async () => {
  const bridge = readFileSync(resolve(process.cwd(), "public/sandbox/bridge.js"), "utf-8");
  vi.spyOn(window, "origin", "get").mockReturnValue("null"); // origine opaque de l'iframe
  vi.spyOn(window, "postMessage").mockImplementation(() => {});
  new Function(bridge)();
  window.dispatchEvent(
    new MessageEvent("message", {
      source: window,
      data: {
        gs: 1,
        type: "init",
        manifest: {
          moduleUrl: "https://e.example.org/m.js",
          integrity: null,
          tag: "contract-probe-b",
          events: [],
          actions: [],
          connectHosts: [],
          imgHosts: [],
        },
        state: { props: {}, variables: {}, mode: "runtime" },
      },
    }),
  );
  customElements.define("contract-probe-b", class extends HTMLElement {});
  await vi.waitFor(() => expect(document.querySelector("contract-probe-b")).not.toBeNull());
  expect(Object.keys(document.querySelector("contract-probe-b")!).sort()).toEqual(expected);
  vi.restoreAllMocks();
});

test("le d.ts publié aux auteurs décrit exactement le contrat v1", () => {
  const dts = readFileSync(resolve(process.cwd(), "../examples/external-widget/sdk.d.ts"), "utf-8");
  const body = dts.split("interface GeoStudioWidgetElement")[1].split("\n}")[0];
  const members = [...body.matchAll(/^\s{2}(\w+)\??\s*[:(]/gm)].map((m) => m[1]).sort();
  expect(members).toEqual(expected);
  expect(dts).toContain("gs:ready");
});

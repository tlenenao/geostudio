// SPDX-License-Identifier: Apache-2.0
import { render } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, vi } from "vitest";
import { DOM_CONTRACT_V1, DOM_CONTRACT_V2 } from "./domContract";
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

// P08 : contrat DOM v2, servi en parallèle du v1 gelé (ADR 0042 § 2) à une extension `sdkVersion: 2`.
const expectedV2 = [...DOM_CONTRACT_V2.properties].sort();

test("le contrat v2 est un sur-ensemble strict du v1 (le v1 reste gelé)", () => {
  expect(expectedV2).toEqual(expect.arrayContaining(expected));
  expect(expectedV2.length).toBeGreaterThan(expected.length);
  expect(DOM_CONTRACT_V2.events).toEqual(DOM_CONTRACT_V1.events);
});

test("l'hôte in-DOM pose exactement le contrat v2 pour sdkVersion 2", () => {
  customElements.define("contract-probe-c", class extends HTMLElement {});
  const Host = makeWcHost({
    type: "x",
    tag: "contract-probe-c",
    label: "x",
    props: [],
    defaultSize: { w: 1, h: 1 },
    sdkVersion: 2,
  });
  const { container } = render(<Host props={{}} ctx={{ mode: "runtime" } as WidgetContext} />);
  const el = container.querySelector("contract-probe-c")!;
  expect(Object.keys(el).sort()).toEqual(expectedV2);
});

test("le pont de sandbox pose exactement le contrat v2 sur un init du protocole 2", async () => {
  const bridge = readFileSync(resolve(process.cwd(), "public/sandbox/bridge.js"), "utf-8");
  vi.spyOn(window, "origin", "get").mockReturnValue("null");
  vi.spyOn(window, "postMessage").mockImplementation(() => {});
  new Function(bridge)();
  window.dispatchEvent(
    new MessageEvent("message", {
      source: window,
      data: {
        gs: 2,
        type: "init",
        manifest: {
          moduleUrl: "https://e.example.org/m.js",
          integrity: null,
          tag: "contract-probe-d",
          events: [],
          actions: [],
          connectHosts: [],
          imgHosts: [],
        },
        state: { props: {}, variables: {}, mode: "runtime", crossFilter: {} },
      },
    }),
  );
  customElements.define("contract-probe-d", class extends HTMLElement {});
  await vi.waitFor(() => expect(document.querySelector("contract-probe-d")).not.toBeNull());
  expect(Object.keys(document.querySelector("contract-probe-d")!).sort()).toEqual(expectedV2);
  vi.restoreAllMocks();
});

test("le d.ts publié aux auteurs décrit exactement le contrat v2", () => {
  const dts = readFileSync(resolve(process.cwd(), "../examples/external-widget/sdk.d.ts"), "utf-8");
  const head = dts.split("interface GeoStudioWidgetElementV2")[1];
  expect(head).toMatch(/^\s+extends Omit<\s*GeoStudioWidgetElement,\s*"sdkVersion"\s*>/);
  const body = head.split("{\n")[1].split("\n}")[0];
  const own = [...body.matchAll(/^\s{2}(\w+)\??\s*[:(]/gm)].map((m) => m[1]);
  const inherited = expected.filter((p) => p !== "sdkVersion");
  expect([...inherited, ...own].sort()).toEqual(expectedV2);
  expect(dts).toContain("GsReadyEventV2 = CustomEvent<{ sdkVersion: 2 }>");
});

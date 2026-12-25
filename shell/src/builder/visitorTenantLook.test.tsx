// SPDX-License-Identifier: Apache-2.0
// Sans session, `/me` n'annonce pas le tenant : la page publique demande elle-même sa marque.
import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, test } from "vitest";
import type { AppConfig } from "../config";
import { ConfigProvider } from "../ConfigContext";
import { loadTenantLook } from "../lib/theme";
import { appLookAttr, PUBLIC_TENANT_ID, useVisitorTenantLook } from "./theme";

const wrapper = ({ children }: { children: ReactNode }) => (
  <ConfigProvider config={{ coreUrl: "https://core.test" } as AppConfig}>{children}</ConfigProvider>
);
const links = () => [
  ...document.head.querySelectorAll<HTMLLinkElement>("link[data-gs-tenant-look]"),
];

afterEach(() => loadTenantLook("https://core.test", null));

test("app au look de l'organisation : la feuille du tenant public est chargée puis appliquée", () => {
  renderHook(() => useVisitorTenantLook("tenant", PUBLIC_TENANT_ID), { wrapper });
  expect(links().map((l) => l.href)).toEqual(["https://core.test/v1/looks/tenant-default.css"]);
  links()[0].dispatchEvent(new Event("load"));
  expect(appLookAttr("tenant")).toBe("tenant-default");
});

test("autre look, ou tenant inconnu (cœur antérieur) : aucune requête", () => {
  renderHook(() => useVisitorTenantLook("nordique", PUBLIC_TENANT_ID), { wrapper });
  renderHook(() => useVisitorTenantLook(null, PUBLIC_TENANT_ID), { wrapper });
  renderHook(() => useVisitorTenantLook("tenant", undefined), { wrapper });
  expect(links()).toHaveLength(0);
});

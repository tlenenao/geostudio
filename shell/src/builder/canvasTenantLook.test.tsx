// SPDX-License-Identifier: Apache-2.0
// Pages hors AppLayout : la page demande elle-même la marque, pour la toile de l'app seulement.
import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { expect, test } from "vitest";
import type { AppConfig } from "../config";
import { ConfigProvider } from "../ConfigContext";
import { tenantLookId } from "../lib/theme";
import { appLookAttr, PUBLIC_TENANT_ID, useCanvasTenantLook } from "./theme";

const wrapper = ({ children }: { children: ReactNode }) => (
  <ConfigProvider config={{ coreUrl: "https://core.test" } as AppConfig}>{children}</ConfigProvider>
);
const links = () => [
  ...document.head.querySelectorAll<HTMLLinkElement>("link[data-gs-canvas-tenant-look]"),
];

test("la feuille du tenant est chargée, appliquée à la toile seule, puis retirée", () => {
  const { unmount } = renderHook(() => useCanvasTenantLook("tenant", PUBLIC_TENANT_ID), {
    wrapper,
  });
  expect(links().map((l) => l.href)).toEqual(["https://core.test/v1/looks/tenant-default.css"]);
  expect(appLookAttr("tenant")).toBe("bento"); // pas de jetons avant la fin du chargement
  links()[0].dispatchEvent(new Event("load"));
  expect(appLookAttr("tenant")).toBe("tenant-default");
  // La marque visitée ne déborde ni sur le studio, ni sur la prochaine visite.
  expect(tenantLookId()).toBeNull();
  expect(document.documentElement).not.toHaveAttribute("data-look");
  expect(localStorage.getItem("gs-tenant-look")).toBeNull();
  unmount();
  expect(links()).toHaveLength(0);
  expect(appLookAttr("tenant")).toBe("bento");
});

test("autre look, ou tenant inconnu (cœur antérieur) : aucune requête", () => {
  renderHook(() => useCanvasTenantLook("nordique", PUBLIC_TENANT_ID), { wrapper });
  renderHook(() => useCanvasTenantLook(null, PUBLIC_TENANT_ID), { wrapper });
  renderHook(() => useCanvasTenantLook("tenant", undefined), { wrapper });
  expect(links()).toHaveLength(0);
});

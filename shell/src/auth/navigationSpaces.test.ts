// SPDX-License-Identifier: Apache-2.0
// UX-01 : 4 espaces de navigation, chacune ouvre un écran distinct (porte V11).
import { describe, expect, test } from "vitest";
import { DOMAINS, domainLabelKey, navigableDomains, type Profile } from "./capabilities";
import { DOMAIN_PATHS, isDomainActive } from "../shell/chrome/domainRoutes";

const CAPS: Profile["capabilities"] = {
  readOnly: false,
  etlEnabled: true,
  exportEnabled: false,
  appExportEnabled: false,
  tileset3dEnabled: false,
  terrain3dEnabled: false,
  copilotEnabled: false,
  quotasEnabled: false,
};
const profile = (privileges: string[]): Profile => ({
  privileges: new Set(privileges),
  capabilities: CAPS,
});
const READER = profile(["analytics.view"]);
const CREATOR = profile([
  "catalog.manage",
  "maps.manage",
  "data.view",
  "data.manage",
  "apps.manage",
  "automation.manage",
  "analytics.view",
  "tasks.view",
]);
const ADMIN = profile([...CREATOR.privileges, "admin.users.manage", "settings.instance.manage"]);

describe("espaces de navigation", () => {
  test("exactement 4 entrées, chemins distincts, aucun catalogue filtré par ?type=", () => {
    expect(DOMAINS.length).toBe(4);
    const paths = DOMAINS.map((d) => DOMAIN_PATHS[d.id]);
    expect(new Set(paths).size).toBe(paths.length);
    expect(paths.some((p) => p.includes("?"))).toBe(false);
  });

  test("le lecteur voit Accueil et Paramètres seulement", () => {
    const ids = navigableDomains(READER).map((d) => d.domain.id);
    expect(ids).toEqual(["home", "settings"]);
    const settings = DOMAINS.find((d) => d.id === "settings")!;
    expect(domainLabelKey(settings, READER)).toBe("domain.settings");
  });

  test("le créateur voit les 4 espaces (Activité n'en est pas un) ; l'administrateur lit « Administration »", () => {
    expect(navigableDomains(CREATOR).map((d) => d.domain.id)).toEqual([
      "home",
      "create",
      "data",
      "settings",
    ]);
    const settings = DOMAINS.find((d) => d.id === "settings")!;
    expect(domainLabelKey(settings, CREATOR)).toBe("domain.settings");
    expect(domainLabelKey(settings, ADMIN)).toBe("domain.admin");
  });

  test("actif : Accueil sur / quel que soit ?tab=, les autres par préfixe", () => {
    expect(isDomainActive("/", { pathname: "/", search: "?tab=views" })).toBe(true);
    expect(isDomainActive("/", { pathname: "/create", search: "" })).toBe(false);
    expect(isDomainActive("/data", { pathname: "/data", search: "?tab=pipelines" })).toBe(true);
    expect(isDomainActive("/settings", { pathname: "/admin/users", search: "" })).toBe(true);
  });
});

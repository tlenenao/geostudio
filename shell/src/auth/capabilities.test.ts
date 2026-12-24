// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import {
  DOMAINS,
  domainState,
  navigableDomains,
  type InstanceCapabilities,
  type Profile,
} from "./capabilities";

const ALL_ON: InstanceCapabilities = {
  readOnly: false,
  etlEnabled: true,
  exportEnabled: true,
  appExportEnabled: true,
  tileset3dEnabled: true,
  terrain3dEnabled: true,
  copilotEnabled: true,
  quotasEnabled: true,
};

// Miroir de BUILT_IN_ROLE_PRIVILEGES (core/app/roles/privileges.py) — mêmes
// valeurs, dupliquées ici faute de source unique inter-langages (le shell ne
// consomme ce catalogue que via GET /roles/catalog à l'exécution, jamais à la
// compilation des tests).
const admin: Profile = {
  privileges: new Set([
    "catalog.manage",
    "maps.manage",
    "data.view",
    "data.manage",
    "apps.manage",
    "automation.manage",
    "automation.secrets.manage",
    "analytics.view",
    "analytics.sql_lab.access",
    "tasks.view",
    "tasks.view_all",
    "admin.users.manage",
    "admin.roles.manage",
    "admin.harvest.manage",
    "admin.collections.manage",
    "admin.extensions.manage",
    "admin.secrets.manage",
    "settings.instance.manage",
    "tenant.brand.manage",
  ]),
  capabilities: ALL_ON,
};
const creator: Profile = {
  privileges: new Set([
    "catalog.manage",
    "maps.manage",
    "data.view",
    "data.manage",
    "apps.manage",
    "automation.manage",
    "automation.secrets.manage",
    "analytics.view",
    "tasks.view",
  ]),
  capabilities: ALL_ON,
};
const analyst: Profile = {
  privileges: new Set(["data.view", "analytics.view", "analytics.sql_lab.access", "tasks.view"]),
  capabilities: ALL_ON,
};
// REV-270/P12.10 : le Lecteur porte analytics.view (cf. BUILT_IN_ROLE_PRIVILEGES).
const reader: Profile = { privileges: new Set(["analytics.view"]), capabilities: ALL_ON };

function stateOf(id: string, profile: Profile) {
  const domain = DOMAINS.find((d) => d.id === id);
  if (!domain) throw new Error(`domaine inconnu dans le test : ${id}`);
  return domainState(domain, profile);
}

describe("domainState", () => {
  it("déclare les quatre espaces de navigation", () => {
    expect(DOMAINS.map((d) => d.id)).toEqual(["home", "create", "data", "settings"]);
  });

  it("le domaine settings (fusionné avec l'ancien admin) est toujours visible, quel que soit le privilège", () => {
    expect(stateOf("settings", reader)).toBe("visible");
    expect(stateOf("settings", creator)).toBe("visible");
    expect(stateOf("settings", admin)).toBe("visible");
  });

  it("l'accueil est toujours visible ; Créer exige maps.manage ou apps.manage", () => {
    expect(stateOf("home", reader)).toBe("visible");
    expect(stateOf("create", reader)).toBe("hidden");
    expect(stateOf("create", creator)).toBe("visible");
    expect(stateOf("create", analyst)).toBe("hidden");
  });

  it("masque le domaine Données au lecteur, le montre au créateur et à l'analyste", () => {
    expect(stateOf("data", reader)).toBe("hidden");
    expect(stateOf("data", creator)).toBe("visible");
    expect(stateOf("data", analyst)).toBe("visible");
  });

  it("aucun espace n'est verrouillé aujourd'hui, même ETL coupé (le mécanisme reste pour les capacités futures)", () => {
    const etlOff: Profile = { ...creator, capabilities: { ...ALL_ON, etlEnabled: false } };
    for (const domain of DOMAINS) expect(domainState(domain, etlOff)).not.toBe("locked");
  });

  it("le privilège l'emporte sur la capacité : un domaine masqué le reste", () => {
    // Sinon un lecteur apprendrait l'existence d'un domaine par son verrou.
    const def = {
      id: "data",
      labelKey: "domain.data",
      requiresPrivilege: "x",
      requiresCapability: "etlEnabled",
    } as const;
    const off = { ...reader, capabilities: { ...ALL_ON, etlEnabled: false } };
    expect(domainState(def, off)).toBe("hidden");
    expect(domainState(def, { ...off, privileges: new Set(["x"]) })).toBe("locked");
  });

  it("le mode démo ne masque ni ne verrouille aucun domaine", () => {
    // Il retire l'écriture, pas la navigation (spec §6.7).
    const demo: Profile = { ...creator, capabilities: { ...ALL_ON, readOnly: true } };
    for (const domain of DOMAINS) {
      expect(domainState(domain, demo)).toBe(domainState(domain, creator));
    }
  });
});

describe("navigableDomains", () => {
  it("rend les espaces visibles dans l'ordre déclaré", () => {
    expect(navigableDomains(creator).map((r) => r.domain.id)).toEqual([
      "home",
      "create",
      "data",
      "settings",
    ]);
    expect(navigableDomains(reader).map((r) => r.domain.id)).toEqual(["home", "settings"]);
  });
});

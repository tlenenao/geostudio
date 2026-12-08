// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { DomainBar } from "./DomainBar";
import { navigableDomains, type Profile } from "../../auth/capabilities";

// Aucun espace n'a de capacité aujourd'hui : le rendu « verrouillé » (mécanisme gardé pour les
// capacités futures) est exercé en faisant renvoyer un DomainDef ad hoc à navigableDomains.
vi.mock("../../auth/capabilities", async (orig) => {
  const actual = await orig<typeof import("../../auth/capabilities")>();
  return { ...actual, navigableDomains: vi.fn(actual.navigableDomains) };
});
const LOCKED_DOMAIN = {
  domain: { id: "data", labelKey: "domain.data" },
  state: "locked",
} as unknown as ReturnType<typeof navigableDomains>[number];
function lockData() {
  vi.mocked(navigableDomains).mockImplementationOnce((p) => [
    LOCKED_DOMAIN,
    ...vi.mocked(navigableDomains).getMockImplementation()!(p).filter(
      (d) => d.domain.id !== "data",
    ),
  ]);
}

// Privilèges d'un Créateur (cf. BUILT_IN_ROLE_PRIVILEGES, core/app/roles/privileges.py,
// dupliqué en fixture dans capabilities.test.ts) — comprend analytics.view
// (le domaine Analytique lui est visible, sans analytics.sql_lab.access —
// SQL Lab reste hors d'atteinte, cf. RequirePrivilege sur /analytics/sql ;
// DOMAIN_PATHS.analytics pointe désormais vers /?type=bookmark, une
// destination que le Créateur peut réellement ouvrir — SP-42, revue de la
// dernière passe de correctifs, points 7/8) ; ni admin.*.
const BASE_PROFILE: Profile = {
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
  capabilities: {
    readOnly: false,
    etlEnabled: true,
    exportEnabled: false,
    appExportEnabled: false,
    tileset3dEnabled: false,
    terrain3dEnabled: false,
    copilotEnabled: false,
    quotasEnabled: false,
  },
};

function renderBar(profile: Profile, initialPath = "/") {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <DomainBar profile={profile} />
    </MemoryRouter>,
  );
}

test("affiche les quatre espaces accessibles à un créateur", () => {
  renderBar(BASE_PROFILE);
  for (const label of ["Accueil", "Créer", "Données", "Paramètres"]) {
    expect(screen.getByRole("link", { name: label })).toBeInTheDocument();
  }
});

test("un administrateur lit « Administration »", () => {
  renderBar({
    ...BASE_PROFILE,
    privileges: new Set([...BASE_PROFILE.privileges, "admin.users.manage"]),
  });
  expect(screen.getByRole("link", { name: "Administration" })).toHaveAttribute("href", "/settings");
});

test("un lecteur ne voit que Accueil et Paramètres", () => {
  renderBar({ ...BASE_PROFILE, privileges: new Set(["analytics.view"]) });
  expect(screen.getAllByRole("link").map((l) => l.textContent)).toEqual(["Accueil", "Paramètres"]);
});

test("Paramètres reste visible même sans aucun privilège admin.*", () => {
  renderBar({ ...BASE_PROFILE, privileges: new Set() });
  expect(screen.getByRole("link", { name: "Paramètres" })).toBeInTheDocument();
});

test("chaque espace pointe vers son propre chemin, sans ?type=", () => {
  renderBar(BASE_PROFILE);
  expect(screen.getByRole("link", { name: "Accueil" })).toHaveAttribute("href", "/");
  expect(screen.getByRole("link", { name: "Créer" })).toHaveAttribute("href", "/create");
  expect(screen.getByRole("link", { name: "Données" })).toHaveAttribute("href", "/data");
});

test("marque l'espace courant actif, et Accueil seulement sur /", () => {
  renderBar(BASE_PROFILE, "/data");
  expect(screen.getByRole("link", { name: "Données" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Accueil" })).not.toHaveAttribute("aria-current");
});

test("Paramètres reste actif sur /activity et /admin/*", () => {
  renderBar(BASE_PROFILE, "/activity");
  expect(screen.getByRole("link", { name: "Paramètres" })).toHaveAttribute("aria-current", "page");
});

test("un espace verrouillé est rendu désactivé", () => {
  lockData();
  renderBar(BASE_PROFILE);
  const locked = screen.getByText("Données");
  expect(locked.closest("[aria-disabled]")).toHaveAttribute("aria-disabled", "true");
});

test("j06-010 : un domaine verrouillé est atteignable au clavier et décrit", () => {
  lockData();
  renderBar(BASE_PROFILE);
  const locked = screen.getByText("Données").closest("[aria-disabled]") as HTMLElement;
  expect(locked).toHaveAttribute("tabindex", "0");
  expect(locked).toHaveAttribute("aria-disabled", "true");
  expect(locked).toHaveAccessibleDescription(
    "Désactivé sur cette instance — voir un administrateur.",
  );
});

test("revue finale etl : l'indice n'entre pas dans le nom accessible du domaine verrouillé", () => {
  lockData();
  renderBar(BASE_PROFILE);
  const locked = screen.getByText("Données").closest("[aria-disabled]") as HTMLElement;
  expect(locked).toHaveAccessibleName("Données");
  expect(locked).not.toHaveAttribute("title");
  expect(locked).not.toHaveAttribute("href");
});

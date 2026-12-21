// SPDX-License-Identifier: Apache-2.0
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { CommandPalette } from "./CommandPalette";
import { navigableDomains, type Profile } from "../../auth/capabilities";
import type { HasPermissions } from "../../auth/permissions";

// Aucun espace n'a de capacité aujourd'hui : le verrou est exercé via navigableDomains simulé.
vi.mock("../../auth/capabilities", async (orig) => {
  const actual = await orig<typeof import("../../auth/capabilities")>();
  return { ...actual, navigableDomains: vi.fn(actual.navigableDomains) };
});

const navigateMock = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return { ...actual, useNavigate: () => navigateMock };
});

// useOpenItem exige un ItemClientProvider ; sa logique de destination a ses propres tests.
vi.mock("../../shell/useOpenItem", async () => {
  const { editorPath } = await import("../../shell/editorPath");
  return {
    useOpenItem: () => ({
      onOpenItem: (pk: string, type: string, item?: HasPermissions) =>
        navigateMock(editorPath(pk, type, item)),
    }),
  };
});

vi.mock("../../api/hooks", () => ({
  useMe: () => ({ data: { privileges: ["apps.manage", "admin.users.manage"] } }),
  useItems: (params: { q: string }) => ({
    data:
      params.q === "zonage"
        ? { items: [{ pk: "42", resourceType: "map", title: "Zonage PLU" }] }
        : undefined,
  }),
}));

const profile: Profile = {
  privileges: new Set(["apps.manage", "admin.users.manage"]),
  capabilities: {
    readOnly: false,
    etlEnabled: false,
    exportEnabled: false,
    appExportEnabled: false,
    tileset3dEnabled: false,
    terrain3dEnabled: false,
    copilotEnabled: false,
    quotasEnabled: false,
  },
};

describe("CommandPalette", () => {
  // Le mock module-level `navigateMock` n'est jamais recréé entre les `it()`
  // (vitest.config n'active ni clearMocks ni restoreMocks) — sans ce
  // `beforeEach`, un appel de navigate() dans un test antérieur restait visible
  // par `toHaveBeenCalledWith` dans un test suivant qui n'appelle pas navigate.
  beforeEach(() => {
    navigateMock.mockClear();
  });

  it("navigue vers le domaine sélectionné au clavier puis se ferme", async () => {
    const onOpenChange = vi.fn();
    render(
      <MemoryRouter>
        <CommandPalette open onOpenChange={onOpenChange} profile={profile} />
      </MemoryRouter>,
    );
    const input = screen.getByRole("combobox");
    await userEvent.type(input, "Créer");
    await userEvent.keyboard("{Enter}");
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith("/create"));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("AUD-119 : option active annoncée (aria-activedescendant) et message « Aucun résultat »", async () => {
    render(
      <MemoryRouter>
        <CommandPalette open onOpenChange={vi.fn()} profile={profile} />
      </MemoryRouter>,
    );
    const input = screen.getByRole("combobox");
    const active = screen.getAllByRole("option")[0];
    expect(input).toHaveAttribute("aria-activedescendant", active.id);
    expect(input).toHaveAttribute("aria-controls", screen.getByRole("listbox").id);
    await userEvent.type(input, "zzzzqqq");
    expect(screen.getByRole("status")).toHaveTextContent("Aucun résultat");
    expect(input).not.toHaveAttribute("aria-activedescendant");
  });

  it("propose Nouvel élément et clique le vrai déclencheur du DOM", async () => {
    document.body.innerHTML = '<button id="new-item-trigger">Nouveau</button>';
    const realButton = document.getElementById("new-item-trigger")!;
    const clickSpy = vi.spyOn(realButton, "click");
    render(
      <MemoryRouter>
        <CommandPalette open onOpenChange={vi.fn()} profile={profile} />
      </MemoryRouter>,
    );
    const input = screen.getByRole("combobox");
    await userEvent.type(input, "Nouvel");
    await userEvent.keyboard("{Enter}");
    expect(clickSpy).toHaveBeenCalled();
  });

  it("ferme sur Échap sans naviguer", async () => {
    const onOpenChange = vi.fn();
    render(
      <MemoryRouter>
        <CommandPalette open onOpenChange={onOpenChange} profile={profile} />
      </MemoryRouter>,
    );
    await userEvent.keyboard("{Escape}");
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(navigateMock).not.toHaveBeenCalled();
  });

  // j06-011 : la palette respecte le verrou de la barre de domaines.
  it("n'offre pas un domaine verrouillé mais l'offre quand il est actif", async () => {
    const real = vi.mocked(navigableDomains).getMockImplementation()!;
    const withData = (state: "locked" | "visible") => (p: Profile) =>
      real(p).map((d) => (d.domain.id === "create" ? { ...d, state } : d));
    vi.mocked(navigableDomains).mockImplementation(withData("locked"));
    const { rerender } = render(
      <MemoryRouter>
        <CommandPalette open onOpenChange={vi.fn()} profile={profile} />
      </MemoryRouter>,
    );
    expect(screen.queryByText("Créer")).not.toBeInTheDocument();
    vi.mocked(navigableDomains).mockImplementation(withData("visible"));
    rerender(
      <MemoryRouter>
        <CommandPalette open onOpenChange={vi.fn()} profile={{ ...profile }} />
      </MemoryRouter>,
    );
    expect(await screen.findByText("Créer")).toBeInTheDocument();
    vi.mocked(navigableDomains).mockImplementation(real);
  });

  it("AUD-119 : propose les items récents à saisie vide et les ouvre", async () => {
    localStorage.setItem(
      "geostudio.recentItems",
      JSON.stringify([{ pk: "7", type: "map", title: "Carte récente" }]),
    );
    render(
      <MemoryRouter>
        <CommandPalette open onOpenChange={vi.fn()} profile={profile} />
      </MemoryRouter>,
    );
    await userEvent.click(await screen.findByRole("option", { name: "Carte récente" }));
    expect(navigateMock).toHaveBeenCalledWith("/maps/7");
    localStorage.clear();
  });

  it("AUD-119 : trouve un item du catalogue et l'ouvre", async () => {
    render(
      <MemoryRouter>
        <CommandPalette open onOpenChange={vi.fn()} profile={profile} />
      </MemoryRouter>,
    );
    await userEvent.type(screen.getByRole("combobox"), "zonage");
    const option = await screen.findByRole("option", { name: "Zonage PLU" });
    await userEvent.click(option);
    expect(navigateMock).toHaveBeenCalledWith("/maps/42");
  });
});

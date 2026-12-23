// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import * as ToastPrimitive from "@radix-ui/react-toast";
import { ToastProvider } from "../ui/kit/ToastProvider";
import { UsersAdminPage } from "./UsersAdminPage";

function stubMatchMedia(matches: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockReturnValue({
      matches,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  );
}

beforeEach(() => stubMatchMedia(false));
afterEach(() => vi.unstubAllGlobals());

function Harness({ entry = "/admin/users" }: { entry?: string }) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return (
    <MemoryRouter initialEntries={[entry]}>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <ToastPrimitive.Provider>
            <ToastProvider>
              <UsersAdminPage />
            </ToastProvider>
            <ToastPrimitive.Viewport />
          </ToastPrimitive.Provider>
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>
  );
}

const ROLES = [
  { id: "role-admin", name: "Administrateur", slug: "admin", isBuiltIn: true, privileges: [] },
  { id: "role-reader", name: "Lecteur", slug: "reader", isBuiltIn: true, privileges: [] },
];
const USERS = [
  { id: "u1", username: "alice", roleSlug: "admin" },
  { id: "u2", username: "bob", roleSlug: "reader" },
];

test("affiche la liste des utilisateurs avec le rôle courant sélectionné", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () => HttpResponse.json({ users: USERS, total: 2 })),
  );
  render(<Harness />);
  await screen.findByText("alice");
  expect(screen.getByLabelText("Rôle de alice")).toHaveValue("role-admin");
  expect(screen.getByLabelText("Rôle de bob")).toHaveValue("role-reader");
});

// F02 : la recherche globale ouvre /admin/users?q=<nom> ; la page part de ce filtre.
test("F02 : ?q= préremplit la recherche et filtre la requête", async () => {
  let seenQ: string | null = null;
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", ({ request }) => {
      seenQ = new URL(request.url).searchParams.get("q");
      return HttpResponse.json({ users: [USERS[1]], total: 1 });
    }),
  );
  render(<Harness entry="/admin/users?q=bob" />);
  await screen.findByText("bob");
  expect(seenQ).toBe("bob");
  expect(screen.getByDisplayValue("bob")).toBeInTheDocument();
});

test("changer le rôle d'un utilisateur appelle PATCH /users/{id} avec le roleId choisi", async () => {
  let patchedBody: unknown = null;
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () => HttpResponse.json({ users: USERS, total: 2 })),
    http.patch("https://core.test/v1/users/u2", async ({ request }) => {
      patchedBody = await request.json();
      return HttpResponse.json({ id: "u2", username: "bob", roleSlug: "admin" });
    }),
  );
  render(<Harness />);
  await screen.findByText("bob");
  await userEvent.selectOptions(screen.getByLabelText("Rôle de bob"), "role-admin");
  await waitFor(() => expect(patchedBody).toEqual({ roleId: "role-admin" }));
});

test("un changement de rôle refusé affiche une erreur sur la bonne ligne, sans affecter les autres", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () => HttpResponse.json({ users: USERS, total: 2 })),
    http.patch("https://core.test/v1/users/u1", () => new HttpResponse(null, { status: 409 })),
  );
  render(<Harness />);
  await screen.findByText("alice");
  await userEvent.selectOptions(screen.getByLabelText("Rôle de alice"), "role-reader");

  const aliceRow = screen.getByText("alice").closest("tr") as HTMLElement;
  await waitFor(() =>
    expect(within(aliceRow).getByText("Échec de la mise à jour du rôle.")).toBeInTheDocument(),
  );
  const bobRow = screen.getByText("bob").closest("tr") as HTMLElement;
  expect(within(bobRow).queryByText("Échec de la mise à jour du rôle.")).not.toBeInTheDocument();
  // Le select revient à la valeur d'avant la tentative (donnée serveur inchangée).
  expect(screen.getByLabelText("Rôle de alice")).toHaveValue("role-admin");
});

test("la recherche interroge /users avec q et remet la page à 1", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ users: USERS, total: 2 });
    }),
  );
  render(<Harness />);
  await screen.findByText("alice");
  await userEvent.type(screen.getByLabelText("Rechercher"), "ali");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("q")).toBe("ali"));
  expect(new URL(lastUrl).searchParams.get("page")).toBe("1");
});

test("pagination : Précédent désactivé en page 1, Suivant désactivé quand tout est chargé", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () => HttpResponse.json({ users: USERS, total: 2 })),
  );
  render(<Harness />);
  await screen.findByText("alice");
  expect(screen.getByRole("button", { name: "Précédent" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Suivant" })).toBeDisabled();
});

test("pagination : un clic sur Suivant redemande la page 2", async () => {
  let lastPage = "";
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", ({ request }) => {
      lastPage = new URL(request.url).searchParams.get("page") ?? "";
      return HttpResponse.json({ users: USERS, total: 120 });
    }),
  );
  render(<Harness />);
  await screen.findByText("alice");
  expect(screen.getByRole("button", { name: "Suivant" })).toBeEnabled();
  await userEvent.click(screen.getByRole("button", { name: "Suivant" }));
  await waitFor(() => expect(lastPage).toBe("2"));
});

test("un échec de /users affiche une alerte de chargement", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () => new HttpResponse(null, { status: 500 })),
  );
  render(<Harness />);
  expect(await screen.findByText("Échec du chargement des utilisateurs.")).toBeInTheDocument();
});

test("un échec de /roles (403) affiche une alerte expliquant le privilège manquant, sans planter la table", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => new HttpResponse(null, { status: 403 })),
    http.get("https://core.test/v1/users", () => HttpResponse.json({ users: USERS, total: 2 })),
  );
  render(<Harness />);
  expect(
    await screen.findByText(/gestion des rôles.*requis en plus.*gestion des utilisateurs/i),
  ).toBeInTheDocument();
  // La table (qui dépend de rolesQuery.data) ne doit pas apparaître.
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});

test("le volet Détail explique l'invariant anti-lockout", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () => HttpResponse.json({ users: USERS, total: 2 })),
  );
  render(<Harness />);
  await screen.findByText("alice");
  expect(
    screen.getByText(/dernier titulaire de la gestion des rôles et des utilisateurs/i),
  ).toBeInTheDocument();
});

test("cliquer l'en-tête Nom d'utilisateur trie les utilisateurs (DataTable, Tâche 21)", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () =>
      HttpResponse.json({
        users: [
          { id: "u2", username: "bob", roleSlug: "reader" },
          { id: "u1", username: "alice", roleSlug: "admin" },
        ],
        total: 2,
      }),
    ),
  );

  render(<Harness />);
  await screen.findByText("bob");
  const rowsBefore = screen.getAllByRole("row").slice(1);
  expect(within(rowsBefore[0]).getByText("bob")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("columnheader", { name: "Nom d'utilisateur" }));

  const rowsAfter = screen.getAllByRole("row").slice(1);
  expect(within(rowsAfter[0]).getByText("alice")).toBeInTheDocument();
  expect(within(rowsAfter[1]).getByText("bob")).toBeInTheDocument();
});

test("affiche un état vide quand aucun utilisateur ne correspond à la recherche", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () => HttpResponse.json({ users: [], total: 0 })),
  );
  render(<Harness />);
  expect(
    await screen.findByText("Aucun utilisateur ne correspond à cette recherche"),
  ).toBeInTheDocument();
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});

test("anonymiser un compte depuis sa ligne, après confirmation (j08-006)", async () => {
  let erased = "";
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () => HttpResponse.json({ users: USERS, total: 2 })),
    http.post("https://core.test/v1/compliance/users/u2/erase", async ({ request }) => {
      // AUD-094 : la ligne connaît le nom, la confirmation est envoyée d'office.
      expect(await request.json()).toEqual({ confirmUsername: "bob" });
      erased = "u2";
      return new HttpResponse(null, { status: 204 });
    }),
  );
  render(<Harness />);
  await screen.findByText("bob");
  await userEvent.click(screen.getByRole("button", { name: "Anonymiser bob" }));
  const dialog = await screen.findByRole("alertdialog");
  expect(erased).toBe("");
  await userEvent.click(within(dialog).getByRole("button", { name: "Anonymiser" }));
  await waitFor(() => expect(erased).toBe("u2"));
});

test.each([
  [404, { detail: "user not found in this tenant" }, "Utilisateur introuvable dans ce tenant."],
  [
    409,
    { detail: "Utilisateur déjà anonymisé", code: "user_already_erased" },
    "Ce compte est déjà anonymisé.",
  ],
  [
    409,
    {
      detail: "cannot erase the last holder of 'admin.users.manage' in this tenant",
      code: "anonymization_lockout",
    },
    "Impossible : ce compte est le dernier titulaire d'un privilège de gestion des utilisateurs ou des rôles.",
  ],
  [
    403,
    { detail: "privilege 'admin.users.manage' required" },
    "Droits insuffisants pour anonymiser ce compte.",
  ],
])(
  "un échec d'anonymisation %i affiche un message distinct (j08-006)",
  async (status, body, message) => {
    server.use(
      http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
      http.get("https://core.test/v1/users", () => HttpResponse.json({ users: USERS, total: 2 })),
      http.post("https://core.test/v1/compliance/users/u1/erase", () =>
        HttpResponse.json(
          { title: "err", status, ...body },
          { status, headers: { "Content-Type": "application/problem+json" } },
        ),
      ),
    );
    render(<Harness />);
    await screen.findByText("alice");
    await userEvent.click(screen.getByRole("button", { name: "Anonymiser alice" }));
    const dialog = await screen.findByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Anonymiser" }));
    const aliceRow = screen.getByText("alice").closest("tr") as HTMLElement;
    expect(await within(aliceRow).findByText(message)).toBeInTheDocument();
  },
);

test("un compte anonymisé est signalé : sélecteur de rôle désactivé, pas d'action (j08-013)", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () =>
      HttpResponse.json({
        users: [
          {
            id: "u9",
            username: "utilisateur-efface-abc",
            roleSlug: "reader",
            erasedAt: "2026-09-01T00:00:00",
          },
        ],
        total: 1,
      }),
    ),
  );
  render(<Harness />);
  await screen.findByText("utilisateur-efface-abc");
  expect(screen.getByLabelText("Rôle de utilisateur-efface-abc")).toBeDisabled();
  expect(screen.getByText("Compte anonymisé")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /^Anonymiser / })).not.toBeInTheDocument();
});

test("désactiver un compte demande confirmation puis appelle le cœur (SEC-05)", async () => {
  let called = "";
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () =>
      HttpResponse.json({ users: [{ id: "u2", username: "bob", roleSlug: "reader" }], total: 1 }),
    ),
    http.post("https://core.test/v1/compliance/users/u2/disable", () => {
      called = "disable";
      return HttpResponse.json({ id: "u2", disabledAt: "2026-12-06T10:00:00" });
    }),
  );
  render(<Harness />);
  await userEvent.click(await screen.findByRole("button", { name: "Désactiver bob" }));
  const dialog = await screen.findByRole("alertdialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Désactiver" }));
  await waitFor(() => expect(called).toBe("disable"));
});

test("un compte désactivé est signalé et peut être réactivé (SEC-05)", async () => {
  let called = "";
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () =>
      HttpResponse.json({
        users: [
          { id: "u2", username: "bob", roleSlug: "reader", disabledAt: "2026-12-06T10:00:00" },
        ],
        total: 1,
      }),
    ),
    http.post("https://core.test/v1/compliance/users/u2/enable", () => {
      called = "enable";
      return HttpResponse.json({ id: "u2", disabledAt: null });
    }),
  );
  render(<Harness />);
  expect(await screen.findByText("Compte désactivé")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Réactiver bob" }));
  await waitFor(() => expect(called).toBe("enable"));
});

// Le cœur traduit `detail` (Accept-Language) : le message se choisit sur `code` (revue T12).
test.each([
  [409, "cannot_disable_your_own_account", "Conflit", /propre compte/],
  [409, "user_already_erased", "Utilisateur déjà anonymisé", /déjà anonymisé/],
  [409, "cannot_leave_the_tenant_without_an_admin", "Dernier admin", /dernier administrateur/],
  [409, "code_inconnu", "Autre conflit", /opération sur le compte a échoué/],
  [403, "insufficient_privilege", "Interdit", /désactiver ou réactiver ce compte/],
])(
  "désactiver : %i %s affiche le message propre au code (SEC-05)",
  async (status, code, detail, message) => {
    server.use(
      http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
      http.get("https://core.test/v1/users", () =>
        HttpResponse.json({
          users: [{ id: "u1", username: "alice", roleSlug: "admin" }],
          total: 1,
        }),
      ),
      http.post("https://core.test/v1/compliance/users/u1/disable", () =>
        HttpResponse.json(
          { title: "Erreur", detail, status, code },
          { status, headers: { "content-type": "application/problem+json" } },
        ),
      ),
    );
    render(<Harness />);
    await userEvent.click(await screen.findByRole("button", { name: "Désactiver alice" }));
    const dialog = await screen.findByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Désactiver" }));
    expect(await screen.findByText(message)).toBeInTheDocument();
  },
);

test("un échec de réactivation affiche un message sur la ligne (SEC-05)", async () => {
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () =>
      HttpResponse.json({
        users: [
          { id: "u2", username: "bob", roleSlug: "reader", disabledAt: "2026-12-06T10:00:00" },
        ],
        total: 1,
      }),
    ),
    http.post("https://core.test/v1/compliance/users/u2/enable", () =>
      HttpResponse.json(
        {
          title: "Erreur",
          detail: "Utilisateur déjà anonymisé",
          status: 409,
          code: "user_already_erased",
        },
        { status: 409, headers: { "content-type": "application/problem+json" } },
      ),
    ),
  );
  render(<Harness />);
  await userEvent.click(await screen.findByRole("button", { name: "Réactiver bob" }));
  expect(await screen.findByText(/déjà anonymisé/)).toBeInTheDocument();
});

// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import type { AuthState } from "../../auth/useAuth";
import { RuntimeHeader } from "./RuntimeHeader";

const authState = { isAuthenticated: true } as AuthState;
vi.mock("../../auth/useAuth", () => ({ useAuth: () => authState }));
// Cloche et compte ont leurs propres tests : ici seule leur présence compte.
vi.mock("../../shell/chrome/NotificationBell", () => ({
  NotificationBell: () => <button>Notifications</button>,
}));
vi.mock("../../shell/chrome/AccountMenu", () => ({
  AccountMenu: () => <button>Compte</button>,
}));

beforeEach(() => {
  authState.isAuthenticated = true;
});

const renderHeader = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

test("titre visible, retour, cloche, compte, question", async () => {
  const onAsk = vi.fn();
  renderHeader(<RuntimeHeader title="Chantiers" onAsk={onAsk} />);
  expect(screen.getByRole("heading", { level: 1, name: "Chantiers" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Retour" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Notifications" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Compte" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Poser une question" }));
  expect(onAsk).toHaveBeenCalled();
});

test("sans onAsk : pas de bouton question", () => {
  renderHeader(<RuntimeHeader title="Chantiers" />);
  expect(screen.queryByRole("button", { name: "Poser une question" })).toBeNull();
});

test("sans session : titre et retour seulement", () => {
  authState.isAuthenticated = false;
  renderHeader(<RuntimeHeader title="Public" onAsk={() => {}} />);
  expect(screen.getByRole("heading", { level: 1, name: "Public" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Retour" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Notifications" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Compte" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Poser une question" })).toBeNull();
});

test("retour : première entrée de session (lien externe) → catalogue, pas navigate(-1)", async () => {
  render(
    <MemoryRouter initialEntries={["/apps/1"]}>
      <Routes>
        <Route path="/" element={<p>catalogue</p>} />
        <Route path="/apps/1" element={<RuntimeHeader title="App" />} />
      </Routes>
    </MemoryRouter>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Retour" }));
  expect(screen.getByText("catalogue")).toBeVisible();
});

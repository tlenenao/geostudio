// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { NavigationPanel } from "./NavigationPanel";
import { _resetRegistry } from "./registry";
import { registerBuiltinWidgets } from "./widgets";
import type { Page } from "../api/types";
import { expectTokenizedClasses } from "../ui/kit/testUtils";

beforeEach(() => {
  _resetRegistry();
  registerBuiltinWidgets();
});

function pageWithMap(): Page {
  return {
    id: "p1",
    name: "Intro",
    layout: {
      type: "grid",
      breakpoints: {},
      items: [{ id: "m1", widget: "map", x: 0, y: 0, w: 4, h: 3, props: {} }],
    },
    onEnter: [],
  };
}

test("toggles the navigation mode", async () => {
  const onMode = vi.fn();
  render(
    <NavigationPanel
      navigationMode="tabs"
      onNavigationModeChange={onMode}
      page={pageWithMap()}
      onPageChange={vi.fn()}
    />,
  );
  await userEvent.selectOptions(screen.getByLabelText("Mode de navigation"), "story");
  expect(onMode).toHaveBeenCalledWith("story");
});

test("adds an onEnter flyTo with a center payload to the active page", async () => {
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={pageWithMap()}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.selectOptions(screen.getByLabelText("Widget cible"), "m1");
  await userEvent.selectOptions(screen.getByLabelText("Action"), "flyTo");
  await userEvent.type(screen.getByLabelText("Longitude"), "2.35");
  await userEvent.type(screen.getByLabelText("Latitude"), "48.85");
  await userEvent.click(screen.getByRole("button", { name: "Ajouter à ce chapitre" }));

  expect(onPageChange).toHaveBeenCalledTimes(1);
  const updated = onPageChange.mock.calls[0][0] as Page;
  expect(updated.onEnter).toHaveLength(1);
  expect(updated.onEnter![0]).toMatchObject({
    from: "p1",
    event: "enter",
    to: "m1",
    action: "flyTo",
    payload: { center: [2.35, 48.85] },
  });
});

test("removes an existing onEnter message", async () => {
  const onPageChange = vi.fn();
  const page: Page = {
    ...pageWithMap(),
    onEnter: [
      {
        id: "oe1",
        from: "p1",
        event: "enter",
        to: "m1",
        action: "flyTo",
        payload: { center: [1, 2] },
      },
    ],
  };
  const { container } = render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={page}
      onPageChange={onPageChange}
    />,
  );
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
  await userEvent.click(screen.getByRole("button", { name: "Retirer l'action 1" }));
  const updated = onPageChange.mock.calls[0][0] as Page;
  expect(updated.onEnter).toHaveLength(0);
});

test("shows an inline error for an invalid when condition", async () => {
  const page: Page = {
    ...pageWithMap(),
    onEnter: [
      {
        id: "oe1",
        from: "p1",
        event: "enter",
        to: "m1",
        action: "flyTo",
        payload: {},
        when: "vars.(",
      },
    ],
  };
  const { container } = render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={page}
      onPageChange={vi.fn()}
    />,
  );
  // D35 : le message brut de cel-js est préfixé « • » (formatCelError),
  // pas affiché tel quel.
  expect(screen.getByRole("alert")).toHaveTextContent("•");
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
});

test("rejects adding onEnter when longitude is blank", async () => {
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={pageWithMap()}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.selectOptions(screen.getByLabelText("Widget cible"), "m1");
  await userEvent.selectOptions(screen.getByLabelText("Action"), "flyTo");
  await userEvent.type(screen.getByLabelText("Latitude"), "48.85");
  // Longitude left blank
  await userEvent.click(screen.getByRole("button", { name: "Ajouter à ce chapitre" }));
  expect(onPageChange).not.toHaveBeenCalled();
});

test("rejects adding onEnter when latitude is blank", async () => {
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={pageWithMap()}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.selectOptions(screen.getByLabelText("Widget cible"), "m1");
  await userEvent.selectOptions(screen.getByLabelText("Action"), "flyTo");
  await userEvent.type(screen.getByLabelText("Longitude"), "2.35");
  // Latitude left blank
  await userEvent.click(screen.getByRole("button", { name: "Ajouter à ce chapitre" }));
  expect(onPageChange).not.toHaveBeenCalled();
});

function pageWithMapAndDrawer(): Page {
  return {
    id: "p1",
    name: "Intro",
    layout: {
      type: "grid",
      breakpoints: {},
      items: [
        { id: "m1", widget: "map", x: 0, y: 0, w: 4, h: 3, props: {} },
        {
          id: "d1",
          widget: "drawer",
          x: 0,
          y: 3,
          w: 4,
          h: 1,
          props: { title: "T", items: [], side: "right" },
        },
      ],
    },
    onEnter: [],
  };
}

test("does not attach a map center payload to a non-map action (drawer.open)", async () => {
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={pageWithMapAndDrawer()}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.selectOptions(screen.getByLabelText("Widget cible"), "d1");
  await userEvent.selectOptions(screen.getByLabelText("Action"), "open");

  // A drawer.open action has no reason to require geographic coordinates —
  // the lat/lon inputs only make sense for a map-centering action.
  expect(screen.queryByLabelText("Longitude")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Latitude")).not.toBeInTheDocument();

  // If the fields still exist (pre-fix), fill them in the way the current
  // form forces the user to, so we can inspect the resulting payload.
  const lonField = screen.queryByLabelText("Longitude");
  const latField = screen.queryByLabelText("Latitude");
  if (lonField && latField) {
    await userEvent.type(lonField, "2.35");
    await userEvent.type(latField, "48.85");
  }

  await userEvent.click(screen.getByRole("button", { name: "Ajouter à ce chapitre" }));

  expect(onPageChange).toHaveBeenCalledTimes(1);
  const updated = onPageChange.mock.calls[0][0] as Page;
  expect(updated.onEnter).toHaveLength(1);
  expect(updated.onEnter![0]).toMatchObject({ to: "d1", action: "open" });
  expect(updated.onEnter![0].payload?.center).toBeUndefined();
});

test("rejects adding onEnter when both longitude and latitude are blank", async () => {
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={pageWithMap()}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.selectOptions(screen.getByLabelText("Widget cible"), "m1");
  await userEvent.selectOptions(screen.getByLabelText("Action"), "flyTo");
  // Both left blank
  await userEvent.click(screen.getByRole("button", { name: "Ajouter à ce chapitre" }));
  expect(onPageChange).not.toHaveBeenCalled();
});

test("j10-006 : retirer une action rechargée sans id ne retire que celle-ci", async () => {
  // Un chemin de lecture qui n'attribue pas d'id (config publique, importée) livre des actions
  // sans id : la suppression se fait par index.
  const page = pageWithMap();
  page.onEnter = [
    { from: "p1", event: "enter", to: "m1", action: "flyTo", payload: { center: [1, 2] } },
    { from: "p1", event: "enter", to: "m1", action: "flyTo", payload: { center: [3, 4] } },
  ] as unknown as Page["onEnter"];
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={page}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Retirer l'action 1" }));
  const updated = onPageChange.mock.calls[0][0] as Page;
  expect(updated.onEnter).toHaveLength(1);
  expect(updated.onEnter?.[0].payload).toEqual({ center: [3, 4] });
});

test("j10-006 : modifier la condition d'une action sans id ne touche qu'elle", async () => {
  const page = pageWithMap();
  page.onEnter = [
    { from: "p1", event: "enter", to: "m1", action: "flyTo" },
    { from: "p1", event: "enter", to: "m1", action: "flyTo" },
  ] as unknown as Page["onEnter"];
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={page}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.type(screen.getByLabelText("Condition de l'action 2"), "x");
  const updated = onPageChange.mock.calls[0][0] as Page;
  expect(updated.onEnter?.[0].when).toBeUndefined();
  expect(updated.onEnter?.[1].when).toBe("x");
});

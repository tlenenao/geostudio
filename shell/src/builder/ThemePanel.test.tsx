// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { Theme } from "../api/types";
import { ThemePanel } from "./ThemePanel";
import { DEFAULT_THEME_COLORS, DEFAULT_FONT, DEFAULT_RADIUS, DEFAULT_SPACE } from "./theme";
import { expectTokenizedClasses } from "../ui/kit/testUtils";

test("prefills every control from theme defaults when the theme is empty", () => {
  const { container } = render(<ThemePanel theme={{}} onChange={vi.fn()} />);
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
  expect(screen.getByLabelText("Couleur primaire")).toHaveValue(DEFAULT_THEME_COLORS.primary);
  expect(screen.getByLabelText("Couleur de fond")).toHaveValue(DEFAULT_THEME_COLORS.background);
  expect(screen.getByLabelText("Couleur de surface")).toHaveValue(DEFAULT_THEME_COLORS.surface);
  expect(screen.getByLabelText("Couleur du texte")).toHaveValue(DEFAULT_THEME_COLORS.text);
  expect(screen.getByLabelText("Couleur atténuée")).toHaveValue(DEFAULT_THEME_COLORS.muted);
  expect(screen.getByLabelText("Couleur de bordure")).toHaveValue(DEFAULT_THEME_COLORS.border);
  expect(screen.getByLabelText("Police")).toHaveValue(DEFAULT_FONT);
  expect(screen.getByLabelText("Arrondi")).toHaveValue(DEFAULT_RADIUS);
  expect(screen.getByLabelText("Espacement")).toHaveValue(DEFAULT_SPACE);
});

test("changing the primary color emits an updated theme, other fields untouched", async () => {
  const onChange = vi.fn();
  const theme: Theme = { colors: { primary: "#2563eb" }, radius: "1rem" };
  render(<ThemePanel theme={theme} onChange={onChange} />);
  // ColorField du kit : champ texte hexadécimal (le sélecteur natif porte « (sélecteur) »).
  const field = screen.getByLabelText("Couleur primaire");
  await userEvent.clear(field);
  await userEvent.type(field, "#ff0000");
  expect(onChange).toHaveBeenCalledWith({ colors: { primary: "#ff0000" }, radius: "1rem" });
});

test("changing the radius select emits an updated theme", async () => {
  const onChange = vi.fn();
  render(<ThemePanel theme={{}} onChange={onChange} />);
  await userEvent.selectOptions(screen.getByLabelText("Arrondi"), "1rem");
  expect(onChange).toHaveBeenCalledWith({ radius: "1rem" });
});

test("REV-284(e) : signale une couleur atténuée illisible sur le fond", () => {
  render(<ThemePanel theme={{ colors: { muted: "#ffffff" } }} onChange={vi.fn()} />);
  expect(screen.getByRole("status")).toHaveTextContent(
    "Contraste insuffisant : « Couleur atténuée » sur la couleur de fond (1:1, minimum recommandé 4,5:1).",
  );
});

test("prévient quand la couleur primaire passe pour celle du danger", () => {
  render(<ThemePanel theme={{ colors: { primary: "#c62828" } }} onChange={vi.fn()} />);
  expect(screen.getByRole("status")).toHaveTextContent("actions destructrices");
});

test("REV-284(e) : aucun avertissement avec le thème par défaut", () => {
  render(<ThemePanel theme={{}} onChange={vi.fn()} />);
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

test("look de l'app : liste fermée, choix émis ; sous un look, seul l'espacement reste", async () => {
  const onLookChange = vi.fn();
  const { rerender } = render(
    <ThemePanel theme={{}} onChange={vi.fn()} look={null} onLookChange={onLookChange} />,
  );
  const select = screen.getByLabelText(/Look de l'app/);
  expect([...(select as HTMLSelectElement).options].map((o) => o.value)).toEqual([
    "",
    "bento",
    "nordique",
    "terroir",
    "geostudio",
  ]); // marque du tenant proposée seulement quand elle est chargée
  await userEvent.selectOptions(select, "nordique");
  expect(onLookChange).toHaveBeenLastCalledWith("nordique");
  rerender(
    <ThemePanel theme={{}} onChange={vi.fn()} look="nordique" onLookChange={onLookChange} />,
  );
  expect(screen.queryByLabelText("Couleur primaire")).toBeNull();
  expect(screen.queryByLabelText("Police")).toBeNull();
  expect(screen.getByLabelText("Espacement")).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText(/Look de l'app/), "");
  expect(onLookChange).toHaveBeenLastCalledWith(null);
});

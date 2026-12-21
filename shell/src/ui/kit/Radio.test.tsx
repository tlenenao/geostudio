// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { Radio } from "./Radio";
import { expectTokenizedClasses } from "./testUtils";

test("sélectionne une option au clic et notifie onValueChange", async () => {
  const onValueChange = vi.fn();
  const { container } = render(
    <Radio.Group aria-label="Rôle" value="lecteur" onValueChange={onValueChange}>
      <Radio.Item value="lecteur">Lecteur</Radio.Item>
      <Radio.Item value="editeur">Éditeur</Radio.Item>
    </Radio.Group>,
  );
  await userEvent.click(screen.getByRole("radio", { name: "Éditeur" }));
  expect(onValueChange).toHaveBeenCalledWith("editeur");
  expectTokenizedClasses(container);
});

test("la navigation clavier flèche bas déplace la sélection", async () => {
  const onValueChange = vi.fn();
  render(
    <Radio.Group aria-label="Rôle" value="lecteur" onValueChange={onValueChange}>
      <Radio.Item value="lecteur">Lecteur</Radio.Item>
      <Radio.Item value="editeur">Éditeur</Radio.Item>
    </Radio.Group>,
  );
  screen.getByRole("radio", { name: "Lecteur" }).focus();
  await userEvent.keyboard("{ArrowDown}");
  expect(onValueChange).toHaveBeenCalledWith("editeur");
});

test("disabled empêche la sélection", async () => {
  const onValueChange = vi.fn();
  render(
    <Radio.Group aria-label="Rôle" value="lecteur" onValueChange={onValueChange} disabled>
      <Radio.Item value="lecteur">Lecteur</Radio.Item>
      <Radio.Item value="editeur">Éditeur</Radio.Item>
    </Radio.Group>,
  );
  await userEvent.click(screen.getByRole("radio", { name: "Éditeur" }));
  expect(onValueChange).not.toHaveBeenCalled();
});

test("disabled empêche la sélection au clavier", async () => {
  const onValueChange = vi.fn();
  render(
    <Radio.Group aria-label="Rôle" value="lecteur" onValueChange={onValueChange} disabled>
      <Radio.Item value="lecteur">Lecteur</Radio.Item>
      <Radio.Item value="editeur">Éditeur</Radio.Item>
    </Radio.Group>,
  );
  screen.getByRole("radio", { name: "Lecteur" }).focus();
  await userEvent.keyboard("{ArrowDown}");
  expect(onValueChange).not.toHaveBeenCalled();
});

test("deux groupes aux valeurs communes ne partagent pas leurs ids (clic label isolé)", async () => {
  const a = vi.fn();
  const b = vi.fn();
  render(
    <>
      <Radio.Group aria-label="A" value="x" onValueChange={a}>
        <Radio.Item value="none">Aucune A</Radio.Item>
        <Radio.Item value="x">X A</Radio.Item>
      </Radio.Group>
      <Radio.Group aria-label="B" value="y" onValueChange={b}>
        <Radio.Item value="none">Aucune B</Radio.Item>
        <Radio.Item value="y">Y B</Radio.Item>
      </Radio.Group>
    </>,
  );
  await userEvent.click(screen.getByText("Aucune B"));
  expect(b).toHaveBeenCalledWith("none");
  expect(a).not.toHaveBeenCalled();
});

// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { FileInput } from "./FileInput";

test("expose un sélecteur de fichier et relaie le choix", async () => {
  const onChange = vi.fn();
  render(<FileInput aria-label="Fichier" onChange={onChange} />);
  const input = screen.getByLabelText("Fichier");
  expect(input).toHaveAttribute("type", "file");
  await userEvent.upload(input, new File(["x"], "a.sld"));
  expect(onChange).toHaveBeenCalled();
});

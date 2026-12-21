// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { ToastProvider } from "./ToastProvider";

vi.mock("./ToastLayer", async () => {
  throw new Error("chunk load failed");
});

it("garde l'app rendue quand le chunk du ToastLayer ne se charge pas", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  render(
    <ToastProvider>
      <p>contenu</p>
    </ToastProvider>,
  );
  await act(async () => {
    await new Promise((r) => setTimeout(r, 50));
  });
  expect(screen.getByText("contenu")).toBeInTheDocument();
});

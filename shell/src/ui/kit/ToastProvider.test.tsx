// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ToastProvider, useToast } from "./ToastProvider";

function Trigger({ variant }: { variant?: "success" | "error" }) {
  const { showToast } = useToast();
  return <button onClick={() => showToast("Enregistré", { variant })}>déclencher</button>;
}

describe("ToastProvider", () => {
  it("affiche un toast poussé par un descendant", async () => {
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "déclencher" }));
    expect(await screen.findByText("Enregistré")).toBeInTheDocument();
  });

  it("affiche un toast d'erreur avec le rôle alert", async () => {
    render(
      <ToastProvider>
        <Trigger variant="error" />
      </ToastProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "déclencher" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enregistré");
  });

  it("affiche ensuite un toast émis avant l'arrivée du chunk", async () => {
    vi.resetModules(); // chunk du ToastLayer à nouveau non résolu
    const fresh = await import("./ToastProvider");
    function FreshTrigger() {
      const { showToast } = fresh.useToast();
      return <button onClick={() => showToast("Enregistré")}>déclencher</button>;
    }
    render(
      <fresh.ToastProvider>
        <FreshTrigger />
      </fresh.ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "déclencher" }));
    expect(screen.queryByText("Enregistré")).not.toBeInTheDocument();
    expect(await screen.findByText("Enregistré")).toBeInTheDocument();
  });
});

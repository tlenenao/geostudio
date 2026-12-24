// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test, vi } from "vitest";
import { Dialog } from "./Dialog";
import { expectTokenizedClasses } from "./testUtils";

test("ne rend rien quand fermé", () => {
  render(
    <Dialog open={false} onOpenChange={() => {}} title="T">
      <p>corps</p>
    </Dialog>,
  );
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("rend le contenu et le titre quand ouvert, Échap ferme", async () => {
  const onOpenChange = vi.fn();
  const { baseElement } = render(
    <Dialog open onOpenChange={onOpenChange} title="Titre">
      <p>corps</p>
    </Dialog>,
  );
  expect(screen.getByRole("dialog", { name: "Titre" })).toBeInTheDocument();
  expect(screen.getByText("corps")).toBeInTheDocument();
  await userEvent.keyboard("{Escape}");
  expect(onOpenChange).toHaveBeenCalledWith(false);
  expectTokenizedClasses(baseElement);
});

test("le focus est piégé dans la boîte de dialogue à l'ouverture", async () => {
  render(
    <Dialog open onOpenChange={() => {}} title="Titre">
      <button>Premier</button>
      <button>Second</button>
    </Dialog>,
  );
  expect(await screen.findByRole("button", { name: "Premier" })).toHaveFocus();
});

test("size='lg' rend une largeur plus grande que le défaut 'md'", () => {
  const { rerender } = render(
    <Dialog open onOpenChange={() => {}} title="T" size="lg">
      <p>corps</p>
    </Dialog>,
  );
  expect(screen.getByRole("dialog")).toHaveClass("max-w-2xl");

  rerender(
    <Dialog open onOpenChange={() => {}} title="T">
      <p>corps</p>
    </Dialog>,
  );
  expect(screen.getByRole("dialog")).toHaveClass("max-w-md");
});

// D48, revue finale Vague C (point 3) : même filet de non-régression que
// Drawer.test.tsx ("le focus revient sur le déclencheur externe après une
// fermeture au clavier (Échap)") — Dialog.tsx avait le même défaut, jamais
// corrigé jusqu'ici. Falsifié : retirer temporairement
// `useFocusRestoreOnClose`/`onCloseAutoFocus` de Dialog.tsx fait échouer ce
// test (le focus part sur `document.body` au lieu du déclencheur).
test("D48 : le focus revient sur le déclencheur externe après une fermeture au clavier (Échap)", async () => {
  function Harness() {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button type="button" onClick={() => setOpen(true)}>
          Ouvrir
        </button>
        <Dialog open={open} onOpenChange={setOpen} title="Titre">
          <p>corps</p>
        </Dialog>
      </>
    );
  }
  render(<Harness />);
  const trigger = screen.getByRole("button", { name: "Ouvrir" });
  await userEvent.click(trigger);
  expect(screen.getByRole("dialog", { name: "Titre" })).toBeInTheDocument();
  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(document.activeElement).toBe(trigger);
});

test("entrée animée sur les jetons de mouvement (T6), sans animation de sortie", () => {
  render(
    <Dialog open onOpenChange={() => {}} title="T">
      <p>corps</p>
    </Dialog>,
  );
  const dialog = screen.getByRole("dialog");
  expect(dialog).toHaveClass("data-[state=open]:animate-gs-enter");
  // Pas de data-[state=closed]:animate-* : Radix Presence démonte alors sans attendre animationend.
  expect(dialog.className).not.toMatch(/state=closed\]:animate/);
});

// #337 (WCAG 1.4.10 / 2.4.11) : centré par translation sans plafond de hauteur, un dialogue plus
// haut que la fenêtre (zoom 400 %, paysage téléphone) débordait en haut et en bas, inatteignable.
// Miroir de Drawer.test.tsx (`overflow-y-auto`). La preuve en vrai navigateur est dans
// e2e/dialog-reflow.spec.ts.
test("#337 : hauteur plafonnée à la fenêtre dynamique et contenu défilant", () => {
  render(
    <Dialog open onOpenChange={() => {}} title="T">
      <p>corps</p>
    </Dialog>,
  );
  const dialog = screen.getByRole("dialog");
  expect(dialog).toHaveClass("max-h-[calc(100dvh-2rem)]", "overflow-y-auto");
});

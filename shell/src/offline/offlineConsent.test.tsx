// SPDX-License-Identifier: Apache-2.0
// ADR 0038 option 4 : avertissement unique avant la première saisie hors ligne, rejoué quand
// l'empreinte des données collectées change ; accusé mémorisé par propriétaire.
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { consentFingerprint, outboxErrorMessage, useOfflineConsent } from "./offlineConsent";
import { t } from "../i18n";
import { OutboxLimitError, OutboxStorageError } from "./outbox";

beforeEach(() => localStorage.clear());
afterEach(cleanup);

test("l'empreinte ne dépend que des noms/types des champs (ordre indifférent) et de la géométrie", () => {
  const a = { name: "a", type: "string" };
  const b = { name: "b", type: "attachment" };
  expect(consentFingerprint([a, b], false)).toBe(consentFingerprint([b, a], false));
  expect(consentFingerprint([a, b], true)).not.toBe(consentFingerprint([a, b], false));
  expect(consentFingerprint([a], false)).not.toBe(consentFingerprint([a, b], false));
  expect(consentFingerprint([a], false)).not.toBe(
    consentFingerprint([{ name: "a", type: "integer" }], false),
  );
});

let ask: () => Promise<boolean>;
function Harness({ owner, fp }: { owner: string | null; fp: string }) {
  const consent = useOfflineConsent(owner, [{ name: fp, type: "string" }], false);
  ask = consent.ask;
  return consent.dialog;
}

// Radix ouvre le dialogue en deux rendus : l'effet de la couche pose `pointer-events: none` sur
// <body>, puis un second rendu (planifié, hors act : `ask()` ouvre après un `await`) remet la
// couche en `auto`. Cliquer entre les deux échoue (« pointer-events: none ») : on attend l'état
// observable que user-event vérifie, un bouton cliquable.
async function clickWhenInteractive(name: string): Promise<void> {
  const button = screen.getByRole("button", { name });
  await waitFor(() => expect(getComputedStyle(button).pointerEvents).not.toBe("none"));
  await userEvent.click(button);
}

async function askAndAnswer(answer: "accept" | "cancel" | null): Promise<boolean> {
  let result!: Promise<boolean>;
  act(() => {
    result = ask();
  });
  if (answer === null) {
    const ok = await result;
    expect(screen.queryByRole("alertdialog")).toBeNull();
    return ok;
  }
  const dialog = await screen.findByRole("alertdialog", {
    name: "Saisies conservées sur cet appareil",
  });
  expect(dialog).toHaveTextContent(/en clair dans ce navigateur/);
  await clickWhenInteractive(answer === "accept" ? "J'ai compris, continuer" : "Annuler");
  return result;
}

test("refus : rien n'est mémorisé et l'avertissement revient ; accord : plus jamais pour la même empreinte", async () => {
  const { rerender } = render(<Harness owner="t:u" fp="f1" />);
  expect(await askAndAnswer("cancel")).toBe(false);
  expect(await askAndAnswer("accept")).toBe(true);
  expect(await askAndAnswer(null)).toBe(true); // aucun dialogue

  rerender(<Harness owner="t:u" fp="f2" />); // données collectées modifiées : rejoué
  expect(await askAndAnswer("accept")).toBe(true);
  rerender(<Harness owner="t:u" fp="f1" />); // retour au premier formulaire : déjà accepté
  expect(await askAndAnswer(null)).toBe(true);
  rerender(<Harness owner="t:autre" fp="f2" />); // autre propriétaire du même appareil
  expect(await askAndAnswer("accept")).toBe(true);
  rerender(<Harness owner="t:u" fp="f2" />);
  expect(await askAndAnswer(null)).toBe(true);
});

test("le propriétaire n'est jamais stocké en clair (jeton public = secret)", async () => {
  const { rerender } = render(<Harness owner="public:s3cr3t-tok" fp="f1" />);
  expect(await askAndAnswer("accept")).toBe(true);
  rerender(<Harness owner="t1:alice-sub" fp="f1" />);
  expect(await askAndAnswer("accept")).toBe(true);
  const raw = localStorage.getItem("gs-collect-consent") ?? "";
  expect(raw).not.toContain("s3cr3t-tok");
  expect(raw).not.toContain("alice-sub");
  expect(Object.keys(JSON.parse(raw) as object)).toHaveLength(2);
});

test("stockage refusé : l'accord tient en mémoire pour la session", async () => {
  const spy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("denied");
  });
  render(<Harness owner="t:memoire" fp="f1" />);
  expect(await askAndAnswer("accept")).toBe(true);
  expect(await askAndAnswer(null)).toBe(true);
  spy.mockRestore();
});

test("texte : connecté = déconnexion ; lien public = pas de déconnexion ; purge manuelle dans les deux", async () => {
  const { rerender } = render(<Harness owner="t:u" fp="f1" />);
  act(() => void ask());
  let dialog = await screen.findByRole("alertdialog");
  expect(dialog).toHaveTextContent(/déconnexion/);
  expect(dialog).toHaveTextContent(/Abandonner/);
  await clickWhenInteractive("Annuler");
  rerender(<Harness owner="public:tok" fp="f1" />);
  act(() => void ask());
  dialog = await screen.findByRole("alertdialog");
  expect(dialog).not.toHaveTextContent(/déconnexion/);
  expect(dialog).toHaveTextContent(/Abandonner/);
  expect(dialog).toHaveTextContent(/données de ce site/);
});

// Q09 : branches restantes (sans propriétaire, messages de refus de mise en file).
test("sans propriétaire : l'avertissement est demandé à chaque fois, rien n'est mémorisé", async () => {
  render(<Harness owner={null} fp="f1" />);
  expect(await askAndAnswer("accept")).toBe(true);
  expect(await askAndAnswer("cancel")).toBe(false);
  expect(localStorage.getItem("gs-collect-consent")).toBeNull();
});

test("outboxErrorMessage : un message par limite, stockage plein sinon", () => {
  expect(outboxErrorMessage(new OutboxLimitError("entries"))).toBe(t("outbox.limitEntries"));
  expect(outboxErrorMessage(new OutboxLimitError("bytes"))).toBe(t("outbox.limitBytes"));
  expect(outboxErrorMessage(new OutboxLimitError("photos"))).toBe(t("outbox.limitPhotos"));
  expect(outboxErrorMessage(new OutboxStorageError())).toBe(t("outbox.storageError"));
  expect(outboxErrorMessage(new Error("autre"))).toBe(t("outbox.storageError"));
});

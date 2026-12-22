// SPDX-License-Identifier: Apache-2.0
// ADR 0038 option 4 : avertissement unique avant la première saisie hors ligne, rejoué quand
// l'empreinte des données collectées change ; accusé mémorisé par propriétaire.
import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test } from "vitest";
import { consentFingerprint, useOfflineConsent } from "./offlineConsent";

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
function Harness({ owner, fp }: { owner: string; fp: string }) {
  const consent = useOfflineConsent(owner, [{ name: fp, type: "string" }], false);
  ask = consent.ask;
  return consent.dialog;
}

async function askAndAnswer(answer: "accept" | "cancel" | null): Promise<boolean> {
  let result!: Promise<boolean>;
  act(() => {
    result = ask();
  });
  if (answer === null) return result;
  const dialog = await screen.findByRole("alertdialog", {
    name: "Saisies conservées sur cet appareil",
  });
  expect(dialog).toHaveTextContent(/en clair dans ce navigateur/);
  await userEvent.click(
    screen.getByRole("button", {
      name: answer === "accept" ? "J'ai compris, continuer" : "Annuler",
    }),
  );
  return result;
}

test("refus : rien n'est mémorisé et l'avertissement revient ; accord : plus jamais pour la même empreinte", async () => {
  const { rerender } = render(<Harness owner="t:u" fp="f1" />);
  expect(await askAndAnswer("cancel")).toBe(false);
  expect(await askAndAnswer("accept")).toBe(true);
  expect(await askAndAnswer(null)).toBe(true); // aucun dialogue
  expect(screen.queryByRole("alertdialog")).toBeNull();

  rerender(<Harness owner="t:u" fp="f2" />); // données collectées modifiées : rejoué
  expect(await askAndAnswer("accept")).toBe(true);
  rerender(<Harness owner="t:autre" fp="f2" />); // autre propriétaire du même appareil
  expect(await askAndAnswer("accept")).toBe(true);
  rerender(<Harness owner="t:u" fp="f2" />);
  expect(await askAndAnswer(null)).toBe(true);
});

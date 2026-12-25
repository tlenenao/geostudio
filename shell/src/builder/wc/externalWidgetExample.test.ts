// SPDX-License-Identifier: Apache-2.0
// Le widget d'exemple est copié par les auteurs tiers : il ne doit pas enseigner la perte du focus.
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";
import "../../../../examples/external-widget/widget.js";

afterEach(() => document.body.replaceChildren());

test("incrémenter garde le focus clavier sur le bouton, reset remet la valeur initiale", async () => {
  const el = document.createElement("external-example-widget") as HTMLElement & {
    props: unknown;
    reset(): void;
  };
  document.body.append(el);
  el.props = { initial: 3 };
  await userEvent.click(el.querySelector("button")!);
  expect(el).toHaveTextContent("4");
  expect(el.querySelector("button")).toHaveFocus();
  el.reset();
  expect(el.querySelector("span")).toHaveTextContent("3");
});

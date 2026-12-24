// SPDX-License-Identifier: Apache-2.0
// Q09 : ARC-17, éditeur de mode avancé testé directement (jusqu'ici seulement via
// MapSymbologyEditor, sans les modes prédominant/bivarié/comparer ni les effets).
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test, vi } from "vitest";
import type { DataRecord } from "../api/types";
import type { LayerSymbology } from "../builder/widgets/mapSymbology";
import { AdvancedSymbologyEditor } from "./AdvancedSymbologyEditor";

const minMax = (min: number, max: number): DataRecord[] => [{ id: 0, properties: { min, max } }];

function Harness({
  initial,
  runStatistics = vi.fn(),
  spy,
}: {
  initial?: LayerSymbology;
  runStatistics?: (q: Record<string, unknown>) => Promise<DataRecord[]>;
  spy: (v: LayerSymbology | undefined) => void;
}) {
  const [value, setValue] = useState(initial);
  return (
    <AdvancedSymbologyEditor
      value={value}
      availableFields={["a", "b"]}
      runStatistics={runStatistics}
      onChange={(v) => {
        spy(v);
        setValue(v);
      }}
    />
  );
}

const mode = () => screen.getByRole("combobox", { name: "Mode avancé" });

test("prédominant : cocher puis décocher un champ ; « Aucun » sans autre réglage => undefined", async () => {
  const spy = vi.fn();
  render(<Harness spy={spy} />);
  await userEvent.selectOptions(mode(), "predominant");
  expect(spy).toHaveBeenLastCalledWith({ advanced: { kind: "predominant", fields: [] } });
  const [a] = screen.getAllByRole("checkbox");
  await userEvent.click(a);
  expect(spy).toHaveBeenLastCalledWith({ advanced: { kind: "predominant", fields: ["a"] } });
  await userEvent.click(a);
  expect(spy).toHaveBeenLastCalledWith({ advanced: { kind: "predominant", fields: [] } });
  await userEvent.selectOptions(mode(), "none");
  expect(spy).toHaveBeenLastCalledWith(undefined);
});

test("bivarié : changer un champ invalide l'échelle ; recalcul => domaines X et Y", async () => {
  const spy = vi.fn();
  const runStatistics = vi.fn(async (q: Record<string, unknown>) => {
    const field = (q.measures as { field: string }[])[0].field;
    return field === "a" ? minMax(1, 5) : minMax(10, 20);
  });
  const { unmount } = render(<Harness spy={spy} runStatistics={runStatistics} />);
  await userEvent.selectOptions(mode(), "bivariate");
  expect(screen.getByRole("button", { name: "Recalculer l'échelle" })).toBeDisabled();
  unmount();
  const computed: LayerSymbology = {
    advanced: {
      kind: "bivariate",
      fieldX: "b",
      fieldY: "b",
      domainX: { min: 0, max: 1 },
      domainY: { min: 0, max: 1 },
      computedAt: "2026-01-01",
    },
  };
  render(<Harness initial={computed} spy={spy} runStatistics={runStatistics} />);
  const recompute = screen.getByRole("button", { name: "Recalculer l'échelle" });
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Champ X" }), "a");
  expect(spy.mock.lastCall?.[0].advanced.computedAt).toBe("");
  await userEvent.click(recompute);
  await waitFor(() => expect(spy.mock.lastCall?.[0].advanced.computedAt).not.toBe(""));
  expect(spy.mock.lastCall?.[0].advanced).toMatchObject({
    domainX: { min: 1, max: 5 },
    domainY: { min: 10, max: 20 },
  });
});

test("comparer : maxAbs = plus grand écart possible entre A et B ; une erreur est affichée", async () => {
  const spy = vi.fn();
  let fail = false;
  const runStatistics = vi.fn(async (q: Record<string, unknown>) => {
    if (fail) throw new Error("stat KO");
    const field = (q.measures as { field: string }[])[0].field;
    return field === "a" ? minMax(-10, 0) : minMax(3, 5); // |a.min - b.max| = 15 l'emporte
  });
  const initial: LayerSymbology = {
    advanced: { kind: "compare", fieldA: "a", fieldB: "b", maxAbs: 0, computedAt: "" },
  };
  render(<Harness initial={initial} spy={spy} runStatistics={runStatistics} />);
  const recompute = screen.getByRole("button", { name: "Recalculer l'échelle" });
  await userEvent.click(recompute);
  await waitFor(() => expect(spy.mock.lastCall?.[0].advanced.maxAbs).toBe(15));
  fail = true;
  await userEvent.click(recompute);
  expect(await screen.findByRole("alert")).toHaveTextContent("stat KO");
});

test("densité de points : champ et valeur par point", async () => {
  const spy = vi.fn();
  render(<Harness spy={spy} />);
  await userEvent.selectOptions(mode(), "dotDensity");
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Champ" }), "b");
  expect(spy.mock.lastCall?.[0].advanced).toMatchObject({ kind: "dotDensity", field: "b" });
  const perDot = screen.getByRole("spinbutton", { name: "Valeur par point" });
  await userEvent.clear(perDot);
  await userEvent.type(perDot, "5");
  expect(spy.mock.lastCall?.[0].advanced.valuePerDot).toBe(5);
});

test("effets : activer puis désactiver ; le reste de la symbologie est conservé", async () => {
  const spy = vi.fn();
  const initial = { opacity: 50 } as LayerSymbology;
  render(<Harness initial={initial} spy={spy} />);
  await userEvent.click(screen.getByRole("checkbox", { name: "Halo (bloom)" }));
  expect(spy).toHaveBeenLastCalledWith({ opacity: 50, effects: { bloom: true } });
  await userEvent.click(screen.getByRole("checkbox", { name: "Halo (bloom)" }));
  expect(spy).toHaveBeenLastCalledWith({ opacity: 50 });
});

test("effets seuls retirés : symbologie vide => undefined", async () => {
  const spy = vi.fn();
  render(<Harness initial={{ effects: { shadow: true } } as LayerSymbology} spy={spy} />);
  await userEvent.click(screen.getByRole("checkbox", { name: "Ombre portée" }));
  expect(spy).toHaveBeenLastCalledWith(undefined);
});

// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CopilotClientOp, MapConfig } from "../../api/types";

let ops: ((o: CopilotClientOp[]) => unknown) | undefined;
vi.mock("../../builder/copilot/CopilotChat", () => ({
  CopilotChat: (p: { onClientOps: (o: CopilotClientOp[]) => unknown }) => {
    ops = p.onClientOps;
    return null;
  },
}));
// Mutables par test (Q09) ; valeurs par défaut = comportement d'origine de ce fichier.
const env = {
  enabled: true,
  sources: [] as unknown[],
  schemas: [] as unknown[],
  query: (): Promise<unknown> => Promise.reject(new Error("boom")),
};
vi.mock("../../api/hooks", () => ({
  useInstanceInfo: () => ({ data: { copilotEnabled: env.enabled } }),
  useLayerSources: () => ({ data: env.sources }),
}));
vi.mock("@tanstack/react-query", () => ({ useQueries: () => env.schemas }));
vi.mock("../../api/ItemClientProvider", () => ({
  useItemClient: () => ({ queryDataSource: () => env.query() }),
}));

import { MapCopilotPanel } from "./MapCopilotPanel";

const base = {
  basemap: "x",
  view: { center: [0, 0], zoom: 1 },
  layers: [{ id: "l1", kind: "vector", title: "A", collectionId: "c1" }],
} as unknown as MapConfig;

beforeEach(() => {
  env.enabled = true;
  env.sources = [];
  env.schemas = [];
  env.query = () => Promise.reject(new Error("boom"));
});

describe("MapCopilotPanel", () => {
  it("applique les ops sur le brouillon courant (updater fonctionnel)", () => {
    const onChange = vi.fn();
    render(<MapCopilotPanel config={base} onChange={onChange} />);
    ops!([{ op: "setMapView", args: { center: [1, 2], zoom: 5 } }]);
    const updater = onChange.mock.calls[0][0] as (c: MapConfig) => MapConfig;
    expect(typeof updater).toBe("function");
    // édition manuelle survenue pendant le tour : elle survit
    const edited = { ...base, basemap: "edited" } as unknown as MapConfig;
    const out = updater(edited);
    expect(out.basemap).toBe("edited");
    expect(out.view.zoom).toBe(5);
  });

  it("signale l'échec du calcul du domaine", async () => {
    env.schemas = [{ data: { fields: [{ name: "f" }] } }];
    render(<MapCopilotPanel config={base} onChange={vi.fn()} />);
    ops!([{ op: "setLayerCategoricalStyle", args: { layerId: "l1", field: "f" } }]);
    await waitFor(() => expect(screen.getByRole("status")).toBeTruthy());
  });
});

// Q09 : branches restantes (copilote éteint, champ inconnu, domaine calculé, source connue).
describe("MapCopilotPanel — cas limites", () => {
  const styled = {
    ...base,
    layers: [
      { id: "l1", kind: "vector", title: "A", collectionId: "c1" },
      { id: "r", kind: "raster", title: "R", tilesUrl: "t" },
    ],
  } as unknown as MapConfig;

  it("copilote désactivé sur l'instance : panneau indisponible", () => {
    env.enabled = false;
    render(<MapCopilotPanel config={base} onChange={vi.fn()} />);
    expect(screen.queryByRole("region")).toBeNull();
    expect(screen.getByRole("status")).toBeTruthy();
  });

  it("champ absent du schéma de la collection : op refusée, rien n'est appliqué au champ", () => {
    env.schemas = [{ data: { fields: [{ name: "nom" }] } }];
    render(<MapCopilotPanel config={styled} onChange={vi.fn()} />);
    const results = ops!([
      { op: "setLayerCategoricalStyle", args: { layerId: "l1", field: "inconnu" } },
    ]) as unknown[];
    expect(results[0]).toMatch(/inconnu/);
  });

  it("domaine calculé : posé sur la seule couche stylée, les autres couches intactes", async () => {
    env.schemas = [{ data: { fields: [{ name: "f" }] } }];
    env.query = () => Promise.resolve([{ id: "a", properties: {} }]);
    const onChange = vi.fn();
    render(<MapCopilotPanel config={styled} onChange={onChange} />);
    ops!([{ op: "setLayerCategoricalStyle", args: { layerId: "l1", field: "f" } }]);
    const styledDraft = (onChange.mock.calls[0][0] as (c: MapConfig) => MapConfig)(styled);
    await waitFor(() => expect(onChange).toHaveBeenCalledTimes(2));
    const out = (onChange.mock.calls[1][0] as (c: MapConfig) => MapConfig)(styledDraft);
    const l1 = out.layers[0] as { symbology?: { color?: { domain?: unknown } } };
    expect(l1.symbology?.color?.domain).toEqual({ kind: "categorical", values: ["a"] });
    expect(out.layers[1]).toBe(styledDraft.layers[1]);
    // Style retiré entre-temps (brouillon sans symbologie) : le domaine n'est pas posé.
    const other = (onChange.mock.calls[1][0] as (c: MapConfig) => MapConfig)(styled);
    expect(other.layers[0]).toBe(styled.layers[0]);
  });

  it("REV-469 : schéma non chargé, op de style refusée sans rien appliquer", () => {
    env.schemas = [{ data: undefined }];
    render(<MapCopilotPanel config={styled} onChange={vi.fn()} />);
    const results = ops!([
      { op: "setLayerCategoricalStyle", args: { layerId: "l1", field: "f" } },
    ]) as unknown[];
    expect(typeof results[0]).toBe("string");
  });

  it("REV-470 : domaine écrit hors historique, ignoré si computedAt déjà posé", async () => {
    env.schemas = [{ data: { fields: [{ name: "f" }] } }];
    env.query = () => Promise.resolve([{ id: "a", properties: {} }]);
    const onChange = vi.fn();
    render(<MapCopilotPanel config={styled} onChange={onChange} />);
    ops!([{ op: "setLayerCategoricalStyle", args: { layerId: "l1", field: "f" } }]);
    const styledDraft = (onChange.mock.calls[0][0] as (c: MapConfig) => MapConfig)(styled);
    await waitFor(() => expect(onChange).toHaveBeenCalledTimes(2));
    expect(onChange.mock.calls[0][1]).toBeUndefined();
    expect(onChange.mock.calls[1][1]).toEqual({ record: false });
    const fill = onChange.mock.calls[1][0] as (c: MapConfig) => MapConfig;
    const recomputed = {
      ...styledDraft,
      layers: styledDraft.layers.map((l, i) =>
        i === 0
          ? {
              ...l,
              symbology: {
                color: {
                  ...(l as { symbology: { color: object } }).symbology.color,
                  computedAt: "2026-01-01",
                },
              },
            }
          : l,
      ),
    } as unknown as MapConfig;
    expect(fill(recomputed).layers[0]).toBe(recomputed.layers[0]);
  });

  it("addCollectionLayer : seule une source déjà listée peut être ajoutée", () => {
    env.sources = [
      {
        id: "c2",
        title: "C2",
        service: "core",
        kind: "vector",
        collectionId: "c2",
        tilesUrl: "u",
        sourceLayer: "c2",
      },
    ];
    render(<MapCopilotPanel config={base} onChange={vi.fn()} />);
    const results = ops!([
      { op: "addCollectionLayer", args: { collectionId: "c2" } },
      { op: "addCollectionLayer", args: { collectionId: "absente" } },
    ]) as unknown[];
    expect(results[0]).toBe(true);
    expect(results[1]).toMatch(/absente/);
  });
});

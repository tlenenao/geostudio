// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CopilotClientOp, MapConfig } from "../../api/types";

let ops: ((o: CopilotClientOp[]) => unknown) | undefined;
vi.mock("../../builder/copilot/CopilotChat", () => ({
  CopilotChat: (p: { onClientOps: (o: CopilotClientOp[]) => unknown }) => {
    ops = p.onClientOps;
    return null;
  },
}));
vi.mock("../../api/hooks", () => ({
  useInstanceInfo: () => ({ data: { copilotEnabled: true } }),
  useLayerSources: () => ({ data: [] }),
}));
vi.mock("@tanstack/react-query", () => ({ useQueries: () => [] }));
vi.mock("../../api/ItemClientProvider", () => ({
  useItemClient: () => ({ queryDataSource: () => Promise.reject(new Error("boom")) }),
}));

import { MapCopilotPanel } from "./MapCopilotPanel";

const base = {
  basemap: "x",
  view: { center: [0, 0], zoom: 1 },
  layers: [{ id: "l1", kind: "vector", title: "A", collectionId: "c1" }],
} as unknown as MapConfig;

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
    render(<MapCopilotPanel config={base} onChange={vi.fn()} />);
    ops!([{ op: "setLayerCategoricalStyle", args: { layerId: "l1", field: "f" } }]);
    await waitFor(() => expect(screen.getByRole("status")).toBeTruthy());
  });
});

// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { ApiError } from "../api/ApiError";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { ItemClient, MapLayer } from "../api/types";
import { QgsProjectImport } from "./QgsProjectImport";

const raster: MapLayer = {
  id: "r1",
  title: "OSM",
  visible: true,
  kind: "raster",
  tilesUrl: "https://t.example.org/{z}/{x}/{y}.png",
  opacity: 1,
};

function renderImport(importQgsProject: ItemClient["importQgsProject"], external = true) {
  const onAdd = vi.fn();
  const getInstanceInfo = vi.fn().mockResolvedValue({ externalBasemapsEnabled: external });
  const client = { importQgsProject, getInstanceInfo } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <QgsProjectImport onAdd={onAdd} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return { onAdd, getInstanceInfo };
}

const upload = async (file: File) =>
  fireEvent.change(await screen.findByLabelText(/projet QGIS/), { target: { files: [file] } });

test("REV-541 : le projet part en base64, ses couches sont ajoutées, les ignorées listées", async () => {
  const importQgsProject = vi.fn().mockResolvedValue({
    layers: [raster],
    skipped: [{ title: "Parcelles", provider: "ogr", reason: "local_source" }],
  });
  const { onAdd } = renderImport(importQgsProject);
  await upload(new File(["<qgis/>"], "demo.qgs"));
  await waitFor(() => expect(importQgsProject).toHaveBeenCalledWith(btoa("<qgis/>")));
  expect(onAdd).toHaveBeenCalledWith([raster]);
  expect(await screen.findByRole("status")).toHaveTextContent(
    "1 couche(s) importée(s), 1 ignorée(s).",
  );
  expect(screen.getByText(/Parcelles : source locale au poste/)).toBeInTheDocument();
});

test("REV-541 : projet illisible (422) => message dédié, rien d'ajouté", async () => {
  const importQgsProject = vi.fn().mockRejectedValue(new ApiError(422));
  const { onAdd } = renderImport(importQgsProject);
  await upload(new File(["x"], "demo.qgz"));
  expect(await screen.findByRole("status")).toHaveTextContent("Projet QGIS illisible.");
  expect(onAdd).not.toHaveBeenCalled();
});

test("REV-541 : masqué en mode sans service externe", async () => {
  const { getInstanceInfo } = renderImport(vi.fn());
  await screen.findByLabelText(/projet QGIS/);
  const sovereign = renderImport(vi.fn(), false);
  await waitFor(() => expect(sovereign.getInstanceInfo).toHaveBeenCalled());
  expect(getInstanceInfo).toHaveBeenCalled();
  expect(screen.getAllByLabelText(/projet QGIS/)).toHaveLength(1);
});

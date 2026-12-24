// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { ItemClient, LayerSource, MapLayer, QgisProjectImport } from "../api/types";
import { t } from "../i18n";
import QgisImport, { qgisProjectLayers } from "./QgisProjectImport";

const communes: LayerSource = {
  id: "c1",
  title: "Communes 2024",
  service: "core",
  kind: "vector",
  tilesUrl: "/tiles/communes/{z}/{x}/{y}",
  sourceLayer: "communes",
  collectionId: "communes",
  geometryKind: "polygon",
};
const project: QgisProjectImport = {
  layers: [
    {
      name: "OSM",
      visible: true,
      kind: "raster",
      tilesUrl: "https://t/{z}/{x}/{y}.png",
      skipped: [],
    },
    {
      name: "Mes communes",
      visible: false,
      kind: "vector",
      geometryKind: "polygon",
      paint: { "fill-color": "rgba(255, 0, 0, 1)" },
      sourceName: "COMMUNES",
      skipped: [],
    },
    {
      name: "Routes",
      visible: true,
      kind: "vector",
      geometryKind: "line",
      sourceName: "troncons",
      skipped: [],
    },
  ],
  skipped: ["MNT : source raster locale (gdal) non transportable"],
};

it("rattache les couches vecteur aux collections publiées du même nom", () => {
  const { layers, skipped } = qgisProjectLayers(project, [communes]);
  expect(layers).toHaveLength(2);
  expect(layers[0]).toMatchObject({
    kind: "raster",
    title: "OSM",
    tilesUrl: project.layers[0].tilesUrl,
  });
  expect(layers[1]).toMatchObject({
    kind: "vector",
    title: "Mes communes",
    visible: false,
    collectionId: "communes",
    paint: { "fill-color": "rgba(255, 0, 0, 1)" },
  });
  expect(skipped).toEqual([project.skipped[0], t("qgisImport.unmatched", { name: "Routes" })]);
});

it("n'applique pas un paint d'une autre géométrie", () => {
  const points = { ...communes, geometryKind: "point" as const };
  const { layers } = qgisProjectLayers(project, [points]);
  expect(layers[1]).not.toHaveProperty("paint");
});

it("ajoute les couches importées à la carte et liste les ignorées", async () => {
  const onChange = vi.fn();
  const client = {
    importQgisProject: vi.fn().mockResolvedValue(project),
    listLayerSources: vi.fn().mockResolvedValue([communes]),
  } as unknown as ItemClient;
  const existing: MapLayer = { id: "a", title: "A", visible: true, kind: "raster", tilesUrl: "x" };
  render(
    <ItemClientProvider client={client}>
      <QgisImport layers={[existing]} onChange={onChange} />
    </ItemClientProvider>,
  );
  fireEvent.change(screen.getByTestId("qgis-import-input"), {
    target: { files: [new File(["<qgis/>"], "p.qgs")] },
  });
  await waitFor(() => expect(onChange).toHaveBeenCalled());
  expect(client.importQgisProject).toHaveBeenCalledWith("<qgis/>");
  expect((onChange.mock.calls[0][0] as MapLayer[]).map((l) => l.title)).toEqual([
    "A",
    "OSM",
    "Mes communes",
  ]);
  const status = await screen.findByRole("status");
  expect(status).toHaveTextContent(t("styleTransfer.importResult", { imported: 2, skipped: 2 }));
  expect(status).toHaveTextContent("Routes");
});

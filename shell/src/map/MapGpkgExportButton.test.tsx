// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { ItemClient } from "../api/types";
import { saveExportedFile } from "../api/saveExportedFile";
import { MapGpkgExportButton } from "./MapGpkgExportButton";

vi.mock("../api/saveExportedFile", () => ({ saveExportedFile: vi.fn() }));

const renderWith = (client: Partial<ItemClient>, dirty = false) =>
  render(
    <ItemClientProvider client={client as ItemClient}>
      <MapGpkgExportButton itemId="m1" dirty={dirty} />
    </ItemClientProvider>,
  );

describe("MapGpkgExportButton", () => {
  it("downloads the saved map as a GeoPackage", async () => {
    const file = { blob: new Blob(["x"]), filename: "carte.gpkg" };
    const exportMapGpkg = vi.fn().mockResolvedValue(file);
    renderWith({ exportMapGpkg });
    await userEvent.click(screen.getByRole("button", { name: "Exporter en GeoPackage" }));
    expect(exportMapGpkg).toHaveBeenCalledWith("m1");
    expect(saveExportedFile).toHaveBeenCalledWith(file);
  });

  it("warns that unsaved changes are not exported", () => {
    renderWith({ exportMapGpkg: vi.fn() }, true);
    expect(screen.getByText(/version enregistrée/)).toBeInTheDocument();
  });

  it("shows the error when the export fails", async () => {
    renderWith({ exportMapGpkg: vi.fn().mockRejectedValue(new Error("trop d'entités")) });
    await userEvent.click(screen.getByRole("button", { name: "Exporter en GeoPackage" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("trop d'entités");
  });

  it("renders nothing for a client without the export", () => {
    const { container } = renderWith({});
    expect(container).toBeEmptyDOMElement();
  });
});

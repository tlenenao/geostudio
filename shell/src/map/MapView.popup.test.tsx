// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { ItemClient, MapConfig } from "../api/types";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { mapInstances } from "../test/MockMaplibreMap";
import { overlayInstances } from "../test/MockDeckgl";
import { installImageDecodeStub } from "../test/imageDecodeStub";
import { clickPayload, config, tiled } from "./MapView.testUtils";

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  class ScaleControl {
    constructor(public opts: unknown) {}
  }
  return { Map: MockMap, ScaleControl, setWorkerUrl: () => {} };
});

vi.mock("@deck.gl/mapbox", async () => {
  const { MockMapboxOverlay } = await import("../test/MockDeckgl");
  return { MapboxOverlay: MockMapboxOverlay };
});
vi.mock("@deck.gl/aggregation-layers", async () => {
  const { HeatmapLayer, HexagonLayer } = await import("../test/MockDeckgl");
  return { HeatmapLayer, HexagonLayer };
});
vi.mock("@deck.gl/layers", async () => {
  const { ColumnLayer } = await import("../test/MockDeckgl");
  return { ColumnLayer };
});
vi.mock("@deck.gl/geo-layers", async () => {
  const { Tile3DLayer } = await import("../test/MockDeckgl");
  return { Tile3DLayer };
});
vi.mock("@loaders.gl/3d-tiles", async () => {
  const { Tiles3DLoader } = await import("../test/MockLoadersGl");
  return { Tiles3DLoader };
});

const { MapView } = await import("./MapView");

beforeEach(() => {
  mapInstances.length = 0;
  overlayInstances.length = 0;
});

let imageStub: ReturnType<typeof installImageDecodeStub> | undefined;
afterEach(() => {
  imageStub?.restore();
  imageStub = undefined;
  vi.unstubAllGlobals();
});

// `fireOnLayer` invoque le handler de clic hors du système d'événements React
// (c'est un appel JS direct sur le mock, pas un dispatch DOM) : le setState
// qu'il déclenche doit être enveloppé dans `act` pour être flush avant
// l'assertion, sans quoi React 18 le bufferise en dehors du test.
test("clicking a feature of a layer with a popup opens it", () => {
  render(<MapView config={tiled({ geometryKind: "polygon", popup: { titleField: "nom" } })} />);
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  expect(screen.getByText("Tulle")).toBeInTheDocument();
  expect(screen.getByText("population")).toBeInTheDocument();
});

test("the popup is positioned at the projected click point", () => {
  render(<MapView config={tiled({ geometryKind: "polygon", popup: {} })} />);
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  const popup = screen.getByRole("dialog");
  expect(popup.style.left).toBe("12px");
  expect(popup.style.top).toBe("34px");
});

test("no popup opens for a layer that does not declare one", () => {
  render(<MapView config={tiled({ geometryKind: "polygon" })} />);
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("the click stays additive: onFeatureClick still fires with a popup configured", () => {
  const onFeatureClick = vi.fn();
  render(
    <MapView
      config={tiled({ geometryKind: "polygon", popup: { titleField: "nom" } })}
      onFeatureClick={onFeatureClick}
    />,
  );
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  expect(onFeatureClick).toHaveBeenCalledOnce();
  expect(screen.getByRole("dialog")).toBeInTheDocument();
});

test("the popup closes on its close button", async () => {
  render(<MapView config={tiled({ geometryKind: "polygon", popup: {} })} />);
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  await userEvent.click(screen.getByRole("button", { name: "Fermer" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("the popup follows the map when it moves", () => {
  render(<MapView config={tiled({ geometryKind: "polygon", popup: {} })} />);
  const map = mapInstances[0];
  act(() => map.fireOnLayer("click", "communes", clickPayload));
  map.project = (ll: { lng: number; lat: number }) => ({ x: ll.lng + 100, y: ll.lat + 100 });
  act(() => map.fire("move"));
  expect(screen.getByRole("dialog").style.left).toBe("112px");
});

test("the popup closes when the layer that opened it disappears from the config", () => {
  const { rerender } = render(<MapView config={tiled({ geometryKind: "polygon", popup: {} })} />);
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  rerender(<MapView config={config} />);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("the popup closes when its layer keeps its id but loses its popup config", () => {
  // Le popup ne doit pas seulement figer son affichage : `resolvePopupContent`
  // se réévalue à chaque rendu, donc un `popup` retiré de la config sans
  // fermer le popup ferait retomber sur la branche "pas de config → tout
  // afficher", exposant un champ que l'auteur avait explicitement exclu.
  const { rerender } = render(
    <MapView config={tiled({ geometryKind: "polygon", popup: { fields: [{ name: "nom" }] } })} />,
  );
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      features: [{ id: 7, properties: { nom: "Tulle", secret: "ne-pas-afficher" } }],
      lngLat: { lng: 12, lat: 34 },
    }),
  );
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  expect(screen.queryByText("secret")).not.toBeInTheDocument();
  rerender(<MapView config={tiled({ geometryKind: "polygon" })} />);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

// P30.03 : pièces jointes et schéma passent par ItemClient (plus de fetch nu).
function renderWithClient(ui: React.ReactElement, client: Partial<ItemClient>) {
  return render(<ItemClientProvider client={client as ItemClient}>{ui}</ItemClientProvider>);
}
const schemaOf = (fields: unknown[] = []) => ({ collection: "communes", pk: "id", fields });
const noAttachments = () => vi.fn().mockResolvedValue([]);

test("D35 (Vague C, SP-C6) : a `fields` popup formats a numeric value fr-FR using the collection's schema", async () => {
  const getCollectionSchema = vi
    .fn()
    .mockResolvedValue(schemaOf([{ name: "population", type: "number", required: false }]));
  renderWithClient(
    <MapView
      config={tiled({ geometryKind: "polygon", popup: { fields: [{ name: "population" }] } })}
    />,
    { getCollectionSchema },
  );
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      features: [{ id: 7, properties: { population: 14000 } }],
      lngLat: { lng: 12, lat: 34 },
    }),
  );
  await waitFor(() => expect(getCollectionSchema).toHaveBeenCalledWith("communes"));
  // `findByText`/`getByText` normalisent l'espace fine insécable (U+202F,
  // séparateur de milliers fr-FR) en espace normale lors de la
  // comparaison — comparé au `textContent` brut à la place pour ne pas
  // fausser l'assertion elle-même (piège découvert en écrivant ce test).
  await waitFor(() => {
    expect(screen.getByRole("dialog").textContent).toContain(
      new Intl.NumberFormat("fr-FR").format(14000),
    );
  });
  expect(screen.getByRole("dialog").textContent).not.toContain("14000");
});

test("D35 : a `template` popup is never formatted fr-FR, even when a schema is available", async () => {
  const getCollectionSchema = vi
    .fn()
    .mockResolvedValue(schemaOf([{ name: "population", type: "number", required: false }]));
  renderWithClient(
    <MapView
      config={tiled({
        geometryKind: "polygon",
        popup: { template: "${record.population}" },
      })}
    />,
    { getCollectionSchema },
  );
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      features: [{ id: 7, properties: { population: 14000 } }],
      lngLat: { lng: 12, lat: 34 },
    }),
  );
  expect(screen.getByRole("dialog").textContent).toContain("14000");
});

test("a template popup renders its sanitized html", () => {
  render(
    <MapView
      config={tiled({ geometryKind: "polygon", popup: { template: "**${record.nom}**" } })}
    />,
  );
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  expect(screen.getByText("Tulle").tagName).toBe("STRONG");
});

test("clicking a second feature replaces the popup instead of stacking it", () => {
  render(<MapView config={tiled({ geometryKind: "polygon", popup: { titleField: "nom" } })} />);
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      features: [{ id: 8, properties: { nom: "Brive", population: 47000 } }],
      lngLat: { lng: 20, lat: 40 },
    }),
  );
  expect(screen.getAllByRole("dialog")).toHaveLength(1);
  expect(screen.getByText("Brive")).toBeInTheDocument();
  expect(screen.queryByText("Tulle")).not.toBeInTheDocument();
});

test("the move listener that reprojects the popup is detached when the popup closes", async () => {
  render(<MapView config={tiled({ geometryKind: "polygon", popup: {} })} />);
  const map = mapInstances[0];
  act(() => map.fireOnLayer("click", "communes", clickPayload));
  expect(map.handlers.move ?? []).toHaveLength(1);
  act(() => map.fire("move"));
  screen.getByRole("dialog");
  await userEvent.click(screen.getByRole("button", { name: "Fermer" }));
  expect(map.handlers.move ?? []).toHaveLength(0);
});

test("the popup survives a config change that keeps the layer but changes something else", () => {
  const { rerender } = render(
    <MapView config={tiled({ geometryKind: "polygon", popup: { titleField: "nom" } })} />,
  );
  act(() => mapInstances[0].fireOnLayer("click", "communes", clickPayload));
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  rerender(
    <MapView
      config={tiled({ geometryKind: "polygon", popup: { titleField: "nom" }, title: "Communes 2" })}
    />,
  );
  expect(screen.getByRole("dialog")).toBeInTheDocument();
});

// Pièces jointes de l'entité cliquée (chantier 4.12) : via ItemClient
// (P30.03) ; hors ItemClientProvider, MapView n'en charge aucune.
const attachmentSummary = {
  id: "a1",
  fieldKey: "photos",
  filename: "a.jpg",
  contentType: "image/jpeg",
  byteSize: 1,
  createdAt: "",
};
const attClient = (over: Partial<ItemClient> = {}): Partial<ItemClient> => ({
  getCollectionSchema: vi.fn().mockResolvedValue(schemaOf()),
  listAttachments: noAttachments(),
  ...over,
});
const photosPopup = {
  geometryKind: "polygon",
  pkColumn: "code",
  popup: { attachmentField: "photos" },
} as const;

test("fetches and shows the entity's attachments when the layer's popup declares an attachmentField", async () => {
  const blob = new Blob(["x"]);
  const listAttachments = vi.fn().mockResolvedValue([attachmentSummary]);
  const downloadAttachment = vi.fn().mockResolvedValue({ blob, filename: "a.jpg" });
  const createObjectURL = vi.fn().mockReturnValue("blob:fake");
  const revokeObjectURL = vi.fn();
  vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL });
  renderWithClient(<MapView config={tiled({ ...photosPopup })} />, {
    ...attClient({ listAttachments }),
    downloadAttachment,
  });
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      // Pas de `id` top-level (SP-40 Task 20) : `code` est une PK non entière.
      features: [{ properties: { code: "19272", nom: "Tulle" } }],
      lngLat: { lng: 12, lat: 34 },
    }),
  );
  await waitFor(() => expect(listAttachments).toHaveBeenCalledWith("communes", "19272", "photos"));
  await screen.findByText("Pièces jointes");
  await userEvent.click(screen.getByRole("button", { name: "a.jpg" }));
  expect(downloadAttachment).toHaveBeenCalledWith("communes", "19272", "a1");
  await waitFor(() => expect(createObjectURL).toHaveBeenCalledWith(blob));
});

test("sans ItemClientProvider, MapView n'affiche aucune pièce jointe (export statique)", () => {
  render(<MapView config={tiled({ ...photosPopup })} />);
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      features: [{ properties: { code: "19272", nom: "Tulle" } }],
      lngLat: { lng: 12, lat: 34 },
    }),
  );
  expect(screen.queryByText("Pièces jointes")).not.toBeInTheDocument();
});

test("does not fetch the entity's attachments when the popup does not declare an attachmentField", () => {
  const client = attClient();
  renderWithClient(
    <MapView
      config={tiled({ geometryKind: "polygon", pkColumn: "code", popup: { titleField: "nom" } })}
    />,
    client,
  );
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      features: [{ id: 7, properties: { code: "19272", nom: "Tulle" } }],
      lngLat: { lng: 12, lat: 34 },
    }),
  );
  expect(client.listAttachments).not.toHaveBeenCalled();
});

test("does not fetch attachments for a feature layer even when attachmentField is configured", () => {
  // Une couche `feature` sans collectionId (GeoJSON externe pur) n'a aucune
  // pièce jointe possible (cf. le test avec collectionId/pkColumn ci-dessous).
  const client = attClient();
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "pts",
        title: "Points",
        visible: true,
        kind: "feature",
        url: "https://fs/pts",
        popup: { attachmentField: "photos" },
      },
    ],
  };
  renderWithClient(<MapView config={cfg} />, client);
  act(() =>
    mapInstances[0].fireOnLayer("click", "pts", {
      features: [{ id: 7, properties: { nom: "Parc" } }],
      lngLat: { lng: 1, lat: 2 },
    }),
  );
  expect(client.listAttachments).not.toHaveBeenCalled();
  expect(client.getCollectionSchema).not.toHaveBeenCalled();
});

test("fetches attachments for a feature layer that carries a resolvable collectionId/pkColumn (SP-40, widget carte)", async () => {
  const client = attClient();
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "pts",
        title: "Points",
        visible: true,
        kind: "feature",
        url: "https://core.test/collections/parcs/items.geojson",
        collectionId: "parcs",
        pkColumn: "id",
        popup: { attachmentField: "photos" },
      },
    ],
  };
  renderWithClient(<MapView config={cfg} />, client);
  act(() =>
    mapInstances[0].fireOnLayer("click", "pts", {
      // `id` top-level, pas dans `properties` (SP-40 Task 20).
      features: [{ id: 42, properties: {} }],
      lngLat: { lng: 1, lat: 2 },
    }),
  );
  await waitFor(() => expect(client.listAttachments).toHaveBeenCalledWith("parcs", "42", "photos"));
});

test("does not fetch attachments when the clicked feature has no value for the layer's pkColumn", () => {
  const client = attClient();
  renderWithClient(<MapView config={tiled({ ...photosPopup })} />, client);
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      // Ni `properties` ni `f.id` ne portent la PK.
      features: [{ properties: { nom: "Tulle" } }],
      lngLat: { lng: 12, lat: 34 },
    }),
  );
  expect(client.listAttachments).not.toHaveBeenCalled();
});

test("fetches attachments using the feature's top-level id when properties omits the integer pkColumn (ST_AsMVT feature_id, SP-40 Task 20)", async () => {
  // ST_AsMVT(..., feature_id_name) retire une PK entière de `properties` vers `id`.
  const client = attClient();
  renderWithClient(<MapView config={tiled({ ...photosPopup })} />, client);
  act(() =>
    mapInstances[0].fireOnLayer("click", "communes", {
      features: [{ id: 19272, properties: { nom: "Tulle" } }],
      lngLat: { lng: 12, lat: 34 },
    }),
  );
  await waitFor(() =>
    expect(client.listAttachments).toHaveBeenCalledWith("communes", "19272", "photos"),
  );
});

// I5 de la revue finale SP-24 : avant `layersKey`, chaque frappe dans
// PopupEditor produisait un nouveau tableau `config.layers` (même contenu
// pertinent) qui détruisait puis recréait TOUTES les sources/couches
// MapLibre — scintillement, re-requêtes de tuiles, refetch GeoJSON complet
// pour une couche `feature`. `popup` n'affecte que le rendu React d'un clic
// déjà survenu, jamais ce que MapLibre doit dessiner.
test("editing only a layer's popup config does not tear down and rebuild its MapLibre source/layer", () => {
  const { rerender } = render(
    <MapView config={tiled({ geometryKind: "polygon", popup: { titleField: "nom" } })} />,
  );
  const map = mapInstances[0];
  const addSource = vi.spyOn(map, "addSource");
  const addLayer = vi.spyOn(map, "addLayer");
  const removeSource = vi.spyOn(map, "removeSource");
  rerender(
    <MapView
      config={tiled({ geometryKind: "polygon", popup: { titleField: "nom", template: "**x**" } })}
    />,
  );
  expect(addSource).not.toHaveBeenCalled();
  expect(addLayer).not.toHaveBeenCalled();
  expect(removeSource).not.toHaveBeenCalled();
});

test("editing a layer's geometry-relevant property does still rebuild its MapLibre source/layer", () => {
  const { rerender } = render(<MapView config={tiled({ geometryKind: "point" })} />);
  const map = mapInstances[0];
  const addSource = vi.spyOn(map, "addSource");
  rerender(<MapView config={tiled({ geometryKind: "polygon" })} />);
  expect(addSource).toHaveBeenCalledTimes(1);
});

test("le mock MapLibre transporte un payload d'événement et enregistre les images", () => {
  render(<MapView config={config} />);
  const map = mapInstances[0];
  const seen: unknown[] = [];
  map.on("error", (e?: unknown) => seen.push(e));
  map.fire("error", { error: { message: "boom" } });
  expect(seen).toEqual([{ error: { message: "boom" } }]);

  map.addImage("x", { width: 1 }, { pixelRatio: 1 });
  expect(map.hasImage("x")).toBe(true);
  expect(map.listImages()).toEqual(["x"]);
  expect(map.getStyle().glyphs).toBe("https://glyphs.test/{fontstack}/{range}.pbf");
  expect(map.querySourceFeatures("nope")).toEqual([]);
});

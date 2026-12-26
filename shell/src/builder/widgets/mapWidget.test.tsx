// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { forwardRef, useEffect, useImperativeHandle } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import type { WidgetContext } from "../registry";
import type { DataSourceState, ItemClient, MapConfig, Theme } from "../../api/types";
import { _resetRegistry, getWidget } from "../registry";
import { registerBuiltinWidgets } from "./index";
import { MapWidgetPanel } from "./mapWidgetPanel";
import { ActionBus } from "../ActionBus";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import { AnalyticsContextProvider, useAnalyticsContext } from "../AnalyticsContext";
import { ExplorerProvider } from "../ExplorerContext";
import { expectTokenizedClasses } from "../../ui/kit/testUtils";
import { t } from "../../i18n";
import type { MapSelection } from "../../map/mapSelection";
import { isSourceQuery } from "../../api/queryKeys";

// Radix (kit : Checkbox, Slider des éditeurs de carte) appelle ResizeObserver, absent de jsdom.
beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});

vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ username: "tester" }) }));

const flyToSpy = vi.fn();
const highlightSpy = vi.fn();
const fitBoundsSpy = vi.fn();
let lastConfig: MapConfig | null = null;
let lastDataVersion: number | undefined;
let lastSelection: MapSelection | undefined;

vi.mock("../../map/MapView", () => ({
  MapView: forwardRef(
    (
      {
        config,
        onViewChange,
        onFeatureClick,
        loadCustomIcon,
        themeColors,
        interactiveTools,
        cooperativeGestures,
        dataVersion,
        onReady,
        selection,
      }: {
        config: MapConfig;
        onViewChange?: (v: {
          center: [number, number];
          zoom: number;
          bbox: [number, number, number, number];
        }) => void;
        onFeatureClick?: (
          record: {
            id: string | number;
            properties: Record<string, unknown>;
            geometry?: unknown;
          },
          opts: { additive: boolean },
        ) => void;
        selection?: MapSelection;
        loadCustomIcon?: (iconId: string) => Promise<Blob>;
        themeColors?: unknown;
        interactiveTools?: boolean;
        cooperativeGestures?: boolean;
        dataVersion?: number;
        onReady?: () => void;
      },
      ref: React.Ref<{ flyTo: unknown; highlight: unknown; fitBounds: unknown }>,
    ) => {
      lastConfig = config;
      lastDataVersion = dataVersion;
      lastSelection = selection;
      useImperativeHandle(ref, () => ({
        flyTo: flyToSpy,
        highlight: highlightSpy,
        fitBounds: fitBoundsSpy,
      }));
      // C1 (revue finale) : le vrai MapView ne signale « prêt » qu'une fois
      // idle — cette doublure de test le simule en appelant `onReady` dès son
      // montage (après que le ref ci-dessus soit posé), plutôt que de
      // reproduire toute la mécanique idle/tileset de MapView.tsx.
      useEffect(() => {
        onReady?.();
      }, [onReady]);
      const layer = config.layers[0];

      const url = layer && "url" in layer ? ((layer as any).url ?? "") : "";

      const renderAs = layer && "renderAs" in layer ? ((layer as any).renderAs ?? "") : "";

      const paint = layer && "paint" in layer ? JSON.stringify((layer as any).paint ?? {}) : "{}";
      const symbology =
        layer && "symbology" in layer ? JSON.stringify((layer as any).symbology ?? null) : "null";
      return (
        // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions -- doublure de test pour MapView (vi.mock), jamais rendue à un utilisateur réel ; simule ici un changement de vue déclenché par MapLibre, pas un contrôle clavier/souris de ce composant.
        <div
          data-testid="mapview"
          onClick={() => onViewChange?.({ center: [1, 2], zoom: 9, bbox: [10, 20, 30, 40] })}
        >
          layers:{config.layers.length} url:{url} renderAs:{renderAs} paint:{paint} symbology:
          {symbology} themeColors:{JSON.stringify(themeColors ?? null)} tools:
          {String(!!interactiveTools)} coop:{String(!!cooperativeGestures)} loader:
          {typeof loadCustomIcon}
          <button
            type="button"
            data-testid="feature"
            onClick={() =>
              onFeatureClick?.(
                {
                  id: 1,
                  properties: { nom: "Parc A" },
                  geometry: { type: "Point", coordinates: [5, 6] },
                },
                { additive: false },
              )
            }
          >
            feature
          </button>
        </div>
      );
    },
  ),
}));

beforeEach(() => {
  _resetRegistry();
  registerBuiltinWidgets();
  flyToSpy.mockClear();
  highlightSpy.mockClear();
  fitBoundsSpy.mockClear();
  lastConfig = null;
});
const state = (over: Partial<DataSourceState> = {}): DataSourceState => ({
  loading: false,
  error: false,
  records: [],
  ...over,
});

// Every Component test needs QueryClientProvider + ItemClientProvider —
// the widget calls useItemClient() to get getAuthToken/getCoreUrl for
// MapView, and PropsPanel's MapSymbologyEditor/DataSourceSelect need the
// same providers. Component itself no longer performs any live domain
// query: paint/legend are derived from the frozen `props.symbology` at
// render time (Task 11) — a bare vi.fn() default for queryDataSource is
// safe everywhere it isn't explicitly asserted against.
function withClient(
  children: React.ReactNode,
  queryDataSource: ReturnType<typeof vi.fn> = vi.fn(),
) {
  const client = { queryDataSource } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>{children}</ItemClientProvider>
    </QueryClientProvider>
  );
}

function renderPropsPanel({
  props,
  onChange,
  dataSources = [],
  theme,
  clientOverrides = {},
}: {
  props: Record<string, unknown>;
  onChange: (props: Record<string, unknown>) => void;

  dataSources?: any[];
  theme?: Theme;
  clientOverrides?: Partial<ItemClient>;
}) {
  const Panel = MapWidgetPanel;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={clientOverrides as unknown as ItemClient}>
        <Panel props={props} dataSources={dataSources} onChange={onChange} theme={theme} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

function renderWidget({
  props,
  ctx = {},
}: {
  props: Record<string, unknown>;
  ctx?: Partial<WidgetContext>;
}) {
  const Map = getWidget("map")!.Component;
  const defaultData = {
    loading: false,
    error: false,
    records: [{ id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 2] } }],
    url: "https://core/collections/test/items",
  };
  const defaultCtx: WidgetContext = {
    mode: "runtime",
    data: { ...defaultData, ...ctx?.data },
    ...ctx,
  } as WidgetContext;
  render(withClient(<Map props={props} ctx={defaultCtx} />));
}

function lastMapConfig(): MapConfig {
  if (!lastConfig) throw new Error("No MapConfig captured yet");
  return lastConfig;
}

test("registers with a 6x6 default size", () => {
  expect(getWidget("map")!.defaultSize).toEqual({ w: 6, h: 6 });
});

test("le registre charge le panneau d'édition à la demande", async () => {
  const Panel = getWidget("map")!.PropsPanel;
  render(withClient(<Panel props={{ dataSourceId: "" }} dataSources={[]} onChange={vi.fn()} />));
  expect(screen.getByRole("status")).toBeInTheDocument();
  expect(await screen.findByLabelText("Palette")).toBeInTheDocument();
});

test("PropsPanel mounts MapSymbologyEditor with theme from props", () => {
  const onChange = vi.fn();
  renderPropsPanel({
    props: { dataSourceId: "ds1" },
    onChange,
    theme: { colors: { primary: "#2563eb" } },
  });
  const select = screen.getByLabelText("Palette") as HTMLSelectElement;
  expect(Array.from(select.options).some((o) => o.value === "theme-primary")).toBe(true);
});

// GAP-52 (4/4) : Jenks fonctionne désormais sur ce host via
// ItemClient.sampleDataSourceField (résolution asynchrone du collectionId,
// symétrique de queryDataSource) — remplace l'ancien test qui affirmait que
// sampleField levait systématiquement une erreur explicite "non câblé"
// (comportement révolu, cf. GAP-52/jenks). Une vraie panne du client
// (réseau, champ inconnu) continue de surfacer un message plutôt que de
// faire pendre le bouton indéfiniment — même garde que
// recomputeColor/recomputeSize dans MapSymbologyEditor.
test("choosing Jenks from the widget's PropsPanel surfaces a real client error instead of hanging", async () => {
  const onChange = vi.fn();
  const sampleDataSourceField = vi.fn().mockRejectedValue(new Error("boom"));
  renderPropsPanel({
    props: {
      dataSourceId: "ds1",
      symbology: {
        color: {
          field: "pop",
          mode: "numeric",
          classification: { method: "jenks", classes: 5 },
          palette: "sequential-blue",
          domain: { kind: "numeric", min: 0, max: 0 },
          computedAt: "",
        },
      },
    },
    onChange,
    // Task 9 (D13) monte désormais aussi LayerPicker dans ce PropsPanel, qui
    // interroge listLayerSources : sans mock, sa requête échoue et pose son
    // propre role="alert" ("Impossible de charger les sources de couches."),
    // rendant `findByRole("alert")` ambigu (plusieurs correspondances) — un
    // deuxième client sans rapport avec ce que ce test vérifie.
    clientOverrides: { sampleDataSourceField, listLayerSources: vi.fn().mockResolvedValue([]) },
  });
  await userEvent.click(screen.getByRole("button", { name: "Recalculer les classes" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("boom");
  // The button re-enables afterwards (busy reset in MapSymbologyEditor's
  // `finally`) instead of hanging forever on "Calcul…".
  expect(screen.getByRole("button", { name: "Recalculer les classes" })).not.toBeDisabled();
});

test("Jenks est proposé dans le sélecteur de classification du widget carte (GAP-52/jenks)", () => {
  renderPropsPanel({
    props: {
      dataSourceId: "ds1",
      symbology: {
        color: {
          field: "pop",
          mode: "numeric",
          palette: "sequential-blue",
          domain: { kind: "numeric", min: 0, max: 0 },
          computedAt: "",
        },
      },
    },
    onChange: vi.fn(),
  });
  const select = screen.getByLabelText("Méthode de classification") as HTMLSelectElement;
  expect(Array.from(select.options).some((o) => o.value === "jenks")).toBe(true);
});

test("Jenks fonctionne via sampleDataSourceField, résolu depuis dataSource.layer (GAP-52/jenks)", async () => {
  const onChange = vi.fn();
  const sampleDataSourceField = vi.fn().mockResolvedValue([1, 2, 3, 4, 5]);
  renderPropsPanel({
    props: {
      dataSourceId: "src1",
      symbology: {
        color: {
          field: "pop",
          mode: "numeric",
          classification: { method: "jenks", classes: 5 },
          palette: "sequential-blue",
          domain: { kind: "numeric", min: 0, max: 0 },
          computedAt: "",
        },
      },
    },
    dataSources: [{ id: "src1", type: "features", service: "core", layer: "communes", query: {} }],
    onChange,
    clientOverrides: { sampleDataSourceField },
  });
  await userEvent.click(screen.getByRole("button", { name: "Recalculer les classes" }));
  await waitFor(() =>
    expect(sampleDataSourceField).toHaveBeenCalledWith(
      { layer: "communes", datasetId: undefined },
      "pop",
      expect.any(Number),
    ),
  );
  expect(onChange).toHaveBeenCalledWith(
    expect.objectContaining({
      symbology: expect.objectContaining({
        color: expect.objectContaining({
          domain: expect.objectContaining({ kind: "numeric-classed" }),
        }),
      }),
    }),
  );
});

// I5 de la revue finale SP-25 : `runStatistics` hardcodait `layer: ""` et ne
// résolvait qu'à travers `datasetId` — une source "features" branchée
// directement sur une collection (pas de datasetId, cas valide et
// sélectionnable, cf. DataSourceSelect qui filtre sur `type === "features"`)
// postait alors vers `/collections//aggregate`. Le repli doit utiliser
// `dataSource.layer`, qui porte l'id de collection dans ce cas.
test("PropsPanel expose un sélecteur de fond de carte (GAP-52/basemap)", () => {
  const onChange = vi.fn();
  renderPropsPanel({ props: { dataSourceId: "", zoom: 5 }, onChange });
  const select = screen.getByRole("combobox", { name: "Fond de carte" });
  fireEvent.change(select, {
    target: { value: "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json" },
  });
  expect(onChange).toHaveBeenCalledWith(
    expect.objectContaining({
      basemapStyle: "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    }),
  );
});

test("Component utilise props.basemapStyle s'il est défini (GAP-52/basemap)", async () => {
  renderWidget({
    props: { dataSourceId: "ds1", basemapStyle: "https://custom/style.json" },
  });
  await screen.findByTestId("mapview");
  expect(lastMapConfig().basemap.style).toBe("https://custom/style.json");
});

test("PropsPanel expose le panneau de terrain (GAP-52/terrain)", () => {
  const onChange = vi.fn();
  renderPropsPanel({ props: { dataSourceId: "", zoom: 5 }, onChange });
  expect(screen.getByText("Terrain 3D")).toBeInTheDocument();
});

test("Component transmet props.terrain à MapView (GAP-52/terrain)", async () => {
  const terrain = { tilesUrl: "https://t/{z}/{x}/{y}.png", encoding: "terrarium" as const };
  renderWidget({ props: { dataSourceId: "ds1", terrain } });
  await screen.findByTestId("mapview");
  expect(lastMapConfig().terrain).toEqual(terrain);
});

test("PropsPanel expose les contrôles de caméra (GAP-52/camera)", async () => {
  const onChange = vi.fn();
  renderPropsPanel({ props: { dataSourceId: "", zoom: 5 }, onChange });
  const pitchSlider = screen.getByRole("slider", { name: /Inclinaison/ });
  // Slider Radix : pilotage clavier (PageUp = +10 pas depuis 0).
  pitchSlider.focus();
  await userEvent.keyboard("{PageUp}");
  expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ cameraPitch: 10 }));
});

test("Component transmet la caméra à la vue (GAP-52/camera)", async () => {
  renderWidget({ props: { dataSourceId: "ds1", cameraPitch: 45, cameraBearing: 90 } });
  await screen.findByTestId("mapview");
  expect(lastMapConfig().view.pitch).toBe(45);
  expect(lastMapConfig().view.bearing).toBe(90);
});

// D11 (SP-C6/Tâche 34) : `availableFields` passé à MapSymbologyEditor était
// codé en dur à `[]` (cf. l'ancien commentaire à cet endroit) — aucune app ne
// pouvait configurer une symbologie par champ depuis le builder. Le champ
// couleur de MapSymbologyEditor a toujours son label "Champ couleur" et son
// `list={`${listId}-fields`}` (FieldClassificationPicker.tsx) même quand
// `availableFields` est vide (assertion à la ligne 19 de
// MapSymbologyEditor.test.tsx) : on lit donc le vrai <datalist> résolu par
// son id plutôt que d'introduire un nouveau mécanisme de capture de props.
test("MapSymbologyEditor reçoit les champs non-attachment du schéma réel (D11)", async () => {
  const getCollectionSchema = vi.fn().mockResolvedValue({
    collection: "incidents",
    pk: "id",
    geometry: null,
    fields: [
      { name: "pop", type: "number", required: false },
      { name: "photo", type: "attachment", required: false, label: "Photo" },
    ],
  });
  renderPropsPanel({
    props: { dataSourceId: "ds1" },
    onChange: vi.fn(),
    dataSources: [{ id: "ds1", type: "features", service: "core", layer: "incidents", query: {} }],
    clientOverrides: { getCollectionSchema },
  });
  const colorFieldInput = screen.getByLabelText("Champ couleur");
  await waitFor(() => {
    const listId = colorFieldInput.getAttribute("list")!;
    const datalist = document.getElementById(listId) as HTMLDataListElement;
    expect(Array.from(datalist.options).map((o) => o.value)).toEqual(["pop"]);
  });
});

// D12 (SP-C6/Tâche 34) : la vue par défaut (centre/zoom) était un littéral
// en dur (`[2.4, 46.6]`, zoom 5) dans le Component runtime — aucune app ne
// pouvait cadrer sa carte par défaut ailleurs qu'en France métropolitaine.
// Note d'exécution (déviation du pseudo-code du brief) : le brief proposait
// `userEvent.clear()` puis `userEvent.type()`, mais ce champ est un input
// contrôlé (`value={Number(props.zoom ?? 5)}`) dont ce test ne fait pas
// boucler `onChange` vers `props` (patron déjà établi par les tests voisins
// "GAP-52/camera" ci-dessus, qui utilisent `fireEvent.change` pour la même
// raison) : taper caractère par caractère produirait des valeurs
// intermédiaires parasites (l'input revient à sa valeur contrôlée entre
// deux frappes). Un seul `fireEvent.change` reproduit le patron du fichier
// et vérifie la même propriété (le champ alimente bien `zoom`).
test("le PropsPanel expose des champs longitude/latitude/zoom qui alimentent la vue par défaut (D12)", () => {
  const onChange = vi.fn();
  renderPropsPanel({ props: { dataSourceId: "", center: [1, 2], zoom: 8 }, onChange });
  fireEvent.change(screen.getByLabelText(t("widgetMap.defaultZoomAria")), {
    target: { value: "10" },
  });
  expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ zoom: 10 }));
  fireEvent.change(screen.getByLabelText(t("widgetMap.defaultCenterLngAria")), {
    target: { value: "7.75" },
  });
  expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ center: [7.75, 2] }));
  fireEvent.change(screen.getByLabelText(t("widgetMap.defaultCenterLatAria")), {
    target: { value: "48.58" },
  });
  expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ center: [1, 48.58] }));
});

test("Component lit props.center/props.zoom pour la vue par défaut au lieu du littéral en dur (D12)", async () => {
  renderWidget({ props: { dataSourceId: "ds1", center: [7.75, 48.58], zoom: 11 } });
  await screen.findByTestId("mapview");
  expect(lastMapConfig().view.center).toEqual([7.75, 48.58]);
  expect(lastMapConfig().view.zoom).toBe(11);
});

test("recompute works for a plain collection-backed source (no datasetId), via dataSource.layer", async () => {
  const queryDataSource = vi.fn().mockResolvedValue([{ id: "", properties: { min: 0, max: 100 } }]);
  const onChange = vi.fn();
  const Panel = MapWidgetPanel;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={{ queryDataSource } as unknown as ItemClient}>
        <Panel
          props={{
            dataSourceId: "src1",
            symbology: {
              color: {
                field: "pop",
                mode: "numeric",
                classification: { method: "equalInterval", classes: 4 },
                palette: "sequential-blue",
                domain: { kind: "numeric", min: 0, max: 0 },
                computedAt: "",
              },
            },
          }}
          dataSources={[
            { id: "src1", type: "features", service: "core", layer: "communes", query: {} },
          ]}
          onChange={onChange}
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Recalculer les classes" }));
  expect(queryDataSource).toHaveBeenCalledWith(
    expect.objectContaining({ layer: "communes", datasetId: undefined }),
  );
  await vi.waitFor(() =>
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({
        symbology: expect.objectContaining({
          color: expect.objectContaining({
            domain: { kind: "numeric-classed", breaks: [0, 25, 50, 75, 100] },
          }),
        }),
      }),
    ),
  );
});

test("map widget builds a feature layer from the bound source url", async () => {
  const Map = getWidget("map")!.Component;
  const ctx = {
    mode: "runtime",
    data: state({ url: "https://fs/parcs/items.json", records: [{ id: 1, properties: {} }] }),
  } as WidgetContext;
  render(withClient(<Map props={{ dataSourceId: "d" }} ctx={ctx} />));
  const view = await screen.findByTestId("mapview");
  expect(view).toHaveTextContent("layers:1");
  expect(view).toHaveTextContent("url:https://fs/parcs/items.json");
});

test("AUD-002 : la carte annonce un échantillon quand la source `features` est plafonnée", async () => {
  const Map = getWidget("map")!.Component;
  const ctx = {
    mode: "runtime",
    data: state({
      url: "https://fs/parcs/items.json",
      records: [{ id: 1, properties: {} }],
      total: 5000,
    }),
  } as WidgetContext;
  render(withClient(<Map props={{ dataSourceId: "d" }} ctx={ctx} />));
  expect(await screen.findByText("Échantillon : 1 sur 5000")).toBeInTheDocument();
});

test("SP-B12c : le message d'erreur n'a pas de couleur Tailwind codée en dur", () => {
  const Map = getWidget("map")!.Component;
  const { container } = render(
    withClient(
      <Map
        props={{ dataSourceId: "d" }}
        ctx={{ mode: "runtime", data: state({ error: true }) } as WidgetContext}
      />,
    ),
  );
  expectTokenizedClasses(container);
});

test("map widget renders an empty map when no source is bound", async () => {
  const Map = getWidget("map")!.Component;
  render(withClient(<Map props={{}} ctx={{ mode: "runtime" } as WidgetContext} />));
  const view = await screen.findByTestId("mapview");
  expect(view).toHaveTextContent("layers:0");
});

test("map declares extentChanged/itemSelected/selectionChanged events and flyTo/highlight actions", () => {
  expect(getWidget("map")!.events).toEqual(["extentChanged", "itemSelected", "selectionChanged"]);
  expect(getWidget("map")!.actions).toEqual(expect.arrayContaining(["flyTo", "highlight"]));
});

test("map emits extentChanged when the view moves", async () => {
  const bus = new ActionBus();
  const handler = vi.fn();
  bus.register("sink", "log", handler);
  bus.configure([{ id: "m", from: "map1", event: "extentChanged", to: "sink", action: "log" }]);
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map props={{}} ctx={{ mode: "runtime", bus, widgetId: "map1" } as WidgetContext} />,
    ),
  );
  await userEvent.click(await screen.findByTestId("mapview"));
  expect(handler).toHaveBeenCalledWith({ center: [1, 2], zoom: 9, bbox: [10, 20, 30, 40] });
});

test("map flyTo action flies to a selected record's point", async () => {
  const bus = new ActionBus();
  bus.configure([{ id: "m", from: "list1", event: "itemSelected", to: "map1", action: "flyTo" }]);
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map props={{}} ctx={{ mode: "runtime", bus, widgetId: "map1" } as WidgetContext} />,
    ),
  );
  await screen.findByTestId("mapview");
  bus.emit("list1", "itemSelected", {
    id: 1,
    properties: {},
    geometry: { type: "Point", coordinates: [5, 6] },
  });
  expect(flyToSpy).toHaveBeenCalledWith({ center: [5, 6], zoom: 12 });
});

test("map setBasemap action (ARC-26) remounts the map on the chosen basemap style", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "gal", event: "basemapChanged", to: "map1", action: "setBasemap" },
  ]);
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map props={{}} ctx={{ mode: "runtime", bus, widgetId: "map1" } as WidgetContext} />,
    ),
  );
  await screen.findByTestId("mapview");
  act(() => bus.emit("gal", "basemapChanged", { style: "https://x/style.json" }));
  await waitFor(() => expect(lastConfig?.basemap.style).toBe("https://x/style.json"));
});

test("map emits itemSelected when a feature is clicked", async () => {
  const bus = new ActionBus();
  const handler = vi.fn();
  bus.register("sink", "log", handler);
  bus.configure([{ id: "m", from: "map1", event: "itemSelected", to: "sink", action: "log" }]);
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map props={{}} ctx={{ mode: "runtime", bus, widgetId: "map1" } as WidgetContext} />,
    ),
  );
  await userEvent.click(await screen.findByTestId("feature"));
  expect(handler).toHaveBeenCalledWith({
    id: 1,
    properties: { nom: "Parc A" },
    geometry: { type: "Point", coordinates: [5, 6] },
  });
});

test("map emits selectionChanged, capped at 1000 ids ; nothing in edit mode or unwired", async () => {
  const bus = new ActionBus();
  const handler = vi.fn();
  bus.register("sink", "log", handler);
  bus.configure([{ id: "m", from: "map1", event: "selectionChanged", to: "sink", action: "log" }]);
  const Map = getWidget("map")!.Component;
  const data = state({ url: "https://x/items", collectionId: "c1", pkColumn: "id" });
  const view = (mode: string) =>
    withClient(
      <Map
        props={{ dataSourceId: "s1" }}
        ctx={{ mode, bus, widgetId: "map1", data } as WidgetContext}
      />,
    );
  const { rerender } = render(view("runtime"));
  await screen.findByTestId("mapview");
  act(() => lastSelection!.onChange(["1", "2"]));
  const base = { collectionId: "c1", pkColumn: "id" };
  expect(handler).toHaveBeenLastCalledWith({
    ...base,
    ids: ["1", "2"],
    count: 2,
    truncated: false,
  });
  expect(lastSelection!.ids).toEqual(["1", "2"]);
  act(() => lastSelection!.onChange(Array.from({ length: 1001 }, (_, i) => String(i))));
  expect(handler).toHaveBeenLastCalledWith(
    expect.objectContaining({ count: 1000, truncated: true }),
  );
  expect(lastSelection!.ids).toHaveLength(1000);
  rerender(view("edit"));
  expect(lastSelection).toBeUndefined();
  bus.configure([]); // rien n'écoute : pas d'outil de sélection sur la carte
  rerender(view("runtime"));
  expect(lastSelection).toBeUndefined();
});

test("map sets the extent (debounced by the provider) when the view moves and interactions is auto", async () => {
  function ExtentProbe() {
    const ctx = useAnalyticsContext();
    return <p>extent:{ctx.extent ? ctx.extent.join(",") : "none"}</p>;
  }
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <AnalyticsContextProvider interactions="auto">
        <Map props={{}} ctx={{ mode: "runtime" } as WidgetContext} />
        <ExtentProbe />
      </AnalyticsContextProvider>,
    ),
  );
  const view = await screen.findByTestId("mapview");
  vi.useFakeTimers();
  try {
    fireEvent.click(view);
    act(() => {
      vi.advanceTimersByTime(500);
    });
    expect(screen.getByText("extent:10,20,30,40")).toBeInTheDocument();
  } finally {
    vi.useRealTimers();
  }
});

test("map sets a cross-filter by pkColumn on feature click when dataset-bound", async () => {
  function CrossFilterProbe() {
    const ctx = useAnalyticsContext();
    const entry = Object.values(ctx.crossFilter["dataset-1"] ?? {})[0];
    return (
      <p>
        cf:
        {entry
          ? `${entry.field}=${entry.value};geom=${JSON.stringify(entry.geometry ?? null)}`
          : "none"}
      </p>
    );
  }
  const Map = getWidget("map")!.Component;
  const data = {
    loading: false,
    error: false,
    records: [],
    datasetId: "dataset-1",
    pkColumn: "id",
  };
  render(
    withClient(
      <AnalyticsContextProvider interactions="auto">
        <Map props={{ dataSourceId: "src-1" }} ctx={{ mode: "runtime", data } as WidgetContext} />
        <CrossFilterProbe />
      </AnalyticsContextProvider>,
    ),
  );
  await userEvent.click(await screen.findByTestId("feature"));
  expect(
    await screen.findByText('cf:id=1;geom={"type":"Point","coordinates":[5,6]}'),
  ).toBeInTheDocument();
});

test("shows an explorer menu when bound to a dataset and interactions are auto", async () => {
  const Map = getWidget("map")!.Component;
  const ctx = {
    mode: "runtime",
    data: {
      loading: false,
      error: false,
      records: [],
      datasetId: "ds1",
      url: "https://core/collections/geo/items",
    },
  } as unknown as WidgetContext;
  render(
    withClient(
      <ExplorerProvider enabled>
        <Map props={{ dataSourceId: "src1" }} ctx={ctx} />
      </ExplorerProvider>,
    ),
  );
  expect(await screen.findByLabelText("Explorer")).toBeInTheDocument();
});

test("le widget transmet la symbologie figée à MapView, sans requête de domaine", async () => {
  const queryDataSource = vi.fn();
  const symbology = {
    color: {
      field: "region",
      mode: "categorical",
      palette: "categorical-a",
      domain: { kind: "categorical", values: ["Nord", "Sud"] },
      computedAt: "2026-08-23T10:00:00Z",
    },
  };
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{ dataSourceId: "d", symbology }}
        ctx={
          {
            mode: "runtime",
            data: state({
              url: "https://fs/communes/items.json",
              records: [{ id: 1, properties: {}, geometry: { type: "Polygon", coordinates: [] } }],
            }),
          } as WidgetContext
        }
      />,
      queryDataSource,
    ),
  );
  const view = await screen.findByTestId("mapview");
  expect(view.textContent).toContain("renderAs:fill");
  expect(view.textContent).toContain('"field":"region"');
  expect(view.textContent).toContain('"palette":"categorical-a"');
  // Plus aucun `paint` compilé par le widget : c'est MapView qui compile.
  expect(view.textContent).toContain("paint:{}");
  expect(queryDataSource).not.toHaveBeenCalled();
});

test("un point avec taille et couleur donne renderAs:circle et la symbologie complète", async () => {
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "d",
          symbology: {
            color: {
              field: "valeur",
              mode: "numeric",
              palette: "sequential-blue",
              domain: { kind: "numeric", min: 0, max: 100 },
              computedAt: "2026-08-23T10:00:00Z",
            },
            size: {
              field: "montant",
              domain: { min: 5, max: 25 },
              computedAt: "2026-08-23T10:00:00Z",
            },
          },
        }}
        ctx={
          {
            mode: "runtime",
            data: state({
              url: "https://fs/points/items.json",
              records: [
                { id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 2] } },
              ],
            }),
          } as WidgetContext
        }
      />,
    ),
  );
  const view = await screen.findByTestId("mapview");
  expect(view.textContent).toContain("renderAs:circle");
  expect(view.textContent).toContain('"field":"montant"');
});

// La palette de thème n'est plus résolue par le widget mais par MapView :
// ce qui doit être prouvé ici est que ctx.theme.colors LUI PARVIENT. Sans
// cela, une palette theme-primary rendrait silencieusement les mauvaises
// couleurs (le bug que l'ancienne version de ce test attrapait).
//
// À consigner (constat N14, informatif) : le test existant assertait DEUX
// choses — `toContain('"#2563eb"]}')` **et** `not.toContain("#1e3a8a")`,
// c'est-à-dire « la couleur résolue du thème apparaît, ET PAS la valeur par
// défaut de sequential-blue / NUMERIC_COLOR_HIGH ». Cette assertion NÉGATIVE
// est précisément celle qui avait attrapé le bug d'origine, et elle
// disparaît de ce fichier. La propriété de bout en bout reste couverte,
// mais par un AUTRE fichier :
// `MapView.symbology.test.tsx` ("themeColors reaches the paint compilation
// (theme-primary resolves)") prouve déjà que `themeColors` atteint la
// compilation réelle du paint. Acceptable, et écrit ici pour qu'une revue ne
// le prenne pas pour une perte silencieuse de couverture.
test("ctx.theme.colors est transmis à MapView pour résoudre theme-primary", async () => {
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "d",
          symbology: {
            color: {
              field: "valeur",
              mode: "numeric",
              palette: "theme-primary",
              domain: { kind: "numeric", min: 0, max: 100 },
              computedAt: "2026-08-23T10:00:00Z",
            },
          },
        }}
        ctx={
          {
            mode: "runtime",
            theme: { colors: { primary: "#2563eb" } },
            data: state({
              url: "https://fs/points/items.json",
              records: [
                { id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 2] } },
              ],
            }),
          } as WidgetContext
        }
      />,
    ),
  );
  const view = await screen.findByTestId("mapview");
  expect(view.textContent).toContain('themeColors:{"primary":"#2563eb"}');
  expect(view.textContent).toContain('"palette":"theme-primary"');
});

// Non-régression du chemin historique : une couche sans symbologie doit
// arriver chez MapView exactement comme avant (paint vide, renderAs dérivé
// de la géométrie), et MapView la peint par sa branche `layer.paint ?? {}`.
test("sans symbologie, la couche transmise est inchangée", async () => {
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{ dataSourceId: "d" }}
        ctx={
          {
            mode: "runtime",
            data: state({
              url: "https://fs/communes/items.json",
              records: [{ id: 1, properties: {}, geometry: { type: "Polygon", coordinates: [] } }],
            }),
          } as WidgetContext
        }
      />,
    ),
  );
  const view = await screen.findByTestId("mapview");
  expect(view.textContent).toContain("renderAs:fill");
  expect(view.textContent).toContain("symbology:null");
  expect(view.textContent).toContain("paint:{}");
});

test("la barre mesure/croquis n'est active qu'en dehors du mode édition", async () => {
  const Map = getWidget("map")!.Component;
  const data = state({
    url: "https://fs/communes/items.json",
    records: [{ id: 1, properties: {}, geometry: { type: "Polygon", coordinates: [] } }],
  });
  const { rerender } = render(
    withClient(<Map props={{ dataSourceId: "d" }} ctx={{ mode: "edit", data } as WidgetContext} />),
  );
  expect((await screen.findByTestId("mapview")).textContent).toContain("tools:false");

  rerender(
    withClient(
      <Map props={{ dataSourceId: "d" }} ctx={{ mode: "runtime", data } as WidgetContext} />,
    ),
  );
  expect((await screen.findByTestId("mapview")).textContent).toContain("tools:true");
});

// F07 : sur écran tactile, la carte d'un tableau de bord laisse un doigt faire défiler la page.
test("gestes coopératifs : seulement sur pointeur grossier et hors édition", async () => {
  const coarse = vi.fn((q: string) => ({ matches: q === "(pointer: coarse)" }));
  vi.stubGlobal("matchMedia", coarse);
  try {
    const Map = getWidget("map")!.Component;
    const data = state({ url: "https://fs/c/items.json", records: [] });
    const { rerender } = render(
      withClient(
        <Map props={{ dataSourceId: "d" }} ctx={{ mode: "runtime", data } as WidgetContext} />,
      ),
    );
    expect((await screen.findByTestId("mapview")).textContent).toContain("coop:true");
    rerender(
      withClient(
        <Map props={{ dataSourceId: "d" }} ctx={{ mode: "edit", data } as WidgetContext} />,
      ),
    );
    expect((await screen.findByTestId("mapview")).textContent).toContain("coop:false");
    coarse.mockImplementation(() => ({ matches: false }));
    rerender(
      withClient(
        <Map props={{ dataSourceId: "d" }} ctx={{ mode: "runtime", data } as WidgetContext} />,
      ),
    );
    expect((await screen.findByTestId("mapview")).textContent).toContain("coop:false");
  } finally {
    vi.unstubAllGlobals();
  }
});

test("shows no symbology legend when no encoding is configured", () => {
  const ctx = {
    mode: "runtime",
    data: state({ url: "https://fs/communes/items.json" }),
  } as WidgetContext;
  const Map = getWidget("map")!.Component;
  render(withClient(<Map props={{ dataSourceId: "d" }} ctx={ctx} />));
  expect(screen.queryByText("Nord")).not.toBeInTheDocument();
});

test("shows a categorical symbology legend from frozen props.symbology", async () => {
  const ctx = {
    mode: "runtime",
    data: state({
      url: "https://fs/communes/items.json",
      records: [{ id: 1, properties: {}, geometry: { type: "Polygon", coordinates: [] } }],
    }),
  } as WidgetContext;
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "d",
          symbology: {
            color: {
              field: "region",
              mode: "categorical",
              palette: "categorical-a",
              domain: { kind: "categorical", values: ["Nord", "Sud"] },
              computedAt: "2026-08-23T10:00:00Z",
            },
          },
        }}
        ctx={ctx}
      />,
    ),
  );
  expect(await screen.findByText("Nord")).toBeInTheDocument();
  expect(screen.getByText("Sud")).toBeInTheDocument();
});

// REV-061 (backlog 2026-09-04) : la légende de symbologie du widget Carte
// peignait `bg-white/90` — jumelle non tokenisée de MapLegend.tsx (tokens
// SP-34) — texte noir illisible sur fond quasi noir en ambiance sombre.
// Les deux formes ne sont pas interchangeables (celle-ci décrit des
// swatches de symbologie, MapLegend.tsx liste des titres de couche) :
// correctif minimal côté token, pas de fusion des deux composants.
test("the symbology legend container uses the surface/ink tokens, not a raw white background", async () => {
  const ctx = {
    mode: "runtime",
    data: state({
      url: "https://fs/communes/items.json",
      records: [{ id: 1, properties: {}, geometry: { type: "Polygon", coordinates: [] } }],
    }),
  } as WidgetContext;
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "d",
          symbology: {
            color: {
              field: "region",
              mode: "categorical",
              palette: "categorical-a",
              domain: { kind: "categorical", values: ["Nord", "Sud"] },
              computedAt: "2026-08-23T10:00:00Z",
            },
          },
        }}
        ctx={ctx}
      />,
    ),
  );
  const entry = await screen.findByText("Nord");
  const legend = entry.closest("div.absolute.bottom-2.right-2") as HTMLElement;
  expect(legend).not.toBeNull();
  expect(legend.className).not.toContain("bg-white/90");
  expect(legend.className).toContain("bg-surface/90");
  expect(legend.className).toContain("text-ink");
});

test("the props panel exposes the shared popup editor", async () => {
  const onChange = vi.fn();
  renderPropsPanel({ props: { dataSourceId: "ds1" }, onChange });
  await userEvent.click(screen.getByRole("checkbox", { name: "Afficher les attributs au clic" }));
  expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ popup: {} }));
});

test("the props panel resolves attachment fields from the bound collection's schema (revue finale, I6)", async () => {
  // Avant ce correctif, attachmentFields={[]} était codé en dur : aucune app
  // ne pouvait jamais configurer PopupConfig.attachmentField depuis le
  // builder — seule la dérivation automatique de DatasetPage (/sites/{slug},
  // Tâche 19) l'atteignait. Ce test prouve que le sélecteur « Pièces
  // jointes » de PopupEditor s'affiche désormais dès qu'une vraie
  // collection déclarant un champ attachment est liée.
  const onChange = vi.fn();
  const getCollectionSchema = vi.fn().mockResolvedValue({
    collection: "incidents",
    pk: "id",
    geometry: null,
    fields: [
      { name: "titre", type: "string", required: false },
      { name: "photos", type: "attachment", required: false, label: "Photos" },
    ],
  });
  renderPropsPanel({
    props: { dataSourceId: "ds1", popup: {} },
    onChange,
    dataSources: [{ id: "ds1", type: "features", service: "core", layer: "incidents", query: {} }],
    clientOverrides: { getCollectionSchema },
  });
  await userEvent.selectOptions(await screen.findByLabelText("Pièces jointes"), "photos");
  expect(onChange).toHaveBeenLastCalledWith(
    expect.objectContaining({ popup: { attachmentField: "photos" } }),
  );
});

test("the popup editor accepts a hand-typed field name", async () => {
  // PropsPanel ne reçoit que { props, onChange, dataSources }
  // (builder/registry.ts:33-37) : ni schéma ni enregistrements. La saisie
  // libre est donc le seul chemin ici — le même que les champs « Champ
  // couleur » et « Champ taille » voisins.
  const onChange = vi.fn();
  renderPropsPanel({ props: { dataSourceId: "ds1", popup: {} }, onChange });
  await userEvent.type(screen.getByLabelText("Nom du champ à ajouter"), "nom");
  await userEvent.click(screen.getByRole("button", { name: "Ajouter le champ" }));
  expect(onChange).toHaveBeenLastCalledWith(
    expect.objectContaining({ popup: { fields: [{ name: "nom" }] } }),
  );
});

test("the configured popup reaches the layer the widget builds", async () => {
  renderWidget({ props: { dataSourceId: "ds1", popup: { titleField: "nom" } } });

  await screen.findByTestId("mapview");
  expect((lastMapConfig().layers[0] as any).popup).toEqual({ titleField: "nom" });
});

test("no popup configured means no popup on the layer", async () => {
  renderWidget({ props: { dataSourceId: "ds1" } });

  await screen.findByTestId("mapview");
  expect((lastMapConfig().layers[0] as any).popup).toBeUndefined();
});

test("shows a stroke legend entry from a data-driven stroke color", async () => {
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "d",
          symbology: {
            stroke: {
              color: {
                field: "region",
                domain: { kind: "categorical", values: ["Nord"] },
                palette: "categorical-a",
              },
              width: { fixed: 1 },
              style: "solid",
            },
          },
        }}
        ctx={
          {
            mode: "runtime",
            data: state({
              url: "https://fs/communes/items.json",
              records: [{ id: 1, properties: {}, geometry: { type: "Polygon", coordinates: [] } }],
            }),
          } as WidgetContext
        }
      />,
    ),
  );
  expect(await screen.findByText("Nord")).toBeInTheDocument();
});

// Fix I2 de la revue finale SP-27 : miroir du test ci-dessus, mais pour un
// contour CLASSÉ (quantile/equalInterval/Jenks) — `legend.stroke` était
// jusqu'ici typé catégoriel-seul, alors que le sélecteur de contour (Task 5)
// et le rendu (buildMapPaint) traitent déjà ce cas.
test("shows a classed stroke legend entry from a data-driven stroke color", async () => {
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "d",
          symbology: {
            stroke: {
              color: {
                field: "pop",
                domain: { kind: "numeric-classed", breaks: [0, 10, 20] },
                palette: "sequential-blue",
              },
              width: { fixed: 1 },
              style: "solid",
            },
          },
        }}
        ctx={
          {
            mode: "runtime",
            data: state({
              url: "https://fs/communes/items.json",
              records: [{ id: 1, properties: {}, geometry: { type: "Polygon", coordinates: [] } }],
            }),
          } as WidgetContext
        }
      />,
    ),
  );
  expect(await screen.findByText("0,0 – 10,0")).toBeInTheDocument();
  expect(screen.getByText("10,0 – 20,0")).toBeInTheDocument();
});

test("SP-B12c : la légende de taille (points) n'a pas de couleur Tailwind codée en dur", async () => {
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "d",
          symbology: {
            size: { field: "montant", domain: { min: 5, max: 25 }, computedAt: "" },
          },
        }}
        ctx={
          {
            mode: "runtime",
            data: state({
              url: "https://fs/points/items.json",
              records: [
                { id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 2] } },
              ],
            }),
          } as WidgetContext
        }
      />,
    ),
  );
  const entry = await screen.findByText("5 – 25");
  const legend = entry.closest("div.absolute.bottom-2.right-2") as HTMLElement;
  expect(legend).not.toBeNull();
  expectTokenizedClasses(legend);
});

test("shows an icon legend entry per mapped value", async () => {
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "d",
          symbology: {
            icon: {
              field: "categorie",
              domain: { kind: "categorical", values: ["ecole"] },
              mapping: { ecole: { source: "lucide", name: "school" } },
            },
          },
        }}
        ctx={
          {
            mode: "runtime",
            data: state({
              url: "https://fs/poi/items.json",
              records: [
                { id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 2] } },
              ],
            }),
          } as WidgetContext
        }
      />,
    ),
  );
  expect(await screen.findByText("ecole")).toBeInTheDocument();
});

// Le mock de MapView de ce fichier (lignes 20-75) ne déstructure que
// config/onViewChange/onFeatureClick/loadCustomIcon/ref : cette tâche (Task 12)
// est celle qui ajoute loadCustomIcon au mock et au texte rendu — Task 19 y
// ajoutera symbology/themeColors/tools plus tard, de façon additive sur le
// même return. `client.fetchMapIconBlob` n'a pas besoin d'être défini sur le
// client du test : le composant passe toujours une flèche inline à MapView,
// donc `typeof loadCustomIcon` vaut "function" qu'elle soit jamais appelée
// ou non — ce test ne vérifie que le câblage, pas l'appel.
test("le widget carte fournit le chargeur d'icônes personnalisées à MapView", async () => {
  const Map = getWidget("map")!.Component;
  render(
    withClient(
      <Map
        props={{ dataSourceId: "d" }}
        ctx={{ mode: "runtime", data: state() } as WidgetContext}
      />,
    ),
  );
  expect(await screen.findByText(/loader:function/)).toBeInTheDocument();
});

test("ajuste automatiquement la vue à l'emprise des enregistrements chargés (D18)", async () => {
  fitBoundsSpy.mockClear();
  const Map = getWidget("map")!.Component;
  const data = state({
    url: "https://fs/parcs/items.json",
    records: [
      { id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 10] } },
      { id: 2, properties: {}, geometry: { type: "Point", coordinates: [3, 20] } },
    ],
  });
  render(
    withClient(
      <Map props={{ dataSourceId: "d" }} ctx={{ mode: "runtime", data } as WidgetContext} />,
    ),
  );
  await screen.findByTestId("mapview");
  await waitFor(() => expect(fitBoundsSpy).toHaveBeenCalledTimes(1));
  expect(fitBoundsSpy).toHaveBeenCalledWith([1, 10, 3, 20]);
});

// I1 de la revue finale : SP-A4 (auto-cadrage) et SP-A29 (contexte
// d'emprise, `reactsToExtent`) pouvaient boucler — `onViewChange` →
// `setExtent` → un dataset `reactsToExtent` injecte un paramètre bbox dans
// son URL de fetch → l'ancien code (keyed sur l'URL brute) voyait un
// "nouveau" dataset et rappelait `fitBounds` → nouveau `moveend` → boucle.
// Ce test simule ce même widget recevant une nouvelle URL (bbox injecté par
// le contexte d'emprise) pour le même `dataSourceId`, après le premier
// ajustement, et vérifie que `fitBounds` n'est pas rappelé.
test("ne réajuste pas la vue quand seule l'URL change (contexte d'emprise), même dataSourceId (I1)", async () => {
  fitBoundsSpy.mockClear();
  const Map = getWidget("map")!.Component;
  const initialData = state({
    url: "https://fs/parcs/items.json",
    records: [
      { id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 10] } },
      { id: 2, properties: {}, geometry: { type: "Point", coordinates: [3, 20] } },
    ],
  });
  const { rerender } = render(
    withClient(
      <Map
        props={{ dataSourceId: "d" }}
        ctx={{ mode: "runtime", data: initialData } as WidgetContext}
      />,
    ),
  );
  await screen.findByTestId("mapview");
  await waitFor(() => expect(fitBoundsSpy).toHaveBeenCalledTimes(1));

  // Même dataset (`dataSourceId: "d"`), mais l'URL change — comme le ferait
  // le contexte d'emprise en injectant un paramètre bbox dans le fetch —
  // avec des enregistrements légèrement différents (une valeur plausible
  // pour un re-fetch filtré par emprise).
  const extentShiftedData = state({
    url: "https://fs/parcs/items.json?bbox=1,10,3,20",
    records: [{ id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 10] } }],
  });
  rerender(
    withClient(
      <Map
        props={{ dataSourceId: "d" }}
        ctx={{ mode: "runtime", data: extentShiftedData } as WidgetContext}
      />,
    ),
  );
  await screen.findByText(/url:https:\/\/fs\/parcs\/items\.json\?bbox=1,10,3,20/);
  expect(fitBoundsSpy).toHaveBeenCalledTimes(1);
});

// Revue finale Vague C (point 6) : l'auto-cadrage (D18, test ci-dessus)
// écrasait systématiquement un centre/zoom par défaut explicitement réglé
// par l'auteur (D12) — `fitBounds` était toujours rappelé dès qu'un jeu de
// données avec géométrie était lié, rendant les champs longitude/
// latitude/zoom du PropsPanel sans effet visible dans le cas normal.
//
// `await screen.findByTestId("mapview")` seul ne suffit PAS à prouver
// l'absence d'appel : le <div data-testid="mapview"> apparaît dès le tout
// premier rendu (avant même que la doublure de MapView (lignes 23-101)
// n'appelle `onReady`), donc `findByTestId` se résout immédiatement, avant
// que l'effet dépendant de `mapReady` n'ait eu l'occasion de tourner une
// seconde fois. Vérifié par falsification : sans ce tick supplémentaire,
// retirer la garde ne faisait PAS échouer ce test précis (le seul, parmi
// les 2 ci-dessous, où l'ordre d'exécution du test filtré laissait
// `mapReady` à `false` jusqu'à la fin) — un flush de tick vide via `act`
// force React à traiter la cascade onReady → setMapReady(true) → effet
// avant l'assertion.
async function settleMapReadyEffects(): Promise<void> {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

test("n'ajuste pas automatiquement la vue quand l'auteur a réglé un centre par défaut (point 6, D12 vs D18)", async () => {
  fitBoundsSpy.mockClear();
  const Map = getWidget("map")!.Component;
  const data = state({
    url: "https://fs/parcs/items.json",
    records: [
      { id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 10] } },
      { id: 2, properties: {}, geometry: { type: "Point", coordinates: [3, 20] } },
    ],
  });
  render(
    withClient(
      <Map
        props={{ dataSourceId: "d", center: [7.75, 48.58] }}
        ctx={{ mode: "runtime", data } as WidgetContext}
      />,
    ),
  );
  await screen.findByTestId("mapview");
  await settleMapReadyEffects();
  expect(lastMapConfig().view.center).toEqual([7.75, 48.58]);
  expect(fitBoundsSpy).not.toHaveBeenCalled();
});

test("n'ajuste pas automatiquement la vue quand l'auteur a réglé un zoom par défaut (point 6, D12 vs D18)", async () => {
  fitBoundsSpy.mockClear();
  const Map = getWidget("map")!.Component;
  const data = state({
    url: "https://fs/parcs/items.json",
    records: [
      { id: 1, properties: {}, geometry: { type: "Point", coordinates: [1, 10] } },
      { id: 2, properties: {}, geometry: { type: "Point", coordinates: [3, 20] } },
    ],
  });
  render(
    withClient(
      <Map
        props={{ dataSourceId: "d", zoom: 11 }}
        ctx={{ mode: "runtime", data } as WidgetContext}
      />,
    ),
  );
  await screen.findByTestId("mapview");
  await settleMapReadyEffects();
  expect(lastMapConfig().view.zoom).toBe(11);
  expect(fitBoundsSpy).not.toHaveBeenCalled();
});

test("map widget carries collectionId/pkColumn from ctx.data onto the feature layer (SP-40)", async () => {
  renderWidget({
    props: { dataSourceId: "ds1" },
    ctx: {
      data: state({
        url: "https://core.test/collections/parcs/items.geojson",
        collectionId: "parcs",
        pkColumn: "id",
      }),
    },
  });
  await screen.findByTestId("mapview"); // chargé à la demande
  const layer = lastMapConfig().layers[0] as { collectionId?: string; pkColumn?: string };
  expect(layer.collectionId).toBe("parcs");
  expect(layer.pkColumn).toBe("id");
});

test("le widget carte fusionne la couche feature liée à la DataSource avec les couches additionnelles de props.layers (D13)", async () => {
  const Map = getWidget("map")!.Component;
  const ctx = {
    mode: "runtime",
    data: state({ url: "https://fs/parcs/items.json", records: [{ id: 1, properties: {} }] }),
  } as WidgetContext;
  render(
    withClient(
      <Map
        props={{
          dataSourceId: "ds-1",
          layers: [
            {
              id: "raster-1",
              title: "Ortho",
              visible: true,
              kind: "raster",
              tilesUrl: "https://x/{z}/{x}/{y}.png",
            },
          ],
        }}
        ctx={ctx}
      />,
    ),
  );
  await screen.findByTestId("mapview");
  expect(lastMapConfig().layers).toHaveLength(2);
  expect(lastMapConfig().layers[0].kind).toBe("feature");
  expect(lastMapConfig().layers[1]).toMatchObject({ id: "raster-1", kind: "raster" });
});

test("le contexte temps global filtre les couches feature de props.layers qui déclarent timeField (REV-304)", async () => {
  const Map = getWidget("map")!.Component;
  const ctx = { mode: "runtime", data: state({ url: "/ds", records: [] }) } as WidgetContext;
  render(
    withClient(
      <AnalyticsContextProvider
        initialState={{
          timeRange: { from: "2026-01-01", to: "2026-01-31" },
          extent: null,
          crossFilter: {},
        }}
      >
        <Map
          props={{
            dataSourceId: "ds-1",
            layers: [
              {
                id: "t",
                title: "T",
                visible: true,
                kind: "feature",
                url: "/f?x=1",
                timeField: "d",
              },
              { id: "n", title: "N", visible: true, kind: "feature", url: "/g" },
            ],
          }}
          ctx={ctx}
        />
      </AnalyticsContextProvider>,
    ),
  );
  await screen.findByTestId("mapview");
  const layers = lastMapConfig().layers as Array<{ id: string; url?: string }>;
  expect(layers.find((l) => l.id === "t")?.url).toBe("/f?x=1&d__gte=2026-01-01&d__lte=2026-01-31");
  expect(layers.find((l) => l.id === "n")?.url).toBe("/g");
});

// La brief de cette tâche décrivait un bouton générique "Ajouter une couche"
// suivi d'un choix de type puis d'une saisie d'URL de tuiles — ce flux
// n'existe pas dans LayerPicker.tsx (vérifié contre `LayerPicker.test.tsx` et
// `LayerPicker.tsx` eux-mêmes, piège n°3 de CLAUDE.md). Le seul chemin réel
// pour obtenir une couche `raster` est de choisir une source externe listée
// par `listLayerSources` (cf. test "emits a raster MapLayer for an external
// source" de LayerPicker.test.tsx) — repris ici tel quel, via
// `clientOverrides.listLayerSources`.
test("le PropsPanel du widget carte permet d'ajouter une couche raster via LayerPicker (D13)", async () => {
  const onChange = vi.fn();
  const listLayerSources = vi.fn().mockResolvedValue([
    {
      id: "ext-ortho",
      title: "Orthophoto (WMS)",
      service: "external",
      kind: "raster",
      tilesUrl: "https://ows.example.com/wms?...&bbox={bbox-epsg-3857}",
    },
  ]);
  renderPropsPanel({
    props: { dataSourceId: "ds-1", layers: [], zoom: 5 },
    onChange,
    dataSources: [
      { id: "ds-1", type: "features", label: "Source", datasetId: "d1", layer: "col-1" },
    ],
    clientOverrides: { listLayerSources },
  });
  await userEvent.click(await screen.findByRole("button", { name: /Orthophoto \(WMS\)/ }));
  await waitFor(() =>
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({
        layers: expect.arrayContaining([expect.objectContaining({ kind: "raster" })]),
      }),
    ),
  );
});

test("un widget avec mapItemId rend la carte référencée et superpose la source (D13)", async () => {
  const Map = getWidget("map")!.Component;
  const getMapConfig = vi.fn().mockResolvedValue({
    basemap: { style: "item-style.json" },
    view: { center: [1, 2], zoom: 7 },
    layers: [],
  });
  const client = { getMapConfig, queryDataSource: vi.fn() } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const ctx = { mode: "runtime", data: state({ url: "/ds", records: [] }) } as WidgetContext;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <Map props={{ dataSourceId: "ds", mapItemId: "m1" }} ctx={ctx} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await screen.findByTestId("mapview");
  expect(getMapConfig).toHaveBeenCalledWith("m1");
  expect(lastMapConfig().basemap.style).toBe("item-style.json");
  expect(lastMapConfig().layers.map((l) => l.id)).toEqual(["ds-ds"]);
});

test("un mapItemId illisible affiche un état explicite, pas une carte vide (D13)", async () => {
  const Map = getWidget("map")!.Component;
  const client = {
    getMapConfig: vi.fn().mockRejectedValue(new Error("404")),
    queryDataSource: vi.fn(),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <Map
          props={{ dataSourceId: "ds", mapItemId: "gone" }}
          ctx={{ mode: "runtime" } as WidgetContext}
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  expect(await screen.findByText(t("widgetMap.mapItemError"))).toBeTruthy();
  expect(screen.queryByTestId("mapview")).toBeNull();
});

test("REV-603 : une invalidation des sources (saisie, direct) date une nouvelle version pour la carte", async () => {
  const Component = getWidget("map")!.Component;
  const qc = new QueryClient();
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={{} as ItemClient}>
        <Component props={{ dataSourceId: "s1" }} ctx={{ mode: "runtime" }} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(lastDataVersion).toBe(0));
  await act(() => qc.invalidateQueries({ predicate: isSourceQuery }));
  await waitFor(() => expect(lastDataVersion).toBeGreaterThan(0));
});

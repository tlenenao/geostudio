// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { CollectionAdmin, ItemClient, PipelineNode, PipelineOpEntry } from "../../api/types";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import { PipelineNodeInspector } from "./PipelineNodeInspector";

const COLLECTIONS: CollectionAdmin[] = [
  {
    id: "villes",
    title: "Villes",
    description: "",
    tableName: "villes",
    isPublic: true,
    editable: true,
    geometryType: null,
    srid: null,
    pkColumn: "id",
    permissions: { read: true, write: true, delete: true, share: true },
    featureCount: 10,
    owner: "alice",
    attachmentFields: [],
    sensitiveFields: [],
    license: "",
    licenseUri: "",
    producer: "",
    contact: "",
    updateFrequency: "",
    lineage: "",
    language: "fr",
    version: "",
    temporalStart: null,
    temporalEnd: null,
  },
];

function renderInspector(node: PipelineNode, opEntry: PipelineOpEntry, onChange = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = { listCollections: () => Promise.resolve(COLLECTIONS) };
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineNodeInspector node={node} opEntry={opEntry} errors={[]} onChange={onChange} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return { onChange };
}

test("a collection-id format field renders a CollectionParamSelect", async () => {
  const node: PipelineNode = {
    id: "r1",
    kind: "reader",
    op: "reader.collection",
    x: 0,
    y: 0,
    params: { collectionId: "" },
  };
  const opEntry: PipelineOpEntry = {
    kind: "reader",
    paramsSchema: {
      properties: { collectionId: { type: "string", format: "collection-id" } },
      required: ["collectionId"],
    },
  };
  const { onChange } = renderInspector(node, opEntry);
  await waitFor(() => expect(screen.getByRole("option", { name: /Villes/ })).toBeInTheDocument());
  await userEvent.selectOptions(screen.getByLabelText("collectionId"), "villes");
  expect(onChange).toHaveBeenCalledWith({ collectionId: "villes" });
});

test("a secret-name format field renders a SecretParamSelect, not a plain text input", async () => {
  const node: PipelineNode = {
    id: "rc1",
    kind: "reader",
    op: "reader.connector.rest",
    x: 0,
    y: 0,
    params: { baseUrl: "https://x", secretName: "" },
  };
  const opEntry: PipelineOpEntry = {
    kind: "reader",
    paramsSchema: {
      properties: {
        baseUrl: { type: "string" },
        secretName: { type: "string", format: "secret-name" },
      },
      required: ["baseUrl"],
    },
  };
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = {
    listCollections: () => Promise.resolve(COLLECTIONS),
    listSecrets: () =>
      Promise.resolve([
        { id: "s1", name: "arcgis-key", kind: "api_key", createdAt: "", updatedAt: "" },
      ]),
  };
  const onChange = vi.fn();
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineNodeInspector node={node} opEntry={opEntry} errors={[]} onChange={onChange} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  const control = screen.getByLabelText("secretName");
  expect(control.tagName).toBe("SELECT");
  await waitFor(() =>
    expect(screen.getByRole("option", { name: "arcgis-key" })).toBeInTheDocument(),
  );
  await userEvent.selectOptions(control, "arcgis-key");
  expect(onChange).toHaveBeenLastCalledWith({ baseUrl: "https://x", secretName: "arcgis-key" });
});

test("an enum field renders a plain select with its options", () => {
  const node: PipelineNode = {
    id: "j1",
    kind: "transform",
    op: "transform.join",
    x: 0,
    y: 0,
    params: { withCollectionId: "villes", on: "code", how: "inner" },
  };
  const opEntry: PipelineOpEntry = {
    kind: "transform",
    paramsSchema: {
      properties: {
        withCollectionId: { type: "string", format: "collection-id" },
        on: { type: "string" },
        how: { type: "string", enum: ["inner", "left"] },
      },
      required: ["withCollectionId", "on"],
    },
  };
  renderInspector(node, opEntry);
  const select = screen.getByLabelText("how") as HTMLSelectElement;
  expect(Array.from(select.options).map((o) => o.value)).toEqual(["inner", "left"]);
});

test("a string field renders a text input", async () => {
  const node: PipelineNode = {
    id: "f1",
    kind: "transform",
    op: "transform.filter",
    x: 0,
    y: 0,
    params: { expr: "" },
  };
  const opEntry: PipelineOpEntry = {
    kind: "transform",
    paramsSchema: { properties: { expr: { type: "string" } }, required: ["expr"] },
  };
  const { onChange } = renderInspector(node, opEntry);
  await userEvent.type(screen.getByLabelText("expr"), "pop > 1000");
  expect(onChange).toHaveBeenLastCalledWith({ expr: "pop > 1000" });
});

test("an array-of-string field renders a comma-separated input parsed to a string array", async () => {
  const node: PipelineNode = {
    id: "a1",
    kind: "transform",
    op: "transform.aggregate",
    x: 0,
    y: 0,
    params: { groupBy: [], metrics: {} },
  };
  const opEntry: PipelineOpEntry = {
    kind: "transform",
    paramsSchema: {
      properties: {
        groupBy: { type: "array", items: { type: "string" } },
        metrics: { type: "object", additionalProperties: { type: "string" } },
      },
      required: [],
    },
  };
  const { onChange } = renderInspector(node, opEntry);
  await userEvent.type(screen.getByLabelText("groupBy"), "region, departement");
  expect(onChange).toHaveBeenLastCalledWith({ groupBy: ["region", "departement"], metrics: {} });
});

test("an object field renders a key-value editor; adding a row updates the dict", async () => {
  const node: PipelineNode = {
    id: "a1",
    kind: "transform",
    op: "transform.aggregate",
    x: 0,
    y: 0,
    params: { groupBy: [], metrics: {} },
  };
  const opEntry: PipelineOpEntry = {
    kind: "transform",
    paramsSchema: {
      properties: {
        groupBy: { type: "array", items: { type: "string" } },
        metrics: { type: "object", additionalProperties: { type: "string" } },
      },
      required: [],
    },
  };
  const { onChange } = renderInspector(node, opEntry);
  await userEvent.click(screen.getByRole("button", { name: "Ajouter metrics" }));
  await userEvent.type(screen.getByLabelText("metrics clé 1"), "total_pop");
  await userEvent.type(screen.getByLabelText("metrics valeur 1"), "sum(pop)");
  expect(onChange).toHaveBeenLastCalledWith({ groupBy: [], metrics: { total_pop: "sum(pop)" } });
});

test("a field with a description renders it as helper text under the control", () => {
  const node: PipelineNode = {
    id: "w1",
    kind: "writer",
    op: "writer.collection",
    x: 0,
    y: 0,
    params: { collectionId: "villes", mode: "append" },
  };
  const opEntry: PipelineOpEntry = {
    kind: "writer",
    paramsSchema: {
      properties: {
        collectionId: { type: "string", format: "collection-id" },
        mode: {
          type: "string",
          enum: ["append", "replace"],
          description:
            '"replace" supprime TOUTES les données existantes de la collection cible avant d\'écrire.',
        },
      },
      required: ["collectionId"],
    },
  };
  renderInspector(node, opEntry);
  expect(
    screen.getByText(
      '"replace" supprime TOUTES les données existantes de la collection cible avant d\'écrire.',
    ),
  ).toBeInTheDocument();
});

test("a field without a description renders no helper text", () => {
  const node: PipelineNode = {
    id: "f1",
    kind: "transform",
    op: "transform.filter",
    x: 0,
    y: 0,
    params: { expr: "" },
  };
  const opEntry: PipelineOpEntry = {
    kind: "transform",
    paramsSchema: { properties: { expr: { type: "string" } }, required: ["expr"] },
  };
  renderInspector(node, opEntry);
  // Aucun <p> superflu (pas de texte d'aide vide) quand le champ ne porte
  // pas de description — seuls les <p role="alert"> d'erreurs en portent,
  // absents ici (errors=[]).
  expect(document.body.querySelectorAll("p")).toHaveLength(0);
});

test("passed-in errors render as alerts", () => {
  const node: PipelineNode = {
    id: "r1",
    kind: "reader",
    op: "reader.collection",
    x: 0,
    y: 0,
    params: {},
  };
  const opEntry: PipelineOpEntry = {
    kind: "reader",
    paramsSchema: {
      properties: { collectionId: { type: "string", format: "collection-id" } },
      required: ["collectionId"],
    },
  };
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = { listCollections: () => Promise.resolve([]) };
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineNodeInspector
          node={node}
          opEntry={opEntry}
          errors={["collectionId est requis."]}
          onChange={vi.fn()}
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  expect(screen.getByRole("alert")).toHaveTextContent("collectionId est requis.");
});

test("groups fields into Paramètres requis and Paramètres optionnels sections", () => {
  const node: PipelineNode = {
    id: "n1",
    kind: "reader",
    op: "reader.collection",
    x: 0,
    y: 0,
    params: {},
  };
  const opEntry: PipelineOpEntry = {
    kind: "reader",
    paramsSchema: {
      properties: {
        collectionId: { type: "string" },
        limit: { type: "number" },
      },
      required: ["collectionId"],
    },
  };
  renderInspector(node, opEntry);
  const requiredHeading = screen.getByText("Paramètres requis");
  const optionalHeading = screen.getByText("Paramètres optionnels");
  expect(requiredHeading.compareDocumentPosition(screen.getByLabelText("collectionId"))).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
  expect(optionalHeading.compareDocumentPosition(screen.getByLabelText("limit"))).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
});

test("omits the optional section heading when every field is required", () => {
  const node: PipelineNode = {
    id: "n1",
    kind: "reader",
    op: "reader.collection",
    x: 0,
    y: 0,
    params: {},
  };
  const opEntry: PipelineOpEntry = {
    kind: "reader",
    paramsSchema: {
      properties: { collectionId: { type: "string" } },
      required: ["collectionId"],
    },
  };
  renderInspector(node, opEntry);
  expect(screen.queryByText("Paramètres optionnels")).not.toBeInTheDocument();
});

test("a field-specific error renders under its own control, not only in the bottom list", () => {
  render(
    <PipelineNodeInspector
      node={{
        id: "n1",
        kind: "reader",
        op: "reader.collection",
        x: 0,
        y: 0,
        params: {},
        title: "R",
      }}
      opEntry={{
        kind: "reader",
        paramsSchema: {
          properties: { collectionId: { type: "string" } },
          required: ["collectionId"],
        },
      }}
      errors={["collectionId est requis."]}
      onChange={vi.fn()}
    />,
  );
  const field = screen.getByLabelText("collectionId").closest("div")!;
  expect(within(field).getByText("collectionId est requis.")).toBeInTheDocument();
});

test("an unmatched, node-level error still renders in the bottom fallback list", () => {
  render(
    <PipelineNodeInspector
      node={{
        id: "n1",
        kind: "transform",
        op: "transform.join",
        x: 0,
        y: 0,
        params: {},
        title: "J",
      }}
      opEntry={{ kind: "transform", paramsSchema: { properties: {} }, acceptsSecondaryInput: true }}
      errors={["transform.join : requiert une arête primaire entrante."]}
      onChange={vi.fn()}
    />,
  );
  expect(
    screen.getByText("transform.join : requiert une arête primaire entrante."),
  ).toBeInTheDocument();
});

// j06b-015 : sans valeur enregistrée ni défaut, le select montre une option vide
// (jamais la 1re option comme si elle était posée).
test("an enum field without a stored value or default shows an empty option selected", () => {
  const node: PipelineNode = {
    id: "w1",
    kind: "writer",
    op: "writer.export",
    x: 0,
    y: 0,
    params: {},
  };
  const opEntry: PipelineOpEntry = {
    kind: "writer",
    paramsSchema: {
      properties: { format: { type: "string", enum: ["csv", "geojson"] } },
      required: ["format"],
    },
  };
  renderInspector(node, opEntry);
  const select = screen.getByLabelText("format") as HTMLSelectElement;
  expect(select.value).toBe("");
  expect(Array.from(select.options).map((o) => o.value)).toEqual(["", "csv", "geojson"]);
});

// REV-325
const jsonEntry: PipelineOpEntry = {
  kind: "transform",
  paramsSchema: {
    properties: {
      multipartFields: { type: "array", items: {} },
      paginatorConfig: { type: "object", additionalProperties: true },
    },
    required: [],
  },
};
const jsonNode: PipelineNode = {
  id: "h1",
  kind: "transform",
  op: "transform.httpCall",
  x: 0,
  y: 0,
  params: { multipartFields: [], paginatorConfig: {} },
};

test("multipartFields et paginatorConfig sont édités en JSON, entiers conservés", () => {
  const { onChange } = renderInspector(jsonNode, jsonEntry);
  const cfg = screen.getByLabelText("paginatorConfig");
  fireEvent.change(cfg, { target: { value: '{"limit": 50}' } });
  fireEvent.blur(cfg);
  expect(onChange).toHaveBeenLastCalledWith({
    multipartFields: [],
    paginatorConfig: { limit: 50 },
  });
  const mp = screen.getByLabelText("multipartFields");
  fireEvent.change(mp, { target: { value: '[{"name":"f","valueExpr":"id"}]' } });
  fireEvent.blur(mp);
  expect(onChange).toHaveBeenLastCalledWith({
    multipartFields: [{ name: "f", valueExpr: "id" }],
    paginatorConfig: { limit: 50 },
  });
});

test("un JSON invalide ou de mauvaise forme affiche une erreur sans rien propager", () => {
  const { onChange } = renderInspector(jsonNode, jsonEntry);
  const mp = screen.getByLabelText("multipartFields");
  fireEvent.change(mp, { target: { value: "{}" } });
  fireEvent.blur(mp);
  expect(screen.getByRole("alert")).toHaveTextContent("un tableau est attendu");
  expect(onChange).not.toHaveBeenCalled();
});

const BUFFER_ENTRY: PipelineOpEntry = {
  kind: "transform",
  paramsSchema: {
    properties: {
      distance: { type: "number" },
      keyColumns: { type: "array", items: { type: "string" } },
    },
  },
};

function bufferNode(params: Record<string, unknown>): PipelineNode {
  return { id: "t1", kind: "transform", op: "transform.buffer", x: 0, y: 0, params };
}

test("clearing a numeric field removes the param instead of writing 0 (AUD-087)", () => {
  const { onChange } = renderInspector(bufferNode({ distance: 10 }), BUFFER_ENTRY);
  fireEvent.change(screen.getByLabelText("distance"), { target: { value: "" } });
  const last = onChange.mock.lastCall![0] as Record<string, unknown>;
  expect("distance" in last).toBe(false);
});

test("list fields follow params changed from outside (undo, AUD-087)", () => {
  const qc = new QueryClient();
  const client: Partial<ItemClient> = { listCollections: () => Promise.resolve(COLLECTIONS) };
  const tree = (params: Record<string, unknown>) => (
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineNodeInspector
          node={bufferNode(params)}
          opEntry={BUFFER_ENTRY}
          errors={[]}
          onChange={vi.fn()}
        />
      </ItemClientProvider>
    </QueryClientProvider>
  );
  const { rerender } = render(tree({ keyColumns: ["a"] }));
  expect(screen.getByLabelText("keyColumns")).toHaveValue("a");
  rerender(tree({ keyColumns: ["b", "c"] }));
  expect(screen.getByLabelText("keyColumns")).toHaveValue("b, c");
});

test("shows the op's execution limits from the catalogue", () => {
  const node: PipelineNode = {
    id: "c1",
    kind: "transform",
    op: "transform.chop",
    x: 0,
    y: 0,
    params: {},
  };
  const opEntry: PipelineOpEntry = {
    kind: "transform",
    paramsSchema: { properties: {} },
    limits: { maxFeatures: 20000, timeoutSeconds: 60 },
  };
  renderInspector(node, opEntry);
  expect(
    screen.getByText(/Limites d'exécution : entités max\. 20\s000 · secondes max\. 60/u),
  ).toBeInTheDocument();
});

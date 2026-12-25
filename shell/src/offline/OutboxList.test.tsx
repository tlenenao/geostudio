// SPDX-License-Identifier: Apache-2.0
import "fake-indexeddb/auto";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { DB_NAME, closeDb, type OutboxEntry } from "./db";
import { enqueue, listEntries } from "./outbox";
import { OutboxList } from "./OutboxList";
import { SyncStatusPill } from "./SyncStatusPill";
import { OutboxContext, useOutboxEngine } from "./useOutbox";
import type { SyncTransport } from "./sync";

const OWNER = "t1:alice";
let transport: SyncTransport;

function Harness({ onEdit }: { onEdit?: (e: OutboxEntry) => void }) {
  const api = useOutboxEngine(OWNER, transport);
  return (
    <OutboxContext.Provider value={api}>
      <SyncStatusPill />
      {api && <OutboxList api={api} onEdit={onEdit ?? (() => {})} />}
    </OutboxContext.Provider>
  );
}

beforeEach(async () => {
  await closeDb();
  await new Promise<void>((res) => {
    const r = indexedDB.deleteDatabase(DB_NAME);
    r.onsuccess = () => res();
  });
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(false); // pas de synchro automatique
  transport = { mode: "separate", create: vi.fn(async () => ({ fid: "1" })), uploadBlob: vi.fn() };
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

let qc: QueryClient;
const renderList = (ui: ReactElement) => {
  qc = new QueryClient();
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
};

const add = (n: number) =>
  enqueue(OWNER, {
    opId: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    collectionId: "c",
    payload: { properties: { n }, geometry: null },
  });

test("la pastille annonce le nombre de saisies en attente (aria-live) et la liste montre leur état", async () => {
  await add(1);
  await add(2);
  renderList(<Harness />);
  const pill = await screen.findByRole("button", { name: /2 saisies à envoyer/ });
  expect(pill.closest("[aria-live]")).toHaveAttribute("aria-live", "polite");
  expect(screen.getAllByText("En attente d'envoi")).toHaveLength(2);
});

test("abandon : confirmation puis suppression de la saisie", async () => {
  const e = await add(1);
  renderList(<Harness />);
  await userEvent.click(await screen.findByRole("button", { name: "Abandonner" }));
  await userEvent.click(await screen.findByRole("button", { name: "Abandonner", hidden: false }));
  await waitFor(async () => expect(await listEntries(OWNER)).toEqual([]));
  expect(e.opId).toBeTruthy();
});

test("effacer les données locales : confirmation puis suppression de toutes les saisies listées et de leurs fichiers (ADR 0038 option 3)", async () => {
  await add(1);
  await add(2);
  renderList(<Harness />);
  await userEvent.click(await screen.findByRole("button", { name: "Effacer les données locales" }));
  const dialog = await screen.findByRole("alertdialog", {
    name: "Effacer les saisies de cet appareil ?",
  });
  expect(dialog).toHaveTextContent(/ne seront jamais envoyées/);
  await userEvent.click(screen.getByRole("button", { name: "Effacer" }));
  await waitFor(async () => expect(await listEntries(OWNER)).toEqual([]));
});

test("conflit : détails d'erreur, export JSON et modification proposés", async () => {
  const e = await add(1);
  const { updateEntry } = await import("./outbox");
  await updateEntry(OWNER, e.opId, {
    state: "conflict",
    lastError: "invalid",
    lastDetail: "boom",
    fieldErrors: [{ field: "nom", code: "required", message: "obligatoire" }],
  });
  const onEdit = vi.fn();
  renderList(<Harness onEdit={onEdit} />);
  expect(await screen.findByText("À corriger")).toBeInTheDocument();
  expect(screen.getByText("nom : obligatoire")).toBeInTheDocument();
  expect(screen.getByText("Détails de l'erreur")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Exporter en JSON" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Modifier" }));
  expect(onEdit).toHaveBeenCalledWith(expect.objectContaining({ opId: e.opId }));
});

test("retour du réseau : les données déjà lues sont périmées une fois la saisie envoyée", async () => {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
  renderList(<Harness />);
  qc.setQueryData(["datasource", "s1"], []);
  qc.setQueryData(["me"], {});
  await add(1);
  window.dispatchEvent(new Event("online"));
  await waitFor(() => expect(transport.create).toHaveBeenCalled());
  await waitFor(() => expect(qc.getQueryState(["datasource", "s1"])?.isInvalidated).toBe(true));
  expect(qc.getQueryState(["me"])?.isInvalidated).toBe(false);
});

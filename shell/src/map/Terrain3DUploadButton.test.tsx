// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { http, HttpResponse } from "msw";
import { expect, test, vi } from "vitest";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { Terrain3DUploadButton } from "./Terrain3DUploadButton";

const CORE_URL = "https://core.test";

function Harness({ children }: { children: ReactNode }) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: CORE_URL, getToken: () => "tok" });
  return (
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>{children}</ItemClientProvider>
    </QueryClientProvider>
  );
}

function renderButton(onUploaded: () => void) {
  return render(
    <Harness>
      <Terrain3DUploadButton onUploaded={onUploaded} pollIntervalMs={0} />
    </Harness>,
  );
}

test("uploads a DEM and calls onUploaded once the conversion job is done", async () => {
  server.use(
    http.post(`${CORE_URL}/v1/terrain3d/uploads/presign`, () =>
      HttpResponse.json({ uploadUrl: `${CORE_URL}/fake-s3-put`, key: "tenant/x/dem.tif" }),
    ),
    http.put(`${CORE_URL}/fake-s3-put`, () => new HttpResponse(null, { status: 200 })),
    http.post(`${CORE_URL}/v1/terrain3d/uploads`, () =>
      HttpResponse.json({ jobId: "job-1" }, { status: 201 }),
    ),
    http.get(`${CORE_URL}/v1/terrain3d/uploads/job-1`, () =>
      HttpResponse.json({ status: "done", errorMessage: null, itemId: "t-1" }),
    ),
  );
  const onUploaded = vi.fn();
  renderButton(onUploaded);

  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  const file = new File([new Uint8Array(16)], "dem.tif", { type: "application/octet-stream" });
  await userEvent.upload(screen.getByLabelText(/fichier dem/i), file);
  await userEvent.type(screen.getByLabelText(/titre/i), "Relief du massif");
  await userEvent.click(screen.getByRole("button", { name: /importer/i }));

  await waitFor(() => expect(onUploaded).toHaveBeenCalledWith("t-1"));
});

test("shows the conversion error message and does not call onUploaded", async () => {
  server.use(
    http.post(`${CORE_URL}/v1/terrain3d/uploads/presign`, () =>
      HttpResponse.json({ uploadUrl: `${CORE_URL}/fake-s3-put`, key: "tenant/x/dem.tif" }),
    ),
    http.put(`${CORE_URL}/fake-s3-put`, () => new HttpResponse(null, { status: 200 })),
    http.post(`${CORE_URL}/v1/terrain3d/uploads`, () =>
      HttpResponse.json({ jobId: "job-1" }, { status: 201 }),
    ),
    http.get(`${CORE_URL}/v1/terrain3d/uploads/job-1`, () =>
      HttpResponse.json({ status: "error", errorMessage: "GeoTIFF illisible", itemId: null }),
    ),
  );
  const onUploaded = vi.fn();
  renderButton(onUploaded);

  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  const file = new File([new Uint8Array(16)], "dem.tif", { type: "application/octet-stream" });
  await userEvent.upload(screen.getByLabelText(/fichier dem/i), file);
  await userEvent.type(screen.getByLabelText(/titre/i), "Relief");
  await userEvent.click(screen.getByRole("button", { name: /importer/i }));

  await screen.findByText("GeoTIFF illisible");
  expect(onUploaded).not.toHaveBeenCalled();
});

test("désactive Annuler pendant un envoi en cours (plus d'Escape/backdrop à gérer — panneau en ligne)", async () => {
  server.use(
    http.post(`${CORE_URL}/v1/terrain3d/uploads/presign`, () =>
      HttpResponse.json({ uploadUrl: `${CORE_URL}/fake-s3-put`, key: "tenant/x/dem.tif" }),
    ),
    http.put(`${CORE_URL}/fake-s3-put`, () => new Promise(() => {})), // never resolves: stays "uploading"
  );
  renderButton(vi.fn());

  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  const file = new File([new Uint8Array(16)], "dem.tif", { type: "application/octet-stream" });
  await userEvent.upload(screen.getByLabelText(/fichier dem/i), file);
  await userEvent.type(screen.getByLabelText(/titre/i), "Relief");
  await userEvent.click(screen.getByRole("button", { name: /importer/i }));

  await waitFor(() => expect(screen.getByRole("button", { name: /annuler/i })).toBeDisabled());
});

test("presigns on the terrain3d route with the file's real content type", async () => {
  // C2/C3 (revue finale) : la route générique /uploads/presign signe dans le
  // bucket d'ingestion, que le worker de conversion ne lit jamais ; et un
  // Content-Type signé en dur ne correspond pas à celui que fetch(PUT, body:
  // File) enverra (File.type), ce qui fait échouer S3 en 403
  // SignatureDoesNotMatch.
  let presignBody: unknown = null;
  server.use(
    http.post(`${CORE_URL}/v1/terrain3d/uploads/presign`, async ({ request }) => {
      presignBody = await request.json();
      return HttpResponse.json({ uploadUrl: `${CORE_URL}/fake-s3-put`, key: "tenant/x/dem.tif" });
    }),
    http.put(`${CORE_URL}/fake-s3-put`, () => new HttpResponse(null, { status: 200 })),
    http.post(`${CORE_URL}/v1/terrain3d/uploads`, () =>
      HttpResponse.json({ jobId: "job-1" }, { status: 201 }),
    ),
    http.get(`${CORE_URL}/v1/terrain3d/uploads/job-1`, () =>
      HttpResponse.json({ status: "done", errorMessage: null, itemId: "t-1" }),
    ),
  );
  const onUploaded = vi.fn();
  renderButton(onUploaded);

  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  const file = new File([new Uint8Array(16)], "dem.tif", { type: "image/tiff" });
  await userEvent.upload(screen.getByLabelText(/fichier dem/i), file);
  await userEvent.type(screen.getByLabelText(/titre/i), "Relief");
  await userEvent.click(screen.getByRole("button", { name: /importer/i }));

  await waitFor(() => expect(onUploaded).toHaveBeenCalledWith("t-1"));
  expect(presignBody).toEqual({ filename: "dem.tif", contentType: "image/tiff", size: 16 });
});

test('le déclencheur "Nouveau DEM" ne masque pas un envoi/une conversion en cours (submit()/poll() tourneraient en arrière-plan sans rien pour le refléter)', async () => {
  server.use(
    http.post(`${CORE_URL}/v1/terrain3d/uploads/presign`, () =>
      HttpResponse.json({ uploadUrl: `${CORE_URL}/fake-s3-put`, key: "tenant/x/dem.tif" }),
    ),
    http.put(`${CORE_URL}/fake-s3-put`, () => new Promise(() => {})), // never resolves: stays "uploading"
  );
  renderButton(vi.fn());

  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  const file = new File([new Uint8Array(16)], "dem.tif", { type: "application/octet-stream" });
  await userEvent.upload(screen.getByLabelText(/fichier dem/i), file);
  await userEvent.type(screen.getByLabelText(/titre/i), "Relief");
  await userEvent.click(screen.getByRole("button", { name: /importer/i }));

  await waitFor(() => expect(screen.getByRole("button", { name: /annuler/i })).toBeDisabled());

  // Clicking the trigger again while busy must not hide the in-flight panel.
  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  expect(screen.getByLabelText(/fichier dem/i)).toBeInTheDocument();
});

test('le déclencheur "Nouveau DEM" réinitialise le formulaire à la fermeture, comme le bouton Annuler', async () => {
  renderButton(vi.fn());

  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  await userEvent.type(screen.getByLabelText(/titre/i), "Brouillon");
  // Close via the trigger (not busy) — must reset state exactly like close().
  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  // Reopen: the form must not show the previous draft.
  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  expect(screen.getByLabelText(/titre/i)).toHaveValue("");
});

test("le formulaire n'est jamais une fenêtre modale (pas de role=dialog)", async () => {
  renderButton(vi.fn());
  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  expect(await screen.findByLabelText(/fichier dem/i)).toBeInTheDocument();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("does not poll again or update state after the component is unmounted mid-conversion", async () => {
  let pollCalls = 0;
  let release = () => {};
  const held = new Promise<void>((r) => (release = r));
  server.use(
    http.post(`${CORE_URL}/v1/terrain3d/uploads/presign`, () =>
      HttpResponse.json({ uploadUrl: `${CORE_URL}/fake-s3-put`, key: "tenant/x/dem.tif" }),
    ),
    http.put(`${CORE_URL}/fake-s3-put`, () => new HttpResponse(null, { status: 200 })),
    http.post(`${CORE_URL}/v1/terrain3d/uploads`, () =>
      HttpResponse.json({ jobId: "job-1" }, { status: 201 }),
    ),
    http.get(`${CORE_URL}/v1/terrain3d/uploads/job-1`, async () => {
      pollCalls += 1;
      await held; // la réponse arrive après le démontage : pas de course avec la relecture suivante
      return HttpResponse.json({ status: "converting", errorMessage: null, itemId: null });
    }),
  );
  const onUploaded = vi.fn();
  const { unmount } = render(
    <Harness>
      <Terrain3DUploadButton onUploaded={onUploaded} pollIntervalMs={0} />
    </Harness>,
  );

  await userEvent.click(screen.getByRole("button", { name: /nouveau dem/i }));
  const file = new File([new Uint8Array(16)], "dem.tif", { type: "application/octet-stream" });
  await userEvent.upload(screen.getByLabelText(/fichier dem/i), file);
  await userEvent.type(screen.getByLabelText(/titre/i), "Relief");
  await userEvent.click(screen.getByRole("button", { name: /importer/i }));

  await waitFor(() => expect(pollCalls).toBe(1));
  const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  unmount();
  release();
  await new Promise((r) => setTimeout(r, 500));
  expect(pollCalls).toBe(1);
  expect(onUploaded).not.toHaveBeenCalled();
  expect(errorSpy).not.toHaveBeenCalled();
  errorSpy.mockRestore();
});

// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState } from "react";
import { useItemClient } from "../api/hooks";
import { Button } from "../ui/kit/Button";
import { usePanelTrigger } from "../ui/kit/usePanelTrigger";
import { Input } from "../ui/kit/Input";
import { Panel } from "../ui/kit/Panel";
import { t } from "../i18n";
import "../i18n/domains/map";
import { FileInput } from "../ui/kit/FileInput";

const DEFAULT_POLL_INTERVAL_MS = 1500;
// Un job de conversion qui n'atteint jamais un état terminal ne doit pas
// laisser le panneau définitivement infermable — même garde-fou que
// Tileset3DUploadButton (design tileset3d hosting, leçon Task 12/I3).
const POLL_TIMEOUT_MS = 5 * 60 * 1000;

type Phase = "form" | "uploading" | "converting" | "error";

// pollIntervalMs is injectable for tests only (this file's suite is
// MSW-based with real timers, where fake timers would fight userEvent's
// own scheduler) — mirrors Tileset3DUploadButton's pollTimeoutMs param.
export function ConvertedUploadButton({
  onUploaded,
  pollIntervalMs = DEFAULT_POLL_INTERVAL_MS,
  i18nPrefix,
  accept,
  presign,
  create,
  getJob,
}: {
  onUploaded: (itemId: string) => void;
  pollIntervalMs?: number;
  i18nPrefix: "rasterUpload" | "terrain3dUpload";
  accept: string;
  presign: (
    name: string,
    type: string,
    size: number,
  ) => Promise<{ uploadUrl: string; key: string }>;
  create: (b: { key: string; filename: string; title: string }) => Promise<{ jobId: string }>;
  getJob: (id: string) => Promise<{
    status: string;
    itemId?: string | null;
    errorMessage?: string | null;
  }>;
}) {
  // Clés dynamiques : même jeu de suffixes dans les deux préfixes i18n.
  const tp = (k: string) => t(`${i18nPrefix}.${k}` as "rasterUpload.newButton");
  const [open, setOpen] = useState(false);
  const panel = usePanelTrigger(open);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [phase, setPhase] = useState<Phase>("form");
  const [error, setError] = useState("");
  const client = useItemClient();
  const mountedRef = useRef(true);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      mountedRef.current = false;
      if (timerRef.current) clearTimeout(timerRef.current);
    },
    [],
  );

  function close() {
    setOpen(false);
    setFile(null);
    setTitle("");
    setPhase("form");
    setError("");
  }

  async function poll(jobId: string) {
    const deadline = Date.now() + POLL_TIMEOUT_MS;
    for (;;) {
      if (!mountedRef.current) return;
      const job = await getJob(jobId);
      if (!mountedRef.current) return;
      if (job.status === "done" && job.itemId) {
        onUploaded(job.itemId);
        close();
        return;
      }
      if (job.status === "error") {
        setPhase("error");
        setError(job.errorMessage ?? tp("conversionErrorFallback"));
        return;
      }
      if (Date.now() >= deadline) {
        setPhase("error");
        setError(tp("timeoutError"));
        return;
      }
      await new Promise<void>((resolve) => {
        timerRef.current = setTimeout(resolve, pollIntervalMs);
      });
      if (!mountedRef.current) return;
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file || !title.trim()) return;
    setPhase("uploading");
    setError("");
    try {
      // Route dédiée (jamais presignUpload générique) : elle signe dans le
      // bucket raster, le seul que le worker de conversion lit. Le type
      // est celui que le navigateur enverra réellement — fetch(PUT, body:
      // File) envoie File.type, et un type signé différent fait échouer S3
      // en 403 SignatureDoesNotMatch (même traitement qu'ImportFileButton).
      const { uploadUrl, key } = await presign(
        file.name,
        file.type || "application/octet-stream",
        file.size,
      );
      await client.uploadToPresignedUrl(uploadUrl, file);
      setPhase("converting");
      const { jobId } = await create({
        key,
        filename: file.name,
        title: title.trim(),
      });
      await poll(jobId);
    } catch (e) {
      setPhase("error");
      setError(e instanceof Error ? e.message : tp("uploadErrorFallback"));
    }
  }

  const busy = phase === "uploading" || phase === "converting";

  // Le déclencheur ouvre/ferme le même panneau que le bouton Annuler, avec
  // les mêmes garanties (finding I1, revue finale SP-30c) : désactivé
  // pendant l'envoi/la conversion (sinon un clic masquerait le panneau
  // pendant que submit()/poll() tournent encore en arrière-plan, sans rien
  // pour refléter leur succès ou leur échec) et, à la fermeture, réinitialise
  // intégralement l'état (comme close()) plutôt qu'un simple setOpen(false)
  // qui laisserait une erreur ou un brouillon périmés visibles à la
  // réouverture.
  function toggle() {
    if (busy) return;
    if (open) {
      close();
    } else {
      setOpen(true);
    }
  }

  // Panneau en ligne, pas une fenêtre modale (spec §2.1) : plus d'Escape ni
  // de backdrop à intercepter. Le bouton Annuler ferme lui aussi, et reste
  // désactivé pendant l'envoi/la conversion — fermer laisserait submit()/
  // poll() tourner en arrière-plan sans rien pour le refléter.
  return (
    <div className="flex flex-col gap-2">
      <Button
        size="sm"
        variant="outline"
        className="w-fit"
        onClick={toggle}
        disabled={busy}
        {...panel.triggerProps}
      >
        {tp("newButton")}
      </Button>
      {open && (
        <Panel className="flex flex-col gap-3" {...panel.panelProps}>
          <h4 className="text-sm font-semibold text-ink">{tp("newButton")}</h4>
          <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-3">
            <label className="flex flex-col gap-1 text-sm text-ink">
              {tp("fileLabel")}
              <FileInput accept={accept} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </label>
            <label className="flex flex-col gap-1 text-sm text-ink">
              {tp("titleLabel")}
              <Input value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            {phase === "uploading" && <p className="text-sm text-ink-2">{tp("uploadingStatus")}</p>}
            {phase === "converting" && (
              <p className="text-sm text-ink-2">{tp("convertingStatus")}</p>
            )}
            {phase === "error" && (
              <p role="alert" className="text-sm text-danger">
                {error}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={close} disabled={busy}>
                {tp("cancelButton")}
              </Button>
              <Button type="submit" size="sm" disabled={busy || !file || !title.trim()}>
                {busy ? tp("busyButton") : tp("submitButton")}
              </Button>
            </div>
          </form>
        </Panel>
      )}
    </div>
  );
}

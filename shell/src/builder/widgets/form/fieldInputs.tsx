// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient } from "../../../api/ItemClientProvider";
import type { AttachmentKind } from "../../../api/types";
import { compressImage } from "../../../offline/compressImage";
import { t } from "../../../i18n";
import { ConfirmDialog } from "../../../ui/kit/ConfirmDialog";
import { mediaAttrs, type FormField } from "./formLogic";
import { Input } from "../../../ui/kit/Input";
import { NativeSelect } from "../../../ui/kit/NativeSelect";
import { Checkbox } from "../../../ui/kit/Checkbox";
import { FileInput } from "../../../ui/kit/FileInput";

export type Client = ReturnType<typeof useItemClient>;

export async function uploadAttachment(
  client: Client,
  collectionId: string,
  fid: string,
  fieldKey: string,
  file: File,
) {
  const contentType = file.type || "application/octet-stream";
  const { uploadUrl, key } = await client.presignAttachmentUpload(collectionId, fid, {
    fieldKey,
    filename: file.name,
    contentType,
    size: file.size,
  });
  const res = await fetch(uploadUrl, {
    method: "PUT",
    body: file,
    headers: { "Content-Type": contentType },
  });
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
  await client.confirmAttachmentUpload(collectionId, fid, {
    key,
    fieldKey,
    filename: file.name,
    contentType,
  });
}

export const fieldInputCls = "h-9 rounded-md border border-rule px-2 text-sm";

export function AttachmentFieldInput({
  collectionId,
  fid,
  fieldKey,
  client,
  labelledBy,
  queued,
  onQueue,
  kind,
}: {
  kind?: AttachmentKind;
  collectionId: string;
  fid: string | null;
  fieldKey: string;
  client: ReturnType<typeof useItemClient>;
  labelledBy: string;
  // ARC-27 (mode mobile) : sur une nouvelle saisie, le fichier est gardé puis envoyé après
  // l'enregistrement, au lieu d'exiger d'enregistrer d'abord.
  queued?: File | null;
  onQueue?: (file: File | null) => void;
}) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["attachments", collectionId, fid, fieldKey],
    queryFn: () => client.listAttachments(collectionId, fid!, fieldKey),
    enabled: fid !== null,
  });
  const [fileStatus, setFileStatus] = useState<Record<string, "uploading" | "done" | "error">>({});
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);

  async function handleFiles(files: FileList | null) {
    if (!files || fid === null) return;
    for (const original of Array.from(files)) {
      const file = kind === "image" ? await compressImage(original) : original;
      setFileStatus((s) => ({ ...s, [file.name]: "uploading" }));
      try {
        await uploadAttachment(client, collectionId, fid, fieldKey, file);
        setFileStatus((s) => ({ ...s, [file.name]: "done" }));
      } catch (err) {
        console.error("AttachmentFieldInput: upload failed", err);
        setFileStatus((s) => ({ ...s, [file.name]: "error" }));
      }
    }
    void queryClient.invalidateQueries({
      queryKey: ["attachments", collectionId, fid, fieldKey],
    });
  }

  async function handleDelete(attachmentId: string) {
    if (fid === null) return;
    await client.deleteAttachment(collectionId, fid, attachmentId);
    void queryClient.invalidateQueries({ queryKey: ["attachments", collectionId, fid, fieldKey] });
  }

  async function handleDownload(attachmentId: string) {
    if (fid === null) return;
    const { blob, filename } = await client.downloadAttachment(collectionId, fid, attachmentId);
    const url = URL.createObjectURL(blob);
    const el = document.createElement("a");
    el.href = url;
    el.download = filename;
    el.click();
    URL.revokeObjectURL(url);
  }

  // Photo en file d'attente (aussi après un envoi échoué, saisie déjà créée) : on garde le champ.
  if (onQueue && (fid === null || queued)) {
    return (
      <div className="flex flex-col gap-1">
        <FileInput
          {...mediaAttrs(kind ?? "image")}
          aria-labelledby={labelledBy}
          onChange={(e) => {
            const picked = e.target.files?.[0] ?? null;
            // L8 : une photo est réduite dès le choix (file d'attente, quota, zone à faible débit).
            if (picked && (kind ?? "image") === "image") void compressImage(picked).then(onQueue);
            else onQueue(picked);
          }}
        />
        {queued && (
          <p className="text-xs text-ink-2">
            {t("widgetForm.photoReady", { filename: queued.name })}
          </p>
        )}
      </div>
    );
  }
  if (fid === null) {
    return <p className="text-xs text-ink-3">{t("widgetForm.attachmentsSaveFirst")}</p>;
  }

  return (
    <div className="flex flex-col gap-1">
      <ul className="flex flex-col gap-1" aria-labelledby={labelledBy}>
        {(query.data ?? []).map((a) => (
          <li key={a.id} className="flex items-center gap-2 text-xs">
            <button
              type="button"
              aria-label={a.filename}
              onClick={() => void handleDownload(a.id)}
              className="flex-1 truncate bg-transparent p-0 text-left underline"
            >
              {a.filename}
            </button>
            <button
              type="button"
              aria-label={t("widgetForm.deleteAttachmentAria", { filename: a.filename })}
              className="text-danger underline"
              onClick={() => setPendingDeleteId(a.id)}
            >
              {t("widgetForm.delete")}
            </button>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={pendingDeleteId !== null}
        title={t("widgetForm.confirmDeleteAttachmentTitle")}
        message={t("widgetForm.confirmDeleteAttachment", {
          filename: (query.data ?? []).find((a) => a.id === pendingDeleteId)?.filename ?? "",
        })}
        confirmLabel={t("widgetForm.delete")}
        onCancel={() => setPendingDeleteId(null)}
        onConfirm={() => {
          const id = pendingDeleteId;
          setPendingDeleteId(null);
          if (id !== null) void handleDelete(id);
        }}
      />
      <FileInput
        multiple
        {...(kind ? { accept: mediaAttrs(kind).accept } : {})}
        aria-label={t("widgetForm.addFilesAria")}
        disabled={Object.values(fileStatus).some((s) => s === "uploading")}
        onChange={(e) => void handleFiles(e.target.files)}
      />
      {Object.entries(fileStatus)
        .filter(([, status]) => status !== "done")
        .map(([filename, status]) => (
          <p key={filename} className="text-xs text-ink-2">
            {status === "uploading"
              ? t("widgetForm.attachmentUploading", { filename })
              : t("widgetForm.attachmentError", { filename })}
          </p>
        ))}
    </div>
  );
}

// L8 : `select_multiple` — cases à cocher dans un groupe nommé par le libellé du champ.
export function MultiChoiceInput({
  field,
  value,
  onChange,
  onBlur,
  error,
}: {
  field: FormField;
  value: unknown;
  onChange: (v: unknown) => void;
  onBlur: () => void;
  error: string | null;
}) {
  const picked = Array.isArray(value) ? (value as (string | number)[]) : [];
  return (
    <div
      id={`field-${field.name}`}
      role="group"
      aria-labelledby={`field-${field.name}-label`}
      {...(error ? { "aria-invalid": "true" as const } : {})}
      {...(field.required ? { "aria-required": "true" as const } : {})}
      tabIndex={-1}
      className="flex flex-col gap-1"
    >
      {(field.options ?? []).map((o) => (
        <label key={String(o.value)} className="flex items-center gap-2">
          <Checkbox
            checked={picked.some((p) => String(p) === String(o.value))}
            onCheckedChange={(checked) =>
              onChange(
                checked
                  ? [...picked, o.value]
                  : picked.filter((p) => String(p) !== String(o.value)),
              )
            }
            onBlur={onBlur}
          />
          {o.label}
        </label>
      ))}
    </div>
  );
}

export function FieldInput({
  field,
  value,
  onChange,
  onBlur,
  error,
}: {
  field: FormField;
  value: unknown;
  onChange: (v: unknown) => void;
  onBlur: () => void;
  error: string | null;
}) {
  const fieldId = `field-${field.name}`;
  const errorId = `field-${field.name}-error`;
  const errorProps = error ? { "aria-invalid": "true" as const, "aria-describedby": errorId } : {};
  // D32 : `aria-required` seul (jamais l'attribut natif `required`) —
  // annonce le caractère requis aux lecteurs d'écran sans réactiver la
  // validation navigateur native, qui court-circuiterait le flux
  // touched/validateField existant et, pour la branche boolean,
  // forcerait `checked=true` alors que `false` explicite est une valeur
  // valide (validateField, ligne 221).
  const requiredProps = field.required ? { "aria-required": "true" as const } : {};

  // La branche `attachment` est traitée à part par l'appelant (form.tsx,
  // fields.map) : AttachmentFieldInput y est rendu directement, avec son
  // propre <span id> de label relié par aria-labelledby (D38) — FieldInput
  // n'est donc jamais appelé pour ce type.
  if (field.options && field.type !== "boolean" && field.type !== "attachment") {
    const options = field.options;
    return (
      <NativeSelect
        id={fieldId}
        aria-label={field.label}
        className={fieldInputCls}
        value={value === undefined || value === null ? "" : String(value)}
        onChange={(e) =>
          onChange(options.find((o) => String(o.value) === e.target.value)?.value ?? undefined)
        }
        onBlur={onBlur}
        {...errorProps}
        {...requiredProps}
      >
        <option value=""></option>
        {options.map((o) => (
          <option key={String(o.value)} value={String(o.value)}>
            {o.label}
          </option>
        ))}
      </NativeSelect>
    );
  }
  if (field.type === "boolean") {
    return (
      <Checkbox
        id={fieldId}
        aria-label={field.label}
        checked={Boolean(value)}
        onCheckedChange={(checked) => onChange(checked)}
        onBlur={onBlur}
        {...errorProps}
        {...requiredProps}
      />
    );
  }
  if (field.type === "integer" || field.type === "number") {
    return (
      <Input
        id={fieldId}
        type="number"
        aria-label={field.label}
        className={fieldInputCls}
        value={value === undefined ? "" : String(value)}
        onChange={(e) => onChange(e.target.value === "" ? undefined : Number(e.target.value))}
        onBlur={onBlur}
        {...errorProps}
        {...requiredProps}
      />
    );
  }
  if (field.type === "date") {
    return (
      <Input
        id={fieldId}
        type="date"
        aria-label={field.label}
        className={fieldInputCls}
        value={String(value ?? "")}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
        {...errorProps}
        {...requiredProps}
      />
    );
  }
  if (field.type === "datetime") {
    return (
      <Input
        id={fieldId}
        type="datetime-local"
        aria-label={field.label}
        className={fieldInputCls}
        value={String(value ?? "")}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
        {...errorProps}
        {...requiredProps}
      />
    );
  }
  if (field.type === "enum") {
    return (
      <NativeSelect
        id={fieldId}
        aria-label={field.label}
        className={fieldInputCls}
        value={String(value ?? "")}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
        {...errorProps}
        {...requiredProps}
      >
        <option value=""></option>
        {(field.values ?? []).map((v) => (
          <option key={v} value={v}>
            {v}
          </option>
        ))}
      </NativeSelect>
    );
  }
  return (
    <Input
      id={fieldId}
      type="text"
      aria-label={field.label}
      className={fieldInputCls}
      value={String(value ?? "")}
      onChange={(e) => onChange(e.target.value)}
      onBlur={onBlur}
      {...errorProps}
      {...requiredProps}
    />
  );
}

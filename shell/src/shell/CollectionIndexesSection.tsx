// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import { ApiError } from "../api/ApiError";
import {
  useCollectionIndexes,
  useCreateCollectionIndex,
  useDeleteCollectionIndex,
} from "../api/domains/collectionIndexes.hooks";
import type { CollectionIndex, CollectionIndexKind, CollectionSchemaField } from "../api/types";
import { t } from "../i18n";
import "../i18n/domains/admin";
import { Button } from "../ui/kit/Button";
import { ConfirmDialog } from "../ui/kit/ConfirmDialog";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { apiErrorMessage } from "../api/apiErrorMessage";

const STATUS_KEY = {
  pending: "collectionIndexes.statusPending",
  building: "collectionIndexes.statusBuilding",
  ready: "collectionIndexes.statusReady",
  failed: "collectionIndexes.statusFailed",
  dropping: "collectionIndexes.statusDropping",
} as const;

const errorText = (err: unknown, fallback: string) =>
  apiErrorMessage(err, fallback, { context: true });

/** GEO-08 / spec 0181 : index d'attribut déclaratifs. Masquée sans admin.collections.manage
 *  (la route répond 403, la requête échoue, rien n'est rendu). */
export function CollectionIndexesSection({
  collectionId,
  fields,
}: {
  collectionId: string;
  fields: CollectionSchemaField[];
}) {
  const q = useCollectionIndexes(collectionId);
  const create = useCreateCollectionIndex(collectionId);
  const del = useDeleteCollectionIndex(collectionId);
  const [field, setField] = useState("");
  const [kind, setKind] = useState<CollectionIndexKind>("btree");
  const [toDelete, setToDelete] = useState<CollectionIndex | null>(null);
  // 403 : pas le privilège, rien à afficher ; toute autre erreur (5xx, réseau) est signalée.
  if (q.isError) {
    if (q.error instanceof ApiError && q.error.status === 403) return null;
    return (
      <p role="alert" className="pt-3 text-sm text-danger">
        {errorText(q.error, t("collectionIndexes.loadFailed"))}
      </p>
    );
  }
  if (!q.isSuccess) return null;
  const candidates = fields.filter((f) => f.type !== "attachment");
  const isText = candidates.find((f) => f.name === field)?.type === "string";

  return (
    <section aria-label={t("collectionIndexes.title")} className="flex flex-col gap-2 pt-3">
      <p className="text-sm text-ink-muted">{t("collectionIndexes.help")}</p>
      {q.data.length === 0 ? (
        <p className="text-sm text-ink-muted">{t("collectionIndexes.none")}</p>
      ) : (
        <table className="w-full text-sm text-ink">
          <caption className="sr-only">{t("collectionIndexes.title")}</caption>
          <thead>
            <tr className="text-left text-xs text-ink-muted">
              <th scope="col">{t("collectionIndexes.fieldLabel")}</th>
              <th scope="col">{t("collectionIndexes.kindLabel")}</th>
              <th scope="col">{t("collectionIndexes.statusLabel")}</th>
              <th scope="col">
                <span className="sr-only">{t("collectionIndexes.actionsLabel")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {q.data.map((i) => (
              <tr key={i.id}>
                <th scope="row" className="text-left font-normal">
                  {i.field}
                </th>
                <td>
                  {t(
                    i.kind === "trgm"
                      ? "collectionIndexes.kindTrgm"
                      : "collectionIndexes.kindBtree",
                  )}
                </td>
                <td className={i.status === "failed" ? "text-danger" : "text-ink-muted"}>
                  {t(STATUS_KEY[i.status])}
                  {i.status === "failed" && i.error ? ` : ${i.error}` : ""}
                </td>
                <td className="text-right">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={del.isPending || i.status === "dropping"}
                    onClick={() => setToDelete(i)}
                  >
                    {t("collectionIndexes.remove", { field: i.field })}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <label className="flex flex-col gap-1 text-sm text-ink">
        {t("collectionIndexes.fieldLabel")}
        <NativeSelect
          className="h-control w-auto rounded-md border border-control bg-surface px-2 text-sm text-ink"
          value={field}
          onChange={(e) => {
            setField(e.target.value);
            setKind("btree");
          }}
        >
          <option value="" />
          {candidates.map((f) => (
            <option key={f.name} value={f.name}>
              {f.name}
            </option>
          ))}
        </NativeSelect>
      </label>
      <label className="flex flex-col gap-1 text-sm text-ink">
        {t("collectionIndexes.kindLabel")}
        <NativeSelect
          className="h-control w-auto rounded-md border border-control bg-surface px-2 text-sm text-ink"
          value={kind}
          onChange={(e) => setKind(e.target.value as CollectionIndexKind)}
        >
          <option value="btree">{t("collectionIndexes.kindBtree")}</option>
          <option value="trgm" disabled={!isText}>
            {t("collectionIndexes.kindTrgm")}
          </option>
        </NativeSelect>
      </label>
      {(create.isError || del.isError) && (
        <p role="alert" className="text-sm text-danger">
          {create.isError
            ? errorText(create.error, t("collectionIndexes.createFailed"))
            : errorText(del.error, t("collectionIndexes.deleteFailed"))}
        </p>
      )}
      <div className="flex justify-end">
        <Button
          type="button"
          size="sm"
          disabled={!field || create.isPending}
          onClick={() => create.mutate({ field, kind })}
        >
          {t("collectionIndexes.create")}
        </Button>
      </div>
      <ConfirmDialog
        open={toDelete !== null}
        title={t("collectionIndexes.confirmTitle")}
        message={t("collectionIndexes.confirmMessage", { field: toDelete?.field ?? "" })}
        confirmLabel={t("collectionIndexes.confirmRemove")}
        pending={del.isPending}
        onCancel={() => setToDelete(null)}
        onConfirm={() => {
          const i = toDelete;
          setToDelete(null);
          if (i) del.mutate(i.id);
        }}
      />
    </section>
  );
}

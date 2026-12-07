// SPDX-License-Identifier: Apache-2.0
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useItemClient } from "../api/ItemClientProvider";
import type { Item } from "../api/types";
import { Button } from "../ui/kit/Button";
import { Dialog } from "../ui/kit/Dialog";
import { t } from "../i18n";
import { useReferencedCollectionIds, useReferencedMapIds } from "./referencedCollections";
import { LoadingState } from "../ui/kit/LoadingState";
import "../i18n/domains/misc";

// j03-012 : publier une carte/app ne publie pas les collections qu'elle lit —
// un anonyme verrait la config mais des données vides. Le dialogue liste les
// collections encore non publiques et propose de les publier avec l'item.
// C1/REV-472 : idem pour les cartes référencées par un widget carte (D13) — une
// carte non publiée reste illisible pour le public, jamais lue via l'app.
export function PublishDialog({
  item,
  open,
  pending,
  onPublish,
  onCancel,
  returnFocusRef,
}: {
  item: Item;
  open: boolean;
  pending: boolean;
  onPublish: () => void;
  onCancel: () => void;
  returnFocusRef?: React.RefObject<HTMLElement | null>;
}) {
  const client = useItemClient();
  const queryClient = useQueryClient();
  const ids = useReferencedCollectionIds(item, open);
  const [failed, setFailed] = useState(false);
  const check = useQuery({
    queryKey: ["publish-check", item.pk, ids],
    enabled: open && ids.length > 0,
    queryFn: async () => {
      const rows = await Promise.all(
        ids.map((id) =>
          client
            .getCollectionSharing(id)
            .then((sharing) => ({ id, sharing }))
            .catch(() => null),
        ),
      );
      return rows.filter((r) => r !== null && !r.sharing.public);
    },
  });
  const mapIds = useReferencedMapIds(item, open);
  const mapCheck = useQuery({
    queryKey: ["publish-check-maps", item.pk, mapIds],
    enabled: open && mapIds.length > 0,
    queryFn: async () => {
      const maps = await Promise.all(mapIds.map((pk) => client.getItem(pk).catch(() => null)));
      return maps.filter((m): m is Item => m !== null && !m.isPublished);
    },
  });
  const privates = check.data ?? [];
  const privateMaps = mapCheck.data ?? [];
  const hasDependencies = privates.length > 0 || privateMaps.length > 0;

  async function publishWithCollections() {
    setFailed(false);
    try {
      await Promise.all([
        ...privates.map((row) =>
          client.setCollectionSharing(row!.id, { ...row!.sharing, public: true }),
        ),
        ...privateMaps.map((m) => client.updateItem(m.pk, { isPublished: true })),
      ]);
      void queryClient.invalidateQueries({ queryKey: ["collection-sharing"] });
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      onPublish();
    } catch {
      setFailed(true);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && onCancel()}
      title={t("publish.title")}
      returnFocusRef={returnFocusRef}
    >
      {(check.isLoading || mapCheck.isLoading) && <LoadingState />}
      {privateMaps.length > 0 && (
        <div className="mb-4 text-sm text-ink-2">
          <p>{t("publish.privateMaps")}</p>
          <ul className="list-disc pl-5">
            {privateMaps.map((m) => (
              <li key={m.pk}>{m.title}</li>
            ))}
          </ul>
        </div>
      )}
      {privates.length > 0 && (
        <div className="mb-4 text-sm text-ink-2">
          <p>{t("publish.privateCollections")}</p>
          <ul className="list-disc pl-5">
            {privates.map((row) => (
              <li key={row!.id}>{row!.id}</li>
            ))}
          </ul>
        </div>
      )}
      {failed && (
        <p role="alert" className="mb-2 text-sm text-danger">
          {t("publish.collectionsFailed")}
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="outline" size="sm" onClick={onCancel}>
          {t("confirmDialog.cancel")}
        </Button>
        <Button
          type="button"
          variant={hasDependencies ? "outline" : "default"}
          size="sm"
          disabled={pending || check.isLoading || mapCheck.isLoading}
          onClick={onPublish}
        >
          {hasDependencies ? t("publish.itemOnly") : t("actions.publish")}
        </Button>
        {hasDependencies && (
          <Button
            type="button"
            size="sm"
            disabled={pending}
            onClick={() => void publishWithCollections()}
          >
            {t("publish.withDependencies")}
          </Button>
        )}
      </div>
    </Dialog>
  );
}

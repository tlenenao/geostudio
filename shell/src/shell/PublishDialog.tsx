// SPDX-License-Identifier: Apache-2.0
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useItemClient } from "../api/ItemClientProvider";
import type { Item, Sharing } from "../api/types";
import { qk } from "../api/queryKeys";

type PrivateRow = { id: string; sharing: Sharing };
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
  const [failures, setFailures] = useState<string[] | null>(null);
  // Collections lues : privées (à publier) ou illisibles pour l'utilisateur (listées à part).
  const check = useQuery({
    queryKey: ["publish-check", item.pk, ids],
    enabled: open && ids.length > 0,
    queryFn: async () => {
      const rows = await Promise.all(
        ids.map((id) =>
          client
            .getCollectionSharing(id)
            .then((sharing) => ({ id, sharing }))
            .catch(() => ({ id, sharing: null })),
        ),
      );
      return {
        privates: rows.flatMap((r) => (r.sharing && !r.sharing.public ? [r as PrivateRow] : [])),
        unreadable: rows.filter((r) => r.sharing === null).map((r) => r.id),
      };
    },
  });
  // Re-revue I-A : cartes publiables (droit `publish`, ni publiées ni publiques), cartes
  // non publiables par l'utilisateur, cartes illisibles (404) — jamais retirées en silence.
  const mapIds = useReferencedMapIds(item, open);
  const mapCheck = useQuery({
    queryKey: ["publish-check-maps", item.pk, mapIds],
    enabled: open && mapIds.length > 0,
    queryFn: async () => {
      const rows = await Promise.all(
        mapIds.map(async (pk) => {
          const m = await client.getItem(pk).catch(() => null);
          if (!m || m.isPublished) return { pk, m };
          // Minor 1 : une carte publique (non publiée) est déjà lisible en anonyme.
          const sharing = m.permissions.share
            ? await client.getSharing(pk).catch(() => null)
            : null;
          return { pk, m: sharing?.public ? null : m, visible: sharing?.public === true };
        }),
      );
      const pending = rows.flatMap((r) => (r.m && !r.m.isPublished ? [r.m] : []));
      return {
        publishable: pending.filter((m) => m.permissions.publish),
        blocked: [
          ...pending.filter((m) => !m.permissions.publish).map((m) => m.title),
          ...rows.filter((r) => r.m === null && !r.visible).map((r) => r.pk),
        ],
      };
    },
  });
  // REV-500 : l'analyse DEPS en audience anonyme simulée couvre ce que les contrôles ci-dessus
  // ignorent (datasets, dépendances transitives) ; seules les dépendances non déjà listées
  // sont ajoutées, en avertissement (les correctifs DEPS supposent l'item déjà publié).
  const deps = useQuery({
    queryKey: qk.dependencies(item.pk, "anonymous"),
    enabled: open,
    retry: false,
    queryFn: () => client.getDependencies(item.pk, { audience: "anonymous" }),
  });
  const covered = new Set([
    ...ids.map((id) => `collection:${id}`),
    ...mapIds.map((pk) => `item:${pk}`),
  ]);
  const others = [
    ...new Map(
      (deps.data?.issues ?? []).flatMap((i) =>
        i.code === "missing_access" && i.dependency
          ? [[`${i.dependency.type}:${i.dependency.id}`, i.dependency.title] as const]
          : [],
      ),
    ),
  ].filter(([key]) => !covered.has(key));
  const privates = check.data?.privates ?? [];
  const privateMaps = mapCheck.data?.publishable ?? [];
  const blocked = [...(mapCheck.data?.blocked ?? []), ...(check.data?.unreadable ?? [])];
  const hasDependencies = privates.length > 0 || privateMaps.length > 0;

  async function publishWithCollections() {
    setFailures(null);
    const targets = [
      ...privates.map((row) => ({
        name: row.id,
        run: () => client.setCollectionSharing(row.id, { ...row.sharing, public: true }),
      })),
      ...privateMaps.map((m) => ({
        name: m.title,
        run: () => client.updateItem(m.pk, { isPublished: true }),
      })),
    ];
    const results = await Promise.allSettled(targets.map((target) => target.run()));
    void queryClient.invalidateQueries({ queryKey: qk.collectionSharing() });
    void queryClient.invalidateQueries({ queryKey: qk.items() });
    const failed = targets.filter((_, i) => results[i]!.status === "rejected").map((x) => x.name);
    // Une dépendance demandée a échoué : l'élément n'est pas publié, et on le dit.
    if (failed.length > 0) setFailures(failed);
    else onPublish();
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && onCancel()}
      title={t("publish.title")}
      returnFocusRef={returnFocusRef}
    >
      {(check.isLoading || mapCheck.isLoading || deps.isLoading) && <LoadingState />}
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
              <li key={row.id}>{row.id}</li>
            ))}
          </ul>
        </div>
      )}
      {blocked.length > 0 && (
        <div className="mb-4 text-sm text-ink-2">
          <p>{t("publish.blockedDependencies")}</p>
          <ul aria-label={t("publish.blockedDependencies")} className="list-disc pl-5">
            {blocked.map((name) => (
              <li key={name}>{name}</li>
            ))}
          </ul>
        </div>
      )}
      {others.length > 0 && (
        <div className="mb-4 text-sm text-ink-2">
          <p>{t("publish.otherDependencies")}</p>
          <ul aria-label={t("publish.otherDependencies")} className="list-disc pl-5">
            {others.map(([key, title]) => (
              <li key={key}>{title}</li>
            ))}
          </ul>
        </div>
      )}
      {failures && (
        <p role="alert" className="mb-2 text-sm text-danger">
          {t("publish.dependenciesFailed", { names: failures.join(", ") })}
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
          disabled={pending || check.isLoading || mapCheck.isLoading || deps.isLoading}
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

// SPDX-License-Identifier: Apache-2.0
// Panneau « Historique » générique (SP-23, chantier 4.18). Les configs
// versionnées et POST /configs/{id}/rollback existent depuis SP-0 et
// n'avaient aucun appelant côté shell. Un seul composant sert les cinq
// éditeurs adossés à une config (app/dashboard/site, carte, dataset,
// pipeline, rapport) : la route serveur est générique, le coût marginal par
// éditeur est le point de montage seul.
//
// Pas de sondage, contrairement à PipelineRunPanel/ReportRunPanel : un
// historique de versions ne bouge que quand CET utilisateur enregistre ou
// restaure. On charge au montage et après chaque restauration.
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { useItemClient } from "../api/ItemClientProvider";
import type { ConfigRevisionInfo } from "../api/types";
import { t } from "../i18n";
import { formatDateTime } from "../lib/format";
import { diffJson, type JsonChange } from "../lib/jsonDiff";
import { Button } from "../ui/kit/Button";
import { ConfirmDialog } from "../ui/kit/ConfirmDialog";
import "../i18n/domains/misc";

const formatDate = formatDateTime;

// F04 : une valeur longue (une couche entière) est tronquée ; le chemin suffit à la retrouver.
function formatValue(v: unknown): string {
  if (v === undefined) return "—";
  const s = JSON.stringify(v);
  return s.length > 120 ? `${s.slice(0, 117)}…` : s;
}

export function ConfigHistoryPanel({
  pk,
  currentVersion,
  onRestored,
}: {
  pk: string;
  currentVersion: number | null;
  onRestored: () => void | Promise<void>;
}) {
  const client = useItemClient();
  const queryClient = useQueryClient();
  const [revisions, setRevisions] = useState<ConfigRevisionInfo[] | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [restoreError, setRestoreError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [pendingVersion, setPendingVersion] = useState<number | null>(null);
  const [comparison, setComparison] = useState<{
    version: number;
    current: number;
    changes: JsonChange[];
  } | null>(null);
  const [compareError, setCompareError] = useState(false);

  const load = useCallback(async () => {
    try {
      const rows = await client.listConfigRevisions(pk);
      // Plus récente en tête. Le serveur trie par version croissante.
      setRevisions([...rows].sort((a, b) => b.version - a.version));
      setLoadError(false);
    } catch {
      // Sans cet état, un historique vide pour cause de panne réseau serait
      // indiscernable d'un « aucune version » légitime (même défaut corrigé
      // en revue sur SP-16b puis SP-17b).
      setLoadError(true);
    }
  }, [client, pk]);

  useEffect(() => {
    void load();
  }, [load]);

  // P09.08 : une sauvegarde invalide puis refetch la config de CET item
  // (useSaveApp/useSaveMap/… : clés différentes, toutes contenant le pk) —
  // on relit alors la liste, sinon la nouvelle version n'apparaît qu'au
  // remontage du panneau et la précédente reste affichée « courante ».
  useEffect(() => {
    return queryClient.getQueryCache().subscribe((event) => {
      if (
        event.type === "updated" &&
        event.action.type === "success" &&
        event.query.queryKey.includes(pk)
      ) {
        void load();
      }
    });
  }, [queryClient, pk, load]);

  const latest = revisions?.[0]?.version ?? null;
  const current = currentVersion ?? latest;

  // F04 : comparer est une lecture pure (GET de deux versions), jamais une écriture.
  async function compare(version: number, against: number) {
    const getRevision = client.getConfigRevision;
    if (!getRevision) return;
    setCompareError(false);
    try {
      const [before, after] = await Promise.all([
        getRevision(pk, version),
        getRevision(pk, against),
      ]);
      setComparison({ version, current: against, changes: diffJson(before, after) });
    } catch {
      setComparison(null);
      setCompareError(true);
    }
  }

  async function restore(version: number) {
    // Confirmation systématique, sans chercher à savoir si le brouillon est
    // modifié : aucun des cinq éditeurs ne porte de drapeau « sale », et une
    // confirmation n'est jamais fausse devant une écriture serveur
    // (spec SP-23 §3.4).
    setBusy(true);
    setRestoreError(false);
    setComparison(null);
    try {
      await client.rollbackConfig(pk, version);
      // Une restauration est une écriture, et toute écriture de ce dépôt
      // invalide la clé de requête de sa config (useSaveApp/useSaveMap/
      // useSaveDataset/useSavePipeline). Sans ça, le cache garde le contenu
      // d'avant le rollback : le premier refetch (staleTime: 0 et
      // refetchOnWindowFocus par défaut, App.tsx) ramène alors un contenu
      // différent, donc une nouvelle référence, et réécrase le brouillon sur
      // les éditeurs dont l'effet de seed est inconditionnel.
      //
      // L'invalidation est portée ici plutôt que dans les cinq pages : leurs
      // clés diffèrent (["app", pk, mode], ["map", pk], ["dataset", pk],
      // ["pipeline", pk], ["report-schedule", pk]), et un prédicat sur le pk
      // les couvre toutes — y compris un sixième éditeur futur — sans liste à
      // tenir synchronisée. Tout ce qui est mis en cache pour CET item est de
      // fait périmé par la restauration. `void`, comme les mutations de
      // hooks.ts : un refetch en échec ne doit pas se faire passer pour un
      // échec de restauration.
      void queryClient.invalidateQueries({ predicate: (q) => q.queryKey.includes(pk) });
      await load();
      await onRestored();
    } catch {
      setRestoreError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <h2 className="text-sm font-medium">{t("configHistory.heading")}</h2>
      {loadError && (
        <p role="alert" className="text-sm text-danger">
          {t("configHistory.loadError")}
        </p>
      )}
      {restoreError && (
        <p role="alert" className="text-sm text-danger">
          {t("configHistory.restoreError")}
        </p>
      )}
      {compareError && (
        <p role="alert" className="text-sm text-danger">
          {t("configHistory.compareError")}
        </p>
      )}
      {!loadError && revisions !== null && revisions.length === 0 && (
        <p className="text-sm text-ink-2">{t("configHistory.empty")}</p>
      )}
      <ul className="flex flex-col gap-1">
        {(revisions ?? []).map((r) => (
          <li key={r.version} className="flex items-center gap-2 text-sm">
            <span>
              {t("configHistory.versionLabel", {
                version: r.version,
                date: formatDate(r.createdAt),
              })}
            </span>
            {r.version === current ? (
              <span className="text-xs text-ink-2">{t("configHistory.currentLabel")}</span>
            ) : (
              <>
                {client.getConfigRevision && current !== null && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => void compare(r.version, current)}
                  >
                    {t("configHistory.compareButton")}
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => setPendingVersion(r.version)}
                >
                  {t("configHistory.restoreButton")}
                </Button>
              </>
            )}
          </li>
        ))}
      </ul>
      {comparison && (
        <section
          aria-label={t("configHistory.compareHeading", {
            version: comparison.version,
            current: comparison.current,
          })}
          className="flex flex-col gap-1 rounded border border-rule p-2 text-sm"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-medium">
              {t("configHistory.compareHeading", {
                version: comparison.version,
                current: comparison.current,
              })}
            </h3>
            <Button size="sm" variant="ghost" onClick={() => setComparison(null)}>
              {t("configHistory.compareClose")}
            </Button>
          </div>
          {comparison.changes.length === 0 ? (
            <p className="text-ink-2">{t("configHistory.compareEmpty")}</p>
          ) : (
            <ul className="flex flex-col gap-1">
              {comparison.changes.map((c) => (
                <li key={c.path} className="break-all">
                  <code>{c.path || "/"}</code> : <span>{formatValue(c.before)}</span> →{" "}
                  <span>{formatValue(c.after)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      <ConfirmDialog
        open={pendingVersion !== null}
        title={t("configHistory.confirmTitle")}
        message={t("configHistory.confirmMessage", { version: pendingVersion ?? 0 })}
        confirmLabel={t("configHistory.restoreButton")}
        pending={busy}
        onConfirm={() => {
          const version = pendingVersion;
          setPendingVersion(null);
          if (version !== null) void restore(version);
        }}
        onCancel={() => setPendingVersion(null)}
      />
    </div>
  );
}

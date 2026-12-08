// SPDX-License-Identifier: Apache-2.0
// DEPS (v0.6-M, D13b) : dépendances d'un item, incohérences et correctifs confirmés. Le cœur
// recalcule l'analyse et n'applique qu'un correctif encore proposé, sous les droits de l'utilisateur.
import { lazy, Suspense, useId, useState } from "react";
import { Link } from "react-router-dom";
import { useUrlSyncedState } from "../../lib/useUrlSyncedState";
import { Segmented } from "../../ui/kit/Segmented";
import { useApplyDependencyFixes, useDependencies } from "../../api/domains/dependencies.hooks";
import type { DependencyFixResult, DependencyIssue, LineageNode } from "../../api/types";
import { Badge } from "../../ui/kit/Badge";
import { Button } from "../../ui/kit/Button";
import { ConfirmDialog } from "../../ui/kit/ConfirmDialog";
import { LoadingState } from "../../ui/kit/LoadingState";
import { plural, t } from "../../i18n";
import {
  fixLabel,
  fixReason,
  issueMessage,
  nodeKey,
  resultText,
  titleIndex,
  uniqueFixes,
} from "./issueText";
import "../../i18n/domains/automation";

// Le graphe est chargé à la demande : rien dans le chunk initial.
const DependencyGraph = lazy(() =>
  import("./DependencyGraph").then((m) => ({ default: m.DependencyGraph })),
);

function NodeList({
  label,
  nodes,
  flagged,
}: {
  label: string;
  nodes: LineageNode[];
  flagged: Set<string>;
}) {
  const id = useId();
  return (
    <div>
      <p id={id} className="text-xs font-medium text-ink-2">
        {label}
      </p>
      {nodes.length === 0 ? (
        <p className="text-xs text-ink-2">{t("lineage.none")}</p>
      ) : (
        <ul aria-labelledby={id} className="text-sm">
          {nodes.map((n) => (
            <li key={nodeKey(n)} className="flex items-center gap-1">
              {/* Pas de page de détail de collection dans le shell : titre seul. */}
              {n.type === "item" ? (
                <Link to={`/items/${n.id}`} className="text-accent hover:underline">
                  {n.title}
                </Link>
              ) : (
                <span>{n.title}</span>
              )}
              {flagged.has(nodeKey(n)) && <Badge variant="warn">{t("deps.flagged")}</Badge>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function DependenciesPanel({ itemId }: { itemId: string }) {
  const titleId = useId();
  const [deps, setDeps] = useUrlSyncedState<"graph">("deps", null);
  const view = deps === "graph" ? "graph" : "list";
  const setView = (next: string) => setDeps(next === "graph" ? "graph" : null);
  const q = useDependencies(itemId);
  const apply = useApplyDependencyFixes(itemId);
  const [pending, setPending] = useState<DependencyIssue[] | null>(null);
  const [result, setResult] = useState<DependencyFixResult | null>(null);
  if (q.isLoading) return <LoadingState label={t("deps.loading")} />;
  if (q.isError || !q.data) return null;
  const report = q.data;
  const titles = titleIndex(report);
  const fixable = uniqueFixes(report.issues.filter((i) => i.fix?.allowed));
  const flagged = new Set(report.issues.map((i) => nodeKey(i.dependency ?? i.consumer)));

  async function confirm() {
    if (!pending) return;
    setResult(null);
    try {
      setResult(await apply.mutateAsync(pending.map((i) => i.fix!.id)));
    } catch {
      /* surfaced via apply.isError */
    } finally {
      setPending(null);
    }
  }

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-3">
      <h2 id={titleId} className="text-sm font-semibold text-ink">
        {t("deps.title")}
      </h2>
      <div className="flex flex-col gap-2">
        <h3 className="text-xs font-medium text-ink-2">
          {t("deps.issuesTitle", { n: report.issues.length })}
        </h3>
        {report.issues.length === 0 ? (
          <p className="text-xs text-ink-2">{t("deps.noIssue")}</p>
        ) : (
          <ul className="flex flex-col gap-2 text-sm">
            {report.issues.map((issue) => (
              <li key={issue.id} className="flex flex-wrap items-center gap-2">
                <span>{issueMessage(issue, titles)}</span>
                {issue.fix?.allowed ? (
                  <Button
                    size="sm"
                    variant="outline"
                    aria-label={t("deps.fixFor", { what: fixLabel(issue, titles) })}
                    onClick={() => {
                      setResult(null);
                      setPending([issue]);
                    }}
                  >
                    {t("deps.fix")}
                  </Button>
                ) : issue.fix ? (
                  <span className="text-xs text-ink-2">{fixReason(issue, titles)}</span>
                ) : issue.consumer.type === "item" && issue.consumer.id !== report.target.id ? (
                  <Link
                    to={`/items/${issue.consumer.id}`}
                    aria-label={t("deps.openFor", {
                      title: titles.get(nodeKey(issue.consumer)) ?? issue.consumer.id,
                    })}
                    className="text-accent hover:underline"
                  >
                    {t("deps.openConsumer")}
                  </Link>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {fixable.length > 1 && (
          <Button
            size="sm"
            className="w-fit"
            onClick={() => {
              setResult(null);
              setPending(fixable);
            }}
          >
            {t("deps.fixAll", { n: fixable.length })}
          </Button>
        )}
        {!report.sharingChecked && (
          <p className="text-xs text-ink-2">{t("deps.sharingNotChecked")}</p>
        )}
        {report.truncated && <p className="text-xs text-ink-2">{t("deps.truncated")}</p>}
        <p role="status" className="text-xs text-ink-2">
          {result ? resultText(result) : ""}
        </p>
        {apply.isError && (
          <p role="alert" className="text-sm text-danger">
            {t("deps.applyFailed")}
          </p>
        )}
      </div>
      <Segmented
        aria-label={t("deps.viewLabel")}
        value={view}
        onValueChange={setView}
        options={[
          { value: "list", label: t("deps.viewList") },
          { value: "graph", label: t("deps.viewGraph") },
        ]}
      />
      {view === "graph" ? (
        <Suspense fallback={<LoadingState label={t("deps.loading")} />}>
          <DependencyGraph report={report} flagged={flagged} />
        </Suspense>
      ) : (
        <>
          <NodeList
            label={t("deps.uses")}
            nodes={report.nodes.filter((n) => n.direction === "upstream")}
            flagged={flagged}
          />
          <NodeList
            label={t("deps.usedBy")}
            nodes={report.nodes.filter((n) => n.direction === "downstream")}
            flagged={flagged}
          />
        </>
      )}
      {report.hiddenCount > 0 && (
        <p className="text-xs text-ink-2">
          {t(plural(report.hiddenCount, "lineage.hiddenOne", "lineage.hiddenMany"), {
            n: report.hiddenCount,
          })}
        </p>
      )}
      <ConfirmDialog
        open={pending !== null}
        title={t("deps.confirmTitle")}
        message={t("deps.confirmMessage")}
        confirmLabel={t("deps.confirmLabel")}
        onConfirm={() => void confirm()}
        onCancel={() => setPending(null)}
        pending={apply.isPending}
      >
        <ul className="mb-3 list-disc pl-5 text-sm">
          {(pending ?? []).map((i) => (
            <li key={i.id}>
              {fixLabel(i, titles)}
              {i.fix?.broader && (
                <strong className="block text-warn">{t("deps.broaderWarning")}</strong>
              )}
            </li>
          ))}
        </ul>
      </ConfirmDialog>
    </section>
  );
}

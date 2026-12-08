// SPDX-License-Identifier: Apache-2.0
// DEPS : libellés des incohérences et des correctifs — source unique pour le panneau de la page
// d'item, sa confirmation et les suggestions du dialogue de partage.
import type {
  DependencyAudience,
  DependencyFixResult,
  DependencyIssue,
  DependencyReport,
  ImpactTarget,
} from "../../api/types";
import { plural, t } from "../../i18n";
import "../../i18n/domains/automation";

export const nodeKey = (n: ImpactTarget): string => `${n.type}:${n.id}`;

export function titleIndex(report: DependencyReport): Map<string, string> {
  const titles = new Map<string, string>([[nodeKey(report.target), report.target.title]]);
  for (const n of report.nodes) titles.set(nodeKey(n), n.title);
  return titles;
}

function consumerTitle(issue: DependencyIssue, titles: Map<string, string>): string {
  return titles.get(nodeKey(issue.consumer)) ?? issue.consumer.id;
}

export function audienceLabel(a: DependencyAudience): string {
  if (a.type === "group") return t("deps.audienceGroup", { name: a.name ?? a.id ?? "" });
  return a.type === "tenant" ? t("deps.audienceTenant") : t("deps.audienceAnonymous");
}

export function issueMessage(issue: DependencyIssue, titles: Map<string, string>): string {
  if (issue.code === "missing_access" && issue.dependency && issue.audience) {
    return t("deps.missingAccess", {
      title: issue.dependency.title,
      audience: audienceLabel(issue.audience),
    });
  }
  return t("deps.unavailable", { consumer: consumerTitle(issue, titles), ref: issue.ref ?? "" });
}

export function fixLabel(issue: DependencyIssue, titles: Map<string, string>): string {
  if (issue.fix?.kind === "remove_reference") {
    return t("deps.fixRemoveRef", { ref: issue.ref ?? "", consumer: consumerTitle(issue, titles) });
  }
  const title = issue.dependency?.title ?? "";
  const a = issue.audience;
  if (a?.type === "group") return t("deps.fixGrantGroup", { title, name: a.name ?? a.id ?? "" });
  return a?.type === "tenant"
    ? t("deps.fixGrantTenant", { title })
    : t("deps.fixPublish", { title });
}

export function fixReason(issue: DependencyIssue, titles: Map<string, string>): string {
  switch (issue.fix?.reason) {
    case "publish_rights_required":
      return t("deps.reasonPublish");
    case "write_required":
      return t("deps.reasonWrite", { consumer: consumerTitle(issue, titles) });
    default:
      return t("deps.reasonShare", { owner: issue.ownerName ?? "?" });
  }
}

export function resultText(r: DependencyFixResult): string {
  const applied = t(plural(r.applied.length, "deps.appliedOne", "deps.appliedMany"), {
    n: r.applied.length,
  });
  if (r.skipped.length === 0) return applied;
  const skipped = t(plural(r.skipped.length, "deps.skippedOne", "deps.skippedMany"), {
    n: r.skipped.length,
  });
  return `${applied} ${skipped}`;
}

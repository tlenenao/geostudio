// SPDX-License-Identifier: Apache-2.0
import type { AdminToolName } from "../api/types";
import {
  useInstanceInfo,
  useInstanceStatus,
  useLaunchAdminTool,
  useQuotaUsage,
} from "../api/hooks";
import { Button } from "../ui/kit/Button";
import { SettingsNav } from "../shell/chrome/SettingsNav";
import { TriptychLayout } from "../shell/chrome/TriptychLayout";
import { plural, t } from "../i18n";
import { formatBytes } from "../lib/format";
import { PageTitle } from "../ui/kit/PageTitle";
import "../i18n/domains/admin";

const PROTECTED_TOOLS: { tool: AdminToolName; label: string }[] = [
  { tool: "titiler", label: "Titiler" },
  { tool: "grafana", label: "Grafana" },
];

function Probe({
  label,
  ok,
  detail,
  notConfigured,
}: {
  label: string;
  ok: boolean;
  detail?: string;
  notConfigured?: boolean;
}) {
  const state = notConfigured
    ? t("infrastructure.statusNotConfigured")
    : ok
      ? t("infrastructure.statusOk")
      : t("infrastructure.statusDown");
  return (
    <li>
      {label} : {state}
      {detail ? ` (${detail})` : ""}
    </li>
  );
}

// REV-442 : le jeton de lancement part dans le corps d'un POST, jamais dans l'URL.
function openWithPostedToken(url: string, token: string): void {
  const form = document.createElement("form");
  form.method = "POST";
  form.action = url;
  form.target = "_blank";
  form.rel = "noopener";
  const field = document.createElement("input");
  field.type = "hidden";
  field.name = "token";
  field.value = token;
  form.appendChild(field);
  document.body.appendChild(form);
  form.submit();
  form.remove();
}

function minioUrl(): string {
  return `${window.location.protocol}//${window.location.hostname}:9001`;
}

export function AdminInfrastructurePage() {
  const instanceQuery = useInstanceInfo();
  const launch = useLaunchAdminTool();
  const adminToolsEnabled = instanceQuery.data?.adminToolsEnabled === true;
  // TiTiler ne tourne qu'avec le profil compose `raster` (OPS-09) : sans lui la passerelle mène à un 502.
  const rasterEnabled = instanceQuery.data?.rasterEnabled === true;
  const usageQuery = useQuotaUsage();
  const statusQuery = useInstanceStatus();
  const status = statusQuery.data;
  const backlog = (status?.jobs.queues ?? [])
    .filter((q) => q.status === "todo" || q.status === "doing")
    .reduce((n, q) => n + q.count, 0);
  const usage = usageQuery.data;

  return (
    <div className="-m-6 flex flex-1 flex-col overflow-hidden">
      <TriptychLayout
        browse={{
          id: "back",
          label: t("domain.catalog"),
          content: <SettingsNav />,
        }}
        work={{
          id: "infrastructure",
          label: t("infrastructure.title"),
          content: (
            <div className="flex h-full flex-col gap-4 overflow-y-auto p-4">
              <PageTitle>{t("infrastructure.heading")}</PageTitle>
              {!adminToolsEnabled && (
                <p className="text-sm text-ink-2">{t("infrastructure.disabled")}</p>
              )}
              {adminToolsEnabled && (
                <div className="flex flex-wrap gap-2">
                  {PROTECTED_TOOLS.filter(({ tool }) => tool !== "titiler" || rasterEnabled).map(
                    ({ tool, label }) => (
                      <Button
                        key={tool}
                        variant="outline"
                        disabled={launch.isPending}
                        title={t("infrastructure.newTab")}
                        onClick={() => {
                          launch.mutateAsync(tool).then(
                            ({ url, token }) => openWithPostedToken(url, token),
                            () => {},
                          );
                        }}
                      >
                        {label}
                      </Button>
                    ),
                  )}
                </div>
              )}
              {status && (
                <div className="flex flex-col gap-1 text-sm text-ink-2">
                  <p className="font-medium text-ink">{t("infrastructure.statusHeading")}</p>
                  <ul>
                    <Probe label="PostgreSQL" ok={status.postgres.ok} />
                    <Probe label="S3" ok={status.s3.ok} />
                    <Probe
                      label="CDC"
                      ok={status.cdc.ok && status.cdc.slotActive === true}
                      notConfigured={status.cdc.ok && status.cdc.configured === false}
                    />
                    <Probe
                      label={t("infrastructure.statusJobs")}
                      ok={status.jobs.ok && !status.jobs.stalled}
                      detail={
                        status.jobs.ok
                          ? t(
                              plural(
                                status.jobs.stalled ?? 0,
                                "infrastructure.statusJobsDetailOne",
                                "infrastructure.statusJobsDetailMany",
                              ),
                              { pending: backlog, stalled: status.jobs.stalled ?? 0 },
                            )
                          : undefined
                      }
                    />
                  </ul>
                </div>
              )}
              {status?.minioConsolePublished && (
                <p className="text-sm text-ink-2">
                  <a
                    href={minioUrl()}
                    target="_blank"
                    rel="noopener noreferrer"
                    // Lien intégré dans une phrase (`link-in-text-block`,
                    // trouvé par l'échantillon a11y élargi REV-178) :
                    // `hover:underline` seul ne distingue le lien du texte
                    // environnant qu'au survol, et le contraste de
                    // `text-accent` sur ce fond est insuffisant (1.49:1) pour
                    // s'en remettre à la seule couleur. Soulignement
                    // permanent, même patron que ReportRunPanel.tsx.
                    className="text-accent underline"
                  >
                    {t("infrastructure.minioConsole")}
                    <span className="sr-only"> {t("infrastructure.newTab")}</span>
                  </a>{" "}
                  {t("infrastructure.minioNote")}
                </p>
              )}
              {usage && (
                <div className="flex flex-col gap-1 text-sm text-ink-2">
                  <p className="font-medium text-ink">{t("infrastructure.usageHeading")}</p>
                  {(
                    [
                      [
                        usage.maxItems === null
                          ? t("infrastructure.usageItems", { count: usage.itemCount })
                          : t("infrastructure.usageItemsWithLimit", {
                              count: usage.itemCount,
                              limit: usage.maxItems,
                            }),
                        usage.itemCount,
                        usage.maxItems,
                      ],
                      [
                        usage.maxCollections === null
                          ? t("infrastructure.usageCollections", { count: usage.collectionCount })
                          : t("infrastructure.usageCollectionsWithLimit", {
                              count: usage.collectionCount,
                              limit: usage.maxCollections,
                            }),
                        usage.collectionCount,
                        usage.maxCollections,
                      ],
                      [
                        usage.maxUsers === null
                          ? t("infrastructure.usageUsers", { count: usage.userCount })
                          : t("infrastructure.usageUsersWithLimit", {
                              count: usage.userCount,
                              limit: usage.maxUsers,
                            }),
                        usage.userCount,
                        usage.maxUsers,
                      ],
                      [
                        usage.maxStorageBytes === null
                          ? `${t("infrastructure.usageStorage", { size: formatBytes(usage.storageBytes) })} (${t("infrastructure.usageNoLimit")})`
                          : t("infrastructure.usageStorageWithLimit", {
                              size: formatBytes(usage.storageBytes),
                              limitSize: formatBytes(usage.maxStorageBytes),
                            }),
                        usage.storageBytes,
                        usage.maxStorageBytes,
                      ],
                    ] as [string, number, number | null][]
                  ).map(([label, value, limit]) => (
                    <div key={label}>
                      <p>{label}</p>
                      {limit !== null && limit > 0 && (
                        <>
                          <progress
                            className="h-2 w-full"
                            value={Math.min(value, limit)}
                            max={limit}
                            aria-label={label}
                          />
                          {value / limit >= 0.8 && (
                            <p role="status" className="text-xs text-danger">
                              {t("infrastructure.usageAlert")}
                            </p>
                          )}
                        </>
                      )}
                    </div>
                  ))}
                  {usage.maxActiveRuns !== null && (
                    <p>
                      {t("infrastructure.usageActiveRunsLimit", { limit: usage.maxActiveRuns })}
                    </p>
                  )}
                </div>
              )}
              {usage?.rateLimits && (
                <div className="flex flex-col gap-1 text-sm text-ink-2">
                  <table className="text-left">
                    <caption className="text-left font-medium text-ink">
                      {t("infrastructure.rateLimitsHeading")}
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">{t("infrastructure.rateLimitsGroup")}</th>
                        <th scope="col">{t("infrastructure.rateLimitsPerCaller")}</th>
                        <th scope="col">{t("infrastructure.rateLimitsPerTenant")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {usage.rateLimits.groups.map((g) => (
                        <tr key={g.group}>
                          <th scope="row" className="font-normal">
                            {g.group}
                          </th>
                          <td>{g.perCaller}</td>
                          <td>{g.perTenant ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p>{t("infrastructure.rateLimitsNote")}</p>
                  <p>
                    {usage.rateLimits.tenantMultiplier > 0
                      ? t("infrastructure.rateLimitsTenantOn", {
                          multiplier: usage.rateLimits.tenantMultiplier,
                        })
                      : t("infrastructure.rateLimitsTenantOff")}
                  </p>
                </div>
              )}
              {launch.isError && (
                <p role="alert" className="text-sm text-danger">
                  {t("infrastructure.launchError")}
                </p>
              )}
            </div>
          ),
        }}
        inspect={{ id: "detail", label: t("infrastructure.detail"), content: null }}
      />
    </div>
  );
}

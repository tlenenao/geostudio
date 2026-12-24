// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useItemFacets, useItems, useMe } from "../api/hooks";
import type {
  ContentStatus,
  Item,
  ItemScope,
  ItemSort,
  ResourceType,
  ResourceTypeFilter,
} from "../api/types";
import {
  CATALOG_TYPE_FILTERS,
  RESOURCE_TYPE_LABELS,
  RESOURCE_TYPE_ORDER,
} from "../api/resourceTypes";
import { ItemCard } from "../ui/kit/ItemCard";
import { ItemActions } from "../shell/ItemActions";
import { Input } from "../ui/kit/Input";
import { Button } from "../ui/kit/Button";
import { Panel } from "../ui/kit/Panel";
import { Banner } from "../ui/kit/Banner";
import { EmptyState } from "../ui/kit/EmptyState";
import { NewItemButton } from "../shell/NewItemButton";
import { StartPanel } from "./catalog/StartPanel";
import { TriptychLayout } from "../shell/chrome/TriptychLayout";
import { plural, t } from "../i18n";
import { formatNumber } from "../lib/format";
import { LoadingState } from "../ui/kit/LoadingState";
import type { Bbox } from "./CatalogSpatialFilter";
import "../i18n/domains/admin";
import "../i18n/domains/misc";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { normalizeWgs84Bbox } from "../lib/geometryBbox";

// La carte du filtre spatial embarque maplibre-gl (vendor-map, ~284 Ko gzip) :
// chargée seulement à l'ouverture du panneau, pas au premier rendu (t03-005, LCP).
const CatalogSpatialFilter = lazy(() =>
  import("./CatalogSpatialFilter").then((m) => ({ default: m.CatalogSpatialFilter })),
);

const PAGE_SIZE = 12;
const SCOPE_LABELS: Record<ItemScope, string> = {
  all: t("catalog.allOption"),
  mine: t("catalog.scopeMine"),
  shared: t("catalog.scopeShared"),
  public: t("catalog.scopePublic"),
};
const SORT_LABELS: Record<ItemSort, string> = {
  relevance: t("catalog.sortRelevance"),
  date_desc: t("catalog.sortDateDesc"),
  date_asc: t("catalog.sortDateAsc"),
  updated_desc: t("catalog.sortUpdatedDesc"),
  title_asc: t("catalog.sortTitleAsc"),
  title_desc: t("catalog.sortTitleDesc"),
};
const STATUS_OPTIONS = ["authoritative", "deprecated", "none"] as const;
const STATUS_LABEL_KEYS = {
  none: "catalog.statusNone",
  authoritative: "catalog.statusAuthoritative",
  deprecated: "catalog.statusDeprecated",
} as const;
const SORT_ORDER: ItemSort[] = [
  "relevance",
  "date_desc",
  "date_asc",
  "updated_desc",
  "title_asc",
  "title_desc",
];

export { CatalogTabs } from "./catalog/CatalogTabs";
export function CatalogPage({
  onOpenItem,
  onPrefetchItem,
  fixedType,
  openError,
  tabs,
  hideHeading,
}: {
  onOpenItem: (pk: string, type: ResourceType, item?: Item) => void;
  onPrefetchItem?: (pk: string, type: ResourceType, item?: Item) => void;
  fixedType?: ResourceType;
  openError?: string;
  tabs?: ReactNode;
  /** La page hôte porte son propre h1. */
  hideHeading?: boolean;
}) {
  const [q, setQ] = useState("");
  const [searchParams, setSearchParams] = useSearchParams();
  const urlType = searchParams.get("type");
  const validUrlType =
    urlType !== null &&
    (urlType === "apps" || (RESOURCE_TYPE_ORDER as readonly string[]).includes(urlType))
      ? (urlType as ResourceTypeFilter)
      : "";
  // L'URL est la source de vérité (DomainBar navigue en changeant ?type=) :
  // pas de useState local qui figerait la valeur au premier rendu et
  // ignorerait les navigations suivantes vers la même page montée.
  const type = fixedType ?? validUrlType;
  const setType = (next: ResourceTypeFilter | "") => {
    const params = new URLSearchParams(searchParams);
    if (next) {
      params.set("type", next);
    } else {
      params.delete("type");
    }
    // replace: true — SP-30a review finale : une entrée d'historique par
    // changement de filtre rendait le retour arrière du navigateur inutile.
    setSearchParams(params, { replace: true });
  };
  const [scope, setScope] = useState<ItemScope>("all");
  // null = choix automatique : « Pertinence » tant qu'une recherche est posée (sinon
  // le tri par date écrase l'ordre de la recherche hybride), « Date » sinon.
  const [sortChoice, setSortChoice] = useState<ItemSort | null>(null);
  const [ownerFilter, setOwnerFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<ContentStatus | "">("");
  const [selectedKeywords, setSelectedKeywords] = useState<string[]>([]);
  const [spatialBbox, setSpatialBbox] = useState<Bbox | null>(null);
  const [spatialOpen, setSpatialOpen] = useState(false);
  const [page, setPage] = useState(1);
  // SP-30a review finale : la page n'était pas réinitialisée en changeant de
  // domaine via DomainBar (?type= change sans démontage de CatalogPage) —
  // "Page 3 / 1" restait affiché sur une grille vide.
  useEffect(() => {
    setPage(1);
  }, [type, fixedType]);
  const me = useMe();

  // "mine"/"shared" need the current username; gate the query until it's known
  // so the grid never briefly shows unfiltered results under those scopes.
  const sort: ItemSort =
    sortChoice === "relevance" && !q
      ? "date_desc"
      : (sortChoice ?? (q ? "relevance" : "date_desc"));
  const requiresMe = scope === "mine" || scope === "shared";
  const query = useItems(
    {
      q: q || undefined,
      type: type || undefined,
      page,
      pageSize: PAGE_SIZE,
      scope,
      sort,
      owner: ownerFilter || undefined,
      status: statusFilter || undefined,
      keywords: selectedKeywords.length > 0 ? selectedKeywords : undefined,
      // I1 : rectangle tracé sur une copie du monde → replié (400 du cœur sinon).
      bbox: spatialBbox ? normalizeWgs84Bbox(spatialBbox)?.join(",") : undefined,
      me: requiresMe ? me.data?.username : undefined,
    },
    { enabled: !requiresMe || !!me.data },
  );
  const facetsQuery = useItemFacets(
    { q: q || undefined, type: type || undefined, scope },
    { enabled: !requiresMe || !!me.data },
  );

  const hasActiveFilter =
    q.length > 0 ||
    (!fixedType && type !== "") ||
    scope !== "all" ||
    ownerFilter.length > 0 ||
    statusFilter !== "" ||
    selectedKeywords.length > 0 ||
    spatialBbox !== null;
  const total = query.data?.total ?? 0;
  // UX-03/UX-06 : « Démarrer » pour un créateur qui ne possède rien ; accueil lecteur sinon.
  const privileges = me.data?.privileges;
  const canCreate =
    privileges !== undefined &&
    (privileges.includes("apps.manage") || privileges.includes("maps.manage"));
  const owned = useItems(
    { scope: "mine", page: 1, pageSize: 1, me: me.data?.username },
    { enabled: !fixedType && canCreate && !!me.data?.username },
  );
  const showStart = !fixedType && canCreate && owned.data?.total === 0 && !hasActiveFilter;
  const countText = t(plural(total, "catalog.countOne", "catalog.countMany"), { n: total });
  const viewHeadingKey =
    fixedType === "bookmark"
      ? "docTitle.bookmarks"
      : fixedType === "report"
        ? "docTitle.reports"
        : "docTitle.catalog";

  const totalPages = query.data ? Math.max(1, Math.ceil(query.data.total / PAGE_SIZE)) : 1;

  function toggleKeyword(keyword: string) {
    setSelectedKeywords((prev) =>
      prev.includes(keyword) ? prev.filter((k) => k !== keyword) : [...prev, keyword],
    );
    setPage(1);
  }

  return (
    <div className="-m-6 flex flex-1 flex-col overflow-hidden">
      <TriptychLayout
        defaultTabId="catalog"
        browse={{
          id: "filter",
          label: t("catalog.filterLabel"),
          content: (
            <div className="flex flex-col gap-4 p-3">
              <label className="flex flex-col gap-1 text-sm text-ink">
                {t("catalog.searchLabel")}
                <Input
                  value={q}
                  onChange={(e) => {
                    setQ(e.target.value);
                    setPage(1);
                  }}
                />
              </label>
              {!fixedType && (
                <label className="flex flex-col gap-1 text-sm text-ink">
                  {t("catalog.typeLabel")}
                  <NativeSelect
                    className="h-control rounded-md border border-control bg-surface px-3 text-sm text-ink w-auto"
                    value={type}
                    onChange={(e) => setType(e.target.value as ResourceTypeFilter | "")}
                  >
                    <option value="">{t("catalog.allOption")}</option>
                    {CATALOG_TYPE_FILTERS.map((f) => (
                      <option key={f.value} value={f.value}>
                        {f.label}
                      </option>
                    ))}
                  </NativeSelect>
                </label>
              )}
              <label className="flex flex-col gap-1 text-sm text-ink">
                {t("catalog.scopeLabel")}
                <NativeSelect
                  className="h-control rounded-md border border-control bg-surface px-3 text-sm text-ink w-auto"
                  value={scope}
                  onChange={(e) => {
                    setScope(e.target.value as ItemScope);
                    setPage(1);
                  }}
                >
                  {(Object.keys(SCOPE_LABELS) as ItemScope[]).map((s) => (
                    <option key={s} value={s}>
                      {SCOPE_LABELS[s]}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <label className="flex flex-col gap-1 text-sm text-ink">
                {t("catalog.sortByLabel")}
                <NativeSelect
                  className="h-control rounded-md border border-control bg-surface px-3 text-sm text-ink w-auto"
                  value={sort}
                  onChange={(e) => {
                    setSortChoice(e.target.value as ItemSort);
                    setPage(1);
                  }}
                >
                  {SORT_ORDER.filter((s) => s !== "relevance" || q).map((s) => (
                    <option key={s} value={s}>
                      {SORT_LABELS[s]}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <label className="flex flex-col gap-1 text-sm text-ink">
                {t("catalog.ownerLabel")}
                <NativeSelect
                  className="h-control rounded-md border border-control bg-surface px-3 text-sm text-ink w-auto"
                  value={ownerFilter}
                  onChange={(e) => {
                    setOwnerFilter(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="">{t("catalog.allOption")}</option>
                  {(facetsQuery.data?.owners ?? []).map((o) => (
                    <option key={o.username} value={o.username}>
                      {o.username} ({o.count})
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <label className="flex flex-col gap-1 text-sm text-ink">
                {t("catalog.statusLabel")}
                <NativeSelect
                  className="h-control rounded-md border border-control bg-surface px-3 text-sm text-ink w-auto"
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value as ContentStatus | "");
                    setPage(1);
                  }}
                >
                  <option value="">{t("catalog.allOption")}</option>
                  {STATUS_OPTIONS.map((st) => {
                    const count = facetsQuery.data?.statuses?.find((f) => f.status === st)?.count;
                    return (
                      <option key={st} value={st}>
                        {t(STATUS_LABEL_KEYS[st])}
                        {count === undefined ? "" : ` (${count})`}
                      </option>
                    );
                  })}
                </NativeSelect>
              </label>
              {(facetsQuery.data?.keywords.length ?? 0) > 0 && (
                <div className="flex flex-col gap-1 text-sm text-ink">
                  {t("catalog.keywordsLabel")}
                  <div className="flex flex-wrap gap-2">
                    {(facetsQuery.data?.keywords ?? []).map((k) => (
                      <button
                        key={k.keyword}
                        type="button"
                        aria-pressed={selectedKeywords.includes(k.keyword)}
                        onClick={() => toggleKeyword(k.keyword)}
                        className="rounded-full border border-control bg-surface px-3 py-1 text-xs text-ink aria-pressed:border-accent aria-pressed:bg-accent aria-pressed:text-on-accent"
                      >
                        {k.keyword} ({k.count})
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div className="flex flex-col gap-1 text-sm text-ink">
                {t("catalog.spatialSearchLabel")}
                <Button
                  variant="outline"
                  aria-expanded={spatialOpen}
                  aria-controls="catalog-spatial-filter"
                  onClick={() => {
                    if (spatialOpen) {
                      setSpatialBbox(null);
                      setPage(1);
                    }
                    setSpatialOpen(!spatialOpen);
                  }}
                >
                  {spatialOpen ? t("catalog.spatialHide") : t("catalog.spatialShow")}
                </Button>
                {spatialOpen && (
                  <div id="catalog-spatial-filter">
                    <Suspense fallback={<LoadingState />}>
                      <CatalogSpatialFilter
                        onChange={(bbox) => {
                          setSpatialBbox(bbox);
                          setPage(1);
                        }}
                      />
                    </Suspense>
                  </div>
                )}
              </div>
            </div>
          ),
        }}
        work={{
          id: "catalog",
          label: t("domain.catalog"),
          content: (
            <div className="flex h-full flex-col gap-4 overflow-y-auto p-6">
              {tabs}
              {!hideHeading && <h1 className="sr-only">{t(viewHeadingKey)}</h1>}
              {/* P33.17 : nombre de résultats / état vide annoncé à chaque
                  changement de filtre (région polie, hors écran). */}
              <p role="status" className="sr-only">
                {query.isSuccess
                  ? hasActiveFilter && total === 0
                    ? t("catalog.emptyFilteredTitle")
                    : countText
                  : ""}
              </p>
              {openError && (
                <p role="alert" className="text-sm text-danger">
                  {openError}
                </p>
              )}
              {showStart && <StartPanel />}
              {query.isLoading && <LoadingState />}
              {query.isError && (
                <Banner variant="danger" onRetry={() => void query.refetch()}>
                  {t("catalog.loadError")}
                </Banner>
              )}
              {query.isSuccess &&
                query.data.items.length === 0 &&
                (() => {
                  if (hasActiveFilter) {
                    return (
                      <EmptyState
                        title={t("catalog.emptyFilteredTitle")}
                        description={t("catalog.emptyFilteredDescription")}
                        action={
                          <Button
                            variant="outline"
                            onClick={() => {
                              setSearchParams({});
                              setQ("");
                              setOwnerFilter("");
                              setStatusFilter("");
                              setSelectedKeywords([]);
                              setScope("all");
                              setSpatialBbox(null);
                              setPage(1);
                            }}
                          >
                            {t("catalog.resetFilters")}
                          </Button>
                        }
                      />
                    );
                  }
                  if (fixedType === "bookmark" || fixedType === "report") {
                    return (
                      <EmptyState
                        title={t(
                          fixedType === "report"
                            ? "catalog.emptyReportsTitle"
                            : "catalog.emptyBookmarksTitle",
                        )}
                        description={t(
                          fixedType === "report"
                            ? "catalog.emptyReportsDescription"
                            : "catalog.emptyBookmarksDescription",
                        )}
                        action={
                          fixedType === "report" ? (
                            <Link to="/reports/new" className="text-accent hover:underline">
                              {t("catalog.emptyReportsAction")}
                            </Link>
                          ) : undefined
                        }
                      />
                    );
                  }
                  // Profil pas encore chargé : ne pas montrer « Nouveau » à un lecteur.
                  if (privileges === undefined) return <LoadingState />;
                  if (!canCreate) return <EmptyState title={t("start.readerEmpty")} />;
                  return (
                    <EmptyState
                      title={t("catalog.emptyNoFilterTitle")}
                      description={t("catalog.emptyNoFilterDescription")}
                      action={<NewItemButton />}
                    />
                  );
                })()}
              {query.isSuccess && query.data.items.length > 0 && (
                <>
                  {/* REV-284(c) : repère de section pour la navigation par titres. */}
                  <h2 className="sr-only">{t("catalog.resultsHeading")}</h2>
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    {query.data.items.map((item) => (
                      <ItemCard
                        key={item.pk}
                        item={item}
                        onOpen={onOpenItem}
                        onIntent={onPrefetchItem}
                        actions={<ItemActions item={item} />}
                      />
                    ))}
                  </div>
                </>
              )}
              {total > 0 && (
                <div className="mt-auto flex items-center gap-3">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    {t("usage.previous")}
                  </Button>
                  <span className="text-sm text-ink-2">
                    {t("usage.pageOf", { page, totalPages })}
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    {t("usage.next")}
                  </Button>
                </div>
              )}
            </div>
          ),
        }}
        inspect={{
          id: "summary",
          label: t("catalog.summaryLabel"),
          content: (
            <Panel className="m-3 flex flex-col gap-2 text-sm">
              <p className="font-medium text-ink">
                {(() => {
                  const n = query.data?.total ?? 0;
                  return t(plural(n, "catalog.countOne", "catalog.countMany"), { n });
                })()}
              </p>
              <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1 text-xs text-ink-2">
                <dt>{t("catalog.searchResultLabel")}</dt>
                <dd>{q || "—"}</dd>
                <dt>{t("catalog.typeLabel")}</dt>
                <dd>
                  {type
                    ? type === "apps"
                      ? RESOURCE_TYPE_LABELS.app
                      : RESOURCE_TYPE_LABELS[type]
                    : t("catalog.allOption")}
                </dd>
                <dt>{t("catalog.scopeLabel")}</dt>
                <dd>{SCOPE_LABELS[scope]}</dd>
                <dt>{t("catalog.sortByLabel")}</dt>
                <dd>{SORT_LABELS[sort]}</dd>
                <dt>{t("catalog.ownerLabel")}</dt>
                <dd>{ownerFilter || t("catalog.allOption")}</dd>
                <dt>{t("catalog.keywordsLabel")}</dt>
                <dd>{selectedKeywords.length > 0 ? selectedKeywords.join(", ") : "—"}</dd>
                <dt>{t("catalog.spatialExtentLabel")}</dt>
                <dd>
                  {spatialBbox ? spatialBbox.map((n) => formatNumber(n, 2, 2)).join(", ") : "—"}
                </dd>
              </dl>
            </Panel>
          ),
        }}
      />
    </div>
  );
}

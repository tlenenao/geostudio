// SPDX-License-Identifier: Apache-2.0
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useItemClient } from "../api/ItemClientProvider";
import { CATALOG_TYPE_FILTERS } from "../api/resourceTypes";
import type { Item, ResourceType, ResourceTypeFilter } from "../api/types";
import { t } from "../i18n";
import { publicThumbnailSrc } from "../lib/publicThumbnail";
import { useDocumentMeta } from "../shell/useDocumentMeta";
import { CONFORMITY_RATE, rgaaStatus } from "./accessibility/status";
import { Banner } from "../ui/kit/Banner";
import { Button } from "../ui/kit/Button";
import { EmptyState } from "../ui/kit/EmptyState";
import { Input } from "../ui/kit/Input";
import { ItemCard } from "../ui/kit/ItemCard";
import { LoadingState } from "../ui/kit/LoadingState";
import { PageTitle } from "../ui/kit/PageTitle";
import "../i18n/domains/misc";
import { NativeSelect } from "../ui/kit/NativeSelect";

// Types servis par GET /public/items (PUBLIC_KINDS), présentés comme le catalogue privé :
// « App » (= app + dashboard + site, UX-09), carte, jeu de données.
const PUBLIC_TYPES: ResourceTypeFilter[] = ["apps", "map", "dataset"];
const PUBLIC_OPTIONS = CATALOG_TYPE_FILTERS.filter((f) => PUBLIC_TYPES.includes(f.value));
const PAGE_SIZE = 12;

/** Catalogue consultable sans connexion (P35.01) : items publiés, filtre
 * type/mot-clé, pagination — état dans l'URL. */
export function PublicCatalogPage() {
  const client = useItemClient();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const rawType = params.get("type");
  const type = PUBLIC_TYPES.find((p) => p === rawType);
  const tag = params.get("tag") ?? "";
  const page = Math.max(1, Number(params.get("page")) || 1);

  useDocumentMeta({
    title: t("publicCatalog.title"),
    description: t("publicCatalog.description"),
    canonicalUrl: `${window.location.origin}/public`,
  });

  const query = useQuery({
    queryKey: ["public-catalog", type, tag, page],
    queryFn: () =>
      client.listPublicItems({ type, tag: tag || undefined, page, pageSize: PAGE_SIZE }),
    retry: false,
  });

  function setParam(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  }

  function open(pk: string, resourceType: ResourceType) {
    const item = query.data?.items.find((i) => i.pk === pk);
    void navigate(
      resourceType === "site" && item?.slug
        ? `/sites/${encodeURIComponent(item.slug)}`
        : `/public/items/${encodeURIComponent(pk)}`,
    );
  }

  const pages = Math.max(1, Math.ceil((query.data?.total ?? 0) / PAGE_SIZE));
  const items: Item[] = (query.data?.items ?? []).map((i) => ({
    ...i,
    thumbnailUrl: publicThumbnailSrc(i.thumbnailUrl),
  }));

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-4 p-6">
      <header className="flex flex-col gap-1">
        <PageTitle>{t("publicCatalog.title")}</PageTitle>
        <p className="text-sm text-ink-2">{t("publicCatalog.description")}</p>
      </header>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm text-ink">
          {t("publicCatalog.typeLabel")}
          <NativeSelect
            className="h-control rounded-md border border-control bg-surface px-2 text-sm text-ink w-auto"
            value={type ?? ""}
            onChange={(e) => setParam("type", e.target.value)}
          >
            <option value="">{t("publicCatalog.allTypes")}</option>
            {PUBLIC_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="flex flex-col gap-1 text-sm text-ink">
          {t("publicCatalog.tagLabel")}
          <Input value={tag} onChange={(e) => setParam("tag", e.target.value)} />
        </label>
      </div>
      {query.isLoading && <LoadingState />}
      {query.isError && <Banner variant="danger">{t("publicCatalog.loadError")}</Banner>}
      {query.isSuccess && items.length === 0 && <EmptyState title={t("publicCatalog.empty")} />}
      {items.length > 0 && (
        <>
          <h2 className="sr-only">{t("catalog.resultsHeading")}</h2>
          <ul className="grid list-none grid-cols-1 gap-4 p-0 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((item) => (
              <li key={item.pk}>
                <ItemCard item={item} onOpen={open} />
              </li>
            ))}
          </ul>
        </>
      )}
      {pages > 1 && (
        <nav className="flex items-center justify-between" aria-label={t("publicCatalog.title")}>
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setParam("page", String(page - 1))}
          >
            {t("publicCatalog.previous")}
          </Button>
          <span className="text-sm text-ink-2">{t("publicCatalog.pageOf", { page, pages })}</span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= pages}
            onClick={() => setParam("page", String(page + 1))}
          >
            {t("publicCatalog.next")}
          </Button>
        </nav>
      )}
      <p className="text-sm text-ink-2">
        <Link to="/accessibilite" className="inline-flex min-h-6 items-center underline">
          {t("statusBar.accessibility", {
            status: t(`a11yStatus.${rgaaStatus(CONFORMITY_RATE)}`),
          })}
        </Link>
      </p>
    </main>
  );
}

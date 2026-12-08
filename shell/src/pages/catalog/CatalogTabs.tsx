// SPDX-License-Identifier: Apache-2.0
import { Link } from "react-router-dom";
import { t, type MessageKey } from "../../i18n";
import "../../i18n/domains/misc";

export type CatalogTabId = "all" | "views" | "reports";

const TABS: { id: CatalogTabId; to: string; label: MessageKey }[] = [
  { id: "all", to: "/", label: "catalogTabs.all" },
  { id: "views", to: "/?tab=views", label: "catalogTabs.views" },
  { id: "reports", to: "/?tab=reports", label: "catalogTabs.reports" },
];

export function CatalogTabs({ active }: { active: CatalogTabId }) {
  return (
    <nav aria-label={t("catalogTabs.label")} className="mb-3 flex gap-1 border-b border-rule">
      {TABS.map((tab) => (
        <Link
          key={tab.id}
          to={tab.to}
          aria-current={tab.id === active ? "page" : undefined}
          className={
            tab.id === active
              ? "border-b-2 border-accent px-3 py-2 text-sm font-semibold text-ink"
              : "px-3 py-2 text-sm text-ink-2 hover:text-ink"
          }
        >
          {t(tab.label)}
        </Link>
      ))}
    </nav>
  );
}

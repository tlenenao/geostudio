// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import { registerWidget } from "../registry";
import type { WidgetItem } from "../../api/types";
import { LayoutEditor } from "../LayoutEditor";
import { GridCanvas } from "../GridCanvas";
import { WidgetHost } from "../WidgetHost";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { Input } from "../../ui/kit/Input";

type Tab = { id: string; label: string; items: WidgetItem[] };
type TabsProps = { tabs: Tab[] };

const inputCls = "h-9 rounded-md border border-rule px-2 text-sm";

export function registerTabsWidget(): void {
  registerWidget({
    type: "tabs",
    label: t("widgetTabs.paletteLabel"),
    defaultProps: { tabs: [{ id: "tab-1", label: "Onglet 1", items: [] }] },
    defaultSize: { w: 6, h: 6 },
    // Son seul champ, `tabs`, est array-shaped — hors de portée pour
    // updateWidgetProps en v1 (cf. Global Constraints). Rien à lister ici.
    configSchema: [],
    PropsPanel: ({ props, onChange, dataSources, variables }) => {
      const { tabs } = props as TabsProps;
      const [activeId, setActiveId] = useState(tabs[0]?.id);
      const active = tabs.find((t) => t.id === activeId) ?? tabs[0];

      function addTab() {
        const tab = { id: crypto.randomUUID(), label: `Onglet ${tabs.length + 1}`, items: [] };
        onChange({ tabs: [...tabs, tab] });
        setActiveId(tab.id);
      }
      function renameTab(id: string, label: string) {
        onChange({ tabs: tabs.map((t) => (t.id === id ? { ...t, label } : t)) });
      }
      function removeTab(id: string) {
        if (tabs.length <= 1) return;
        const next = tabs.filter((t) => t.id !== id);
        onChange({ tabs: next });
        if (activeId === id) setActiveId(next[0].id);
      }
      function moveTab(id: string, dir: -1 | 1) {
        const i = tabs.findIndex((t) => t.id === id);
        const j = i + dir;
        if (j < 0 || j >= tabs.length) return;
        const next = [...tabs];
        [next[i], next[j]] = [next[j], next[i]];
        onChange({ tabs: next });
      }
      function setActiveItems(items: WidgetItem[]) {
        onChange({ tabs: tabs.map((t) => (t.id === activeId ? { ...t, items } : t)) });
      }

      if (!active) return null;

      return (
        <div className="flex flex-col gap-2 text-sm">
          <div className="flex flex-col gap-1">
            {tabs.map((tab, i) => (
              <div key={tab.id} className="flex items-center gap-1">
                <button
                  type="button"
                  aria-label={t("widgetTabs.selectTabAria", { label: tab.label })}
                  className={tab.id === activeId ? "font-semibold underline" : ""}
                  onClick={() => setActiveId(tab.id)}
                >
                  {tab.label}
                </button>
                <Input
                  aria-label={t("widgetTabs.tabNameAria", { label: tab.label })}
                  className={inputCls}
                  value={tab.label}
                  onChange={(e) => renameTab(tab.id, e.target.value)}
                />
                <button
                  type="button"
                  aria-label={t("widgetTabs.moveUpAria", { label: tab.label })}
                  disabled={i === 0}
                  onClick={() => moveTab(tab.id, -1)}
                >
                  ↑
                </button>
                <button
                  type="button"
                  aria-label={t("widgetTabs.moveDownAria", { label: tab.label })}
                  disabled={i === tabs.length - 1}
                  onClick={() => moveTab(tab.id, 1)}
                >
                  ↓
                </button>
                <button
                  type="button"
                  aria-label={t("widgetTabs.removeTabAria", { label: tab.label })}
                  disabled={tabs.length <= 1}
                  className="text-xs text-danger disabled:opacity-30"
                  onClick={() => removeTab(tab.id)}
                >
                  {t("widgetTabs.removeTab")}
                </button>
              </div>
            ))}
            <button
              type="button"
              aria-label={t("widgetTabs.addTabAria")}
              className={inputCls}
              onClick={addTab}
            >
              {t("widgetTabs.addTab")}
            </button>
          </div>
          <LayoutEditor
            items={active.items}
            onChange={setActiveItems}
            dataSources={dataSources}
            breakpoint="lg"
            variables={variables}
          />
        </div>
      );
    },
    Component: ({ props, ctx }) => {
      const { tabs } = props as TabsProps;
      const [activeId, setActiveId] = useState(tabs[0]?.id);
      const active = tabs.find((t) => t.id === activeId) ?? tabs[0];

      if (!active) {
        return (
          <div className="flex h-full items-center justify-center bg-sunken text-xs text-ink-2">
            {t("widgetTabs.noTab")}
          </div>
        );
      }

      if (ctx.mode === "edit") {
        return (
          <div className="flex h-full flex-col">
            <div className="flex gap-1 border-b border-[var(--gs-color-border)] p-1 text-xs">
              {tabs.map((t) => (
                <span key={t.id} className="px-2 py-1">
                  {t.label}
                </span>
              ))}
            </div>
            <div className="min-h-0 flex-1">
              <GridCanvas
                items={active.items}
                breakpoint={ctx.breakpoint ?? "lg"}
                editable={false}
                selectedId={null}
                onSelect={() => {}}
                onMoveItem={() => {}}
                onRemoveItem={() => {}}
                renderItem={(item) => (
                  <WidgetHost
                    item={item}
                    mode="preview"
                    pages={ctx.pages}
                    navigate={ctx.navigate}
                    breakpoint={ctx.breakpoint}
                  />
                )}
              />
            </div>
          </div>
        );
      }

      return (
        <div className="flex h-full flex-col">
          <div className="flex gap-1 border-b border-[var(--gs-color-border)] p-1 text-xs">
            {tabs.map((t) => (
              // gs-raw-color-ok (SP-B12c grounding) : text-white reste ici volontairement, même
              // convention que widgets/index.tsx (bouton) et form.tsx (bouton
              // d'envoi) — le fond de l'onglet actif est la couleur "primary"
              // de l'app auteur.
              <button
                key={t.id}
                type="button"
                className={`rounded px-2 py-1 ${t.id === active.id ? "bg-[var(--gs-color-primary)] text-white" : ""}`} // gs-raw-color-ok: cf. commentaire ci-dessus
                onClick={() => setActiveId(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>
          <div className="min-h-0 flex-1">
            <GridCanvas
              items={active.items}
              breakpoint={ctx.breakpoint ?? "lg"}
              editable={false}
              selectedId={null}
              onSelect={() => {}}
              onMoveItem={() => {}}
              onRemoveItem={() => {}}
              renderItem={(item) => (
                <WidgetHost
                  item={item}
                  mode={ctx.mode}
                  pages={ctx.pages}
                  navigate={ctx.navigate}
                  breakpoint={ctx.breakpoint}
                />
              )}
            />
          </div>
        </div>
      );
    },
  });
}

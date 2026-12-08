// SPDX-License-Identifier: Apache-2.0
import { useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { DataSourceSelect } from "../../DataSourceSelect";
import { useItemClient } from "../../../api/ItemClientProvider";
import type { DataSource } from "../../../api/types";
import { t } from "../../../i18n";
import { LoadingState } from "../../../ui/kit/LoadingState";
import { qk } from "../../../api/queryKeys";
import { fieldsFromSchema, type FormField } from "./formLogic";

const overrideInputCls = "h-9 w-full rounded border border-rule px-2 text-xs";

function FieldOverrides({
  fields,
  onChange,
}: {
  fields: FormField[];
  onChange: (fields: FormField[]) => void;
}) {
  const sorted = [...fields].sort((a, b) => a.order - b.order);

  function patch(name: string, changes: Partial<FormField>) {
    onChange(fields.map((f) => (f.name === name ? { ...f, ...changes } : f)));
  }

  function reorder(fromIndex: number, toIndex: number) {
    if (fromIndex === toIndex) return;
    const next = [...sorted];
    const [moved] = next.splice(fromIndex, 1);
    next.splice(toIndex, 0, moved);
    onChange(next.map((f, i) => ({ ...f, order: i })));
  }

  // Une ref : une variable locale serait perdue à chaque re-rendu pendant le glisser (REV-365 g).
  const dragIndex = useRef<number | null>(null);

  return (
    <ul className="flex flex-col gap-1">
      {sorted.map((f, i) => (
        <li
          key={f.name}
          draggable
          onDragStart={(e) => {
            dragIndex.current = i;
            e.dataTransfer.setData("text/plain", String(i));
          }}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (dragIndex.current !== null) reorder(dragIndex.current, i);
            dragIndex.current = null;
          }}
          className="flex cursor-move flex-col gap-1 rounded border border-rule p-1.5"
        >
          <div className="flex flex-wrap items-center gap-1">
            <span className="text-xs text-ink-2" aria-hidden="true">
              ⠿
            </span>
            <button
              type="button"
              className="rounded border border-rule px-1 text-xs disabled:opacity-50"
              aria-label={t("widgetForm.moveFieldUpAria", { name: f.name })}
              disabled={i === 0}
              onClick={() => reorder(i, i - 1)}
            >
              ↑
            </button>
            <button
              type="button"
              className="rounded border border-rule px-1 text-xs disabled:opacity-50"
              aria-label={t("widgetForm.moveFieldDownAria", { name: f.name })}
              disabled={i === sorted.length - 1}
              onClick={() => reorder(i, i + 1)}
            >
              ↓
            </button>
            <input
              aria-label={t("widgetForm.fieldLabelAria", { name: f.name })}
              className={overrideInputCls}
              value={f.label}
              onChange={(e) => patch(f.name, { label: e.target.value })}
            />
            <label className="flex items-center gap-1 whitespace-nowrap text-xs">
              {/* eslint-disable-next-line geostudio/label-no-aria-label -- le nom accessible contient le texte visible et ajoute le contexte dynamique (champ/ligne) */}
              <input
                type="checkbox"
                aria-label={t("widgetForm.hideFieldAria", { name: f.name })}
                checked={f.hidden}
                onChange={(e) => patch(f.name, { hidden: e.target.checked })}
              />
              {t("widgetForm.hiddenToggle")}
            </label>
            {f.type !== "unsupported" && f.type !== "attachment" && f.type !== "list" && (
              <label className="flex items-center gap-1 whitespace-nowrap text-xs">
                {/* eslint-disable-next-line geostudio/label-no-aria-label -- le nom accessible contient le texte visible et ajoute le contexte dynamique (champ/ligne) */}
                <input
                  type="checkbox"
                  aria-label={t("widgetForm.requireFieldAria", { name: f.name })}
                  checked={f.required}
                  onChange={(e) => patch(f.name, { required: e.target.checked })}
                />
                {t("widgetForm.requiredToggle")}
              </label>
            )}
          </div>
          {(f.type === "integer" || f.type === "number") && (
            <div className="flex gap-1">
              <input
                aria-label={t("widgetForm.minFieldAria", { name: f.name })}
                type="number"
                placeholder={t("widgetForm.minPlaceholder")}
                className={overrideInputCls}
                value={f.min ?? ""}
                onChange={(e) =>
                  patch(f.name, { min: e.target.value === "" ? undefined : Number(e.target.value) })
                }
              />
              <input
                aria-label={t("widgetForm.maxFieldAria", { name: f.name })}
                type="number"
                placeholder={t("widgetForm.maxPlaceholder")}
                className={overrideInputCls}
                value={f.max ?? ""}
                onChange={(e) =>
                  patch(f.name, { max: e.target.value === "" ? undefined : Number(e.target.value) })
                }
              />
            </div>
          )}
          {f.type === "string" && (
            <input
              aria-label={t("widgetForm.patternFieldAria", { name: f.name })}
              placeholder={t("widgetForm.patternPlaceholder")}
              className={overrideInputCls}
              value={f.pattern ?? ""}
              onChange={(e) => patch(f.name, { pattern: e.target.value || undefined })}
            />
          )}
        </li>
      ))}
    </ul>
  );
}

export function FormPropsPanel({
  props,
  onChange,
  dataSources,
}: {
  props: Record<string, unknown>;
  onChange: (props: Record<string, unknown>) => void;
  dataSources: DataSource[];
}) {
  const client = useItemClient();
  const dataSourceId = String(props.dataSourceId ?? "");
  const fields = (props.fields as FormField[] | undefined) ?? [];
  const source = dataSources.find((s) => s.id === dataSourceId);
  const collectionId = source?.layer ?? "";
  const schemaQuery = useQuery({
    queryKey: qk.collectionSchema(collectionId),
    queryFn: () => client.getCollectionSchema(collectionId),
    enabled: collectionId !== "",
  });

  return (
    <div className="flex flex-col gap-2 text-sm">
      <DataSourceSelect
        value={dataSourceId}
        dataSources={dataSources.filter((s) => s.type === "features")}
        onChange={(id) => onChange({ ...props, dataSourceId: id, fields: [], geometryType: null })}
      />
      {collectionId !== "" && schemaQuery.isLoading && (
        <LoadingState label={t("widgetForm.loadingSchema")} />
      )}
      {collectionId !== "" && schemaQuery.isError && (
        <p role="alert" className="text-xs text-danger">
          {t("widgetForm.schemaNotFound", { collectionId })}
        </p>
      )}
      {collectionId !== "" && schemaQuery.data && fields.length === 0 && (
        <button
          type="button"
          className="rounded border border-rule px-2 py-1 text-xs hover:bg-sunken"
          onClick={() =>
            onChange({
              ...props,
              fields: fieldsFromSchema(schemaQuery.data),
              geometryType: schemaQuery.data.geometry?.type ?? null,
            })
          }
        >
          {t("widgetForm.loadSchemaButton")}
        </button>
      )}
      {fields.length > 0 && (
        <FieldOverrides fields={fields} onChange={(next) => onChange({ ...props, fields: next })} />
      )}
    </div>
  );
}

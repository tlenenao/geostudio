// SPDX-License-Identifier: Apache-2.0
import type { Dispatch, MutableRefObject, SetStateAction } from "react";
import { useQuery } from "@tanstack/react-query";
import { plural, t } from "../../../i18n";
import { Button } from "../../../ui/kit/Button";
import { formatDateTime } from "../../../lib/format";
import type { CollectionSchema } from "../../../api/types";
import { ACCURACY_WARN_M, GeometryInput, lineKind, type GeometryIssue } from "../GeometryInput";
import { schemaKind, type FormField } from "./formLogic";
import {
  AttachmentFieldInput,
  FieldInput,
  MultiChoiceInput,
  fieldInputCls,
  type Client,
} from "./fieldInputs";
import { Input } from "../../../ui/kit/Input";

// ARC-27 : « mes saisies » — enregistrements créés par l'appelant, plus récents d'abord.
export function MyEntries({ client, collectionId }: { client: Client; collectionId: string }) {
  const query = useQuery({
    queryKey: ["my-entries", collectionId],
    queryFn: () => (client.listMyEntries ? client.listMyEntries(collectionId, 20) : []),
    retry: false,
  });
  const entries = query.data ?? [];
  return (
    <section aria-label={t("widgetForm.myEntries")} className="flex flex-col gap-1">
      <h3 className="text-sm font-medium">{t("widgetForm.myEntries")}</h3>
      {query.isError && <p className="text-xs text-danger">{t("widgetForm.myEntriesError")}</p>}
      {!query.isError && entries.length === 0 && (
        <p className="text-xs text-ink-2">{t("widgetForm.myEntriesEmpty")}</p>
      )}
      <ul className="flex flex-col gap-1">
        {entries.map((e) => {
          const first = Object.values(e.properties).find((v) => typeof v === "string" && v !== "");
          return (
            <li key={e.fid} className="flex justify-between gap-2 text-xs">
              <span className="truncate">{String(first ?? `#${e.fid}`)}</span>
              <time dateTime={e.at} className="text-ink-2">
                {formatDateTime(e.at)}
              </time>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

// REV-223 : résumé d'erreurs figé à la soumission (role=alert unique).
export function ErrorSummary({
  fields,
  summaryNames,
}: {
  fields: FormField[];
  summaryNames: string[] | null;
}) {
  return (
    <>
      {summaryNames !== null &&
        (() => {
          const invalid = fields.filter((f) => summaryNames.includes(f.name));
          if (invalid.length === 0) return null;
          const title = t(
            plural(invalid.length, "widgetForm.errorSummaryOne", "widgetForm.errorSummaryMany"),
            { count: invalid.length },
          );
          return (
            <div
              role="alert"
              aria-label={title}
              className="rounded border border-danger bg-danger-soft p-2 text-xs text-danger"
            >
              <p className="font-medium">{title}</p>
              <ul className="list-disc pl-4">
                {invalid.map((f) => (
                  <li key={f.name}>
                    <a
                      href={`#field-${f.name}`}
                      className="underline"
                      onClick={(e) => {
                        e.preventDefault();
                        document.getElementById(`field-${f.name}`)?.focus();
                      }}
                    >
                      {f.label}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          );
        })()}
    </>
  );
}

export function FieldsList({
  fields,
  values,
  errorFor,
  summaryNames,
  editedRef,
  setValues,
  setTouched,
  schema,
  client,
  collectionId,
  editingId,
  mobile,
  pendingFiles,
  setPendingFiles,
}: {
  fields: FormField[];
  values: Record<string, unknown>;
  errorFor: (field: FormField) => string | null;
  summaryNames: string[] | null;
  editedRef: MutableRefObject<Set<string>>;
  setValues: Dispatch<SetStateAction<Record<string, unknown>>>;
  setTouched: Dispatch<SetStateAction<Record<string, boolean>>>;
  schema: CollectionSchema | undefined;
  client: Client;
  collectionId: string;
  editingId: string | number | null;
  mobile: boolean;
  pendingFiles: Record<string, File | null>;
  setPendingFiles: Dispatch<SetStateAction<Record<string, File | null>>>;
}) {
  return (
    <>
      {fields.map((f) =>
        f.multiple && f.options ? (
          <div key={f.name} className="flex flex-col gap-1">
            <span id={`field-${f.name}-label`}>
              {f.label}
              {f.required ? " *" : ""}
            </span>
            {f.hint && <span className="text-xs text-ink-2">{f.hint}</span>}
            <MultiChoiceInput
              field={f}
              value={values[f.name]}
              onChange={(v) => {
                editedRef.current.add(f.name);
                setValues((old) => ({ ...old, [f.name]: v }));
              }}
              onBlur={() => setTouched((t) => ({ ...t, [f.name]: true }))}
              error={errorFor(f)}
            />
            {errorFor(f) && (
              <span
                id={`field-${f.name}-error`}
                role={summaryNames?.length ? undefined : "alert"}
                className="text-xs text-danger"
              >
                {errorFor(f)}
              </span>
            )}
          </div>
        ) : f.type === "attachment" ? (
          <div key={f.name} className="flex flex-col gap-1">
            <span id={`field-${f.name}-label`}>
              {f.label}
              {f.required ? " *" : ""}
            </span>
            {f.hint && <span className="text-xs text-ink-2">{f.hint}</span>}
            <AttachmentFieldInput
              collectionId={collectionId}
              fid={editingId === null ? null : String(editingId)}
              fieldKey={f.name}
              client={client}
              labelledBy={`field-${f.name}-label`}
              {...((f.kind ?? schemaKind(schema, f.name))
                ? { kind: (f.kind ?? schemaKind(schema, f.name))! }
                : {})}
              {...(mobile
                ? {
                    queued: pendingFiles[f.name] ?? null,
                    onQueue: (file: File | null) =>
                      setPendingFiles((old) => ({ ...old, [f.name]: file })),
                  }
                : {})}
            />
          </div>
        ) : (
          <label key={f.name} className="flex flex-col gap-1">
            {f.label}
            {f.required ? " *" : ""}
            {f.hint && <span className="text-xs text-ink-2">{f.hint}</span>}
            <FieldInput
              field={f}
              value={values[f.name]}
              onChange={(v) =>
                setValues((old) => {
                  editedRef.current.add(f.name);
                  const next = { ...old, [f.name]: v };
                  // ARC-13 : choisir un sous-type pré-remplit ses défauts sur les champs vides.
                  const sub = schema?.subtypes;
                  if (sub && sub.field === f.name) {
                    const picked = sub.items.find((i) => String(i.value) === String(v));
                    for (const [k, d] of Object.entries(picked?.defaults ?? {}))
                      if (next[k] === undefined || next[k] === "") next[k] = d;
                  }
                  return next;
                })
              }
              onBlur={() => setTouched((t) => ({ ...t, [f.name]: true }))}
              error={errorFor(f)}
            />
            {errorFor(f) && (
              // REV-323 : pas de double annonce — quand le résumé (role=alert) est affiché, le
              // message du champ n'est plus qu'un `aria-describedby` relu au focus.
              <span
                id={`field-${f.name}-error`}
                role={summaryNames?.length ? undefined : "alert"}
                className="text-xs text-danger"
              >
                {errorFor(f)}
              </span>
            )}
          </label>
        ),
      )}
    </>
  );
}

export function GeometrySection({
  geometryType,
  geomKey,
  loadedGeometry,
  editedRef,
  setLoadedGeometry,
  setGeomIssue,
  setGeometryError,
  geometryError,
  mobile,
  locate,
  geoError,
  accuracy,
  lon,
  lat,
  setLon,
  setLat,
}: {
  geometryType: string | null | undefined;
  geomKey: number;
  loadedGeometry: unknown;
  editedRef: MutableRefObject<Set<string>>;
  setLoadedGeometry: (g: unknown) => void;
  setGeomIssue: (i: GeometryIssue) => void;
  setGeometryError: (e: string | null) => void;
  geometryError: string | null;
  mobile: boolean;
  locate: () => void;
  geoError: boolean;
  accuracy: number | null;
  lon: string;
  lat: string;
  setLon: (v: string) => void;
  setLat: (v: string) => void;
}) {
  return (
    <>
      {lineKind(geometryType) && (
        <GeometryInput
          key={geomKey}
          geometryType={geometryType!}
          value={loadedGeometry}
          onChange={(g, issue) => {
            editedRef.current.add("__geom");
            setLoadedGeometry(g);
            setGeomIssue(issue);
            setGeometryError(null);
          }}
        />
      )}
      {geometryError && (
        <p role="alert" className="text-xs text-danger">
          {geometryError}
        </p>
      )}
      {mobile && geometryType === "Point" && (
        <div className="flex flex-col gap-1">
          <Button type="button" variant="outline" onClick={locate}>
            {t("widgetForm.useMyPosition")}
          </Button>
          {geoError && (
            <p role="alert" className="text-xs text-danger">
              {t("widgetForm.positionError")}
            </p>
          )}
          {accuracy !== null && (
            <p
              className={accuracy > ACCURACY_WARN_M ? "text-xs text-danger" : "text-xs text-ink-2"}
              role={accuracy > ACCURACY_WARN_M ? "alert" : undefined}
            >
              {t(
                accuracy > ACCURACY_WARN_M ? "widgetForm.accuracyWarning" : "widgetForm.accuracyOk",
                { meters: Math.round(accuracy) },
              )}
            </p>
          )}
        </div>
      )}
      {geometryType === "Point" && (
        <div className="flex gap-2">
          <label className="flex flex-1 flex-col gap-1">
            {t("widgetForm.longitude")}
            <Input
              type="number"
              step="any"
              className={fieldInputCls}
              value={lon}
              onChange={(e) => {
                editedRef.current.add("__geom");
                setLon(e.target.value);
              }}
            />
          </label>
          <label className="flex flex-1 flex-col gap-1">
            {t("widgetForm.latitude")}
            <Input
              type="number"
              step="any"
              className={fieldInputCls}
              value={lat}
              onChange={(e) => {
                editedRef.current.add("__geom");
                setLat(e.target.value);
              }}
            />
          </label>
        </div>
      )}
    </>
  );
}

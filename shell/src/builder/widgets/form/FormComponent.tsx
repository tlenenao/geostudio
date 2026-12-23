// SPDX-License-Identifier: Apache-2.0
import "../../../i18n/domains/widgets";
import "../../../i18n/domains/misc";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient } from "../../../api/ItemClientProvider";
import { useInstanceInfo } from "../../../api/hooks";
import { useBusAction } from "../../ActionBusContext";
import { FeatureValidationError } from "../../../api/itemClient";
import { ApiError } from "../../../api/ApiError";
import type { DataRecord } from "../../../api/types";
import type { WidgetContext } from "../../registry";
import { t } from "../../../i18n";
import { ConfirmDialog } from "../../../ui/kit/ConfirmDialog";
import { FeatureHistoryPanel } from "../FeatureHistoryPanel";
import { RelatedRecordsPanel } from "../RelatedRecordsPanel";
import { CoreUnreachableError } from "../../../api/CoreUnreachableError";
import { listBlobs } from "../../../offline/outbox";
import { outboxErrorMessage, useOfflineConsent } from "../../../offline/offlineConsent";
import { blobToFile } from "../../../offline/sync";
import type { OutboxEntry } from "../../../offline/db";
import { OutboxList } from "../../../offline/OutboxList";
import { useOutbox } from "../../../offline/useOutbox";
import {
  applyDomains,
  isFieldVisible,
  localizeField,
  schemaKind,
  validateField,
  type FormField,
} from "./formLogic";
import { uploadAttachment } from "./fieldInputs";
import { ErrorSummary, FieldsList, GeometrySection, MyEntries } from "./formParts";
import { useFormGeometry } from "./useFormGeometry";
import { useFormRecord } from "./useFormRecord";

export function FormComponent({
  props,
  ctx,
}: {
  props: Record<string, unknown>;
  ctx: WidgetContext;
}) {
  const client = useItemClient();
  const queryClient = useQueryClient();
  const baseFields = ((props.fields as FormField[] | undefined) ?? [])
    .filter((f) => !f.hidden && f.type !== "unsupported" && f.type !== "list")
    .sort((a, b) => a.order - b.order)
    .map(localizeField);
  // Les colonnes `list` (non éditables ici) sont renvoyées telles que chargées :
  // le PUT remplace tout, les omettre les mettrait à NULL (c01-004).
  const allFields = ((props.fields as FormField[] | undefined) ?? []).filter(
    (f) => f.type !== "unsupported",
  );
  const geometryType = props.geometryType as string | null | undefined;
  // ARC-27 : mode collecte mobile (GPS, photo à l'enregistrement, « mes saisies »).
  const mobile = props.mobile === true;
  const showMyEntries = props.showMyEntries === true;
  const [pendingFiles, setPendingFiles] = useState<Record<string, File | null>>({});
  // L8 : identité d'opération créée à l'ouverture du brouillon (= Idempotency-Key de la création,
  // en ligne comme en file) ; renouvelée à chaque nouvelle saisie.
  const opIdRef = useRef<string>(crypto.randomUUID());
  // Saisie rouverte depuis la file : supprimée de la file quand l'envoi direct réussit.
  const queuedRef = useRef<{ opId: string; createdAt: number } | null>(null);
  const outbox = useOutbox();
  const [queueNotice, setQueueNotice] = useState<string | null>(null);
  const consent = useOfflineConsent(outbox?.ownerKey, allFields, !!geometryType);
  const {
    lon,
    lat,
    setLon,
    setLat,
    accuracy,
    setAccuracy,
    geoError,
    setGeoError,
    locate,
    geomIssue,
    setGeomIssue,
    geomKey,
    bumpGeomKey,
    geometryError,
    setGeometryError,
    loadedGeometry,
    setLoadedGeometry,
  } = useFormGeometry();
  const {
    values,
    setValues,
    touched,
    setTouched,
    serverErrors,
    setServerErrors,
    etag,
    setEtag,
    etagLoading,
    setEtagLoading,
    editingId,
    setEditingId,
    conflict,
    setConflict,
    editedRef,
  } = useFormRecord();
  const [genericError, setGenericError] = useState(false);
  const [attachmentFailed, setAttachmentFailed] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  // Résumé d'erreurs figé à la soumission (REV-223) : ne se recalcule pas à chaque frappe,
  // sinon le role=alert serait réannoncé en continu. null = aucune soumission en cours.
  // Les messages par champ restent rendus mais sans role=alert tant que le résumé est affiché
  // (REV-323 : plus de double annonce) ; relus au focus via aria-describedby.
  const [summaryNames, setSummaryNames] = useState<string[] | null>(null);

  const collectionId = ctx.data?.layer ?? "";
  // ARC-13 : domaines et sous-types lus au schéma courant (ils peuvent changer après la
  // configuration du widget) ; sans schéma, le formulaire reste celui de la config.
  const schemaQuery = useQuery({
    queryKey: ["collection-schema-domains", collectionId],
    queryFn: () => client.getCollectionSchema(collectionId),
    enabled: collectionId !== "",
    staleTime: 60_000,
    retry: false,
  });
  const withDomains = applyDomains(baseFields, schemaQuery.data, values);
  const everyName = withDomains.map((f) => f.name);
  // ARC-27 : seuls les champs pertinents (`visibleWhen`) sont affichés, validés et envoyés.
  const fields = withDomains.filter((f) => isFieldVisible(f, values, everyName));
  const irrelevant = new Set(withDomains.filter((f) => !fields.includes(f)).map((f) => f.name));
  const permissionQuery = useQuery({
    queryKey: ["collection-permission", collectionId],
    queryFn: () => client.getCollectionPermission(collectionId),
    enabled: collectionId !== "",
  });
  const instanceQuery = useInstanceInfo();
  const readOnly = instanceQuery.data?.readOnly === true;
  // Defaulting to `true` while the permission query is still loading
  // (`data === undefined`, `isError === false`) avoids a flash of
  // disabled UI in the common case. But a genuinely failed query (e.g.
  // StaticItemClient's zero-backend `unsupported()` rejection in a static
  // export) also leaves `data === undefined` — `?? true` alone can't tell
  // those apart and would fail open, rendering the form as writable when
  // it can never actually write (SP-18a review, I5).
  const canWrite = (permissionQuery.isError ? false : (permissionQuery.data ?? true)) && !readOnly;

  const write = useMutation({
    mutationFn: async (input: {
      properties: Record<string, unknown>;
      geometry: unknown | null;
    }) => {
      const feature = {
        type: "Feature" as const,
        properties: input.properties,
        geometry: input.geometry,
      };
      let fid: string | number;
      if (editingId !== null) {
        const args = [collectionId, String(editingId), feature] as const;
        if (etag) await client.updateFeature(...args, { ifMatch: etag });
        else await client.updateFeature(...args);
        fid = editingId;
      } else {
        fid = (
          await client.createFeature(collectionId, feature, { idempotencyKey: opIdRef.current })
        ).id;
      }
      // Photos mises en file : envoyées une fois la saisie identifiée (création ou reprise après
      // échec). Un échec ne fait pas échouer la saisie déjà enregistrée ; il est remonté
      // pour que le formulaire reste ouvert sur cette saisie avec les fichiers à renvoyer.
      const failed: Record<string, File> = {};
      for (const [key, file] of Object.entries(pendingFiles)) {
        if (!file) continue;
        try {
          await uploadAttachment(client, collectionId, String(fid), key, file);
        } catch {
          failed[key] = file;
        }
      }
      return { fid, failed };
    },
  });

  const remove = useMutation({
    mutationFn: () =>
      etag
        ? client.deleteFeature(collectionId, String(editingId), { ifMatch: etag })
        : client.deleteFeature(collectionId, String(editingId)),
  });

  async function handleDelete() {
    if (editingId === null) return;
    try {
      await remove.mutateAsync();
      void queryClient.invalidateQueries({ queryKey: ["datasource"] });
      ctx.bus?.emit(ctx.widgetId ?? "", "submitted", { properties: {} });
      resetTo();
    } catch (err) {
      setGenericError(true);
      ctx.bus?.emit(ctx.widgetId ?? "", "failed", {
        message: err instanceof Error ? err.message : "unknown",
      });
    }
  }

  // Lit l'état serveur de l'enregistrement : ETag + valeurs à jour (client sans
  // `getFeature` ou lecture en échec : on garde ce qui est affiché, sans If-Match).
  async function syncFromServer(fid: string | number, applyValues: boolean) {
    if (!client.getFeature) return;
    setEtagLoading(true);
    try {
      const f = await client.getFeature(collectionId, String(fid));
      setEtag(f.etag);
      if (applyValues) {
        // Les champs déjà saisis par l'utilisateur priment sur la lecture serveur.
        const edited = editedRef.current;
        setValues((old) => {
          const next = { ...f.properties };
          for (const name of edited) if (name in old) next[name] = old[name];
          return next;
        });
        if (!edited.has("__geom")) {
          setLoadedGeometry(f.geometry ?? null);
          bumpGeomKey();
          const g = f.geometry as { type?: string; coordinates?: number[] } | null;
          if (geometryType === "Point" && g?.type === "Point" && Array.isArray(g.coordinates)) {
            setLon(String(g.coordinates[0]));
            setLat(String(g.coordinates[1]));
          }
        }
      }
    } catch {
      setEtag(null);
    } finally {
      setEtagLoading(false);
    }
  }

  function resetTo() {
    editedRef.current = new Set();
    setEtag(null);
    setConflict(false);
    setValues({});
    setTouched({});
    setServerErrors({});
    setGenericError(false);
    setAttachmentFailed(false);
    setLon("");
    setLat("");
    setLoadedGeometry(null);
    bumpGeomKey();
    setGeomIssue(null);
    setGeometryError(null);
    setAccuracy(null);
    setEditingId(null);
    setSummaryNames(null);
    setPendingFiles({});
    setGeoError(false);
    opIdRef.current = crypto.randomUUID();
    queuedRef.current = null;
    setQueueNotice(null);
    write.reset();
  }
  useBusAction(ctx.bus, ctx.widgetId, "reset", resetTo);

  function handleLoadRecord(payload?: unknown) {
    const record = payload as DataRecord | undefined;
    if (!record) return;
    setEditingId(record.id);
    setConflict(false);
    editedRef.current = new Set();
    setEtag(null);
    void syncFromServer(record.id, true);
    setValues({ ...record.properties });
    setTouched({});
    setServerErrors({});
    setGenericError(false);
    setSummaryNames(null);
    setLoadedGeometry(record.geometry ?? null);
    bumpGeomKey();
    setGeomIssue(null);
    setGeometryError(null);
    const geom = record.geometry as { type?: string; coordinates?: number[] } | undefined;
    if (geometryType === "Point" && geom?.type === "Point" && Array.isArray(geom.coordinates)) {
      setLon(String(geom.coordinates[0]));
      setLat(String(geom.coordinates[1]));
    } else {
      setLon("");
      setLat("");
    }
  }
  useBusAction(ctx.bus, ctx.widgetId, "loadRecord", handleLoadRecord);

  function errorFor(field: FormField): string | null {
    if (touched[field.name]) {
      const clientError = validateField(field, values[field.name]);
      if (clientError) return clientError;
    }
    return serverErrors[field.name] ?? null;
  }

  /** `false` : avertissement refusé, rien d'écrit, saisie ouverte. */
  async function queueEntry(properties: Record<string, unknown>, geometry: unknown) {
    if (!outbox || !(await consent.ask())) return false;
    const blobs = Object.entries(pendingFiles)
      .filter((kv): kv is [string, File] => kv[1] != null)
      .map(([fieldKey, file]) => {
        const f = allFields.find((x) => x.name === fieldKey);
        return {
          fieldKey,
          kind: f?.kind ?? schemaKind(schemaQuery.data, fieldKey) ?? "image",
          file,
        };
      });
    try {
      await outbox.enqueue(
        { opId: opIdRef.current, collectionId, payload: { properties, geometry }, blobs },
        queuedRef.current?.createdAt,
      );
    } catch (err) {
      setGenericError(false);
      setQueueNotice(outboxErrorMessage(err));
      return true; // le formulaire reste ouvert : rien n'est perdu
    }
    resetTo();
    setQueueNotice(t("outbox.queuedNotice"));
    ctx.bus?.emit(ctx.widgetId ?? "", "submitted", { properties });
    // Demande de stockage persistant (best-effort) : évite l'éviction de la file par le navigateur.
    void navigator.storage?.persist?.();
    return true;
  }

  // Rouvre une saisie de la file (sans fiche serveur) : même opId, même horodatage d'origine.
  async function handleEditQueued(entry: OutboxEntry) {
    const stored = await listBlobs(entry.ownerKey, entry.opId);
    resetTo();
    opIdRef.current = entry.opId;
    queuedRef.current = { opId: entry.opId, createdAt: entry.createdAt };
    setValues({ ...entry.payload.properties });
    const files: Record<string, File | null> = {};
    for (const b of stored) files[b.fieldKey] = blobToFile(b);
    setPendingFiles(files);
    const g = entry.payload.geometry as { type?: string; coordinates?: number[] } | null;
    setLoadedGeometry(g ?? null);
    bumpGeomKey();
    if (geometryType === "Point" && g?.type === "Point" && Array.isArray(g.coordinates)) {
      setLon(String(g.coordinates[0]));
      setLat(String(g.coordinates[1]));
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    // REV-367 d : jamais d'écriture sans If-Match tant que l'ETag est en cours de lecture.
    if (etagLoading) return;
    const allTouched: Record<string, boolean> = {};
    fields.forEach((f) => {
      allTouched[f.name] = true;
    });
    setTouched(allTouched);
    const invalidNow = fields.filter((f) => validateField(f, values[f.name]) !== null);
    setSummaryNames(invalidNow.map((f) => f.name));
    const firstInvalid = invalidNow[0];
    // L8 : géométrie requise (schéma courant) ou incomplète (ligne < 2 points, polygone < 3).
    const pointGeometry =
      geometryType === "Point" && lon !== "" && lat !== ""
        ? { type: "Point", coordinates: [Number(lon), Number(lat)] }
        : null;
    const geometryNow = geometryType === "Point" ? pointGeometry : loadedGeometry;
    const geometryMissing =
      !!geometryType && schemaQuery.data?.geometry?.required === true && geometryNow === null;
    setGeometryError(geometryMissing ? t("widgetForm.geometryRequired") : null);
    if (firstInvalid) {
      // REV-223 : focus sur le premier champ invalide (les contrôles portent id=field-<name>).
      document.getElementById(`field-${firstInvalid.name}`)?.focus();
      return;
    }
    if (geomIssue !== null || geometryMissing) return;
    setServerErrors({});
    setGenericError(false);
    setAttachmentFailed(false);
    const properties: Record<string, unknown> = {};
    allFields.forEach((f) => {
      if (values[f.name] !== undefined && !irrelevant.has(f.name))
        properties[f.name] = values[f.name];
    });
    // L8 : précision du fix GPS, seulement si la collection déclare la colonne `gps_accuracy`.
    if (accuracy !== null && allFields.some((f) => f.name === "gps_accuracy"))
      properties.gps_accuracy = Math.round(accuracy);
    const geometry = geometryNow;
    // L8 : hors réseau, une CRÉATION part dans la file locale (jamais une modification : elle
    // exige l'ETag courant). Le formulaire n'est vidé qu'une fois l'écriture locale réussie.
    // ADR 0038 option 5 : jamais pour une collection interdite hors ligne.
    // Limite : schéma inconnu (requête échouée) = file permise, comme avant l'option 5 ;
    // fermer ce cas exigerait un schéma mis en cache sur l'appareil.
    const queueable = editingId === null && outbox !== null && schemaQuery.data?.offline !== false;
    if (queueable && navigator.onLine === false) {
      await queueEntry(properties, geometry);
      return;
    }
    try {
      const { fid, failed } = await write.mutateAsync({ properties, geometry });
      if (queuedRef.current && outbox) await outbox.remove(queuedRef.current.opId);
      void queryClient.invalidateQueries({ queryKey: ["datasource"] });
      void queryClient.invalidateQueries({ queryKey: ["my-entries", collectionId] });
      ctx.bus?.emit(ctx.widgetId ?? "", "submitted", { properties });
      if (Object.keys(failed).length > 0) {
        // Ne jamais vider le formulaire : saisie créée, photos à renvoyer par un nouvel envoi.
        setEditingId(fid);
        setPendingFiles(failed);
        setAttachmentFailed(true);
        return;
      }
      if (editingId === null) {
        resetTo();
      } else {
        // Reprise après échec d'envoi : photos parties, on vide la file (sinon doublon).
        setPendingFiles({});
        void syncFromServer(editingId, false);
      }
    } catch (err) {
      // Avertissement refusé : on retombe sur l'échec d'envoi (message générique).
      if (
        queueable &&
        err instanceof CoreUnreachableError &&
        (await queueEntry(properties, geometry))
      )
        return;
      if (err instanceof ApiError && err.status === 412 && editingId !== null) {
        // ARC-04 : modifié ailleurs depuis la lecture — message + rechargement des valeurs.
        setConflict(true);
        editedRef.current = new Set();
        void syncFromServer(editingId, true);
        void queryClient.invalidateQueries({ queryKey: ["datasource"] });
      } else if (err instanceof FeatureValidationError) {
        const byField: Record<string, string> = {};
        err.errors.forEach((fe) => {
          byField[fe.field] = fe.message;
        });
        setServerErrors(byField);
        const serverInvalid = fields.filter((f) => f.name in byField);
        setSummaryNames(serverInvalid.map((f) => f.name));
        // REV-323 : le focus suit aussi l'erreur serveur (comme l'erreur client plus haut).
        if (serverInvalid[0]) document.getElementById(`field-${serverInvalid[0].name}`)?.focus();
        // P10.02 : une erreur sur un champ absent du formulaire (tenant_id,
        // champ masqué, géométrie…) n'a aucun emplacement visible : message générique.
        const shown = new Set(fields.map((f) => f.name));
        if (err.errors.some((fe) => !shown.has(fe.field))) setGenericError(true);
      } else {
        setGenericError(true);
      }
      ctx.bus?.emit(ctx.widgetId ?? "", "failed", {
        message: err instanceof Error ? err.message : "unknown",
      });
    }
  }

  return (
    <form
      className={
        mobile
          ? "flex h-full flex-col gap-3 overflow-auto text-base [&_input]:min-h-11 [&_select]:min-h-11 [&_button]:min-h-11"
          : "flex h-full flex-col gap-2 overflow-auto text-sm"
      }
      onSubmit={(e) => void handleSubmit(e)}
      noValidate
    >
      <ErrorSummary fields={fields} summaryNames={summaryNames} />
      <FieldsList
        fields={fields}
        values={values}
        errorFor={errorFor}
        summaryNames={summaryNames}
        editedRef={editedRef}
        setValues={setValues}
        setTouched={setTouched}
        schema={schemaQuery.data}
        client={client}
        collectionId={collectionId}
        editingId={editingId}
        mobile={mobile}
        pendingFiles={pendingFiles}
        setPendingFiles={setPendingFiles}
      />
      <GeometrySection
        geometryType={geometryType}
        geomKey={geomKey}
        loadedGeometry={loadedGeometry}
        editedRef={editedRef}
        setLoadedGeometry={setLoadedGeometry}
        setGeomIssue={setGeomIssue}
        setGeometryError={setGeometryError}
        geometryError={geometryError}
        mobile={mobile}
        locate={locate}
        geoError={geoError}
        accuracy={accuracy}
        lon={lon}
        lat={lat}
        setLon={setLon}
        setLat={setLat}
      />
      {editingId !== null && (
        <p className="text-xs text-[var(--gs-color-muted)]">
          {t("widgetForm.editingRecord", { id: String(editingId) })}
          <button type="button" className="ml-2 text-xs underline" onClick={resetTo}>
            {t("widgetForm.cancel")}
          </button>
          {canWrite && (
            <button
              type="button"
              className="ml-2 text-xs text-danger underline"
              disabled={remove.isPending}
              onClick={() => setConfirmingDelete(true)}
            >
              {t("widgetForm.delete")}
            </button>
          )}
        </p>
      )}
      {editingId !== null && (
        <RelatedRecordsPanel client={client} collectionId={collectionId} fid={String(editingId)} />
      )}
      {editingId !== null && (
        <FeatureHistoryPanel
          client={client}
          collectionId={collectionId}
          fid={String(editingId)}
          canWrite={canWrite}
          onRestored={() => {
            editedRef.current = new Set();
            void syncFromServer(editingId, true);
            void queryClient.invalidateQueries({ queryKey: ["datasource"] });
          }}
        />
      )}
      <ConfirmDialog
        open={confirmingDelete}
        title={t("widgetForm.confirmDeleteTitle")}
        message={t("widgetForm.confirmDelete")}
        confirmLabel={t("widgetForm.delete")}
        pending={remove.isPending}
        onCancel={() => setConfirmingDelete(false)}
        onConfirm={() => {
          setConfirmingDelete(false);
          void handleDelete();
        }}
      />
      <div className="mt-auto flex items-center gap-2">
        {canWrite && (
          // gs-raw-color-ok (SP-B12c grounding) : text-white reste ici volontairement, même
          // convention que widgets/index.tsx (bouton) et tabs.tsx (onglet actif).
          <button
            type="submit"
            disabled={write.isPending || etagLoading}
            className="rounded-[var(--gs-radius)] bg-[var(--gs-color-primary)] px-3 py-1.5 text-sm text-white disabled:opacity-50" // gs-raw-color-ok: cf. commentaire ci-dessus
          >
            {String(props.submitLabel ?? t("widgetForm.submitDefault"))}
          </button>
        )}
        <button
          type="button"
          className="rounded border border-rule px-3 py-1.5 text-sm"
          onClick={resetTo}
        >
          {t("widgetForm.reset")}
        </button>
      </div>
      {consent.dialog}
      {queueNotice && (
        <p role="status" className="text-xs text-ink-2">
          {queueNotice}
        </p>
      )}
      {outbox && collectionId !== "" && (
        <OutboxList
          api={outbox}
          collectionId={collectionId}
          onEdit={(entry) => void handleEditQueued(entry)}
        />
      )}
      {showMyEntries && collectionId !== "" && (
        <MyEntries client={client} collectionId={collectionId} />
      )}
      {conflict && (
        <p role="alert" className="text-xs text-danger">
          {t("widgetForm.conflict")}
        </p>
      )}
      {genericError && (
        <p role="alert" className="text-xs text-danger">
          {t("widgetForm.saveFailed")}
        </p>
      )}
      {attachmentFailed && (
        <p role="alert" className="text-xs text-danger">
          {t("widgetForm.attachmentRetry")}
        </p>
      )}
    </form>
  );
}

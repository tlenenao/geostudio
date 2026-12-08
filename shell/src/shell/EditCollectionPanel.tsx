// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import {
  useCollectionIndexes,
  useCollectionSchema,
  useInstanceInfo,
  useMetadataCatalog,
  useUpdateCollection,
} from "../api/hooks";
import { ApiError } from "../api/ApiError";
import type { CollectionAdmin } from "../api/types";
import { Button } from "../ui/kit/Button";
import { Input } from "../ui/kit/Input";
import { Select } from "../ui/kit/Select";
import { Tabs } from "../ui/kit/Tabs";
import { Textarea } from "../ui/kit/Textarea";
import { CollectionIndexesSection } from "./CollectionIndexesSection";
import { t } from "../i18n";
import { LoadingState } from "../ui/kit/LoadingState";
import "../i18n/domains/admin";
import "../i18n/domains/misc";

const UNSET = "unset";

export function EditCollectionPanel({
  collection,
  onClose,
}: {
  collection: CollectionAdmin;
  onClose: () => void;
}) {
  const updateCollection = useUpdateCollection(collection.id);
  const instanceQuery = useInstanceInfo();
  const catalogQuery = useMetadataCatalog();
  // GAP-22 : même donnée de schéma qu'un futur éditeur de pièces jointes
  // basé sur les colonnes réelles — un seul appel `GET
  // /collections/{id}/schema`, réutilisé pour lister les champs cochables
  // « Champs sensibles ».
  const schemaQuery = useCollectionSchema(collection.id);
  // Onglet Index masqué sans admin.collections.manage (la route répond 403) ; même clé de
  // requête que la section, pas de second appel.
  const indexesQuery = useCollectionIndexes(collection.id);
  const indexesForbidden =
    indexesQuery.error instanceof ApiError && indexesQuery.error.status === 403;
  const readOnly = instanceQuery.data?.readOnly === true;
  const [title, setTitle] = useState(collection.title);
  const [description, setDescription] = useState(collection.description);
  const [isPublic, setIsPublic] = useState(collection.isPublic);
  const [editable, setEditable] = useState(collection.editable);
  const [attachmentFields, setAttachmentFields] = useState(collection.attachmentFields ?? []);
  const [sensitiveFields, setSensitiveFields] = useState(collection.sensitiveFields ?? []);
  const [draftKey, setDraftKey] = useState("");
  const [draftLabel, setDraftLabel] = useState("");
  const [license, setLicense] = useState(collection.license || UNSET);
  const [licenseUri, setLicenseUri] = useState(collection.licenseUri);
  const [producer, setProducer] = useState(collection.producer);
  const [contact, setContact] = useState(collection.contact);
  const [updateFrequency, setUpdateFrequency] = useState(collection.updateFrequency || UNSET);
  const [lineage, setLineage] = useState(collection.lineage);
  const [language, setLanguage] = useState(collection.language);
  const [version, setVersion] = useState(collection.version);
  const [keywords, setKeywords] = useState((collection.keywords ?? []).join(", "));
  const [inspireTheme, setInspireTheme] = useState(collection.inspireTheme || UNSET);
  const [temporalStart, setTemporalStart] = useState(collection.temporalStart ?? "");
  const [temporalEnd, setTemporalEnd] = useState(collection.temporalEnd ?? "");

  const licenseOptions = [
    { value: UNSET, label: t("editCollection.noLicenseOption") },
    ...(catalogQuery.data?.licenses.map((l) => ({ value: l.id, label: l.label })) ?? []),
  ];
  const frequencyOptions = [
    { value: UNSET, label: t("editCollection.noFrequencyOption") },
    ...(catalogQuery.data?.frequencies.map((f) => ({ value: f.id, label: f.label })) ?? []),
  ];
  const inspireOptions = [
    { value: UNSET, label: t("editCollection.noInspireThemeOption") },
    ...(catalogQuery.data?.inspireThemes?.map((th) => ({ value: th.id, label: th.label })) ?? []),
  ];
  const languageOptions =
    catalogQuery.data?.languages.map((l) => ({ value: l.id, label: l.label })) ?? [];
  // Les champs de type "attachment" sont des entrées virtuelles ajoutées par
  // table_info_to_schema (core/app/collections/schema_json.py) — pas de
  // colonne SQL réelle derrière, le cœur les rejetterait comme
  // sensitiveFields inconnu (_reject_invalid_sensitive_fields ne connaît
  // que les colonnes introspectées). Exclues de la liste à cocher.
  const sensitiveFieldCandidates = (schemaQuery.data?.fields ?? []).filter(
    (f) => f.type !== "attachment",
  );

  const sameFields = (a: string[], b: string[]) =>
    a.length === b.length && a.every((f) => b.includes(f));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const effectiveLicenseUri = license === "other" ? licenseUri : "";
    try {
      await updateCollection.mutateAsync({
        title,
        description,
        isPublic,
        editable,
        attachmentFields,
        // Omis tant qu'inchangés : un éditeur sans data.view_sensitive reçoit une
        // liste vide du cœur (GAP-22) et ne doit pas la renvoyer comme « effacement ».
        ...(sameFields(sensitiveFields, collection.sensitiveFields ?? [])
          ? {}
          : { sensitiveFields }),
        license: license === UNSET ? "" : license,
        // j07-019 : l'URI n'a de sens que pour la licence « other ».
        // licenseUri/contact omis tant qu'inchangés : le cœur les valide à
        // l'écriture, une valeur historique non conforme ne doit pas bloquer
        // l'enregistrement d'un autre champ.
        ...(effectiveLicenseUri !== collection.licenseUri
          ? { licenseUri: effectiveLicenseUri }
          : {}),
        producer,
        ...(contact !== collection.contact ? { contact } : {}),
        updateFrequency: updateFrequency === UNSET ? "" : updateFrequency,
        lineage,
        language,
        version,
        keywords: keywords
          .split(",")
          .map((k) => k.trim())
          .filter(Boolean),
        inspireTheme: inspireTheme === UNSET ? "" : inspireTheme,
        temporalStart: temporalStart || null,
        temporalEnd: temporalEnd || null,
      });
      onClose();
    } catch {
      // surfaced via updateCollection.isError
    }
  }

  function addAttachmentField() {
    const key = draftKey.trim();
    const label = draftLabel.trim();
    if (!key || !label || attachmentFields.some((f) => f.key === key)) return;
    setAttachmentFields((fields) => [...fields, { key, label }]);
    setDraftKey("");
    setDraftLabel("");
  }

  function removeAttachmentField(key: string) {
    setAttachmentFields((fields) => fields.filter((f) => f.key !== key));
  }

  function toggleSensitiveField(name: string, checked: boolean) {
    setSensitiveFields((fields) =>
      checked ? [...fields, name] : fields.filter((f) => f !== name),
    );
  }

  return (
    <section
      aria-label={t("editCollection.heading", { title: collection.title })}
      className="flex flex-col gap-3"
    >
      <h2 className="text-sm font-semibold text-ink">
        {t("editCollection.heading", { title: collection.title })}
      </h2>
      <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-3">
        <Tabs
          aria-label={t("editCollection.sectionsAria")}
          defaultValue="general"
          tabs={[
            {
              value: "general",
              label: t("editCollection.generalTab"),
              content: (
                <div className="flex flex-col gap-3 pt-3">
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("collectionsAdmin.columnTitle")}
                    <Input value={title} onChange={(e) => setTitle(e.target.value)} />
                  </label>
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("kitGallery.descriptionFieldLabel")}
                    <Input value={description} onChange={(e) => setDescription(e.target.value)} />
                  </label>
                  <label className="flex items-center gap-2 text-sm text-ink">
                    <input
                      type="checkbox"
                      checked={isPublic}
                      onChange={(e) => setIsPublic(e.target.checked)}
                    />
                    {t("collectionsAdmin.columnPublic")}
                  </label>
                  <label className="flex items-center gap-2 text-sm text-ink">
                    <input
                      type="checkbox"
                      checked={editable}
                      onChange={(e) => setEditable(e.target.checked)}
                    />
                    {t("collectionsAdmin.columnEditable")}
                  </label>
                </div>
              ),
            },
            {
              value: "metadata",
              label: t("editCollection.metadataTab"),
              content: (
                <div className="flex flex-col gap-3 pt-3">
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.licenseLabel")}
                    <Select
                      aria-label={t("editCollection.licenseLabel")}
                      value={license}
                      onValueChange={setLicense}
                      options={licenseOptions}
                    />
                  </label>
                  {license === "other" && (
                    <label className="flex flex-col gap-1 text-sm text-ink">
                      {t("editCollection.licenseUriLabel")}
                      <Input value={licenseUri} onChange={(e) => setLicenseUri(e.target.value)} />
                    </label>
                  )}
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.producerLabel")}
                    <Input value={producer} onChange={(e) => setProducer(e.target.value)} />
                  </label>
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.contactLabel")}
                    <Input value={contact} onChange={(e) => setContact(e.target.value)} />
                  </label>
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.updateFrequencyLabel")}
                    <Select
                      aria-label={t("editCollection.updateFrequencyLabel")}
                      value={updateFrequency}
                      onValueChange={setUpdateFrequency}
                      options={frequencyOptions}
                    />
                  </label>
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.lineageLabel")}
                    <Textarea value={lineage} onChange={(e) => setLineage(e.target.value)} />
                  </label>
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.languageLabel")}
                    <Select
                      aria-label={t("editCollection.languageLabel")}
                      value={language}
                      onValueChange={setLanguage}
                      options={languageOptions}
                    />
                  </label>
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.versionLabel")}
                    <Input value={version} onChange={(e) => setVersion(e.target.value)} />
                  </label>
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.keywordsLabel")}
                    <Input value={keywords} onChange={(e) => setKeywords(e.target.value)} />
                  </label>
                  <label className="flex flex-col gap-1 text-sm text-ink">
                    {t("editCollection.inspireThemeLabel")}
                    <Select
                      aria-label={t("editCollection.inspireThemeLabel")}
                      value={inspireTheme}
                      onValueChange={setInspireTheme}
                      options={inspireOptions}
                    />
                  </label>
                  <div className="flex gap-2">
                    <label className="flex flex-1 flex-col gap-1 text-sm text-ink">
                      {t("editCollection.temporalStartAria")}
                      <Input
                        type="date"
                        value={temporalStart}
                        onChange={(e) => setTemporalStart(e.target.value)}
                      />
                    </label>
                    <label className="flex flex-1 flex-col gap-1 text-sm text-ink">
                      {t("editCollection.temporalEndAria")}
                      <Input
                        type="date"
                        value={temporalEnd}
                        onChange={(e) => setTemporalEnd(e.target.value)}
                      />
                    </label>
                  </div>
                </div>
              ),
            },
            {
              value: "attachments",
              label: t("editCollection.attachmentsTab"),
              content: (
                <div className="flex flex-col gap-1 pt-3">
                  <p className="text-sm font-medium text-ink">
                    {t("editCollection.attachmentFieldsTitle")}
                  </p>
                  <ul className="flex flex-col gap-1">
                    {attachmentFields.map((f) => (
                      <li key={f.key} className="flex items-center gap-2">
                        <Input
                          aria-label={t("editCollection.existingKeyAria", { key: f.key })}
                          value={f.key}
                          readOnly
                          className="text-xs"
                        />
                        <Input
                          aria-label={t("editCollection.existingLabelAria", { key: f.key })}
                          value={f.label}
                          readOnly
                          className="text-xs"
                        />
                        <button
                          type="button"
                          className="text-danger underline text-xs"
                          onClick={() => removeAttachmentField(f.key)}
                        >
                          {t("editCollection.removeField")}
                        </button>
                      </li>
                    ))}
                  </ul>
                  <div className="flex gap-2">
                    <Input
                      aria-label={t("editCollection.fieldKeyAria")}
                      value={draftKey}
                      onChange={(e) => setDraftKey(e.target.value)}
                    />
                    <Input
                      aria-label={t("editCollection.fieldLabelAria")}
                      value={draftLabel}
                      onChange={(e) => setDraftLabel(e.target.value)}
                    />
                    <Button type="button" variant="outline" size="sm" onClick={addAttachmentField}>
                      {t("editCollection.addFieldButton")}
                    </Button>
                  </div>
                </div>
              ),
            },
            {
              value: "sensitive",
              label: t("editCollection.sensitiveFieldsTab"),
              content: (
                <div className="flex flex-col gap-1 pt-3">
                  <p className="text-sm font-medium text-ink">
                    {t("editCollection.sensitiveFieldsTitle")}
                  </p>
                  <p className="text-sm text-ink-muted">
                    {t("editCollection.sensitiveFieldsHint")}
                  </p>
                  {schemaQuery.isLoading && <LoadingState />}
                  <ul className="flex flex-col gap-1">
                    {sensitiveFieldCandidates.map((f) => (
                      <li key={f.name}>
                        <label className="flex items-center gap-2 text-sm text-ink">
                          <input
                            type="checkbox"
                            checked={sensitiveFields.includes(f.name)}
                            onChange={(e) => toggleSensitiveField(f.name, e.target.checked)}
                          />
                          {f.name}
                        </label>
                      </li>
                    ))}
                  </ul>
                </div>
              ),
            },
            ...(indexesForbidden
              ? []
              : [
                  {
                    value: "indexes",
                    label: t("collectionIndexes.tab"),
                    content: (
                      <CollectionIndexesSection
                        collectionId={collection.id}
                        fields={schemaQuery.data?.fields ?? []}
                      />
                    ),
                  },
                ]),
          ]}
        />
        {updateCollection.isError && (
          <p role="alert" className="text-sm text-danger">
            {t("editCollection.updateFailed")}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            {t("confirmDialog.cancel")}
          </Button>
          <Button type="submit" size="sm" disabled={updateCollection.isPending || readOnly}>
            {t("common.save")}
          </Button>
        </div>
      </form>
    </section>
  );
}

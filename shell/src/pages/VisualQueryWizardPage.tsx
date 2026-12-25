// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { isConflictError } from "../api/ApiError";
import { useUrlTab } from "../lib/useUrlTab";
import { SaveConflictNotice } from "../builder/SaveConflictNotice";
import { useAuth } from "../auth/useAuth";
import { useItemClient } from "../api/ItemClientProvider";
import { useCollectionsAdmin, useInstanceInfo, useItem, usePipelineConfig } from "../api/hooks";
import type { CollectionSchema, PipelineRefreshPolicy } from "../api/types";
import { RESOURCE_TYPE_LABELS } from "../api/resourceTypes";
import { hasPermission } from "../auth/permissions";
import { Button } from "../ui/kit/Button";
import { Input } from "../ui/kit/Input";
import { Panel } from "../ui/kit/Panel";
import { VisualQueryCopilotPanel } from "../builder/copilot/VisualQueryCopilotPanel";
import { CopilotUnavailable } from "../builder/copilot/CopilotUnavailable";
import { QueryFilterBuilder } from "../builder/visualQuery/QueryFilterBuilder";
import { QueryJoinPicker } from "../builder/visualQuery/QueryJoinPicker";
import { QuerySummaryBuilder } from "../builder/visualQuery/QuerySummaryBuilder";
import { PipelineScheduleEditor } from "../builder/pipeline/PipelineScheduleEditor";
import { PipelineRunPanel } from "../builder/pipeline/PipelineRunPanel";
import { inferOutputColumns } from "../builder/visualQuery/inferSchema";
import { FilterRow, isFilterRowValueValid } from "../builder/visualQuery/compileFilter";
import { InferredSchema, JoinConfig, SummaryConfig } from "../builder/visualQuery/inferSchema";
import {
  VisualQueryState,
  compileVisualQueryToPipeline,
  decompilePipelineToWizardState,
} from "../builder/visualQuery/compilePipeline";
import { TriptychLayout } from "../shell/chrome/TriptychLayout";
import { t } from "../i18n";
import { LoadingState } from "../ui/kit/LoadingState";
import { PageTitle } from "../ui/kit/PageTitle";
import "../i18n/domains/admin";
import "../i18n/domains/automation";
import "../i18n/domains/misc";
import "../i18n/domains/widgets";
import { formatDateTime } from "../lib/format";
import { PipelineModeSwitch } from "./pipeline/PipelineModeSwitch";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { qk } from "../api/queryKeys";

// Compare le schéma de sortie recompilé (déduit de l'état courant du
// formulaire) au schéma réel de la collection de sortie déjà provisionnée,
// pour bloquer une modification en mode édition qui rendrait tout run futur
// silencieusement en échec (Important 1, revue finale d'intégration SP-14o).
function outputSchemaMatches(inferred: InferredSchema, existing: CollectionSchema): boolean {
  const existingNames = new Set(existing.fields.map((f) => f.name));
  const inferredNames = new Set(inferred.columns.map((c) => c.name));
  if (existingNames.size !== inferredNames.size) return false;
  for (const name of inferredNames) if (!existingNames.has(name)) return false;
  return (existing.geometry !== null) === (inferred.geometryType !== null);
}

export function VisualQueryWizardPage({
  pipelinePk,
  initialTitle,
}: {
  pipelinePk: string | null;
  initialTitle?: string;
}) {
  const navigate = useNavigate();
  const { username } = useAuth();
  const client = useItemClient();
  const tabProps = useUrlTab("query");
  // REV-309 : GET /collections plafonne à 100 résultats ; la recherche ?q= côté
  // cœur (debouncée) atteint les suivantes. Liste fusionnée = défaut + résultats.
  const [baseSearch, setBaseSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(baseSearch.trim()), 250);
    return () => clearTimeout(timer);
  }, [baseSearch]);
  const defaultCollectionsQuery = useCollectionsAdmin({ enabled: true });
  const searchedCollectionsQuery = useCollectionsAdmin({
    q: debouncedSearch,
    enabled: debouncedSearch !== "",
  });
  const baseOptions =
    debouncedSearch !== ""
      ? (searchedCollectionsQuery.data ?? [])
      : (defaultCollectionsQuery.data ?? []);
  const collections = [
    ...new Map(
      [...(defaultCollectionsQuery.data ?? []), ...(searchedCollectionsQuery.data ?? [])].map(
        (c) => [c.id, c],
      ),
    ).values(),
  ];
  const existingPipelineQuery = usePipelineConfig(pipelinePk ?? "", {
    enabled: pipelinePk !== null,
  });
  // I2 (revue finale) : contrairement à son jumeau PipelineBuilderPage.tsx
  // (readOnly/etlEnabled, mêmes noms), ce wizard n'avait aucune garde
  // lecture-seule/capacité — un utilisateur sans droit d'écriture sur un
  // pipeline existant, ou une instance avec CORE_ETL_ENABLED éteint,
  // pouvait remplir tout le formulaire et ne découvrir l'échec qu'à la
  // soumission finale (le serveur refuse déjà via
  // `_require_etl_enabled_for_pipeline`, donc pas de trou de sécurité — mais
  // le même anti-pattern D03 que Task 4/5 ont corrigé ailleurs).
  const itemQuery = useItem(pipelinePk ?? "", { enabled: pipelinePk !== null });
  // REV-251 : `hasPermission(undefined)` refuse par défaut — on ne conclut à la
  // lecture seule qu'une fois l'item chargé ; d'ici là (ou en erreur) le bouton
  // est seulement désactivé, sans message trompeur.
  const readOnly =
    pipelinePk !== null && itemQuery.isSuccess && !hasPermission(itemQuery.data, "write");
  const itemPending = pipelinePk !== null && !itemQuery.isSuccess;
  const instanceQuery = useInstanceInfo();
  const copilotEnabled = instanceQuery.data?.copilotEnabled === true;
  const etlEnabled = instanceQuery.data?.etlEnabled === true;

  const [title, setTitle] = useState(initialTitle ?? "");
  const [baseCollectionId, setBaseCollectionId] = useState("");
  const [filters, setFilters] = useState<FilterRow[]>([]);
  const [join, setJoin] = useState<JoinConfig | null>(null);
  const [summary, setSummary] = useState<SummaryConfig | null>(null);
  const [refreshPolicy, setRefreshPolicy] = useState<PipelineRefreshPolicy | null>(null);
  const [error, setError] = useState<string | null>(null);
  // REV-271 : version lue du pipeline édité, envoyée en If-Match à l'enregistrement.
  const baseVersionRef = useRef<number | undefined>(undefined);
  const [conflict, setConflict] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [createdPipelinePk, setCreatedPipelinePk] = useState<string | null>(null);
  // Objets déjà créés par une tentative précédente (j05b-001) : un échec de
  // lancement se rattrape en réutilisant collection/dataset/pipeline, sans
  // orphelins ni doublons au clic suivant.
  const createdRef = useRef<{
    collectionId?: string;
    // Signature du schéma avec lequel la collection a été créée (P01.08).
    schemaSig?: string;
    datasetPk?: string;
    pipelinePk?: string;
  }>({});
  const [createdDatasetPk, setCreatedDatasetPk] = useState<string | null>(null);
  const [unrecognizedShape, setUnrecognizedShape] = useState(false);
  const [existingOutput, setExistingOutput] = useState<{
    collectionId: string;
    datasetItemId: string;
  } | null>(null);
  const [titleTouched, setTitleTouched] = useState(false);

  const baseSchemaQuery = useQuery({
    queryKey: qk.collectionSchema(baseCollectionId),
    queryFn: () => client.getCollectionSchema(baseCollectionId),
    enabled: Boolean(baseCollectionId),
  });
  const joinedSchemaQuery = useQuery({
    queryKey: qk.collectionSchema(join?.collectionId),
    queryFn: () => client.getCollectionSchema(join!.collectionId),
    enabled: Boolean(join?.collectionId),
  });
  // Le Pipeline ne porte pas de titre (seul l'item dataset en a un) : en mode
  // édition, on va le chercher séparément pour pré-remplir le champ Titre.
  const existingDatasetItemQuery = useQuery({
    queryKey: qk.item(existingOutput?.datasetItemId),
    queryFn: () => client.getItem(existingOutput!.datasetItemId),
    enabled: Boolean(existingOutput?.datasetItemId),
  });
  // Schéma réel de la collection de sortie déjà provisionnée (mode édition
  // seulement) — sert de référence pour détecter une incompatibilité de
  // schéma avant soumission (Important 1).
  const existingOutputSchemaQuery = useQuery({
    queryKey: qk.collectionSchema(existingOutput?.collectionId),
    queryFn: () => client.getCollectionSchema(existingOutput!.collectionId),
    enabled: Boolean(existingOutput?.collectionId),
  });

  useEffect(() => {
    if (pipelinePk === null || !existingPipelineQuery.data) return;
    baseVersionRef.current = existingPipelineQuery.data.baseVersion;
    setConflict(false);
    const decompiled = decompilePipelineToWizardState(existingPipelineQuery.data);
    if (decompiled === null) {
      setUnrecognizedShape(true);
      return;
    }
    setBaseCollectionId(decompiled.baseCollectionId);
    setFilters(decompiled.filters);
    setJoin(decompiled.join);
    setSummary(decompiled.summary);
    setRefreshPolicy(existingPipelineQuery.data.refreshPolicy ?? null);
    setExistingOutput({
      collectionId: decompiled.outputCollectionId,
      datasetItemId: decompiled.datasetItemId,
    });
  }, [pipelinePk, existingPipelineQuery.data]);

  // Pré-remplit le Titre depuis l'item dataset une seule fois (la queryKey
  // ne change plus une fois existingOutput posé, donc cet effet ne se
  // redéclenche pas quand l'utilisateur modifie le titre ensuite). Gardé par
  // titleTouched : entre la résolution de existingPipelineQuery (qui affiche
  // déjà "Collection de base") et celle de existingDatasetItemQuery (second
  // aller-retour), l'utilisateur peut avoir commencé à taper un titre — ne
  // pas l'écraser silencieusement.
  useEffect(() => {
    if (existingDatasetItemQuery.data && !titleTouched)
      setTitle(existingDatasetItemQuery.data.title);
  }, [existingDatasetItemQuery.data, titleTouched]);

  useEffect(() => {
    if (!createdPipelinePk || !createdDatasetPk) return;
    let cancelled = false;
    async function poll() {
      try {
        while (!cancelled) {
          const runs = await client.getPipelineRuns(createdPipelinePk!);
          if (cancelled) return;
          const latest = runs[0];
          // "retrying" (F5) et "cancel_requested" ne sont pas terminaux : continuer à sonder.
          const active = ["queued", "running", "retrying", "cancel_requested"];
          if (latest && !active.includes(latest.status)) {
            if (latest.status === "succeeded" || latest.status === "succeeded_with_rejects") {
              void navigate(`/datasets/${createdDatasetPk}/edit`);
              return;
            }
            // Run terminé en échec (ou tout autre statut terminal non
            // "succeeded") : ne pas laisser l'écran "Exécution de la
            // requête…" affiché indéfiniment — revenir au formulaire avec un
            // message d'erreur explicite (Important 2).
            setError(latest.error ?? t("visualQuery.pipelineFailedError"));
            setCreatedPipelinePk(null);
            setCreatedDatasetPk(null);
            return;
          }
          await new Promise((resolve) => setTimeout(resolve, 1500));
        }
      } catch {
        // Même défaut que le statut "failed" ci-dessus, mais côté panne
        // réseau/HTTP du sondage lui-même (jamais catché avant l'activation
        // réelle d'ESLint, SP-22 Task 3) : sans ce catch, une erreur
        // laissait l'écran "Exécution de la requête…" affiché indéfiniment,
        // exactement le bug que le commentaire ci-dessus dit avoir corrigé
        // pour le cas "failed".
        if (cancelled) return;
        setError(t("visualQuery.pipelineFailedError"));
        setCreatedPipelinePk(null);
        setCreatedDatasetPk(null);
      }
    }
    void poll();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [createdPipelinePk, createdDatasetPk]);

  // SP-42 F-shell-pages-05 : sans cette garde, une requête existante dont le
  // chargement échoue laissait l'utilisateur dans un cul-de-sac muet — le
  // garde `!existingOutput` bloque bien la mutation (pas d'écrasement
  // possible ici, contrairement à Pipeline/Rapport), mais rien n'explique
  // pourquoi le bouton reste désactivé.
  // j06-012 : même garde de tête de page que PipelineBuilderPage — un état
  // d'indisponibilité, pas un formulaire qu'on remplit pour rien.
  if (instanceQuery.isLoading) return <LoadingState />;
  if (!etlEnabled) {
    return (
      <p role="status" className="text-sm text-ink-2">
        {t("pipelineBuilder.etlDisabled")}
      </p>
    );
  }

  if (pipelinePk !== null && existingPipelineQuery.isError) {
    return (
      <p role="alert" className="text-sm text-danger">
        {t("visualQuery.notFound")}
      </p>
    );
  }

  if (pipelinePk !== null && unrecognizedShape) {
    return (
      <p role="alert" className="text-sm text-danger">
        {t("visualQuery.unrecognizedShapeText")}{" "}
        <a className="underline" href={`/pipelines/${pipelinePk}/edit`}>
          {t("visualQuery.openInAdvancedEditor")}
        </a>
        .
      </p>
    );
  }

  // GET /collections/{id}/schema fusionne les champs `attachment` déclarés
  // (chantier 4.12) comme pseudo-champs sans colonne SQL réelle — jamais
  // filtrable, joignable ni résumable. Une colonne `list` (REV-191) n'est
  // pas encore filtrable/joignable/résumable non plus dans ce wizard — même
  // exclusion, même point de passage unique plutôt que répété dans chacun
  // des 3 composants de requête visuelle qui consomment
  // baseSchema/joinedSchema (revue finale de branche, I3).
  function withoutUnrepresentableFields(schema: CollectionSchema): CollectionSchema {
    return {
      ...schema,
      fields: schema.fields.filter((f) => f.type !== "attachment" && f.type !== "list"),
    };
  }

  const baseSchema: CollectionSchema | undefined = baseSchemaQuery.data
    ? withoutUnrepresentableFields(baseSchemaQuery.data)
    : undefined;
  const joinedSchema: CollectionSchema | null = joinedSchemaQuery.data
    ? withoutUnrepresentableFields(joinedSchemaQuery.data)
    : null;

  // Calculé une fois pour être réutilisé à la fois par le garde-fou
  // ci-dessous et par la branche création de handleCreate (évite de
  // dupliquer l'appel à inferOutputColumns).
  const inferredOutput: InferredSchema | null = baseSchema
    ? inferOutputColumns(baseSchema, join, joinedSchema, summary)
    : null;
  // Incompatibilité de schéma de sortie, mode édition seulement (Important
  // 1) : bloque la soumission tant que le schéma recompilé ne correspond
  // plus à la collection de sortie déjà provisionnée.
  const outputSchemaMismatch =
    pipelinePk !== null &&
    inferredOutput !== null &&
    existingOutputSchemaQuery.data !== undefined &&
    !outputSchemaMatches(inferredOutput, existingOutputSchemaQuery.data);

  async function handleCreate() {
    if (!baseSchema) return;
    setError(null);
    setSubmitting(true);
    try {
      const state: VisualQueryState = {
        title,
        baseCollectionId,
        filters,
        join,
        summary,
        refreshPolicy,
      };
      let outputCollectionId: string;
      let datasetPk: string;
      let pipelinePkToRun: string;

      if (pipelinePk !== null && existingOutput) {
        outputCollectionId = existingOutput.collectionId;
        datasetPk = existingOutput.datasetItemId;
        pipelinePkToRun = pipelinePk;
        const pipeline = compileVisualQueryToPipeline(
          state,
          baseSchema,
          joinedSchema,
          outputCollectionId,
          datasetPk,
        );
        baseVersionRef.current = await client.savePipelineConfig(pipelinePk, {
          ...pipeline,
          baseVersion: baseVersionRef.current,
        });
        setConflict(false);
        await client.updateItem(datasetPk, { title });
      } else {
        // baseSchema est garanti défini ici (contrôle en tête de fonction),
        // donc inferredOutput (calculé à partir de baseSchema) l'est aussi.
        const inferred = inferredOutput!;
        const created = createdRef.current;
        const sig = JSON.stringify([inferred.columns, inferred.geometryType, inferred.srid]);
        if (created.collectionId && created.schemaSig !== sig) {
          // P01.08 : le schéma a changé depuis la collection créée au clic
          // précédent — la réutiliser garderait ses anciennes colonnes. On en
          // crée une neuve ; dataset et pipeline sont re-liés plus bas.
          const stale = created.collectionId;
          created.collectionId = undefined;
          await client.deleteCollection(stale).catch(() => undefined);
        }
        if (!created.collectionId) {
          const { id } = await client.createEmptyCollection({
            title: t("visualQuery.datasetTitleTemplate", { title }),
            columns: inferred.columns.map((c) => ({ name: c.name, sqlType: c.sqlType })),
            geometryType: inferred.geometryType,
            srid: inferred.srid,
          });
          created.collectionId = id;
          created.schemaSig = sig;
        }
        outputCollectionId = created.collectionId;
        if (!created.datasetPk) {
          const datasetItem = await client.createDatasetItem({
            title,
            owner: username ?? "",
            source: "collection",
            collectionId: outputCollectionId,
          });
          created.datasetPk = datasetItem.pk;
        }
        datasetPk = created.datasetPk;
        const pipeline = compileVisualQueryToPipeline(
          state,
          baseSchema,
          joinedSchema,
          outputCollectionId,
          datasetPk,
        );
        if (!created.pipelinePk) {
          const pipelineItem = await client.createPipelineItem({
            title: t("visualQuery.pipelineTitleTemplate", { title }),
            owner: username ?? "",
            pipeline,
          });
          created.pipelinePk = pipelineItem.pk;
        } else {
          await client.savePipelineConfig(created.pipelinePk, pipeline);
        }
        // Hors du if : si cette liaison échoue, le clic suivant la rejoue (idempotent).
        await client.saveDatasetConfig(datasetPk, {
          source: "collection",
          collectionId: outputCollectionId,
          columns: {},
          sourcePipelineId: created.pipelinePk,
        });
        pipelinePkToRun = created.pipelinePk;
      }

      await client.runPipeline(pipelinePkToRun);
      setCreatedPipelinePk(pipelinePkToRun);
      setCreatedDatasetPk(datasetPk);
    } catch (e) {
      if (isConflictError(e)) {
        setConflict(true);
        return;
      }
      setError(e instanceof Error ? e.message : t("actions.saveFailed"));
    } finally {
      setSubmitting(false);
    }
  }

  const filtersValid =
    !baseSchema || filters.every((row) => isFilterRowValueValid(row, baseSchema));
  const joinValid = !join || Boolean(join.collectionId && join.on);
  const summaryValid = !summary || summary.groupBy.length > 0 || summary.metrics.length > 0;

  if (createdPipelinePk && createdDatasetPk) {
    return (
      <div className="flex flex-col gap-2 p-4">
        <p>{t("visualQuery.runningQuery")}</p>
        <PipelineRunPanel pipelineId={createdPipelinePk} />
      </div>
    );
  }

  return (
    <div className="-m-6 flex flex-1 flex-col overflow-hidden">
      <TriptychLayout
        {...tabProps}
        browse={{
          id: "back",
          label: t("domain.catalog"),
          content: (
            <Panel className="m-3 flex flex-col gap-3 text-sm">
              <Link to="/" className="text-accent hover:underline">
                {t("nav.backToCatalog")}
              </Link>
              {existingDatasetItemQuery.data && (
                <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1 text-xs text-ink-2">
                  <dt>{t("catalog.typeLabel")}</dt>
                  <dd>{RESOURCE_TYPE_LABELS[existingDatasetItemQuery.data.resourceType]}</dd>
                  <dt>{t("datasetEdit.modifiedLabel")}</dt>
                  <dd>{formatDateTime(existingDatasetItemQuery.data.updatedAt)}</dd>
                </dl>
              )}
            </Panel>
          ),
        }}
        work={{
          id: "query",
          label: t("visualQuery.queryLabel"),
          content: (
            <div className="flex h-full flex-col gap-4 overflow-y-auto p-4">
              <PageTitle>
                {pipelinePk !== null ? t("visualQuery.editHeading") : t("visualQuery.newHeading")}
              </PageTitle>
              <PipelineModeSwitch pk={pipelinePk ?? undefined} mode="visual" visualAvailable />
              <label className="flex flex-col gap-1 text-sm">
                {t("visualQuery.titleLabel")}
                <Input
                  value={title}
                  onChange={(e) => {
                    setTitle(e.target.value);
                    setTitleTouched(true);
                  }}
                />
              </label>
              <Input
                aria-label={t("visualQuery.baseCollectionSearchAria")}
                placeholder={t("visualQuery.baseCollectionSearchPlaceholder")}
                value={baseSearch}
                onChange={(e) => setBaseSearch(e.target.value)}
              />
              <label className="flex flex-col gap-1 text-sm">
                {t("visualQuery.baseCollectionLabel")}
                <NativeSelect
                  className="h-control rounded-md border border-control bg-surface px-3 text-sm text-ink w-auto"
                  value={baseCollectionId}
                  onChange={(e) => {
                    // Important 3 : un changement direct de collection de base
                    // invalide filtres/jointure/résumé (colonnes qui n'existent
                    // plus forcément dans la nouvelle collection) — réinitialiser
                    // pour éviter un état validé à tort qui échouerait à
                    // l'exécution. Le useEffect de décompilation (chargement d'une
                    // requête existante) pose ces mêmes champs ensemble et n'a pas
                    // besoin de ce garde : ce n'est pas une interaction utilisateur.
                    setBaseCollectionId(e.target.value);
                    setFilters([]);
                    setJoin(null);
                    setSummary(null);
                  }}
                >
                  <option value="">{t("visualQuery.chooseOption")}</option>
                  {baseCollectionId && !baseOptions.some((c) => c.id === baseCollectionId) && (
                    <option value={baseCollectionId}>
                      {collections.find((c) => c.id === baseCollectionId)?.title ??
                        baseCollectionId}
                    </option>
                  )}
                  {baseOptions.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              {baseSchema && (
                <>
                  <div>
                    <p className="mb-1 text-xs font-medium text-ink-2">
                      {t("visualQuery.filterLabel")}
                    </p>
                    <QueryFilterBuilder schema={baseSchema} rows={filters} onChange={setFilters} />
                  </div>
                  <div>
                    <p className="mb-1 text-xs font-medium text-ink-2">
                      {t("visualQuery.joinLabel")}
                    </p>
                    {join ? (
                      <div className="flex flex-col gap-2">
                        <QueryJoinPicker
                          baseSchema={baseSchema}
                          joinedSchema={joinedSchema}
                          collections={collections}
                          value={join}
                          onChange={setJoin}
                        />
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => setJoin(null)}
                        >
                          {t("visualQuery.removeJoin")}
                        </Button>
                      </div>
                    ) : (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => setJoin({ collectionId: "", on: "", how: "inner" })}
                      >
                        {t("visualQuery.addJoin")}
                      </Button>
                    )}
                  </div>
                  <div>
                    <p className="mb-1 text-xs font-medium text-ink-2">
                      {t("visualQuery.summarizeLabel")}
                    </p>
                    {summary ? (
                      <div className="flex flex-col gap-2">
                        <QuerySummaryBuilder
                          schema={baseSchema}
                          value={summary}
                          onChange={setSummary}
                        />
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => setSummary(null)}
                        >
                          {t("visualQuery.removeSummary")}
                        </Button>
                      </div>
                    ) : (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => setSummary({ groupBy: [], metrics: [] })}
                      >
                        {t("visualQuery.addSummary")}
                      </Button>
                    )}
                  </div>
                </>
              )}
            </div>
          ),
        }}
        inspect={{
          id: "settings",
          label: t("datasetEdit.settingsLabel"),
          content: (
            <div className="flex flex-col gap-4 p-3">
              {baseSchema && (
                <div>
                  <p className="mb-1 text-xs font-medium text-ink-2">
                    {t("visualQuery.scheduleLabel")}
                  </p>
                  <PipelineScheduleEditor value={refreshPolicy} onChange={setRefreshPolicy} />
                </div>
              )}
              {baseSchema && (copilotEnabled || instanceQuery.isSuccess) && (
                <div className="border-t border-rule pt-3">
                  <p className="mb-1 text-xs font-medium text-ink-2">
                    {t("appBuilder.copilotLabel")}
                  </p>
                  {!copilotEnabled && <CopilotUnavailable />}
                  {copilotEnabled && (
                    <VisualQueryCopilotPanel
                      baseCollectionId={baseCollectionId}
                      baseSchema={baseSchema}
                      joinedSchema={joinedSchema}
                      collectionIds={collections.map((c) => c.id)}
                      filters={filters}
                      join={join}
                      summary={summary}
                      setFilters={setFilters}
                      setJoin={setJoin}
                      setSummary={setSummary}
                    />
                  )}
                </div>
              )}
              <div className="flex flex-col gap-2 border-t border-rule pt-3">
                {pipelinePk !== null && outputSchemaMismatch && (
                  <p role="alert" className="text-sm text-danger">
                    {t("visualQuery.outputMismatchText")}
                  </p>
                )}
                {conflict && (
                  <SaveConflictNotice onReload={() => void existingPipelineQuery.refetch()} />
                )}
                {error && (
                  <p role="alert" className="text-sm text-danger">
                    {error}
                  </p>
                )}
                <Button
                  size="sm"
                  className="w-fit"
                  disabled={
                    submitting ||
                    !title.trim() ||
                    !baseSchema ||
                    (join !== null && !joinedSchema) ||
                    !filtersValid ||
                    !joinValid ||
                    !summaryValid ||
                    (pipelinePk !== null && !existingOutput) ||
                    outputSchemaMismatch ||
                    readOnly ||
                    itemPending ||
                    !etlEnabled
                  }
                  onClick={() => void handleCreate()}
                >
                  {pipelinePk !== null
                    ? t("visualQuery.updateButton")
                    : t("visualQuery.createButton")}
                </Button>
                {readOnly && <p className="text-xs text-ink-2">{t("locked.needWrite")}</p>}
                {!etlEnabled && (
                  <p className="text-xs text-ink-2">{t("pipelineBuilder.etlDisabled")}</p>
                )}
              </div>
            </div>
          ),
        }}
      />
    </div>
  );
}

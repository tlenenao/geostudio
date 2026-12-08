// SPDX-License-Identifier: Apache-2.0
import { useEffect, useId, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  useCreateItem,
  useCreateMap,
  useCreateDataset,
  useCollectionsAdmin,
  useFeatureLayers,
  useInstanceInfo,
  useMe,
} from "../api/hooks";
import { useInstantiateTemplate } from "../api/domains/starter.hooks";
import { useAuth } from "../auth/useAuth";
import { Button } from "../ui/kit/Button";
import { Input } from "../ui/kit/Input";
import { Drawer } from "../ui/kit/Drawer";
import { usePanelTrigger } from "../ui/kit/usePanelTrigger";
import { TEMPLATES, featuredTemplates, templateDataSources } from "../builder/templates";
import { isValidSlug, slugify } from "../lib/slug";
import { t } from "../i18n";
import { apiErrorMessage } from "../api/apiErrorMessage";
import "../i18n/domains/admin";
import "../i18n/domains/automation";
import "../i18n/domains/misc";

type Kind = "map" | "app" | "dataset" | "pipeline";
type AppKind = "app" | "dashboard" | "site";
const BLANK_PREFIX = "blank:";
const WITH_SAMPLE_DEFAULT = true;

// UX-22 : une seule notion d'App ; le kind réel vient du gabarit ou du suffixe `blank:`.
function appKindOf(choice: string): AppKind {
  if (choice.startsWith(BLANK_PREFIX)) return choice.slice(BLANK_PREFIX.length) as AppKind;
  return (TEMPLATES.find((tpl) => tpl.id === choice)?.kind as AppKind | undefined) ?? "app";
}

export function NewItemButton() {
  const arcgisHintId = useId();
  const slugErrorId = useId();
  const [open, setOpen] = useState(false);
  const drawerPanel = usePanelTrigger(open);
  const [kind, setKind] = useState<Kind>("app");
  const [title, setTitle] = useState("");
  const [appChoice, setAppChoice] = useState(`${BLANK_PREFIX}app`);
  const [withSample, setWithSample] = useState(WITH_SAMPLE_DEFAULT);
  const [pipelineMode, setPipelineMode] = useState<"graph" | "visual">("graph");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const [collectionId, setCollectionId] = useState("");
  const [datasetSource, setDatasetSource] = useState<"collection" | "arcgis">("collection");
  const [arcgisItemId, setArcgisItemId] = useState("");
  const { username } = useAuth();
  const navigate = useNavigate();
  const create = useCreateItem();
  const createMap = useCreateMap();
  const createDataset = useCreateDataset();
  const instantiate = useInstantiateTemplate();
  const appKind = appKindOf(appChoice);
  const templateId = appChoice.startsWith(BLANK_PREFIX) ? "" : appChoice;
  const isFeatured = featuredTemplates().some((tpl) => tpl.id === templateId);
  const useSample = kind === "app" && isFeatured && withSample;
  const instanceQuery = useInstanceInfo();
  const etlEnabled = instanceQuery.data?.etlEnabled === true;
  // AUD-022 : sources `features` fictives du gabarit, à lier à de vraies collections.
  const templateSources = templateId && !useSample ? templateDataSources(templateId) : [];
  const [bindings, setBindings] = useState<Record<string, string>>({});
  const unboundSource = templateSources.some((s) => !bindings[s]);
  const collectionsQuery = useCollectionsAdmin({
    enabled:
      open &&
      ((kind === "dataset" && datasetSource === "collection") || templateSources.length > 0),
  });
  const featureLayersQuery = useFeatureLayers({
    enabled: open && kind === "dataset" && datasetSource === "arcgis",
  });

  // SP-42/F-shell-pages-01 : ce bouton de chrome (monté sans condition dans
  // TopBar, sur toutes les routes protégées) ne lisait aucun privilège —
  // un rôle Lecteur (0 privilège) créait Map/App/Dashboard/Site/Dataset de
  // bout en bout, malgré le domaine correspondant masqué dans la barre de
  // domaines. Mapping calé sur celui du cœur (create_config,
  // core/app/configs/routes.py::_KIND_PRIVILEGE) : app/dashboard/site
  // partagent apps.manage (même domaine « Apps & sites »), map ->
  // maps.manage, dataset -> data.manage. Pipeline/visual-query ne créent
  // rien via ce formulaire (navigation pure vers un brouillon) — restent
  // gatés sur la seule capacité etlEnabled comme avant, hors périmètre de
  // cette trouvaille (jamais cités par son scénario d'échec).
  const meQuery = useMe();
  const privileges = meQuery.data?.privileges;
  // Tant que le profil n'est pas encore chargé, ne pas masquer
  // prématurément (le profil réel tranchera au rendu suivant) — évite un
  // flash « bouton absent » à chaque montage du chrome.
  const canCreateApp = privileges === undefined || privileges.includes("apps.manage");
  const canCreateMap = privileges === undefined || privileges.includes("maps.manage");
  const canCreateDataset = privileges === undefined || privileges.includes("data.manage");
  // Le privilège masque l'option Pipeline ; la capacité ETL coupée la verrouille
  // (doctrine capabilities.ts : « un privilège manquant MASQUE, une capacité coupée VERROUILLE »).
  const canCreatePipeline = privileges === undefined || privileges.includes("automation.manage");
  const hasAnyCreatableKind = canCreateApp || canCreateMap || canCreateDataset || canCreatePipeline;

  // Slug auto-suivi du titre tant que l'utilisateur ne l'a pas édité lui-même.
  useEffect(() => {
    if (kind === "app" && appKind === "site" && !slugTouched) setSlug(slugify(title));
  }, [title, kind, appKind, slugTouched]);

  // Si le kind actuellement sélectionné cesse d'être autorisé (profil
  // chargé après le montage, ou changé sous nos pieds), retombe sur le
  // premier kind encore disponible plutôt que de laisser un <select>
  // contrôlé pointer vers une <option> qui n'est plus rendue.
  useEffect(() => {
    if (privileges === undefined) return;
    const stillAllowed =
      (kind === "app" && canCreateApp) ||
      (kind === "map" && canCreateMap) ||
      (kind === "dataset" && canCreateDataset) ||
      (kind === "pipeline" && canCreatePipeline);
    if (stillAllowed) return;
    const fallback: Kind | undefined = canCreateApp
      ? "app"
      : canCreateMap
        ? "map"
        : canCreateDataset
          ? "dataset"
          : canCreatePipeline
            ? "pipeline"
            : undefined;
    if (fallback) setKind(fallback);
  }, [privileges, kind, canCreateApp, canCreateMap, canCreateDataset, canCreatePipeline]);

  if (!hasAnyCreatableKind) return null;

  function close() {
    setOpen(false);
    setTitle("");
    setKind("app");
    setAppChoice(`${BLANK_PREFIX}app`);
    setWithSample(WITH_SAMPLE_DEFAULT);
    setPipelineMode("graph");
    setBindings({});
    setSlug("");
    setSlugTouched(false);
    setCollectionId("");
    setDatasetSource("collection");
    setArcgisItemId("");
    create.reset();
    createMap.reset();
    createDataset.reset();
    instantiate.reset();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const clean = title.trim();
    if (!clean) return;
    if (kind === "app" && appKind === "site" && !isValidSlug(slug)) return;
    if (kind === "dataset" && datasetSource === "collection" && !collectionId) return;
    if (kind === "dataset" && datasetSource === "arcgis" && !arcgisItemId) return;
    if (unboundSource) return;
    if (kind === "pipeline") {
      if (!etlEnabled) return;
      close();
      void navigate(pipelineMode === "visual" ? "/pipelines/new/visual" : "/pipelines/new", {
        state: { title: clean },
      });
      return;
    }
    if (useSample) {
      try {
        const created = await instantiate.mutateAsync({
          templateId,
          title: clean,
          withSample: true,
          slug: appKind === "site" ? slug : undefined,
        });
        close();
        void navigate(`/apps/${created.itemId}/edit`);
      } catch {
        // erreur affichée via instantiate.isError
      }
      return;
    }
    try {
      const item =
        kind === "map"
          ? await createMap.mutateAsync({ title: clean, owner: username ?? "" })
          : kind === "dataset"
            ? await createDataset.mutateAsync(
                datasetSource === "arcgis"
                  ? { title: clean, owner: username ?? "", source: "arcgis", arcgisItemId }
                  : { title: clean, owner: username ?? "", source: "collection", collectionId },
              )
            : await create.mutateAsync({
                kind: appKind,
                title: clean,
                owner: username ?? "",
                templateId: templateId || undefined,
                slug: appKind === "site" ? slug : undefined,
                bindings: templateSources.length > 0 ? bindings : undefined,
              });
      close();
      void navigate(
        kind === "map"
          ? `/maps/${item.pk}`
          : kind === "dataset"
            ? `/datasets/${item.pk}/edit`
            : `/apps/${item.pk}/edit`,
      );
    } catch {
      // error surfaced via isError
    }
  }

  const busy =
    create.isPending || createMap.isPending || createDataset.isPending || instantiate.isPending;

  // Fermer pendant une mutation en vol laisserait la chaîne async submit()
  // tourner en arrière-plan (elle appellerait quand même close()+navigate()
  // sur un tiroir depuis longtemps refermé, ou réutiliserait un état
  // fraîchement réinitialisé) — même patron que
  // Tileset3DUploadButton.requestClose() : ignore Échap et le pointerdown
  // extérieur (les deux passent par onOpenChange de Drawer) tant que busy,
  // en plus du disabled={busy} explicite sur Annuler.
  function requestClose() {
    if (busy) return;
    close();
  }

  return (
    <>
      <Button
        id="new-item-trigger"
        size="sm"
        {...drawerPanel.triggerProps}
        onClick={() => setOpen(true)}
      >
        {t("newItem.button")}
      </Button>
      <Drawer
        open={open}
        onOpenChange={(next) => !next && requestClose()}
        title={t("newItem.drawerTitle")}
        id={drawerPanel.panelId}
      >
        <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-sm text-ink">
            {t("catalog.typeLabel")}
            <select
              className="h-9 rounded-md border border-control bg-surface px-3 text-sm text-ink"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value as Kind);
                setAppChoice(`${BLANK_PREFIX}app`);
              }}
            >
              {canCreateApp && <option value="app">{t("newItem.appOption")}</option>}
              {canCreateMap && <option value="map">{t("newItem.mapOption")}</option>}
              {canCreateDataset && (
                <option value="dataset">{t("newItem.datasetSharedOption")}</option>
              )}
              {canCreatePipeline && (
                <option value="pipeline" disabled={!etlEnabled}>
                  {etlEnabled
                    ? t("newItem.pipelineOption")
                    : `${t("newItem.pipelineOption")} — ${t("newItem.pipelineUnavailable")}`}
                </option>
              )}
            </select>
          </label>
          {kind === "app" && (
            <>
              <label className="flex flex-col gap-1 text-sm text-ink">
                {t("newItem.templateLabel")}
                <select
                  className="h-9 rounded-md border border-control bg-surface px-3 text-sm text-ink"
                  value={appChoice}
                  onChange={(e) => {
                    setAppChoice(e.target.value);
                    setBindings({});
                  }}
                >
                  <option value={`${BLANK_PREFIX}app`}>{t("newItem.blankApp")}</option>
                  <option value={`${BLANK_PREFIX}dashboard`}>{t("newItem.blankDashboard")}</option>
                  <option value={`${BLANK_PREFIX}site`}>{t("newItem.blankSite")}</option>
                  <optgroup label={t("newItem.featuredGroup")}>
                    {featuredTemplates().map((tpl) => (
                      <option key={tpl.id} value={tpl.id}>
                        {tpl.name}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label={t("newItem.otherTemplatesGroup")}>
                    {TEMPLATES.filter((tpl) => !tpl.featured).map((tpl) => (
                      <option key={tpl.id} value={tpl.id}>
                        {tpl.name}
                      </option>
                    ))}
                  </optgroup>
                </select>
              </label>
              {isFeatured && (
                <label className="flex items-center gap-2 text-sm text-ink">
                  <input
                    type="checkbox"
                    checked={withSample}
                    onChange={(e) => setWithSample(e.target.checked)}
                  />
                  {t("newItem.withSample")}
                </label>
              )}
            </>
          )}
          {kind === "pipeline" && (
            <fieldset className="flex flex-col gap-1 text-sm text-ink">
              {(["graph", "visual"] as const).map((mode) => (
                <label key={mode} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="pipeline-mode"
                    checked={pipelineMode === mode}
                    onChange={() => setPipelineMode(mode)}
                  />
                  {t(mode === "graph" ? "newItem.pipelineModeGraph" : "newItem.pipelineModeVisual")}
                </label>
              ))}
            </fieldset>
          )}
          {templateSources.map((source) => (
            <label key={source} className="flex flex-col gap-1 text-sm text-ink">
              {t("newItem.bindSource", { source })}
              <select
                className="h-9 rounded-md border border-control bg-surface px-3 text-sm text-ink"
                value={bindings[source] ?? ""}
                onChange={(e) => setBindings((b) => ({ ...b, [source]: e.target.value }))}
              >
                <option value="">{t("visualQuery.chooseOption")}</option>
                {(collectionsQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.title}
                  </option>
                ))}
              </select>
            </label>
          ))}
          {kind === "dataset" && (
            <label className="flex flex-col gap-1 text-sm text-ink">
              {t("newItem.datasetSourceTypeLabel")}
              <select
                className="h-9 rounded-md border border-control bg-surface px-3 text-sm text-ink"
                value={datasetSource}
                onChange={(e) => setDatasetSource(e.target.value as "collection" | "arcgis")}
              >
                <option value="collection">{t("newItem.sourceCollectionOption")}</option>
                <option value="arcgis">{t("harvest.typeArcgis")}</option>
              </select>
            </label>
          )}
          {kind === "dataset" && datasetSource === "collection" && (
            <label className="flex flex-col gap-1 text-sm text-ink">
              {t("newItem.collectionSourceLabel")}
              <select
                className="h-9 rounded-md border border-control bg-surface px-3 text-sm text-ink"
                value={collectionId}
                onChange={(e) => setCollectionId(e.target.value)}
              >
                <option value="">{t("visualQuery.chooseOption")}</option>
                {(collectionsQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.title}
                  </option>
                ))}
              </select>
            </label>
          )}
          {kind === "dataset" && datasetSource === "arcgis" && (
            <div className="flex flex-col gap-1 text-sm text-ink">
              <label className="flex flex-col gap-1">
                {t("newItem.arcgisLayerLabel")}
                <select
                  aria-describedby={arcgisHintId}
                  className="h-9 rounded-md border border-control bg-surface px-3 text-sm text-ink"
                  value={arcgisItemId}
                  onChange={(e) => setArcgisItemId(e.target.value)}
                >
                  <option value="">{t("visualQuery.chooseOption")}</option>
                  {(featureLayersQuery.data ?? []).map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.title}
                    </option>
                  ))}
                </select>
              </label>
              {featureLayersQuery.data?.length === 0 && (
                <span id={arcgisHintId} className="text-xs text-ink-2">
                  {t("newItem.noHarvestedLayers")}
                </span>
              )}
            </div>
          )}
          <label className="flex flex-col gap-1 text-sm text-ink">
            {t("visualQuery.titleLabel")}
            <Input value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          {kind === "app" && appKind === "site" && (
            <div className="flex flex-col gap-1 text-sm text-ink">
              <label className="flex flex-col gap-1">
                {t("newItem.slugLabel")}
                <Input
                  aria-describedby={slugErrorId}
                  value={slug}
                  onChange={(e) => {
                    setSlug(e.target.value);
                    setSlugTouched(true);
                  }}
                />
              </label>
              {slug && !isValidSlug(slug) && (
                <span id={slugErrorId} className="text-xs text-danger">
                  {t("newItem.invalidSlugMessage")}
                </span>
              )}
            </div>
          )}
          {(create.isError || createMap.isError || createDataset.isError || instantiate.isError) &&
            (() => {
              // SP-B5 : une seule des trois mutations est en vol à la fois
              // (kind sélectionne la branche empruntée par submit()) — le
              // premier ?? non-undefined est donc toujours celle qui a échoué.
              const activeError =
                create.error ?? createMap.error ?? createDataset.error ?? instantiate.error;
              return (
                <p role="alert" className="text-sm text-danger">
                  {apiErrorMessage(activeError, t("newItem.createFailed"))}
                </p>
              );
            })()}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={close} disabled={busy}>
              {t("confirmDialog.cancel")}
            </Button>
            <Button
              type="submit"
              size="sm"
              disabled={
                busy ||
                unboundSource ||
                (kind === "app" && appKind === "site" && !isValidSlug(slug)) ||
                (kind === "pipeline" && !etlEnabled) ||
                (kind === "dataset" && datasetSource === "collection" && !collectionId) ||
                (kind === "dataset" && datasetSource === "arcgis" && !arcgisItemId)
              }
            >
              {t("newItem.createButton")}
            </Button>
          </div>
        </form>
      </Drawer>
    </>
  );
}

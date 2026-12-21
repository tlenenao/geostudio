// SPDX-License-Identifier: Apache-2.0
// UX-01/UX-05 : espace Créer — carte, App depuis un des 5 gabarits vedettes (avec données
// d'exemple), import, copilote ; plus les jeux d'exemple à charger seuls.
import { useNavigate, useSearchParams } from "react-router-dom";
import { useCreateMap, useInstanceInfo, useMe } from "../api/hooks";
import { useInstantiateTemplate, useLoadSample, useSamples } from "../api/domains/starter.hooks";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { CreateCopilotDrawer } from "../builder/copilot/CreateCopilotDrawer";
import { featuredTemplates } from "../builder/templates";
import { t } from "../i18n";
import { Button } from "../ui/kit/Button";
import { PageTitle } from "../ui/kit/PageTitle";
import { Panel } from "../ui/kit/Panel";
import "../i18n/domains/misc";

export function CreatePage() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const me = useMe().data;
  const privileges = me?.privileges ?? [];
  const copilotEnabled = useInstanceInfo().data?.copilotEnabled === true;
  const canMap = privileges.includes("maps.manage");
  const canApp = privileges.includes("apps.manage");
  const canData = privileges.includes("data.manage");
  const createMap = useCreateMap();
  const instantiate = useInstantiateTemplate();
  const samples = useSamples(canData);
  const loadSample = useLoadSample();
  const error = createMap.error ?? instantiate.error ?? loadSample.error;

  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{t("domain.create")}</PageTitle>
      <section aria-labelledby="create-start" className="flex flex-col gap-3">
        <h2 id="create-start" className="text-base font-semibold text-ink">
          {t("createPage.startHeading")}
        </h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {canMap && (
            <Button
              variant="outline"
              disabled={createMap.isPending}
              onClick={() =>
                createMap.mutate(
                  { title: t("createPage.newMapTitle"), owner: me?.username ?? "" },
                  { onSuccess: (item) => void navigate(`/maps/${item.pk}`) },
                )
              }
            >
              {t("createPage.newMap")}
            </Button>
          )}
          {canData && (
            <Button
              variant="outline"
              onClick={() => document.getElementById("import-file-trigger")?.click()}
            >
              {t("createPage.import")}
            </Button>
          )}
          {copilotEnabled && canApp && (
            <Button
              variant="outline"
              data-testid="create-copilot"
              onClick={() => setParams({ copilot: "1" })}
            >
              {t("createPage.describe")}
            </Button>
          )}
        </div>
      </section>
      {canApp && canData && (
        <section aria-labelledby="create-templates" className="flex flex-col gap-3">
          <h2 id="create-templates" className="text-base font-semibold text-ink">
            {t("createPage.templatesHeading")}
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {featuredTemplates().map((tpl) => (
              <Panel key={tpl.id} className="flex flex-col gap-2">
                <p className="text-sm font-medium text-ink">{tpl.name}</p>
                <Button
                  size="sm"
                  aria-label={`${tpl.name} — ${t("createPage.withSample")}`}
                  disabled={instantiate.isPending}
                  onClick={() =>
                    instantiate.mutate(
                      {
                        templateId: tpl.id,
                        title: tpl.name,
                        withSample: true,
                        ...(tpl.kind === "site"
                          ? { slug: `${tpl.id}-${Date.now().toString(36)}` }
                          : {}),
                      },
                      { onSuccess: (c) => void navigate(`/apps/${c.itemId}/edit`) },
                    )
                  }
                >
                  {t("createPage.withSample")}
                </Button>
              </Panel>
            ))}
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="w-fit"
            onClick={() => document.getElementById("new-item-trigger")?.click()}
          >
            {t("createPage.fromScratch")}
          </Button>
        </section>
      )}
      {canData && (
        <section id="samples" aria-labelledby="create-samples" className="flex flex-col gap-3">
          <h2 id="create-samples" className="text-base font-semibold text-ink">
            {t("createPage.samplesHeading")}
          </h2>
          <ul className="flex flex-col gap-2">
            {(samples.data ?? []).map((s) => (
              <li
                key={s.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-rule p-3"
              >
                <span className="text-sm text-ink">
                  {s.title} <span className="text-ink-3">— {s.description}</span>
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={loadSample.isPending}
                  onClick={() =>
                    loadSample.mutate(s.id, {
                      // mapItemId nul : carte de l'exemple supprimée, données chargées.
                      onSuccess: (l) => l.mapItemId && void navigate(`/maps/${l.mapItemId}`),
                    })
                  }
                >
                  {s.loaded ? t("createPage.openSample") : t("createPage.loadSample")}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <CreateCopilotDrawer
        open={copilotEnabled && params.get("copilot") === "1"}
        onOpenChange={(o) => setParams(o ? { copilot: "1" } : {})}
      />
      {error && (
        <p role="alert" className="text-sm text-danger">
          {apiErrorMessage(error, t("createPage.failed"))}
        </p>
      )}
    </div>
  );
}

// SPDX-License-Identifier: Apache-2.0
// UX-03 : trois chemins vers une première app utile, pour un créateur qui n'a encore rien.
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useInstanceInfo, useMe } from "../../api/hooks";
import { useInstantiateTemplate } from "../../api/domains/starter.hooks";
import { apiErrorMessage } from "../../api/apiErrorMessage";
import { Button } from "../../ui/kit/Button";
import { Panel } from "../../ui/kit/Panel";
import { FirstUseTour } from "./FirstUseTour";
import { t } from "../../i18n";
import "../../i18n/domains/misc";

// i18n-ok: identifiant de gabarit, pas un texte
const EXAMPLE_TEMPLATE = "tableau-de-bord-territorial";
const LINK_CLASS =
  "inline-flex h-9 items-center justify-center rounded-md border border-control px-3 text-sm text-ink";

export function StartPanel() {
  const navigate = useNavigate();
  const instantiate = useInstantiateTemplate();
  const copilotEnabled = useInstanceInfo().data?.copilotEnabled === true;
  // Mêmes gardes que CreatePage : chaque action n'apparaît que si elle peut aboutir.
  const privileges = useMe().data?.privileges ?? [];
  const canData = privileges.includes("data.manage");
  const canApp = privileges.includes("apps.manage");
  const [tourDialogOpen, setTourDialogOpen] = useState(false);

  async function explore() {
    const created = await instantiate.mutateAsync({
      templateId: EXAMPLE_TEMPLATE,
      title: t("start.exampleTitle"),
      withSample: true,
    });
    void navigate(`/apps/${created.itemId}`);
  }

  if (!canData && !canApp) return null;

  return (
    <Panel className="flex flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-ink">{t("start.title")}</h2>
        <Button variant="ghost" size="sm" onClick={() => setTourDialogOpen(true)}>
          {t("tour.start")}
        </Button>
      </div>
      <p className="text-sm text-ink-2">{t("start.lead")}</p>
      <div className="grid gap-3 sm:grid-cols-3">
        {canData && (
          <Button
            variant="outline"
            onClick={() => document.getElementById("import-file-trigger")?.click()}
          >
            {t("start.import")}
          </Button>
        )}
        {canApp && canData && (
          <Button
            variant="outline"
            disabled={instantiate.isPending}
            onClick={() => void explore().catch(() => undefined)}
          >
            {t("start.explore")}
          </Button>
        )}
        {canApp &&
          (copilotEnabled ? (
            <Link to="/create?copilot=1" className={LINK_CLASS}>
              {t("start.describe")}
            </Link>
          ) : (
            <Link to="/create" className={LINK_CLASS}>
              {t("start.browseTemplates")}
            </Link>
          ))}
      </div>
      {instantiate.isError && (
        <p role="alert" className="text-sm text-danger">
          {apiErrorMessage(instantiate.error, t("createPage.failed"))}
        </p>
      )}
      <FirstUseTour
        open={tourDialogOpen}
        onOpenChange={setTourDialogOpen}
        canBrowseTemplates={canApp && canData}
      />
    </Panel>
  );
}

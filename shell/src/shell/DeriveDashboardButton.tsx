// SPDX-License-Identifier: Apache-2.0
// UX-03 : « Créer un tableau de bord à partir de cette carte ».
import { useNavigate } from "react-router-dom";
import { useMe } from "../api/hooks";
import { useDeriveDashboard } from "../api/domains/starter.hooks";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { Button } from "../ui/kit/Button";
import { t } from "../i18n";
import "../i18n/domains/misc";

export function useDeriveAndOpen(mapPk: string) {
  const derive = useDeriveDashboard();
  const navigate = useNavigate();
  return {
    derive,
    run: async () => {
      const created = await derive.mutateAsync({ mapPk });
      void navigate(`/apps/${created.itemId}/edit`);
    },
  };
}

export function DeriveDashboardButton({ mapPk }: { mapPk: string }) {
  const { derive, run } = useDeriveAndOpen(mapPk);
  // Même garde qu'ItemActions : créer une app exige apps.manage.
  const canCreateApp = useMe().data?.privileges.includes("apps.manage") === true;
  if (!canCreateApp) return null;
  return (
    <div className="flex flex-col gap-1">
      <Button
        variant="outline"
        size="sm"
        className="w-fit"
        disabled={derive.isPending}
        onClick={() => void run().catch(() => undefined)}
      >
        {t("derive.button")}
      </Button>
      {derive.isError && (
        <p role="alert" className="text-xs text-danger">
          {apiErrorMessage(derive.error, t("derive.failed"))}
        </p>
      )}
    </div>
  );
}

// SPDX-License-Identifier: Apache-2.0
// UX-16 (D2) : référentiel « communes » chargeable en un geste depuis l'espace Données.
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useInstanceInfo } from "../api/hooks";
import { useItemClient } from "../api/ItemClientProvider";
import { Button } from "../ui/kit/Button";
import { Input } from "../ui/kit/Input";
import { t } from "../i18n";
import "../i18n/domains/misc";
import { qk } from "../api/queryKeys";

type Loaded = { collectionId: string; itemId: string | null; itemResourceType: string | null };

export function ReferentielLoader({ onLoaded }: { onLoaded: (result: Loaded) => void }) {
  const client = useItemClient();
  const queryClient = useQueryClient();
  // P2 : service tiers, comme les fonds de carte -> coupé en mode souverain, et tant que
  // l'instance n'a pas répondu (=== true, jamais !== false).
  const externalEnabled = useInstanceInfo().data?.externalBasemapsEnabled === true;
  const [dep, setDep] = useState("");
  const load = useMutation({
    mutationFn: (code: string) => client.loadFrenchCommunes!(code),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: qk.items() });
      onLoaded(res);
    },
  });
  if (!client.loadFrenchCommunes || !externalEnabled) return null;
  return (
    <section className="flex flex-col gap-2 rounded-md border border-rule p-3">
      <h2 className="text-sm font-medium text-ink">{t("referentiels.title")}</h2>
      <p className="text-xs text-ink-2">{t("referentiels.communesHelp")}</p>
      <div className="flex items-end gap-2">
        <label className="flex flex-col gap-1 text-xs text-ink">
          {t("referentiels.departementLabel")}
          <Input
            value={dep}
            maxLength={3}
            onChange={(e) => setDep(e.target.value)}
            className="w-20"
          />
        </label>
        <Button
          type="button"
          size="sm"
          disabled={!dep.trim() || load.isPending}
          onClick={() => load.mutate(dep.trim())}
        >
          {t("referentiels.loadCommunes")}
        </Button>
      </div>
      {load.isSuccess && (
        <p role="status" className="text-xs text-ink">
          {t("referentiels.loaded")}
        </p>
      )}
      {load.isError && (
        <p role="alert" className="text-xs text-danger">
          {t("referentiels.failed")}
        </p>
      )}
    </section>
  );
}

// SPDX-License-Identifier: Apache-2.0
// UX-03 : le lecteur d'une app interroge le copilote (lecture seule côté cœur).
import { useInstanceInfo } from "../../api/hooks";
import type { AppConfig } from "../../api/types";
import { Drawer } from "../../ui/kit/Drawer";
import { t } from "../../i18n";
import { CopilotChat } from "./CopilotChat";
import { CopilotUnavailable } from "./CopilotUnavailable";
import "../../i18n/domains/automation";

export function ReaderCopilotDrawer({
  open,
  onOpenChange,
  itemId,
  config,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  itemId: string;
  config: AppConfig;
}) {
  const enabled = useInstanceInfo().data?.copilotEnabled === true;
  const collections = config.dataSources.filter((s) => s.type === "features").map((s) => s.layer);
  return (
    <Drawer open={open} onOpenChange={onOpenChange} title={t("copilot.readerTitle")}>
      {enabled ? (
        <CopilotChat
          itemId={itemId}
          surface="reader"
          contextPayload={{ collections }}
          clientTools={[]}
          opLabels={{}}
          onClientOps={() => []}
        />
      ) : (
        <CopilotUnavailable />
      )}
    </Drawer>
  );
}

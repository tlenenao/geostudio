// SPDX-License-Identifier: Apache-2.0
// UX-03 : le lecteur d'une app interroge le copilote (lecture seule côté cœur). ADR 0043 § 5 : seule
// écriture, « Enregistrer comme application » d'une surface éphémère, confirmée puis ouverte.
import { useNavigate } from "react-router-dom";
import { useInstanceInfo } from "../../api/hooks";
import type { AppConfig, CopilotClientOp } from "../../api/types";
import { editorPath } from "../../shell/editorPath";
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
  const navigate = useNavigate();
  const enabled = useInstanceInfo().data?.copilotEnabled === true;
  function onClientOps(ops: CopilotClientOp[]) {
    return ops.map((op) => {
      const { itemId, resourceType } = op.args as { itemId?: unknown; resourceType?: unknown };
      if (op.op !== "openCreatedItem" || typeof itemId !== "string") return false;
      onOpenChange(false);
      void navigate(editorPath(itemId, typeof resourceType === "string" ? resourceType : ""));
      return true;
    });
  }
  const collections = config.dataSources.filter((s) => s.type === "features").map((s) => s.layer);
  return (
    <Drawer open={open} onOpenChange={onOpenChange} title={t("copilot.readerTitle")}>
      {enabled ? (
        <CopilotChat
          itemId={itemId}
          surface="reader"
          contextPayload={{ collections }}
          clientTools={[]}
          opLabels={{ openCreatedItem: t("copilot.openCreatedItem") }}
          onClientOps={onClientOps}
        />
      ) : (
        <CopilotUnavailable />
      )}
    </Drawer>
  );
}

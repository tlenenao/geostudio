// SPDX-License-Identifier: Apache-2.0
// UX-07 : « Décrire ce que je veux » — le copilote crée l'item (après confirmation) puis l'ouvre.
import { useNavigate } from "react-router-dom";
import { useInstanceInfo } from "../../api/hooks";
import type { CopilotClientOp } from "../../api/types";
import { editorPath } from "../../shell/editorPath";
import { Drawer } from "../../ui/kit/Drawer";
import { t } from "../../i18n";
import { CopilotChat } from "./CopilotChat";
import { CopilotUnavailable } from "./CopilotUnavailable";
import "../../i18n/domains/automation";

export function CreateCopilotDrawer({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const navigate = useNavigate();
  const enabled = useInstanceInfo().data?.copilotEnabled === true;
  function onClientOps(ops: CopilotClientOp[]) {
    return ops.map((op) => {
      if (op.op !== "openCreatedItem") return false;
      const { itemId, resourceType } = op.args as { itemId?: string; resourceType?: string };
      if (!itemId) return false;
      onOpenChange(false);
      void navigate(editorPath(itemId, resourceType ?? ""));
      return true;
    });
  }
  return (
    <Drawer open={open} onOpenChange={onOpenChange} title={t("copilot.createTitle")}>
      {enabled ? (
        <CopilotChat
          surface="create"
          contextPayload={{}}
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

// SPDX-License-Identifier: Apache-2.0
// TESTS UNIQUEMENT : réunit le noyau et tous les domaines (et les enregistre).
// Ne jamais importer depuis du code de production : ce serait ramener tout le
// catalogue dans le chunk d'entrée (REV-307 b).
import { fr } from "../catalog.fr";
import { admin } from "./admin";
import { integrations } from "./integrations";
import { automation } from "./automation";
import { secrets } from "./secrets";
import { map } from "./map";
import { look } from "./look";
import { misc } from "./misc";
import { widgets } from "./widgets";
import { chart } from "./chart";
import { widgetForm } from "./widgetForm";
import { builderPanels } from "./builderPanels";
import { exportPrint } from "./exportPrint";

export const allMessages = {
  ...fr,
  ...admin,
  ...integrations,
  ...automation,
  ...secrets,
  ...map,
  ...look,
  ...misc,
  ...widgets,
  ...chart,
  ...widgetForm,
  ...builderPanels,
  ...exportPrint,
};

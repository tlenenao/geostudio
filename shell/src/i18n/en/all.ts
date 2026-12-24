// SPDX-License-Identifier: Apache-2.0
// Chunk anglais, chargé par `activateLocale("en")` uniquement (import dynamique).
import { adminEn } from "./admin";
import { integrationsEn } from "./integrations";
import { automationEn } from "./automation";
import { secretsEn } from "./secrets";
import { coreEn } from "./core";
import { mapEn } from "./map";
import { lookEn } from "./look";
import { miscEn } from "./misc";
import { widgetsEn } from "./widgets";
import { chartEn } from "./chart";
import { widgetFormEn } from "./widgetForm";
import { builderPanelsEn } from "./builderPanels";
import { exportPrintEn } from "./exportPrint";

export const enMessages: Record<string, string> = {
  ...coreEn,
  ...adminEn,
  ...integrationsEn,
  ...automationEn,
  ...secretsEn,
  ...mapEn,
  ...lookEn,
  ...miscEn,
  ...widgetsEn,
  ...chartEn,
  ...widgetFormEn,
  ...builderPanelsEn,
  ...exportPrintEn,
};

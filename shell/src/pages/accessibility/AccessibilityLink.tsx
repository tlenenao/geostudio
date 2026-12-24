// SPDX-License-Identifier: Apache-2.0
import { t } from "../../i18n";
import { CONFORMITY_RATE, rgaaStatus } from "./status";

/** REV-467 (d) : lien vers la déclaration RGAA sur les pages publiques hors chrome (site, collecte).
 * `<a>` natif : ces pages sont des points d'entrée, rendues aussi hors routeur. */
export function AccessibilityLink() {
  return (
    <a href="/accessibilite" className="inline-flex min-h-6 items-center text-xs underline">
      {t("statusBar.accessibility", { status: t(`a11yStatus.${rgaaStatus(CONFORMITY_RATE)}`) })}
    </a>
  );
}

// SPDX-License-Identifier: Apache-2.0
import { Link } from "react-router-dom";
import { useMe } from "../../api/hooks";
import { t } from "../../i18n";
import { CONFORMITY_RATE, rgaaStatus } from "../../pages/accessibility/status";

export function StatusBar() {
  const meQuery = useMe();
  // UX-18 : mention d'accessibilité et lien vers la déclaration sur chaque page.
  const a11y = (
    <Link to="/accessibilite" className="ml-auto inline-flex min-h-6 items-center underline">
      {t("statusBar.accessibility", {
        status: t(`a11yStatus.${rgaaStatus(CONFORMITY_RATE)}`),
      })}
    </Link>
  );
  if (!meQuery.data)
    return (
      <div className="flex min-h-6 items-center border-t border-rule px-2 text-xs">{a11y}</div>
    );
  return (
    <div className="flex min-h-6 items-center gap-3 border-t border-rule px-2 font-mono text-xs text-ink-3">
      <span>
        v{meQuery.data.version} · {meQuery.data.tenantSlug}
      </span>
      {a11y}
    </div>
  );
}

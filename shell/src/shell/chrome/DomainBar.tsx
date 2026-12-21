// SPDX-License-Identifier: Apache-2.0
import { Fragment } from "react";
import { Link, useLocation } from "react-router-dom";
import { domainLabelKey, navigableDomains, type Profile } from "../../auth/capabilities";
import { DOMAIN_PATHS, isDomainActive } from "./domainRoutes";
import { t } from "../../i18n";

export function DomainBar({ profile }: { profile: Profile }) {
  const location = useLocation();
  const domains = navigableDomains(profile);

  return (
    <nav
      aria-label={t("domainBar.label")}
      className="flex items-center gap-1 border-b border-rule px-4"
    >
      {domains.map(({ domain, state }) => {
        const path = DOMAIN_PATHS[domain.id];
        // Cf. isDomainActive (domainRoutes.ts) pour le détail : plusieurs
        // domaines partagent le pathname "/" et ne diffèrent que par ?type=,
        // d'où l'usage de `Link` plutôt que `NavLink`.
        const isActive = isDomainActive(path, location);
        if (state === "locked") {
          const hintId = `domain-locked-${domain.id}`;
          // L'indice est `hidden` et hors de l'entrée : il reste la description
          // (aria-describedby suit un élément caché) sans polluer le nom accessible.
          return (
            <Fragment key={domain.id}>
              <span
                role="link"
                tabIndex={0}
                aria-disabled="true"
                aria-describedby={hintId}
                className="px-3 py-2 text-sm text-ink-3 opacity-45"
              >
                {t(domainLabelKey(domain, profile))}
              </span>
              <span id={hintId} hidden>
                {t("locked.capabilityOff")}
              </span>
            </Fragment>
          );
        }
        return (
          <Link
            key={domain.id}
            to={path}
            aria-current={isActive ? "page" : undefined}
            className={
              isActive
                ? "border-b-2 border-accent px-3 py-2 text-sm font-semibold text-ink"
                : "px-3 py-2 text-sm text-ink-2 hover:text-ink"
            }
          >
            {t(domainLabelKey(domain, profile))}
          </Link>
        );
      })}
    </nav>
  );
}

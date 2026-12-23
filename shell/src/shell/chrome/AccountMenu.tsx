// SPDX-License-Identifier: Apache-2.0
import { useAuth } from "../../auth/useAuth";
import { useMe } from "../../api/hooks";
import { roleLabel } from "../../auth/roleLabel";
import { Avatar } from "../../ui/kit/Avatar";
import { Popover } from "../../ui/kit/Popover";
import { Badge } from "../../ui/kit/Badge";
import { useUnsentCount } from "../../offline/useOutbox";
import { t } from "../../i18n";
import { useInstallPrompt } from "../../offline/installPrompt";
import { lazy, Suspense, useState } from "react";

// Confirmation rare (saisies non envoyées) : chargée à la demande, hors du chargement initial
// (filet de taille du bundle : Dialog et son domaine i18n n'y entrent pas pour l'en-tête).
const ConfirmDialog = lazy(() =>
  import("../../ui/kit/ConfirmDialog").then((m) => ({ default: m.ConfirmDialog })),
);

function initials(username: string): string {
  return username.slice(0, 2).toUpperCase();
}

export function AccountMenu() {
  const { username, signOut } = useAuth();
  const meQuery = useMe();
  const label = username ?? "";
  const install = useInstallPrompt();
  // ADR 0038 option 3 : la file n'est purgée à la déconnexion que si rien n'attend d'envoi ;
  // sinon les saisies restent sur l'appareil, ce que l'utilisateur confirme.
  const unsent = useUnsentCount();
  const [confirming, setConfirming] = useState(false);

  return (
    <>
      <Popover
        aria-label={t("account.menu")}
        trigger={
          // WCAG 2.5.3 : axe compare par mots — les initiales visibles doivent être un mot du nom accessible
          <button
            aria-label={`${initials(label)} ${t("account.menu")}`.trim()}
            className="rounded-full"
          >
            <Avatar alt={label} fallback={initials(label)} />
          </button>
        }
      >
        <div className="flex min-w-40 flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="font-medium text-ink">{label}</span>
            <Badge>{roleLabel(meQuery.data)}</Badge>
          </div>
          {install && (
            <button className="text-left text-sm text-ink-2 hover:text-ink" onClick={install}>
              {t("account.installApp")}
            </button>
          )}
          <button
            className="text-left text-sm text-ink-2 hover:text-ink"
            onClick={() => (unsent > 0 ? setConfirming(true) : signOut())}
          >
            {t("account.signOut")}
          </button>
        </div>
      </Popover>
      {confirming && (
        <Suspense fallback={null}>
          <ConfirmDialog
            open={confirming}
            title={t("account.signOutUnsentTitle")}
            message={t("account.signOutUnsentMessage")}
            confirmLabel={t("account.signOutUnsentConfirm")}
            onCancel={() => setConfirming(false)}
            onConfirm={() => {
              setConfirming(false);
              signOut();
            }}
          />
        </Suspense>
      )}
    </>
  );
}

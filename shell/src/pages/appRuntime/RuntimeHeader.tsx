// SPDX-License-Identifier: Apache-2.0
// UX-06 : la page d'une app est hors AppLayout ; elle porte son propre en-tête minimal.
import { ArrowLeft } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/useAuth";
import { AccountMenu } from "../../shell/chrome/AccountMenu";
import { NotificationBell } from "../../shell/chrome/NotificationBell";
import { Button } from "../../ui/kit/Button";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";

export function RuntimeHeader({ title, onAsk }: { title: string; onAsk?: () => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { isAuthenticated } = useAuth();
  function back() {
    // key "default" = première entrée de la session (onglet ouvert depuis un lien externe) :
    // `navigate(-1)` quitterait l'application.
    if (location.key !== "default") void navigate(-1);
    else void navigate(isAuthenticated ? "/" : "/public");
  }
  return (
    <header className="flex items-center gap-2 border-b border-rule px-2 py-1">
      <Button size="icon" variant="ghost" aria-label={t("appRuntime.back")} onClick={back}>
        <ArrowLeft size={16} aria-hidden />
      </Button>
      <h1 className="min-w-0 flex-1 truncate text-base font-semibold text-ink">{title}</h1>
      {isAuthenticated && onAsk && (
        <Button size="sm" variant="outline" onClick={onAsk}>
          {t("appRuntime.ask")}
        </Button>
      )}
      {isAuthenticated && <NotificationBell />}
      {isAuthenticated && <AccountMenu />}
    </header>
  );
}

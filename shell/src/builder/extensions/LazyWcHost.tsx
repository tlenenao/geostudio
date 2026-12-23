// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from "react";
import type { ExtensionManifest } from "../../api/types";
import { makeWcHost } from "../wc/WcHost";
import type { WidgetContext } from "../registry";
import { t } from "../../i18n";
import { ensureModuleLoaded, whenElementDefined } from "./moduleCache";

function Placeholder({ text, tone }: { text: string; tone: "loading" | "error" }) {
  return (
    <div
      className={
        tone === "error"
          ? "flex h-full items-center justify-center bg-danger-soft text-xs text-danger"
          : "flex h-full items-center justify-center bg-sunken text-xs text-ink-2"
      }
    >
      {text}
    </div>
  );
}

export function makeLazyWcHost(manifest: ExtensionManifest) {
  const WcHost = makeWcHost(manifest);

  return function LazyWcHost(p: { props: Record<string, unknown>; ctx: WidgetContext }) {
    const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

    useEffect(() => {
      let cancelled = false;
      ensureModuleLoaded(manifest.moduleUrl, undefined, manifest.integrity)
        .then(() => whenElementDefined(manifest.tag))
        .then(() => {
          if (!cancelled) setStatus("ready");
        })
        .catch(() => {
          if (!cancelled) setStatus("error");
        });
      return () => {
        cancelled = true;
      };
    }, []);

    if (status === "loading") return <Placeholder text={t("common.loading")} tone="loading" />;
    if (status === "error")
      return <Placeholder text={t("common.extensionUnavailable")} tone="error" />;
    return <WcHost {...p} />;
  };
}

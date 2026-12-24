// SPDX-License-Identifier: Apache-2.0
// E07 : la carte ENREGISTRÉE en GeoPackage multi-couches (styles QGIS + SLD inclus).
import { useState } from "react";
import { useItemClient } from "../api/ItemClientProvider";
import { saveExportedFile } from "../api/saveExportedFile";
import { Button } from "../ui/kit/Button";
import { t } from "../i18n";
import "../i18n/domains/misc";

export function MapGpkgExportButton({ itemId, dirty }: { itemId: string; dirty: boolean }) {
  const client = useItemClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!client.exportMapGpkg) return null;
  const exportMapGpkg = client.exportMapGpkg;

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      saveExportedFile(await exportMapGpkg(itemId));
    } catch (e) {
      setError(e instanceof Error ? e.message : t("mapGpkg.failed"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-1">
      <Button
        type="button"
        variant="outline"
        size="sm"
        className="w-fit"
        disabled={busy}
        onClick={() => void run()}
      >
        {t("mapGpkg.export")}
      </Button>
      {dirty && <p className="text-xs text-ink-3">{t("mapGpkg.savedOnly")}</p>}
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

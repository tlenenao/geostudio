// SPDX-License-Identifier: Apache-2.0
// REV-541 : import d'un projet QGIS (.qgs/.qgz). Le cœur ne rend que les sources transportables
// (XYZ, WMS, GeoJSON distant) ; les sources du poste (fichiers, PostGIS local) et authentifiées
// sont listées avec leur raison. Couches raster/feature ordinaires : pas de champ de config nouveau.
import { useState } from "react";
import { ApiError } from "../api/ApiError";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { useInstanceInfo } from "../api/hooks";
import { useItemClient } from "../api/ItemClientProvider";
import type { MapLayer, QgsSkippedLayer } from "../api/types";
import { t } from "../i18n";
import "../i18n/domains/map";
import { FileInput } from "../ui/kit/FileInput";

const MAX_QGS_BYTES = 10_000_000;
const REASON_KEYS = {
  local_source: "qgsImport.reasonLocal",
  authentication: "qgsImport.reasonAuth",
  unsupported: "qgsImport.reasonUnsupported",
} as const;

const readBase64 = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    // data:<mime>;base64,<octets> : seul le suffixe est envoyé.
    r.onload = () => resolve(String(r.result).split(",", 2)[1] ?? "");
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });

export function QgsProjectImport({ onAdd }: { onAdd: (layers: MapLayer[]) => void }) {
  const client = useItemClient();
  // P2 : sans fond externe, aucune couche vers un service tiers (toutes le sont ici).
  const externalEnabled = useInstanceInfo().data?.externalBasemapsEnabled === true;
  const [message, setMessage] = useState<string | null>(null);
  const [skipped, setSkipped] = useState<QgsSkippedLayer[]>([]);
  if (!client.importQgsProject || !externalEnabled) return null;
  const importQgs = client.importQgsProject;

  async function onFile(file: File) {
    setSkipped([]);
    if (file.size > MAX_QGS_BYTES) {
      setMessage(t("qgsImport.tooLarge"));
      return;
    }
    try {
      const result = await importQgs(await readBase64(file));
      onAdd(result.layers);
      setSkipped(result.skipped);
      setMessage(
        t("qgsImport.result", { imported: result.layers.length, skipped: result.skipped.length }),
      );
    } catch (err) {
      setMessage(
        err instanceof ApiError && err.status === 422
          ? t("qgsImport.invalid")
          : apiErrorMessage(err, t("qgsImport.failed")),
      );
    }
  }

  return (
    <div className="border-t border-rule pt-2">
      <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
        {t("qgsImport.heading")}
        <FileInput
          accept=".qgs,.qgz"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) void onFile(f);
          }}
        />
      </label>
      {message && (
        <p role="status" className="mt-1 text-xs text-ink-3">
          {message}
        </p>
      )}
      {skipped.length > 0 && (
        <ul className="mt-1 text-xs text-ink-3">
          {skipped.map((s, i) => (
            <li key={i}>
              {t("qgsImport.skippedItem", { title: s.title, reason: t(REASON_KEYS[s.reason]) })}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

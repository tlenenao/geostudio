// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import { ApiError } from "../api/ApiError";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { useItemClient } from "../api/ItemClientProvider";
import type { MapLayer } from "../api/types";
import { t } from "../i18n";
import "../i18n/domains/map";
import { FileInput } from "../ui/kit/FileInput";
import { NativeSelect } from "../ui/kit/NativeSelect";

type GeometryKind = "point" | "line" | "polygon";
const RENDER_AS_KIND = { fill: "polygon", circle: "point", line: "line" } as const;

/** Géométrie connue de la couche : `geometryKind` (vector), sinon `renderAs` (feature). */
export function layerGeometryKind(
  layer: Extract<MapLayer, { kind: "vector" | "feature" }>,
): GeometryKind | undefined {
  if (layer.kind === "vector") return layer.geometryKind;
  return layer.renderAs ? RENDER_AS_KIND[layer.renderAs] : undefined;
}

// UX-24 : import d'un SLD (QGIS, GeoServer) -> `layer.paint`.
export default function LayerSldImport({
  layer,
  onChangeLayer,
  onPaint,
}: {
  layer: Extract<MapLayer, { kind: "vector" | "feature" }>;
  onChangeLayer: (next: MapLayer) => void;
  onPaint: (json: string) => void;
}) {
  const client = useItemClient();
  const [message, setMessage] = useState<string | null>(null);
  // Géométrie déduite de la couche ; le sélecteur n'est qu'un repli quand elle est inconnue.
  const known = layerGeometryKind(layer);
  const [chosen, setChosen] = useState<GeometryKind>("polygon");
  const kind = known ?? chosen;
  async function importSld(file: File) {
    if (!client.importSldPaint) return;
    try {
      const { paint, skipped } = await client.importSldPaint(await file.text(), kind);
      onPaint(JSON.stringify(paint, null, 2));
      // `symbology` l'emporte sur `paint` au rendu : on le retire pour que le style importé s'affiche.
      onChangeLayer({ ...layer, paint, symbology: undefined });
      setMessage(t("layersPanel.sldImported", { skipped: skipped.length }));
    } catch (err) {
      setMessage(
        err instanceof ApiError && err.status === 422
          ? t("layersPanel.sldInvalid")
          : apiErrorMessage(err, t("layersPanel.sldImportFailed")),
      );
    }
  }
  if (!client.importSldPaint) return null;
  return (
    <>
      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
        {!known && (
          <NativeSelect
            aria-label={t("layersPanel.sldGeometryAria")}
            className="h-control w-auto rounded border border-rule bg-surface text-xs"
            value={chosen}
            onChange={(e) => setChosen(e.target.value as GeometryKind)}
          >
            <option value="point">{t("layersPanel.sldGeometryPoint")}</option>
            <option value="line">{t("layersPanel.sldGeometryLine")}</option>
            <option value="polygon">{t("layersPanel.sldGeometryPolygon")}</option>
          </NativeSelect>
        )}
        <label className="flex items-center gap-1">
          {t("layersPanel.sldImport")}
          <FileInput
            accept=".sld,.xml,application/xml"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) void importSld(f);
            }}
          />
        </label>
      </div>
      {message && (
        <p role="status" className="text-xs text-ink-2">
          {message}
        </p>
      )}
    </>
  );
}

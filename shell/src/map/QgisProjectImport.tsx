// SPDX-License-Identifier: Apache-2.0
// REV-541 : import d'un projet QGIS (.qgs). Le cœur extrait les fonds distants et la
// symbologie ; les couches vecteur sont rattachées aux collections publiées dont la table
// (ou le titre) porte le même nom, les autres sont listées comme ignorées.
import { useState } from "react";
import { ApiError } from "../api/ApiError";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { useOptionalItemClient } from "../api/ItemClientProvider";
import type { LayerSource, MapLayer, QgisProjectImport as QgisProject } from "../api/types";
import { t } from "../i18n";
import "../i18n/domains/map";
import { FileInput } from "../ui/kit/FileInput";
import { toMapLayer } from "./LayerPicker";

const norm = (s?: string | null) => (s ?? "").trim().toLowerCase();

export function qgisProjectLayers(
  project: QgisProject,
  sources: LayerSource[],
): { layers: MapLayer[]; skipped: string[] } {
  const layers: MapLayer[] = [];
  const skipped = [...project.skipped];
  for (const q of project.layers) {
    if (q.kind === "raster" && q.tilesUrl) {
      layers.push({
        id: crypto.randomUUID(),
        title: q.name,
        visible: q.visible,
        kind: "raster",
        tilesUrl: q.tilesUrl,
        opacity: 1,
      });
      continue;
    }
    const wanted = [norm(q.sourceName), norm(q.name)].filter(Boolean);
    const src = sources.find(
      (s) =>
        s.service === "core" &&
        s.kind === "vector" &&
        [s.collectionId, s.sourceLayer, s.title].some((k) => wanted.includes(norm(k))),
    );
    if (!src) {
      skipped.push(t("qgisImport.unmatched", { name: q.name }));
      continue;
    }
    const base = toMapLayer(src) as Extract<MapLayer, { kind: "vector" }>;
    // Un paint `fill-*` sur une couche de points ne rendrait rien : on ne garde que l'accord.
    const fits = q.paint && (!src.geometryKind || src.geometryKind === q.geometryKind);
    layers.push({
      ...base,
      title: q.name,
      visible: q.visible,
      ...(fits ? { paint: q.paint! } : {}),
    });
  }
  return { layers, skipped };
}

export default function QgisProjectImport({
  layers,
  onChange,
}: {
  layers: MapLayer[];
  onChange: (layers: MapLayer[]) => void;
}) {
  const client = useOptionalItemClient();
  const [message, setMessage] = useState<string | null>(null);
  const [skipped, setSkipped] = useState<string[]>([]);
  if (!client?.importQgisProject) return null;
  const c = client;

  async function run(file: File) {
    try {
      const [project, sources] = await Promise.all([
        c.importQgisProject!(await file.text()),
        c.listLayerSources().catch(() => []),
      ]);
      const out = qgisProjectLayers(project, sources);
      if (out.layers.length) onChange([...layers, ...out.layers]);
      setSkipped(out.skipped);
      setMessage(
        t("styleTransfer.importResult", {
          imported: out.layers.length,
          skipped: out.skipped.length,
        }),
      );
    } catch (err) {
      setSkipped([]);
      setMessage(
        err instanceof ApiError && err.status === 422
          ? t("qgisImport.invalid")
          : apiErrorMessage(err, t("qgisImport.failed")),
      );
    }
  }

  return (
    <div className="pt-2 text-xs">
      <label className="flex flex-col gap-1">
        {t("qgisImport.label")}
        <FileInput
          accept=".qgs"
          className="max-w-full"
          data-testid="qgis-import-input"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) void run(f);
          }}
        />
      </label>
      {message && (
        <div role="status" className="mt-1 text-ink-3">
          <p>{message}</p>
          {skipped.length > 0 && (
            <ul className="list-disc pl-4">
              {skipped.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from "react";
import { useItemClient } from "../api/ItemClientProvider";
import type { MapLayer } from "../api/types";
import { LayerFilterEditor } from "./LayerFilterEditor";
import { LayerPicker } from "./LayerPicker";
import { MapStyleTransfer } from "./MapStyleTransfer";
import { isHostedCollectionUrl } from "./hostedCoreUrl";
import { tileKeys, useViewport } from "./viewportTiles";
import { t } from "../i18n";
import "../i18n/domains/map";
import { Input } from "../ui/kit/Input";
import { Slider } from "../ui/kit/Slider";
import {
  LayerPopupEditor,
  LayerSymbologyEditor,
  LayerZoomRangeEditor,
  LayerTimeFieldEditor,
  LayerClusterEditor,
  LayerPaintAdvancedEditor,
} from "./layerEditors";

// Boutons-icônes d'une couche : 24 px minimum (WCAG 2.5.8), 44 px sur pointeur
// grossier (P31.08).
const ICON_BTN =
  "inline-flex min-h-6 min-w-6 items-center justify-center px-1 pointer-coarse:min-h-11 pointer-coarse:min-w-11";

export function LayersPanel({
  layers,
  onChange,
  timeFilterable = false,
}: {
  layers: MapLayer[];
  onChange: (layers: MapLayer[]) => void;
  // REV-304 : seul le widget carte a un contexte temps global ; l'éditeur de
  // carte autonome n'expose pas de champ temporel.
  timeFilterable?: boolean;
}) {
  const client = useItemClient();
  const [tileState, setTileState] = useState<Map<string, "aggregated" | "truncated">>(new Map());
  const vectorLayers = layers.filter(
    (l): l is Extract<MapLayer, { kind: "vector" }> => l.kind === "vector",
  );
  // Clé dérivée (id+tilesUrl) plutôt que `layers` en dépendance directe :
  // `layers` change de référence à chaque onChange du panneau (bascule de
  // visibilité, réordonnancement, opacité...), ce qui redéclencherait la
  // sonde réseau sur des changements sans rapport avec l'ensemble des
  // couches vecteur réellement affichées.
  const viewport = useViewport();
  // Tuiles réellement affichées (vue courante), pas la seule 0/0/0 : le badge
  // disparaît quand on zoome sur une zone complète (P29.06). Sans vue publiée
  // (carte pas encore chargée), on retombe sur la tuile racine.
  const tiles = viewport ? tileKeys(viewport) : ["0/0/0"];
  const vectorLayersKey = vectorLayers.map((l) => `${l.id}::${l.tilesUrl}`).join("|");
  const probeKey = `${vectorLayersKey}@${tiles.join(",")}`;

  useEffect(() => {
    if (vectorLayers.length === 0) {
      setTileState(new Map());
      return;
    }
    let cancelled = false;
    void Promise.all(
      vectorLayers.map(async (layer) => {
        // MapLibre ne remonte pas les en-têtes de réponse : on sonde nous-mêmes
        // les tuiles visibles (cache HTTP du navigateur, max-age 300).
        // `?.()` obligatoire : plusieurs hôtes/tests passent un ItemClient PARTIEL.
        // Jeton attaché UNIQUEMENT si la tuile est servie par le cœur (revue
        // finale Vague B, C2) ; getCoreUrl absent => « non hébergé ».
        const probes = await Promise.all(
          tiles.map(async (key) => {
            const url = layer.tilesUrl.replace("{z}/{x}/{y}", key);
            // Tuile non servie par le cœur : pas de sonde (seul le cœur pose
            // X-Tile-Truncated, et aucun jeton ne part vers un hôte libre).
            if (!isHostedCollectionUrl(url, client.getCoreUrl?.()) || !client.fetchUrl) {
              return false;
            }
            try {
              const res = await client.fetchUrl(url, { authenticated: true });
              // REV-283a : agrégée (zoom bas) ou tronquée — badge distinct.
              return res.headers.get("X-Tile-Aggregated") === "true"
                ? "aggregated"
                : res.headers.get("X-Tile-Truncated") === "true"
                  ? "truncated"
                  : false;
            } catch {
              return false;
            }
          }),
        );
        const state = probes.includes("aggregated")
          ? ("aggregated" as const)
          : probes.includes("truncated")
            ? ("truncated" as const)
            : undefined;
        return [layer.id, state] as const;
      }),
    ).then((results) => {
      if (cancelled) return;
      setTileState(
        new Map(results.flatMap(([id, state]) => (state ? [[id, state] as const] : []))),
      );
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [probeKey, client]);

  const badgeFor = (id: string) =>
    tileState.get(id) === "aggregated"
      ? t("layersPanel.aggregatedBadge")
      : t("layersPanel.truncatedBadge");

  function toggle(id: string) {
    onChange(layers.map((l) => (l.id === id ? { ...l, visible: !l.visible } : l)));
  }
  function remove(id: string) {
    onChange(layers.filter((l) => l.id !== id));
  }
  function move(index: number, delta: number) {
    const next = index + delta;
    if (next < 0 || next >= layers.length) return;
    const copy = [...layers];
    [copy[index], copy[next]] = [copy[next], copy[index]];
    onChange(copy);
  }
  return (
    <div className="flex flex-col gap-3">
      <ul className="flex flex-col gap-1">
        {layers.map((layer, i) => (
          <li
            key={layer.id}
            className="flex flex-wrap items-center gap-2 text-sm"
            // flex-wrap : sans lui, le bloc `basis-full` (édition inline,
            // ci-dessous) ne peut jamais passer à la ligne — il écrase le titre à
            // largeur 0 à la place (SP-36).
          >
            <span className="flex-1 truncate">{layer.title}</span>
            {layer.kind === "vector" && tileState.has(layer.id) && (
              <span
                className="rounded bg-warn-soft px-1.5 py-0.5 text-xs text-warn"
                title={badgeFor(layer.id)}
              >
                {badgeFor(layer.id)}
              </span>
            )}
            <button
              type="button"
              aria-label={t("layersPanel.moveUpAria", { title: layer.title })}
              disabled={i === 0}
              className={`${ICON_BTN} disabled:opacity-30`}
              onClick={() => move(i, -1)}
            >
              ↑
            </button>
            <button
              type="button"
              aria-label={t("layersPanel.moveDownAria", { title: layer.title })}
              disabled={i === layers.length - 1}
              className={`${ICON_BTN} disabled:opacity-30`}
              onClick={() => move(i, 1)}
            >
              ↓
            </button>
            <button
              type="button"
              aria-label={
                layer.visible
                  ? t("layersPanel.hideAria", { title: layer.title })
                  : t("layersPanel.showAria", { title: layer.title })
              }
              className={ICON_BTN}
              onClick={() => toggle(layer.id)}
            >
              {layer.visible ? "👁" : "🚫"}
            </button>
            <button
              type="button"
              aria-label={t("layersPanel.removeAria", { title: layer.title })}
              className={`${ICON_BTN} text-danger`}
              onClick={() => remove(layer.id)}
            >
              ✕
            </button>
            {layer.kind === "deck" && (
              <div className="basis-full pl-2">
                {/* Clés de props alignées sur l'API réelle des layers deck.gl
                    sous-jacents (buildDeckLayer, MapView.tsx) — vérifiées
                    contre les .d.ts installés, pas devinées : HeatmapLayer
                    n'a pas de prop "radius" (radiusPixels), HexagonLayer a
                    "radius" (mètres), ColumnLayer a "elevationScale". */}
                {layer.deckType === "heatmap" && (
                  <label className="flex flex-col gap-1 text-sm">
                    {t("layersPanel.radiusPixelsLabel")}
                    <Input
                      type="number"
                      min={1}
                      value={Number(
                        (layer.props as { radiusPixels?: number } | undefined)?.radiusPixels ?? 30,
                      )}
                      onChange={(e) =>
                        onChange(
                          layers.map((l) =>
                            l.id === layer.id
                              ? {
                                  ...layer,
                                  props: { ...layer.props, radiusPixels: Number(e.target.value) },
                                }
                              : l,
                          ),
                        )
                      }
                    />
                  </label>
                )}
                {layer.deckType === "hexbin" && (
                  <label className="flex flex-col gap-1 text-sm">
                    {t("layersPanel.radiusMetersLabel")}
                    <Input
                      type="number"
                      min={1}
                      value={Number(
                        (layer.props as { radius?: number } | undefined)?.radius ?? 1000,
                      )}
                      onChange={(e) =>
                        onChange(
                          layers.map((l) =>
                            l.id === layer.id
                              ? {
                                  ...layer,
                                  props: { ...layer.props, radius: Number(e.target.value) },
                                }
                              : l,
                          ),
                        )
                      }
                    />
                  </label>
                )}
                {layer.deckType === "column" && (
                  <label className="flex flex-col gap-1 text-sm">
                    {t("layersPanel.elevationScaleLabel")}
                    <Input
                      type="number"
                      min={0}
                      value={Number(
                        (layer.props as { elevationScale?: number } | undefined)?.elevationScale ??
                          1,
                      )}
                      onChange={(e) =>
                        onChange(
                          layers.map((l) =>
                            l.id === layer.id
                              ? {
                                  ...layer,
                                  props: { ...layer.props, elevationScale: Number(e.target.value) },
                                }
                              : l,
                          ),
                        )
                      }
                    />
                  </label>
                )}
              </div>
            )}
            {layer.kind === "raster" && (
              <div className="basis-full pl-2">
                <div className="flex flex-col gap-1 text-sm">
                  {t("layersPanel.opacityLabel", {
                    percent: Math.round((layer.opacity ?? 1) * 100),
                  })}
                  <Slider
                    aria-label={t("layersPanel.opacityLabel", {
                      percent: Math.round((layer.opacity ?? 1) * 100),
                    })}
                    min={0}
                    max={1}
                    step={0.05}
                    value={[layer.opacity ?? 1]}
                    onValueChange={([v]) =>
                      onChange(layers.map((l) => (l.id === layer.id ? { ...l, opacity: v } : l)))
                    }
                  />
                </div>
              </div>
            )}
            {timeFilterable && layer.kind !== "vector" && layer.kind !== "feature" && (
              <p className="basis-full pl-2 text-xs text-ink-2">
                {t("layersPanel.timeNotFilterable")}
              </p>
            )}
            {(layer.kind === "vector" || layer.kind === "feature") && (
              <div className="basis-full pl-2">
                {timeFilterable && (
                  <LayerTimeFieldEditor
                    layer={layer}
                    onChangeLayer={(next) =>
                      onChange(layers.map((l) => (l.id === layer.id ? next : l)))
                    }
                  />
                )}
                {layer.kind === "feature" && layer.renderAs === "circle" && (
                  <LayerClusterEditor
                    layer={layer}
                    layers={layers}
                    onChangeLayer={(next) =>
                      onChange(layers.map((l) => (l.id === layer.id ? next : l)))
                    }
                  />
                )}
                <LayerZoomRangeEditor
                  layer={layer}
                  onChangeLayer={(next) =>
                    onChange(layers.map((l) => (l.id === layer.id ? next : l)))
                  }
                />
                <LayerFilterEditor
                  layer={layer}
                  onChangeLayer={(next) =>
                    onChange(layers.map((l) => (l.id === layer.id ? next : l)))
                  }
                />
                <LayerPopupEditor
                  layer={layer}
                  onChangeLayer={(next) =>
                    onChange(layers.map((l) => (l.id === layer.id ? next : l)))
                  }
                />
                <LayerSymbologyEditor
                  layer={layer}
                  onChangeLayer={(next) =>
                    onChange(layers.map((l) => (l.id === layer.id ? next : l)))
                  }
                />
                <LayerPaintAdvancedEditor
                  layer={layer}
                  onChangeLayer={(next) =>
                    onChange(layers.map((l) => (l.id === layer.id ? next : l)))
                  }
                />
              </div>
            )}
          </li>
        ))}
        {layers.length === 0 && (
          <li className="text-xs text-ink-3">{t("layersPanel.emptyText")}</li>
        )}
      </ul>
      <div className="border-t border-rule pt-2">
        <p className="mb-1 text-xs font-medium text-ink-2">{t("layersPanel.addLayerHeading")}</p>
        <LayerPicker onAdd={(layer) => onChange([...layers, layer])} />
      </div>
      <MapStyleTransfer layers={layers} onChange={onChange} />
    </div>
  );
}

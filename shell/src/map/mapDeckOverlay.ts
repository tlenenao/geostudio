// SPDX-License-Identifier: Apache-2.0
// SHELL-01 : seul module du shell qui importe deck.gl et loaders.gl. MapView le charge par
// `import()` uniquement quand une couche `deck` ou `tiles3d` est visible : une carte 2D ne
// télécharge jamais ce chunk (filet : MapView.deckLazy.test.tsx, budget `mapDeckOverlay`).
import { MapboxOverlay } from "@deck.gl/mapbox";
import { HeatmapLayer, HexagonLayer } from "@deck.gl/aggregation-layers";
import { ColumnLayer } from "@deck.gl/layers";
import { Tile3DLayer } from "@deck.gl/geo-layers";
import { Tiles3DLoader } from "@loaders.gl/3d-tiles";
import type { MapConfig } from "../api/types";
import { isHostedTilesetUrl } from "./hostedCoreUrl";
import { tilesetKey, type DeckLayer, type Tiles3DMapLayer } from "./mapDeckTerrain";

// interleaved : les couches deck.gl s'insèrent dans la pile MapLibre et partagent son contexte
// WebGL2 et son tampon de profondeur (les 3D Tiles sont masquées par le terrain).
export function createDeckOverlay(): MapboxOverlay {
  return new MapboxOverlay({ layers: [], interleaved: true });
}

export function buildDeckLayer(layer: DeckLayer) {
  // Canonical fields last so user props can't shadow the id Deck.gl uses for
  // layer reconciliation, nor the data source.
  const props = { ...(layer.props ?? {}), id: layer.id, data: layer.dataUrl };
  switch (layer.deckType) {
    case "heatmap":
      return new HeatmapLayer(props);
    case "hexbin":
      return new HexagonLayer(props);
    case "column":
      return new ColumnLayer(props);
    default:
      // Exhaustiveness guard: a new deckType turns into a compile error here.
      return layer.deckType satisfies never;
  }
}

export function buildTiles3DLayer(
  layer: Tiles3DMapLayer,
  onTilesetLoad?: (key: string) => void,
  getAuthToken?: () => string | undefined,
  getCoreUrl?: () => string,
  getShareLinkToken?: () => string | undefined,
) {
  const hosted = isHostedTilesetUrl(layer.url, getCoreUrl?.());
  return new Tile3DLayer({
    id: layer.id,
    data: layer.url,
    loader: Tiles3DLoader,
    // AUD-053 : jeton relu À CHAQUE requête (un jeton OIDC figé à la construction
    // périme pendant la navigation) ; un invité (lien de partage / embed) présente
    // `X-Share-Link-Token`, comme le fait `transformRequest` de MapLibre.
    loadOptions: hosted
      ? {
          fetch: (url: string, init?: RequestInit) => {
            const headers = new Headers(init?.headers);
            const token = getAuthToken?.();
            const shareToken = getShareLinkToken?.();
            if (token) headers.set("Authorization", `Bearer ${token}`);
            else if (shareToken) headers.set("X-Share-Link-Token", shareToken);
            return globalThis.fetch(url, { ...init, headers });
          },
        }
      : undefined,
    // Fired once the root tileset has loaded. Deck.gl loads 3D Tiles entirely
    // outside MapLibre's knowledge, so this is the only signal that tells the
    // export worker the tileset is actually on screen (see onReady below).
    onTilesetLoad: () => onTilesetLoad?.(tilesetKey(layer)),
  });
}

export function applyDeckLayers(
  overlay: MapboxOverlay,
  layers: MapConfig["layers"],
  onTilesetLoad?: (key: string) => void,
  getAuthToken?: () => string | undefined,
  getCoreUrl?: () => string,
  getShareLinkToken?: () => string | undefined,
) {
  const deckLayers = layers
    .filter((l): l is DeckLayer => l.visible && l.kind === "deck")
    .map(buildDeckLayer);
  const tiles3dLayers = layers
    .filter((l): l is Tiles3DMapLayer => l.visible && l.kind === "tiles3d")
    .map((l) => buildTiles3DLayer(l, onTilesetLoad, getAuthToken, getCoreUrl, getShareLinkToken));
  overlay.setProps({ layers: [...deckLayers, ...tiles3dLayers] });
}

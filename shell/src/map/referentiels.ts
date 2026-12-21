// SPDX-License-Identifier: Apache-2.0
// UX-16 (D2) : couches de référence françaises (Géoplateforme IGN, licence Etalab 2.0), ajoutées
// comme des couches raster ordinaires : aucun champ de config nouveau, rechargement sans piège.
import type { MapLayer } from "../api/types";

const WMTS =
  "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&TILEMATRIXSET=PM" +
  "&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}";

export type ReferenceLayerId = "cadastre" | "limites-admin";
export type ReferenceLayerDef = {
  id: ReferenceLayerId;
  layer: string;
  style: string;
  format: string;
};

export const FRENCH_REFERENCE_LAYERS: ReferenceLayerDef[] = [
  {
    id: "cadastre",
    layer: "CADASTRALPARCELS.PARCELLAIRE_EXPRESS",
    style: "PCI vecteur",
    format: "image/png",
  },
  {
    id: "limites-admin",
    layer: "LIMITES_ADMINISTRATIVES_EXPRESS.LATEST",
    style: "normal",
    format: "image/png",
  },
];

export function referenceTilesUrl(ref: ReferenceLayerDef): string {
  const q = new URLSearchParams({ LAYER: ref.layer, STYLE: ref.style, FORMAT: ref.format });
  return `${WMTS}&${q.toString()}`;
}

export function referenceLayer(ref: ReferenceLayerDef, title: string): MapLayer {
  return {
    id: crypto.randomUUID(),
    title,
    visible: true,
    kind: "raster",
    tilesUrl: referenceTilesUrl(ref),
    opacity: 1,
  };
}

// SPDX-License-Identifier: Apache-2.0
// Recursively walks GeoJSON coordinate arrays (any depth: Point, LineString,
// Polygon, Multi*) to compute an enclosing [minX, minY, maxX, maxY] — no
// turf/geojson dependency, neither is present in this repo (DataRecord.geometry
// is typed `unknown` for the same reason, api/types.ts:351).
function walk(coords: unknown, acc: [number, number, number, number]): void {
  if (Array.isArray(coords) && typeof coords[0] === "number") {
    const [x, y] = coords as [number, number];
    if (x < acc[0]) acc[0] = x;
    if (y < acc[1]) acc[1] = y;
    if (x > acc[2]) acc[2] = x;
    if (y > acc[3]) acc[3] = y;
    return;
  }
  if (Array.isArray(coords)) coords.forEach((c) => walk(c, acc));
}

export function bboxFromGeometry(geometry: unknown): [number, number, number, number] | null {
  if (!geometry || typeof geometry !== "object" || !("coordinates" in geometry)) return null;
  const coords = (geometry as { coordinates: unknown }).coordinates;
  const acc: [number, number, number, number] = [Infinity, Infinity, -Infinity, -Infinity];
  walk(coords, acc);
  if (!isFinite(acc[0])) return null;
  return acc;
}

// Union bbox de plusieurs features — remplace le calcul dupliqué de
// builder/pipeline/PipelinePreviewMap.tsx (collectCoordinates/computeBounds),
// factorisé ici pour SP-A4 (D18) qui a besoin du même calcul côté éditeur
// de carte et widget carte. Réutilise walk() : bboxFromGeometry gère déjà
// une géométrie unique, il suffit d'accumuler sur toutes les features.
export function bboxFromFeatureCollection(
  features: GeoJSON.Feature[],
): [number, number, number, number] | null {
  const acc: [number, number, number, number] = [Infinity, Infinity, -Infinity, -Infinity];
  let found = false;
  for (const f of features) {
    if (!f.geometry) continue;
    const bbox = bboxFromGeometry(f.geometry);
    if (!bbox) continue;
    found = true;
    if (bbox[0] < acc[0]) acc[0] = bbox[0];
    if (bbox[1] < acc[1]) acc[1] = bbox[1];
    if (bbox[2] > acc[2]) acc[2] = bbox[2];
    if (bbox[3] > acc[3]) acc[3] = bbox[3];
  }
  return found ? acc : null;
}

/** I1 (revue finale v1/data) : ramène une emprise (typiquement `map.getBounds()`, non repliée
 * dès qu'on dézoome sous un monde ou qu'on panne au-dessus du Pacifique) dans les bornes
 * WGS84 que le cœur exige sur `/items` (`core/app/bbox.py`, 400 sinon).
 * - largeur ≥ 360° → longitudes [-180, 180] (pas de filtre en longitude ; latitudes gardées) ;
 * - longitudes hors ±180 repliées ; si le rectangle traverse l'antiméridien, ouest > est
 *   (forme comprise par `/items`, REV-364 a, et par l'agrégat — découpe en deux enveloppes) ;
 * - latitudes bornées à ±90 ; `null` si une valeur n'est pas finie.
 * Un rectangle déjà ouest > est dans les bornes (config statique) est laissé tel quel. */
export function normalizeWgs84Bbox(
  bbox: [number, number, number, number],
): [number, number, number, number] | null {
  if (!bbox.every(Number.isFinite)) return null;
  const [minx, miny, maxx, maxy] = bbox;
  const lat = (y: number) => Math.max(-90, Math.min(90, y));
  if (maxx - minx >= 360) return [-180, lat(miny), 180, lat(maxy)];
  const wrap = (x: number) => (x >= -180 && x <= 180 ? x : ((((x + 180) % 360) + 360) % 360) - 180);
  const west = wrap(minx);
  let east = wrap(maxx);
  if (east === -180 && maxx > minx) east = 180;
  return [west, lat(miny), east, lat(maxy)];
}

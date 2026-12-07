// SPDX-License-Identifier: Apache-2.0
// SHELL-03 : précharge les chunks d'une destination à l'intention (survol/focus) et au clic,
// pour que la page et ses imports paresseux (MapView) partent en parallèle au lieu de
// s'enchaîner. import() est dédoublonné par le chargeur de modules : appeler deux fois ne
// télécharge qu'une fois ; un échec réseau n'est pas mémorisé (nouvel essai au prochain appel direct : survol/focus/clic ;
// un lazy() React déjà rejeté, lui, ne se rejoue pas).
type Loader = () => Promise<unknown>;

// Un seul site import() par page : routes.tsx réutilise ces chargeurs dans ses lazy(). Le résultat
// est mémorisé (survol, focus, clic et lazy() partagent une seule promesse) ; un échec ne l'est pas.
const once = <T>(load: () => Promise<T>) => {
  let p: Promise<T> | undefined;
  return () => (p ??= load().catch((e) => ((p = undefined), Promise.reject(e))));
};
export const loadMapEditor = once(() => import("../pages/MapEditorPage"));
export const loadAppBuilder = once(() => import("../pages/AppBuilderPage"));
export const loadAppRuntime = once(() => import("../pages/AppRuntimePage"));
export const loadItemDetail = once(() => import("../pages/ItemDetailPage"));
export const loadDatasetEdit = once(() => import("../pages/DatasetEditPage"));
const loadMapView = once(() => import("../map/MapView"));

export const ROUTE_PRELOADS: ReadonlyArray<readonly [RegExp, ReadonlyArray<Loader>]> = [
  [/^\/maps\/[^/]+$/, [loadMapEditor, loadMapView]],
  [/^\/apps\/[^/]+\/edit$/, [loadAppBuilder]],
  [/^\/apps\/[^/]+(\/[^/]+)?$/, [loadAppRuntime]],
  [/^\/items\/[^/]+$/, [loadItemDetail]],
  [/^\/datasets\/[^/]+\/edit$/, [loadDatasetEdit]],
];

export function preloadPath(path: string): void {
  const pathname = path.split(/[?#]/)[0];
  const match = ROUTE_PRELOADS.find(([re]) => re.test(pathname));
  for (const load of match?.[1] ?? []) void load().catch(() => undefined);
}

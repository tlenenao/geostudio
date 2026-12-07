// SPDX-License-Identifier: Apache-2.0
// SHELL-03 : précharge les chunks d'une destination à l'intention (survol/focus) et au clic,
// pour que la page et ses imports paresseux (MapView) partent en parallèle au lieu de
// s'enchaîner. import() est dédoublonné par le chargeur de modules : appeler deux fois ne
// télécharge qu'une fois ; un échec réseau n'est pas mémorisé (nouvel essai au prochain appel).
type Loader = () => Promise<unknown>;

export const ROUTE_PRELOADS: ReadonlyArray<readonly [RegExp, ReadonlyArray<Loader>]> = [
  [/^\/maps\/[^/]+$/, [() => import("../pages/MapEditorPage"), () => import("../map/MapView")]],
  [/^\/apps\/[^/]+\/edit$/, [() => import("../pages/AppBuilderPage")]],
  [/^\/apps\/[^/]+(\/[^/]+)?$/, [() => import("../pages/AppRuntimePage")]],
  [/^\/datasets\/[^/]+\/edit$/, [() => import("../pages/DatasetEditPage")]],
  [/^\/items\/[^/]+$/, [() => import("../pages/ItemDetailPage")]],
];

export function preloadPath(path: string): void {
  const pathname = path.split(/[?#]/)[0];
  const match = ROUTE_PRELOADS.find(([re]) => re.test(pathname));
  for (const load of match?.[1] ?? []) void load().catch(() => undefined);
}

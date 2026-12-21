// SPDX-License-Identifier: Apache-2.0
import type { ItemClientBase } from "./base";

// `| undefined` : méthodes optionnelles d'`ItemClient` (ex. `loadFrenchCommunes`).
type AsyncMethods<M> = { [K in keyof M]: ((...args: never[]) => Promise<unknown>) | undefined };

/**
 * SHELL-02 : méthodes d'un domaine d'`ItemClient` chargées au premier appel (import dynamique)
 * plutôt que dans la charge initiale. Réservé aux domaines dont TOUTES les méthodes sont
 * asynchrones (contrainte vérifiée par tsc) ; `names` doit lister toutes les méthodes du
 * domaine (exhaustivité vérifiée par tsc : une méthode ajoutée sans être listée casse le build).
 */
export function lazyDomain<M extends AsyncMethods<M>, const K extends readonly (keyof M)[]>(
  base: ItemClientBase,
  load: () => Promise<(base: ItemClientBase) => M>,
  names: K & (Exclude<keyof M, K[number]> extends never ? unknown : never),
): NoInfer<M> {
  let methods: Promise<M> | undefined;
  const get = () =>
    (methods ??= load()
      .then((create) => create(base))
      .catch((err: unknown) => {
        methods = undefined; // échec du chunk (réseau) ou de create(base) : se retente au prochain appel
        throw err;
      }));
  const out: Partial<Record<keyof M, (...args: unknown[]) => Promise<unknown>>> = {};
  for (const name of names) {
    out[name] = (...args) =>
      get().then((m) => (m[name] as (...a: unknown[]) => Promise<unknown>)(...args));
  }
  return out as M;
}

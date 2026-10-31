// SPDX-License-Identifier: Apache-2.0
// P09.04/REV-271/REV-383 : `If-Match: "<version lue>"` fait refuser (412) par le cœur
// une écriture de config issue d'une version périmée. Le cœur EXIGE l'en-tête (428
// sinon) : un client qui ne connaît pas de version (`undefined`, ex. première
// sauvegarde) envoie `*` = écrasement explicite. À passer en `extraHeaders` de
// `base.request`.
export function ifMatchHeader(baseVersion: number | undefined): Record<string, string> {
  return { "If-Match": baseVersion === undefined ? "*" : `"${baseVersion}"` };
}

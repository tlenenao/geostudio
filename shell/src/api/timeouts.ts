// SPDX-License-Identifier: Apache-2.0
// REV-427 : délais client des traitements synchrones dont la borne serveur dépasse 15 s
// (docs/securite/flux-et-donnees.md) : borne serveur + 5 s de marge, par type d'appel.
/** Agrégats et profil : PostGIS jusqu'à 60 s (CORE_DB_API_STATEMENT_TIMEOUT_MS). */
export const ANALYTICS_TIMEOUT_MS = 65_000;
/** Aperçu de pipeline : CORE_PIPELINES_PREVIEW_TIMEOUT_S (30 s). */
export const PIPELINE_PREVIEW_TIMEOUT_MS = 35_000;
/** Analyse enregistrée en collection : COLLECTION_TIMEOUT_S (core/app/pipelines/analysis.py), plus
 *  l'attente d'un créneau (10 s). Coupée avant, un second clic créerait la collection en double. */
export const ANALYSIS_COLLECTION_TIMEOUT_MS = 315_000;
/** Calcul zonal : 20 s côté cœur (core/app/raster/zonal.py). */
export const ZONAL_TIMEOUT_MS = 25_000;
/** Import de référentiel (core/app/referentiels/service.py) : téléchargement jusqu'à 60 s, plus une
 *  dernière lecture (30 s), puis import dans la requête. Coupé avant, un réessai crée un doublon. */
export const REFERENTIEL_TIMEOUT_MS = 120_000;

// `AbortSignal.any` manque à Safari < 17.4 et Firefox < 124 : sans repli, tout appel avec un
// signal y lèverait un TypeError, emballé en CoreUnreachableError (bannière « injoignable » à tort).
export function anySignal(signals: AbortSignal[]): AbortSignal {
  if (typeof AbortSignal.any === "function") return AbortSignal.any(signals);
  const ac = new AbortController();
  for (const s of signals) {
    if (s.aborted) {
      ac.abort(s.reason);
      break;
    }
    // `signal: ac.signal` : écouteurs détachés dès que le signal combiné est annulé (timeout).
    s.addEventListener("abort", () => ac.abort(s.reason), { once: true, signal: ac.signal });
  }
  return ac.signal;
}

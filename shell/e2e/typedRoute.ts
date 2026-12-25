// SPDX-License-Identifier: Apache-2.0
// QDC-06 : réponse mockée vérifiée contre le contrat généré (src/api/generated/core-schema.d.ts).
import type { Route } from "@playwright/test";
import type { components, paths } from "../src/api/generated/core-schema";

type Method = "get" | "post" | "put" | "patch" | "delete";
type Responses<P extends keyof paths, M extends Method> = paths[P][M] extends {
  responses: infer R;
}
  ? R
  : never;
type Ok = 200 | 201 | 202 | 203 | 206;
// Réponses 2xx seules : un 422 a tous ses champs optionnels et laisserait passer `{}`.
export type JsonResponse<P extends keyof paths, M extends Method> =
  Responses<P, M> extends infer R
    ? {
        [S in keyof R & Ok]: R[S] extends { content: { "application/json": infer B } } ? B : never;
      }[keyof R & Ok]
    : never;

export function fulfillTyped<P extends keyof paths, M extends Method>(
  route: Route,
  _path: P,
  _method: M,
  json: JsonResponse<P, M>,
  status = 200,
): Promise<void> {
  return route.fulfill({ status, json });
}

/** Réponse sans corps (204) : rien à vérifier contre l'OpenAPI. */
export function fulfillNoContent(route: Route): Promise<void> {
  return route.fulfill({ status: 204, body: "" });
}

/** Tuile vectorielle binaire (MVT) : le chemin est vérifié contre l'OpenAPI, le corps n'a pas de schéma JSON. */
export function fulfillMvtTile<P extends keyof paths & `${string}/tiles/${string}`>(
  route: Route,
  _path: P,
  body: Buffer,
): Promise<void> {
  return route.fulfill({ status: 200, contentType: "application/vnd.mapbox-vector-tile", body });
}

/** Fichier téléchargé (export binaire) : le chemin GET est vérifié contre l'OpenAPI, le corps n'a pas
 * de schéma JSON (même principe que fulfillMvtTile). */
export function fulfillDownload<P extends keyof paths>(
  route: Route,
  _path: P,
  file: { contentType: string; filename: string; body: string | Buffer },
): Promise<void> {
  return route.fulfill({
    status: 200,
    contentType: file.contentType,
    headers: {
      "Content-Disposition": `attachment; filename="${file.filename}"`,
      "Access-Control-Expose-Headers": "Content-Disposition",
    },
    body: file.body,
  });
}

type GeoJsonPath = {
  [P in keyof paths]: Responses<P, "get"> extends {
    200: { content: { "application/geo+json": unknown } };
  }
    ? P
    : never;
}[keyof paths];

/** Entités GeoJSON : le chemin est vérifié contre l'OpenAPI, qui ne décrit pas le corps ; seule
 * l'enveloppe RFC 7946 l'est ici. */
export function fulfillGeoJson(
  route: Route,
  _path: GeoJsonPath,
  json: { type: "FeatureCollection"; features: object[]; [member: string]: unknown },
): Promise<void> {
  return route.fulfill({ json });
}

/** Réponse hors contrat JSON de l'OpenAPI (flux SSE, GeoJSON statique, route retirée du cœur). */
export function fulfillRaw(route: Route, options: Parameters<Route["fulfill"]>[0]): Promise<void> {
  return route.fulfill(options);
}

/** Erreur RFC 7807 vérifiée contre le `ProblemDetails` du contrat (code d'erreur catalogué). */
export function fulfillProblem(
  route: Route,
  body: components["schemas"]["ProblemDetails"],
): Promise<void> {
  return route.fulfill({
    status: body.status,
    contentType: "application/problem+json",
    json: body,
  });
}

type CssPath = {
  [P in keyof paths]: Responses<P, "get"> extends { 200: { content: { "text/css": string } } }
    ? P
    : never;
}[keyof paths];

/** Feuille CSS d'une route dont le contrat déclare `text/css` (ex. look du tenant, T14). */
export function fulfillCss(route: Route, _path: CssPath, css: string): Promise<void> {
  return route.fulfill({ status: 200, contentType: "text/css; charset=utf-8", body: css });
}

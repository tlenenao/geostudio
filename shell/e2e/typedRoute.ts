// SPDX-License-Identifier: Apache-2.0
// QDC-06 : réponse mockée vérifiée contre le contrat généré (src/api/generated/core-schema.d.ts).
import type { Route } from "@playwright/test";
import type { paths } from "../src/api/generated/core-schema";

type Method = "get" | "post" | "put" | "patch" | "delete";
type Responses<P extends keyof paths, M extends Method> = paths[P][M] extends {
  responses: infer R;
}
  ? R
  : never;
export type JsonResponse<P extends keyof paths, M extends Method> = {
  [S in keyof Responses<P, M>]: Responses<P, M>[S] extends {
    content: { "application/json": infer B };
  }
    ? B
    : never;
}[keyof Responses<P, M>];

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

/** Réponse hors contrat JSON de l'OpenAPI (flux SSE, GeoJSON statique, route retirée du cœur). */
export function fulfillRaw(route: Route, options: Parameters<Route["fulfill"]>[0]): Promise<void> {
  return route.fulfill(options);
}

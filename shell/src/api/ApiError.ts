// SPDX-License-Identifier: Apache-2.0
import type { components } from "./generated/core-schema";

// SP-B5 : le cœur répond en RFC 7807 (`application/problem+json`, champs
// `title`+`detail`) sur toute erreur HTTP depuis SP-26, et porte un en-tête
// `Retry-After` (secondes) sur un 429 (`core/app/main.py` middleware
// `rate_limit_guard`). `request()`/`requestBlob()` (base.ts) jetaient jusqu'ici
// une `Error` générique qui perdait ces trois champs — `ApiError` les porte
// jusqu'à l'UI pour que chaque appelant puisse afficher le détail réel du
// cœur plutôt qu'un message générique, avec une branche dédiée pour le 429.
export class ApiError extends Error {
  readonly status: number;
  readonly title?: string;
  readonly detail?: string;
  readonly retryAfter?: number;
  // P26.09 : `type` problem+json (« quota-exceeded ») et ses champs, pour un message traduit.
  readonly problemType?: string;
  readonly quota?: { kind: string; current: number; limit: number };
  // P22.04 : membre `errors[]` du problem+json (P21 : `{field, code, message}`).
  readonly errors?: { field: string; code: string; message: string }[];
  // CORE-03 : membre `code` du problem+json (`ErrorCode` du cœur), stable quelle que soit la
  // langue du `detail` (traduit selon Accept-Language) : seul critère fiable pour un message.
  readonly code?: string;

  constructor(
    status: number,
    options?: {
      title?: string;
      detail?: string;
      retryAfter?: number;
      problemType?: string;
      quota?: { kind: string; current: number; limit: number };
      errors?: { field: string; code: string; message: string }[];
      code?: string;
    },
  ) {
    super(options?.detail ?? `Erreur HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.title = options?.title;
    this.detail = options?.detail;
    this.retryAfter = options?.retryAfter;
    this.problemType = options?.problemType;
    this.quota = options?.quota;
    this.errors = options?.errors;
    this.code = options?.code;
  }
}

// ADR 0044 §4 : le seul parseur RFC 7807 du shell. Typé sur le `ProblemDetails`
// généré du contrat ; chaque membre est vérifié à la lecture, ce qui accepte aussi
// les formes antérieures (detail sans code, ancien 422 FastAPI à `detail` tableau,
// corps non JSON) et le corps `quota-exceeded` (quota/current/limit).
type ProblemDetails = components["schemas"]["ProblemDetails"];
type FieldError = NonNullable<ProblemDetails["errors"]>[number];
type ProblemBody = { [K in keyof ProblemDetails]?: unknown } & {
  quota?: unknown;
  current?: unknown;
  limit?: unknown;
};

const str = (v: unknown) => (typeof v === "string" ? v : undefined);
const isFieldError = (v: unknown): v is FieldError =>
  typeof v === "object" &&
  v !== null &&
  ["field", "code", "message"].every((k) => typeof (v as Record<string, unknown>)[k] === "string");

/** ApiError d'un corps problem+json déjà décodé (réponse HTTP ou événement SSE `error`). */
export function apiErrorFromProblem(
  body: unknown,
  options?: { status?: number; retryAfter?: number },
): ApiError {
  const p: ProblemBody = typeof body === "object" && body !== null ? body : {};
  const problemType = str(p.type);
  return new ApiError(options?.status ?? Number(p.status), {
    title: str(p.title),
    detail: str(p.detail),
    code: str(p.code),
    problemType,
    errors: Array.isArray(p.errors) ? p.errors.filter(isFieldError) : undefined,
    retryAfter: options?.retryAfter,
    quota:
      problemType === "quota-exceeded"
        ? { kind: String(p.quota), current: Number(p.current), limit: Number(p.limit) }
        : undefined,
  });
}

/** ApiError d'une réponse en échec ; lit un clone, le corps reste lisible. */
export async function parseProblem(res: Response): Promise<ApiError> {
  let body: unknown;
  try {
    body = await res.clone().json();
  } catch {
    // Corps absent ou non JSON (ex. 502 d'un proxy) : message générique.
  }
  const header = res.headers.get("Retry-After");
  const retryAfter =
    res.status === 429 && header !== null && !Number.isNaN(Number(header))
      ? Number(header)
      : undefined;
  return apiErrorFromProblem(body, { status: res.status, retryAfter });
}

// REV-271 : 412 = le cœur a refusé une écriture dont `If-Match` n'est plus la
// version courante (conflit d'édition) — distinct d'un échec d'enregistrement.
export function isConflictError(err: unknown): err is ApiError {
  return err instanceof ApiError && err.status === 412;
}

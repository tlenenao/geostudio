// SPDX-License-Identifier: Apache-2.0
// ADR 0044 §4 : un seul parseur RFC 7807 typé ; ces cas figent la rétrocompatibilité
// avec les formes antérieures au contrat `ProblemDetails`.
import { describe, expect, it } from "vitest";
import { ApiError, apiErrorFromProblem, parseProblem } from "./ApiError";

const problem = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(typeof body === "string" ? body : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/problem+json", ...headers },
  });

describe("parseProblem (ADR 0044 §4)", () => {
  it("lit un ProblemDetails complet du contrat", async () => {
    const e = await parseProblem(
      problem(422, {
        type: "about:blank",
        title: "Unprocessable Content",
        status: 422,
        detail: "validation failed",
        code: "validation_failed",
        errors: [{ field: "url", code: "invalid", message: "url invalide" }],
      }),
    );
    expect(e).toBeInstanceOf(ApiError);
    expect(e).toMatchObject({
      status: 422,
      title: "Unprocessable Content",
      detail: "validation failed",
      code: "validation_failed",
      problemType: "about:blank",
      errors: [{ field: "url", code: "invalid", message: "url invalide" }],
    });
  });

  it("accepte un detail chaîne sans code (forme héritée)", async () => {
    const e = await parseProblem(problem(409, { detail: "déjà existant" }));
    expect(e).toMatchObject({ status: 409, detail: "déjà existant", code: undefined });
  });

  it("ignore un detail non chaîne (ancien 422 FastAPI en tableau)", async () => {
    const e = await parseProblem(problem(422, { detail: [{ loc: ["body"], msg: "x" }] }));
    expect(e.detail).toBeUndefined();
    expect(e.message).toBe("Erreur HTTP 422");
  });

  it("ne lève pas sur un corps non JSON", async () => {
    const e = await parseProblem(new Response("<html>502</html>", { status: 502 }));
    expect(e).toMatchObject({ status: 502, detail: undefined, title: undefined });
  });

  it("garde des errors[] bien formées seulement", async () => {
    const e = await parseProblem(
      problem(400, { errors: [{ field: "a", code: "c", message: "m" }, "bruit", { field: 1 }] }),
    );
    expect(e.errors).toEqual([{ field: "a", code: "c", message: "m" }]);
  });

  it("porte Retry-After numérique sur un 429 seulement", async () => {
    expect((await parseProblem(problem(429, {}, { "Retry-After": "30" }))).retryAfter).toBe(30);
    expect((await parseProblem(problem(429, {}, { "Retry-After": "bientôt" }))).retryAfter).toBe(
      undefined,
    );
    expect((await parseProblem(problem(503, {}, { "Retry-After": "30" }))).retryAfter).toBe(
      undefined,
    );
  });

  it("lit le corps quota-exceeded (P26.09)", async () => {
    const e = await parseProblem(
      problem(409, { type: "quota-exceeded", quota: "items", current: 30, limit: 30 }),
    );
    expect(e).toMatchObject({
      problemType: "quota-exceeded",
      quota: { kind: "items", current: 30, limit: 30 },
    });
  });

  it("laisse le corps lisible par l'appelant", async () => {
    const res = problem(400, { detail: "x" });
    await parseProblem(res);
    expect(await res.json()).toEqual({ detail: "x" });
  });
});

describe("apiErrorFromProblem (corps déjà décodé, ex. événement SSE)", () => {
  it("construit l'ApiError depuis le statut du corps et un retryAfter explicite", () => {
    const e = apiErrorFromProblem(
      { status: 429, detail: "quota", code: "llm_quota_exceeded" },
      { retryAfter: 30 },
    );
    expect(e).toMatchObject({
      status: 429,
      detail: "quota",
      code: "llm_quota_exceeded",
      retryAfter: 30,
    });
  });
});

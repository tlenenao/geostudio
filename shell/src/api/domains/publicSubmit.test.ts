// SPDX-License-Identifier: Apache-2.0
// L8 : soumission publique hors ItemClient. Testée directement : jusqu'ici seulement mockée par
// ses appelants, elle n'entrait dans la couverture que si une route paresseuse la chargeait.
import { afterEach, expect, it, vi } from "vitest";

const solvePow = vi.fn(async () => "nonce-42");
vi.mock("../../offline/pow", () => ({ solvePow }));

const { fetchPublicKit, submitPublic } = await import("./publicSubmit");

afterEach(() => {
  vi.unstubAllGlobals();
  solvePow.mockClear();
});

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const problem = (status: number) =>
  new Response(JSON.stringify({ status, code: "x", detail: "refusé" }), {
    status,
    headers: { "Content-Type": "application/problem+json" },
  });

it("fetchPublicKit : jeton encodé dans le chemin, sans en-tête ni Authorization hors etag", async () => {
  const fetchSpy = vi.fn().mockResolvedValue(json({ title: "Kit" }));
  vi.stubGlobal("fetch", fetchSpy);
  expect(await fetchPublicKit("http://c/v1", "a/b")).toEqual({ title: "Kit" });
  const [url, init] = fetchSpy.mock.calls[0];
  expect(url).toBe("http://c/v1/public/submit/a%2Fb/kit");
  expect(init.headers).toBeUndefined();
});

it("fetchPublicKit : etag envoyé entre guillemets, 304 => null ; erreur => ApiError", async () => {
  const fetchSpy = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 304 }))
    .mockResolvedValueOnce(problem(410));
  vi.stubGlobal("fetch", fetchSpy);
  expect(await fetchPublicKit("http://c/v1", "t", "e1")).toBeNull();
  expect(fetchSpy.mock.calls[0][1].headers).toEqual({ "If-None-Match": '"e1"' });
  await expect(fetchPublicKit("http://c/v1", "t")).rejects.toMatchObject({ status: 410 });
});

const feature = { type: "Feature" as const, properties: { n: 1 }, geometry: null };

it("submitPublic : preuve de travail exigée, fichiers et champs dans le formulaire, POST unique", async () => {
  const fetchSpy = vi
    .fn()
    .mockResolvedValueOnce(json({ challenge: "ch", bits: 4, required: true }))
    .mockResolvedValueOnce(new Response(null, { status: 201 }));
  vi.stubGlobal("fetch", fetchSpy);
  const signal = new AbortController().signal;
  const file = new File(["x"], "photo.jpg");
  await submitPublic(
    "http://c/v1",
    "t",
    { feature, files: [{ fieldKey: "photo", file }], clientOpId: "op-1" },
    signal,
  );
  expect(fetchSpy.mock.calls[0][0]).toBe("http://c/v1/public/submit/t/challenge");
  expect(solvePow).toHaveBeenCalledWith("ch", 4, { signal });
  const [url, init] = fetchSpy.mock.calls[1];
  expect(url).toBe("http://c/v1/public/submit/t");
  expect(init.method).toBe("POST");
  const form = init.body as FormData;
  expect(form.get("powChallenge")).toBe("ch");
  expect(form.get("powNonce")).toBe("nonce-42");
  expect(JSON.parse(form.get("payload") as string)).toEqual(feature);
  expect(form.get("website")).toBe("");
  expect(form.get("clientOpId")).toBe("op-1");
  expect((form.get("files") as File).name).toBe("photo.jpg");
  expect(form.getAll("fieldKeys")).toEqual(["photo"]);
});

it("submitPublic : sans preuve exigée, pas de calcul ; le piège à robots est relayé", async () => {
  const fetchSpy = vi
    .fn()
    .mockResolvedValueOnce(json({ challenge: "ch", bits: 4, required: false }))
    .mockResolvedValueOnce(new Response(null, { status: 201 }));
  vi.stubGlobal("fetch", fetchSpy);
  await submitPublic("http://c/v1", "t", {
    feature,
    files: [],
    clientOpId: "op-2",
    honeypot: "bot",
  });
  expect(solvePow).not.toHaveBeenCalled();
  const form = fetchSpy.mock.calls[1][1].body as FormData;
  expect(form.has("powChallenge")).toBe(false);
  expect(form.get("website")).toBe("bot");
});

it("submitPublic : défi refusé => erreur sans envoi ; envoi refusé => erreur", async () => {
  const fetchSpy = vi.fn().mockResolvedValueOnce(problem(429));
  vi.stubGlobal("fetch", fetchSpy);
  const sub = { feature, files: [], clientOpId: "op-3" };
  await expect(submitPublic("http://c/v1", "t", sub)).rejects.toMatchObject({ status: 429 });
  expect(fetchSpy).toHaveBeenCalledTimes(1);

  fetchSpy
    .mockResolvedValueOnce(json({ challenge: "ch", bits: 4, required: false }))
    .mockResolvedValueOnce(problem(422));
  await expect(submitPublic("http://c/v1", "t", sub)).rejects.toMatchObject({ status: 422 });
  expect(fetchSpy).toHaveBeenCalledTimes(3);
});

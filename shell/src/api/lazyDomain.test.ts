// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it, vi } from "vitest";
import type { ItemClientBase } from "./base";
import { lazyDomain } from "./lazyDomain";

const base = {} as ItemClientBase;

describe("lazyDomain", () => {
  it("ne charge le domaine qu'au premier appel, une seule fois", async () => {
    const create = vi.fn(() => ({ ping: async (x: number) => x + 1 }));
    const load = vi.fn(async () => create);
    const methods = lazyDomain(base, load, ["ping"]);
    expect(load).not.toHaveBeenCalled();
    expect(await methods.ping(1)).toBe(2);
    expect(await methods.ping(2)).toBe(3);
    expect(load).toHaveBeenCalledTimes(1);
    expect(create).toHaveBeenCalledWith(base);
  });

  it("retente le chargement après un échec (chunk injoignable)", async () => {
    const create = () => ({ ping: async () => "ok" });
    const load = vi
      .fn<() => Promise<typeof create>>()
      .mockRejectedValueOnce(new Error("chunk"))
      .mockResolvedValue(create);
    const methods = lazyDomain(base, load, ["ping"]);
    await expect(methods.ping()).rejects.toThrow("chunk");
    expect(await methods.ping()).toBe("ok");
  });

  it("retente aussi quand create(base) lève", async () => {
    const ok = () => ({ ping: async () => "ok" });
    const create = vi
      .fn<(b: ItemClientBase) => { ping: () => Promise<string> }>()
      .mockImplementationOnce(() => {
        throw new Error("create");
      })
      .mockImplementation(ok);
    const methods = lazyDomain(base, async () => create, ["ping"]);
    await expect(methods.ping()).rejects.toThrow("create");
    expect(await methods.ping()).toBe("ok");
  });
});

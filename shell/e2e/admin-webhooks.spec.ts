import { test, expect } from "@playwright/test";
import { mockCore, mockMe, ADMIN_ME } from "./mocks";
import { fulfillTyped } from "./typedRoute";

// X04 : journal des livraisons filtrable, rejeu, rotation du secret de signature.
test("un admin consulte le journal d'un webhook, rejoue une livraison et fait tourner le secret", async ({
  page,
}) => {
  await mockCore(page);
  await mockMe(page, ADMIN_ME);
  const hook = {
    id: "h1",
    url: "https://hook.example.test/in",
    eventTypes: ["item.created"],
    secretName: "sig",
    previousSecretName: null as string | null,
    previousSecretExpiresAt: null as string | null,
    enabled: true,
    consecutiveFailures: 0,
    disabledReason: null,
    createdAt: "2026-12-01T00:00:00+00:00",
  };
  let replayed = false;
  let rotation: unknown = null;
  // Hôte complet (pas de glob par chemin) : `/admin/webhooks` est aussi la route du shell.
  await page.route("https://core.test/v1/webhooks", (route) =>
    fulfillTyped(route, "/v1/webhooks", "get", [hook]),
  );
  await page.route("https://core.test/v1/webhooks/h1/deliveries*", (route) =>
    fulfillTyped(route, "/v1/webhooks/{webhook_id}/deliveries", "get", [
      {
        id: "e1",
        eventType: "item.created",
        payload: { event: "item.created", itemId: "item-42" },
        status: "failed",
        attempts: 5,
        lastError: "livraison échouée : 503",
        nextAttemptAt: null,
        createdAt: "2026-12-02T00:00:00+00:00",
        deliveredAt: null,
      },
    ]),
  );
  await page.route("https://core.test/v1/webhooks/h1/deliveries/e1/replay", (route) => {
    replayed = true;
    return fulfillTyped(
      route,
      "/v1/webhooks/{webhook_id}/deliveries/{event_id}/replay",
      "post",
      { status: "pending" },
      202,
    );
  });
  await page.route("https://core.test/v1/webhooks/h1/rotate-secret", async (route) => {
    rotation = route.request().postDataJSON();
    Object.assign(hook, {
      secretName: "sig2",
      previousSecretName: "sig",
      previousSecretExpiresAt: "2026-12-24T12:00:00+00:00",
    });
    await fulfillTyped(route, "/v1/webhooks/{webhook_id}/rotate-secret", "post", hook);
  });

  await page.goto("/admin/webhooks");
  await page.getByRole("button", { name: "https://hook.example.test/in" }).click();
  const journal = page.getByRole("region", { name: "Journal des livraisons" });
  await expect(journal.getByText("livraison échouée : 503")).toBeVisible();
  await journal.getByRole("button", { name: "Rejouer" }).click();
  await expect(journal.getByRole("status")).toHaveText("Livraison remise en file.");
  expect(replayed).toBe(true);

  const form = page.getByRole("region", { name: "Rotation du secret de signature" });
  await form.getByLabel("Nouveau secret").fill("sig2");
  await form.getByRole("button", { name: "Faire tourner le secret" }).click();
  await expect(page.getByText(/ancien secret « sig » accepté jusqu'au/)).toBeVisible();
  expect(rotation).toEqual({ secretName: "sig2", graceHours: 24 });
});

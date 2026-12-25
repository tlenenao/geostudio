import { test, expect } from "@playwright/test";
import { mockCore } from "./mocks";
import { fulfillGeoJson } from "./typedRoute";

// SHELL-05 / AUD-002 (B) : le tableau d'une collection volumineuse pagine et trie sur le
// serveur — le cœur ne renvoie qu'une page (10 lignes) d'un total de 250.
test("table on a large collection pages and sorts server-side with the exact total", async ({
  page,
}) => {
  await mockCore(page);
  const requests: URL[] = [];
  await page.route("https://core.test/**/collections/parcs/items*", (route) => {
    const url = new URL(route.request().url());
    requests.push(url);
    const offset = Number(url.searchParams.get("offset") ?? 0);
    const desc = (url.searchParams.get("sortby") ?? "").startsWith("-");
    const ids = Array.from({ length: 250 }, (_, i) => i + 1);
    if (desc) ids.reverse();
    return fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      numberMatched: 250,
      features: ids.slice(offset, offset + 10).map((i) => ({
        type: "Feature",
        id: i,
        properties: { nom: `Parc ${String(i).padStart(3, "0")}` },
        geometry: null,
      })),
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  await page.getByRole("dialog", { name: "Nouvel élément" }).getByLabel("Type").selectOption("app");
  await page.getByLabel("Titre", { exact: true }).fill("App tableau");
  await page.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/apps\/9\/edit$/);
  await page.getByRole("button", { name: "Ajouter une source" }).click();
  await page.getByLabel(/Collection de la source/).fill("parcs");
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Enregistrer" }).click();

  await page.goto("/apps/9");
  await expect(page.getByText("250 lignes au total")).toBeVisible();
  await expect(page.getByText("Page 1 / 25")).toBeVisible();
  await page.getByRole("button", { name: "Suivant" }).click();
  await expect(page.getByText("Parc 011")).toBeVisible();
  // En-tête triable de DataTable = <th> (columnheader), pas un bouton.
  const header = page.getByRole("columnheader", { name: "nom" });
  await header.click(); // tri ascendant, page 1
  await header.click(); // tri descendant
  await expect(page.getByText("Parc 250")).toBeVisible();
  expect(requests.some((u) => u.searchParams.get("sortby") === "-nom")).toBe(true);
});

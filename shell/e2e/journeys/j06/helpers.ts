import { execFileSync } from "node:child_process";
import type { Page } from "@playwright/test";
import { loginOidc, type PersonaName } from "../_fixtures/env";

export { spaGo as spaGoto } from "../_fixtures/env";

export async function openAs(page: Page, persona: PersonaName): Promise<void> {
  await loginOidc(page, persona);
  await page.getByRole("navigation", { name: /domaines/i }).waitFor();
}

// Exécute du Python dans le conteneur cœur (mêmes dépendances que la prod).
export function corePython(code: string): string {
  return execFileSync("docker", ["exec", "-i", "geostudio-core-1", "python", "-"], {
    input: code,
    encoding: "utf8",
    stdio: ["pipe", "pipe", "pipe"],
  });
}

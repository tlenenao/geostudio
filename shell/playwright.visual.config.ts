import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

// T01 : régression visuelle seule, à lancer DANS l'image Playwright épinglée (CI : job
// shell-visual ; local : scripts/e2e-visual-docker.sh), où les références ont été générées.
export default defineConfig({
  ...base,
  projects: [{ name: "chromium", testMatch: /e2e\/visual-regression\.spec\.ts$/ }],
});

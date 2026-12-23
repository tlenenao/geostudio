import { defineConfig } from "@playwright/test";
import { quarantineGrepInvert } from "./e2e/quarantine";

// Suite séparée de playwright.config.ts (mock) : celle-ci suppose une
// stack docker compose déjà démarrée (postgis+keycloak+core+shell réels,
// CORE_AUTH_MODE=oidc) — pas de webServer local, pas de mock réseau
// (SP-26/3.8, I13 revue de projet 2026-08-20).
export default defineConfig({
  testDir: "./e2e-oidc",
  use: { baseURL: process.env.OIDC_SHELL_URL ?? "http://localhost:8300", locale: "fr-FR" },
  retries: 0, // QDC-07 : jamais de réessai ; instable = quarantaine datée
  grepInvert: quarantineGrepInvert("e2e-oidc"),
  timeout: 30_000,
});

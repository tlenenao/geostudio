import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";
import { copyMaplibreWorkerPlugin } from "./vite.copyMaplibreWorker.ts";
import { serviceWorkerPlugin } from "./vite.serviceWorker.ts";

export default defineConfig({
  plugins: [react(), tailwindcss(), copyMaplibreWorkerPlugin(), serviceWorkerPlugin()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  build: {
    // manifest: filet de taille (scripts/check-bundle-size.mjs, Task 9) —
    // calcule la charge JS/CSS initiale réelle depuis dist/.vite/manifest.json.
    manifest: true,
    // Attente au niveau module dans i18n/index.ts (locale active avant les `t()` de module).
    target: "es2022",
    rollupOptions: {
      output: {
        codeSplitting: {
          groups: [
            // Bibliothèques volumineuses (GAP-68), une par famille. @deck.gl/@loaders.gl restent
            // au découpage automatique : fusionnés avec maplibre-gl, ils deviennent une
            // dépendance STATIQUE de l'entrée (mesuré).
            { name: "vendor-map", test: /node_modules.*maplibre-gl/, priority: 20 },
            { name: "vendor-echarts", test: /node_modules.*echarts/, priority: 20 },
            { name: "vendor-lit", test: /node_modules.*lit/, priority: 20 },
            // Tout ce que l'entrée charge d'office, en un fichier : 50 morceaux dont 27 sous 2 Ko
            // coûtaient ~1 s de LCP en 4G lente (Lighthouse, 133 requêtes -> 84).
            // index.html et main.tsx restent à part : une entrée vide disparaît du manifeste, dont dépendent la
            // porte de taille et le service worker.
            {
              name: "initial",
              tags: ["$initial"],
              test: (id: string) => !/\/(index\.html|src\/main\.tsx)$/.test(id),
              priority: 10,
            },
            // Socle partagé avec la plupart des pages : sans lui, le groupe suivant l'absorbe et le
            // catalogue public charge tout le rendu d'app.
            {
              name: "ui-base",
              test: /src\/(ui\/kit\/(Input|Textarea|NativeSelect|Checkbox)\.tsx|i18n\/domains\/misc|shell\/useDocumentMeta|pages\/PublicNotFound|map\/(use)?[bB]asemaps)|react-query.*[uU]seQueries/,
              priority: 6,
            },
            { name: "i18n-widgets", test: /src\/i18n\/domains\/widgets/, priority: 6 },
            // Page d'app publiée et ses dépendances statiques, en un fichier : hors HTTP/2 (six
            // connexions par hôte), 28 petits morceaux retardaient de 750 ms la requête de config (REV-602).
            {
              name: "public-app",
              test: /src\/(pages\/PublicItemPage\.tsx|api\/domains\/apps\.ts)$/,
              priority: 5,
            },
          ],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: true,
    // e2e-oidc/** (SP-26/3.8) : suite Playwright séparée, mêmes raisons que
    // e2e/** — vitest ramasserait sinon *.spec.ts par son pattern d'include
    // par défaut et échouerait à la collecte (test.describe de Playwright,
    // pas de vitest).
    exclude: ["e2e/**", "e2e-oidc/**", "node_modules/**", "scripts/**"],
    coverage: {
      provider: "v8",
      reporter: ["text", "json-summary"],
      exclude: [
        "e2e/**",
        "e2e-oidc/**",
        "node_modules/**",
        "src/api/generated/**",
        // SHELL-24 : desktop-etl gelé (v0.4-C tâche 19), hors périmètre 1.0 ; dégel = retirer cette ligne
        "src/desktop/**",
        "**/*.test.{ts,tsx}",
      ],
    },
  },
});

// Captures des 3 looks (clair + sombre) + une variante densité compacte.
// Usage : node capture.mjs   (Playwright de shell/node_modules, Chromium déjà téléchargé)
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
const HERE = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(HERE, "../../../../shell/package.json"));
const { chromium } = require("playwright");
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
const shots = [];
for (const look of ["geostudio", "aurore", "cadastre"])
  for (const theme of ["light", "dark"]) shots.push({ look, theme });
shots.push({ look: "aurore", theme: "light", density: "compact" });
for (const s of shots) {
  const q = new URLSearchParams(Object.entries(s));
  await page.goto(`file://${join(HERE, "demo.html")}?${q}`);
  await page.waitForTimeout(600); // laisser finir les transitions de fond
  const name = `look-${s.look}-${s.theme === "dark" ? "sombre" : "clair"}${s.density ? "-compact" : ""}.png`;
  await page.screenshot({ path: join(HERE, name), fullPage: true });
  console.log(name);
}
await browser.close();

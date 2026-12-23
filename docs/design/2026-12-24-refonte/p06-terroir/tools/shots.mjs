import { chromium } from "/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs";
const dir = new URL("../", import.meta.url).pathname;
const b = await chromium.launch();
const go = async (vp, hash, q, out) => {
  const p = await b.newPage({ viewport: vp });
  await p.goto(`file://${dir}index.html${q}#${hash}`);
  await p.waitForTimeout(500);
  await p.screenshot({ path: dir + out });
  await p.close();
};
const D = { width: 1440, height: 900 }, M = { width: 390, height: 844 };
await go(D, "cat", "", "desktop-catalogue.png");
await go(D, "map", "", "desktop-carte.png");
await go(D, "dash", "", "desktop-dashboard.png");
await go(M, "cat", "", "mobile-catalogue.png");
await go(M, "map", "", "mobile-carte.png");
await go(D, "cat", "?theme=dark", "desktop-catalogue-dark.png");
await go(D, "map", "?theme=dark", "desktop-carte-dark.png");
await b.close();

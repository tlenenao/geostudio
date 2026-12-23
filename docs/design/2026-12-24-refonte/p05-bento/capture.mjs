import { chromium } from '/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs';
import { fileURLToPath } from 'url';
import path from 'path';
const dir = path.dirname(fileURLToPath(import.meta.url));
const url = 'file://' + dir + '/index.html';
const b = await chromium.launch();
async function shot(name, { w, h, screen, dark, full, scale = 1 }) {
  const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: scale, colorScheme: dark ? 'dark' : 'light', reducedMotion: 'reduce' });
  const p = await c.newPage();
  await p.goto(url);
  await p.evaluate(([s, d]) => { document.documentElement.dataset.theme = d; document.querySelector(`[data-screen=${s}]`).click(); }, [screen, dark ? 'dark' : 'light']);
  await p.waitForTimeout(400);
  await p.screenshot({ path: `${dir}/${name}.png`, fullPage: full });
  await c.close();
}
const D = { w: 1440, h: 900 }, M = { w: 390, h: 844, scale: 2 };
await shot('desktop-catalogue', { ...D, screen: 'catalogue', full: true });
await shot('desktop-carte', { ...D, screen: 'carte' });
await shot('desktop-dashboard', { ...D, screen: 'dashboard', full: true });
await shot('mobile-catalogue', { ...M, screen: 'catalogue', full: false });
await shot('mobile-carte', { ...M, screen: 'carte' });
await shot('desktop-catalogue-dark', { ...D, screen: 'catalogue', dark: true, full: true });
await shot('desktop-carte-dark', { ...D, screen: 'carte', dark: true });
await b.close();

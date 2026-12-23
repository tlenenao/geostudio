import { chromium } from '/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs';
import { pathToFileURL } from 'node:url';
import { dirname, join } from 'node:path';
const dir = dirname(new URL(import.meta.url).pathname);
const url = (q, h) => pathToFileURL(join(dir, 'index.html')).href + q + '#' + h;
const shots = [
  ['desktop-catalogue', 1440, 900, '', 'catalogue'],
  ['desktop-carte', 1440, 900, '?drawer=1', 'carte'],
  ['desktop-dashboard', 1440, 900, '?drawer=1', 'dashboard'],
  ['mobile-catalogue', 390, 844, '', 'catalogue'],
  ['mobile-carte', 390, 844, '?sheet=open', 'carte'],
  ['desktop-catalogue-dark', 1440, 900, '?theme=dark', 'catalogue'],
  ['desktop-carte-dark', 1440, 900, '?theme=dark&drawer=1', 'carte'],
  ['extra-mobile-carte-peek', 390, 844, '', 'carte'],
  ['extra-mobile-dashboard', 390, 844, '', 'dashboard'],
  ['extra-dashboard-dark', 1440, 900, '?theme=dark', 'dashboard'],
];
const b = await chromium.launch();
const reqs = [];
for (const [n, w, h, q, hash] of shots) {
  const p = await b.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  p.on('request', r => { if (!r.url().startsWith('file:')) reqs.push(r.url()); });
  p.on('pageerror', e => console.log('ERR', n, e.message));
  await p.goto(url(q, hash)); await p.waitForTimeout(900);
  await p.screenshot({ path: join(dir, n + '.png') }); await p.close();
}
console.log('requêtes non-file:', reqs.length);
await b.close();

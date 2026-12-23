import { createRequire } from 'module';
const require = createRequire('/home/lenen/projets/geostudio-design/shell/package.json');
const { chromium } = require('playwright');
const url = 'file://' + process.cwd() + '/index.html';
const b = await chromium.launch();
async function shot(name, {w=1440,h=900,screen='catalogue',theme='light',mobile=false,palette=false}) {
  const ctx = await b.newContext({ viewport:{width:w,height:h}, deviceScaleFactor: 1, hasTouch: mobile });
  const p = await ctx.newPage();
  await p.goto(url + `?theme=${theme}#${screen}`);
  await p.evaluate(() => document.fonts.ready);
  if (palette) { await p.keyboard.press('Control+k'); }
  await p.waitForTimeout(500);
  await p.screenshot({ path: name + '.png' });
  await ctx.close();
}
await shot('desktop-catalogue', {screen:'catalogue'});
await shot('desktop-carte', {screen:'carte'});
await shot('desktop-dashboard', {screen:'dashboard'});
await shot('mobile-catalogue', {w:390,h:844,screen:'catalogue',mobile:true});
await shot('mobile-carte', {w:390,h:844,screen:'carte',mobile:true});
await shot('desktop-catalogue-dark', {screen:'catalogue',theme:'dark'});
await shot('desktop-carte-dark', {screen:'carte',theme:'dark'});
await shot('desktop-dashboard-dark', {screen:'dashboard',theme:'dark'});
await shot('desktop-palette-dark', {screen:'carte',theme:'dark',palette:true});
await b.close();

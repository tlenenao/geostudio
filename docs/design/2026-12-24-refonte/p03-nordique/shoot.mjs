import { chromium } from '/home/lenen/projets/geostudio-design/shell/node_modules/playwright/index.mjs';
import { fileURLToPath } from 'url'; import path from 'path';
const d = path.dirname(fileURLToPath(import.meta.url)); const url = 'file://' + d + '/index.html';
const b = await chromium.launch();
async function shot(name, tab, {w=1440,h=900,dark=false,mobile=false}={}) {
  const c = await b.newContext({ viewport:{width:w,height:h}, deviceScaleFactor: mobile?2:1, isMobile:mobile, hasTouch:mobile });
  const p = await c.newPage(); const reqs=[]; p.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('data:'))reqs.push(r.url())});
  await p.goto(url); if(dark) await p.click('#theme');
  if(tab!=='catalogue') await p.click(mobile?`.mnav [data-go=${tab}]`:`#t-${tab}`);
  await p.waitForTimeout(400); await p.screenshot({path:`${d}/${name}.png`}); if(reqs.length)console.log('RESEAU',reqs); await c.close();
}
await shot('desktop-catalogue','catalogue'); await shot('desktop-carte','carte'); await shot('desktop-dashboard','dashboard');
await shot('mobile-catalogue','catalogue',{w:390,h:844,mobile:true}); await shot('mobile-carte','carte',{w:390,h:844,mobile:true});
await shot('desktop-catalogue-dark','catalogue',{dark:true}); await shot('desktop-carte-dark','carte',{dark:true});
await shot('desktop-dashboard-dark','dashboard',{dark:true});
await b.close();
